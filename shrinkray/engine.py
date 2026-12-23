"""Dynamic dispatch, characterization, immutable proposals and serial integration."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import threading
import time
import uuid
from contextlib import contextmanager, nullcontext
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import asdict, dataclass
from pathlib import Path

from . import checks
from .planner import RULES, function, metrics, plan, rewrite
from .repo import export
from .runtime import LocalRuntime
from .cloud import CreationBudget, BudgetExhausted


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + uuid.uuid4().hex)
    tmp.write_text(text, encoding="utf-8")
    # Windows may briefly deny a replace while the progress reader holds the old file.
    for attempt in range(6):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 5:
                raise
            time.sleep(0.02 * (attempt + 1))


def encode(value):
    return json.dumps(value, indent=2, ensure_ascii=False)


@dataclass
class Proposal:
    original: bytes
    replacement: bytes
    test_path: str
    tests: bytes
    guarded: bool
    lesson: str


class Skills:
    def __init__(self, home):
        self.root = home / "skills"

    def get(self, rule):
        path = self.root / rule / "SKILL.md"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def publish(self, task, guarded):
        # A single coordinator publishes reviewed templates. Raw model notes stay in the report.
        if task.rule == "semantic":
            return ""
        advice = {
            "dispatch": "Check every key and one unknown key. Only use a lookup for literal values and unique string keys.",
            "predicate": "Check both outcomes. Preserve an actual bool for truthy objects.",
            "coalesce": "Preserve evaluation order and short-circuiting. Verify each original branch separately.",
            "temporary": "Only inline the immediately returned binding. Check exceptions and avoid extra evaluation.",
        }[task.rule]
        if guarded or "unhashable: guard" in self.get(task.rule):
            advice += "\n\nHandle list and dict inputs if the original accepts them.\n\nunhashable: guard"
        text = f"---\nname: {task.rule}\ndescription: {RULES[task.rule]}\n---\n\n{advice}\n\nCapture observed behavior before rewriting. Stop if tests or complexity regress.\n"
        write(self.root / task.rule / "SKILL.md", text)
        return text


class Engine:
    def __init__(
        self,
        source,
        home,
        workers="auto",
        limit=12,
        runtime=None,
        model=None,
        runner="unittest",
        branch=None,
        max_sandboxes=None,
    ):
        self.auto = workers == "auto"
        self.cap = 3 if self.auto else workers
        if type(self.cap) is not int or not 1 <= self.cap <= 8 or not 1 <= limit <= 100:
            raise ValueError("Use 1–8 workers and 1–100 tasks")
        self.remote = hasattr(runtime, "budget")
        self.max_sandboxes = (
            (3 if self.remote else None) if max_sandboxes is None else max_sandboxes
        )
        if self.max_sandboxes is not None and (
            type(self.max_sandboxes) is not int or self.max_sandboxes < 1
        ):
            raise ValueError("Use a positive sandbox budget")
        self.source, self.workers, self.limit = (
            source,
            self.cap if self.auto else workers,
            limit,
        )
        self.suggested = None
        self.runtime, self.model = runtime or LocalRuntime(), model
        self.runner, self.branch = runner, branch
        self.skills = Skills(Path(home))
        self.start = time.monotonic()
        self.lock = threading.RLock()
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.output = Path(home) / "runs" / run_id
        self.output.mkdir(parents=True)
        self.state = dict(
            id=run_id,
            repo=source.name,
            sha=source.sha,
            workers=self.workers,
            worker_cap=self.cap,
            max_sandboxes=self.max_sandboxes,
            sandbox_requests=0,
            task_sandboxes_created=0,
            deferred=0,
            worker_mode="auto" if self.auto else "fixed",
            status="Planning",
            tasks={},
            sessions={},
            events=[],
            baseline=0,
            passed=0,
            removed=0,
            added=0,
            branches=0,
            accepted=0,
            elapsed=0,
            mode="Model" if model else "Offline",
            runtime=type(self.runtime).__name__,
            runner=runner,
        )
        self.tree = source.files.copy()
        self.context = threading.local()
        self.cleanup_error = threading.Event()
        self.state["model_id"] = getattr(model, "model", None)
        self.state["model_provider"] = getattr(model, "provider", None)
        if self.remote:
            self.runtime.budget = CreationBudget(self.max_sandboxes)
            self.runtime.on_reservation = self.record_request
        if hasattr(self.runtime, "notify"):
            self.runtime.notify = self.sandbox_event
            self.state["sandboxes"] = {}

    def record_request(self, used):
        with self.lock:
            self.state["sandbox_requests"] = max(self.state["sandbox_requests"], used)

    def session_stage(self, owner, stage, message, sid=None):
        """Record even brief transitions between dashboard polls."""
        with self.lock:
            row = self.state["tasks"].get(owner, {})
            session = self.state["sessions"].setdefault(
                owner,
                dict(
                    owner=owner,
                    role="integration" if owner == "SYS" else "task",
                    path=row.get("path"),
                    sandbox_id=None,
                    history=[],
                ),
            )
            if sid is not None:
                session["sandbox_id"] = sid
            now = round(time.monotonic() - self.start, 2)
            message = " ".join(message.split())[:180]
            session.update(
                stage=stage, message=message, worker=row.get("worker"), updated=now
            )
            session["history"].append(dict(stage=stage, message=message, time=now))

    def sandbox_event(self, stage, sid):
        with self.lock:
            if stage == "Cleanup failed":
                self.cleanup_error.set()
            owner = getattr(self.context, "task", "SYS")
            self.state["sandboxes"][sid] = {"stage": stage, "owner": owner}
            if stage == "Created":
                self.session_stage(owner, stage, "Preparing the repository", sid)
            elif stage == "Cleanup failed":
                self.session_stage(
                    owner, "Failed", "Deletion failed. Check Daytona.", sid
                )
            elif stage == "Deleted":
                self.session_stage(owner, "Closed", "Sandbox deleted", sid)
            if owner in self.state["tasks"]:
                if stage == "Created":
                    self.state["task_sandboxes_created"] += 1
                self.state["tasks"][owner]["sandbox_id"] = sid
            else:
                self.state["integration_sandbox"] = sid
            active = sum(
                item["stage"] != "Deleted" for item in self.state["sandboxes"].values()
            )
            self.state["peak_sandboxes"] = max(
                active, self.state.get("peak_sandboxes", 0)
            )
            self.event(None, stage, f"Daytona · {owner} · {sid}")

    @contextmanager
    def session(self, snapshot, *, integration=False):
        owner = "SYS" if integration else self.context.task
        method = getattr(self.runtime, "session", None)
        self.session_stage(
            owner,
            "Provisioning",
            "Starting Daytona sandbox" if self.remote else "Preparing local workspace",
        )
        try:
            if self.remote:
                context = method(snapshot, integration=integration)
            else:
                context = method(snapshot) if method else nullcontext()
            with context as box:
                if integration:
                    self.session_stage(owner, "Baseline", "Running original tests")
                else:
                    self.session_stage(owner, "Running", "Starting worker")
                try:
                    yield box
                finally:
                    self.session_stage(owner, "Cleaning up", "Releasing workspace")
        except BudgetExhausted:
            raise
        except Exception as exc:
            with self.lock:
                if self.state["sessions"][owner]["stage"] != "Failed":
                    self.session_stage(owner, "Failed", str(exc))
            raise
        else:
            with self.lock:
                if self.state["sessions"][owner]["stage"] == "Cleaning up":
                    self.session_stage(owner, "Closed", "Workspace released")

    def assigned_worker(self, task, snapshot):
        self.context.task = task.id
        try:
            with self.session(snapshot):
                return self.worker(task, snapshot)
        finally:
            self.context.task = "SYS"

    def view(self):
        with self.lock:
            if self.state["status"] not in ("Complete", "Failed"):
                self.update()
            return json.loads(encode(self.state))

    def update(self, **fields):
        with self.lock:
            self.state.update(fields)
            self.state["elapsed"] = round(time.monotonic() - self.start, 2)

    def event(self, task, stage, message, **fields):
        with self.lock:
            self.update()
            tid = task.id if task else "SYS"
            if task:
                row = self.state["tasks"][tid]
                previous = row["stage"]
                row.update(stage=stage, message=message, **fields)
                # The worker has already closed when its proposal reaches integration.
                if stage == "Integrating":
                    self.session_stage(
                        "SYS", stage, f"Testing {tid} with accepted changes"
                    )
                elif previous == "Integrating":
                    self.session_stage("SYS", "Ready", f"{tid} {stage.lower()}")
                elif stage not in ("Merged", "Rejected"):
                    self.session_stage(tid, stage, message)
            self.state["events"].append(
                dict(time=self.state["elapsed"], task=tid, stage=stage, message=message)
            )

    def checkpoint(self):
        snap = self.view()
        write(self.output / "report.json", encode(snap))
        for tid, row in snap["tasks"].items():
            if row["stage"] in ("Merged", "Rejected", "Blocked", "Deferred"):
                write(self.output / tid / "report.json", encode(row))

    def run(self):
        try:
            self.execute()
        except Exception as exc:
            with self.lock:
                self.update(status="Failed", error=str(exc))
                self.event(None, "Failed", str(exc))
                for tid, row in self.state["tasks"].items():
                    if row["stage"] == "Queued":
                        row.update(stage="Blocked", message="Run stopped before assignment")
                        self.session_stage(tid, row["stage"], row["message"])
        with self.lock:
            if self.state["status"] != "Failed":
                self.update(status="Complete")
            self.checkpoint()
        return self.view()

    def make_plan(self):
        return plan(self.source, self.limit, self.model)

    def execute(self):
        self.event(
            None, "Scan", f"Inspecting {len(self.tree)} files at {self.source.sha[:10]}"
        )
        tasks = self.make_plan()
        # The model recommends a concurrency level. The scheduler owns the hard limits.
        available = len({task.path for task in tasks})
        if self.max_sandboxes is not None:
            available = min(available, self.max_sandboxes)
        proposed = (
            self.suggested
            if self.auto and type(self.suggested) is int and self.suggested > 0
            else None
        )
        self.workers = min(self.workers, available, proposed or self.workers)
        method = (
            "Planner"
            if proposed
            else ("Automatic fallback" if self.auto else "Fixed limit")
        )
        self.update(workers=self.workers, suggested_workers=proposed)
        self.event(
            None,
            "Capacity",
            f"{method} · {self.workers} concurrent workers · {self.max_sandboxes or self.limit} task sessions available for the run",
        )
        self.update(
            tasks={
                t.id: dict(
                    **asdict(t),
                    stage="Queued",
                    message="Waiting for a worker",
                    attempts=[],
                )
                for t in tasks
            },
            status="Baseline",
        )
        if tasks:
            for task in tasks:
                self.session_stage(task.id, "Queued", "Waiting for a worker")
            with self.session(self.tree, integration=True):
                self.execute_tasks(tasks)
        else:
            self.event(None, "Plan", "No work selected. No sandboxes needed.")
        self.update(status="Exporting")
        commit = export(self.source, self.tree, self.output, self.branch)
        self.update(commit=commit, branch=self.branch if commit else None)
        self.event(
            None,
            "Complete",
            f'{self.state["accepted"]} changes integrated and exported',
        )

    def execute_tasks(self, tasks):
        baseline = self.baseline()
        self.session_stage("SYS", "Ready", "Waiting for worker proposals")
        self.update(
            status="Running",
            baseline=baseline["count"],
            passed=baseline["count"],
            baseline_log=baseline["log"],
        )
        self.event(
            None,
            "Plan",
            f'{len(tasks)} tasks queued · {baseline["count"]} original tests',
        )
        self.schedule(tasks)

    def baseline(self):
        with self.runtime.open(self.tree) as box:
            baseline = checks.suite(box, self.runner)
        if not baseline["ok"]:
            raise ValueError("Original suite failed. " + baseline["log"])
        if self.runner == "unittest":
            modules = set(baseline["modules"])
            missed = []
            for name, data in self.tree.items():
                file = Path(name)
                if file.suffix != ".py" or not (
                    file.stem.startswith("test") or file.stem.endswith("_test")
                ):
                    continue
                if file.stem in ("tests", "testing") and not data.strip():
                    continue
                if ".".join(file.with_suffix("").parts) not in modules and data.strip():
                    missed.append(name)
            if missed:
                raise ValueError(
                    "unittest did not discover tests in "
                    + ", ".join(missed[:5])
                    + ". Try --runner pytest."
                )
        if (
            not baseline["count"]
            and self.runner == "pytest"
            and any(
                Path(f).match("test*.py") or f.endswith("_test.py") for f in self.tree
            )
        ):
            raise ValueError(
                "pytest found no passing tests despite visible test files. Check discovery."
            )
        return baseline

    def defer(self, task):
        self.update(deferred=self.state["deferred"] + 1)
        self.event(
            task,
            "Deferred",
            "Run sandbox budget reached. No further task sandbox will be created.",
        )

    def schedule(self, tasks):
        waiting = tasks.copy()
        dispatched = 0
        running, done, failed = {}, set(), set()
        slots = set(range(1, self.workers + 1))
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            while waiting or running:
                for t in waiting.copy():
                    if failed.intersection(t.depends):
                        failed.add(t.id)
                        self.event(
                            t, "Blocked", "An earlier change in this file was rejected"
                        )
                        waiting.remove(t)
                if self.cleanup_error.is_set():
                    for t in waiting:
                        self.event(
                            t,
                            "Blocked",
                            "A sandbox could not be deleted. Check the Daytona dashboard.",
                        )
                    waiting.clear()
                while slots and not self.cleanup_error.is_set():
                    # Prioritize ready work before allocating a nonrenewable task session.
                    if (
                        self.max_sandboxes is not None
                        and dispatched >= self.max_sandboxes
                    ):
                        for pending in waiting:
                            self.defer(pending)
                        waiting.clear()
                        break
                    ready = [t for t in waiting if done.issuperset(t.depends)]
                    if not ready:
                        break
                    task = max(ready, key=lambda t: t.priority)
                    waiting.remove(task)
                    dispatched += 1
                    if not self.remote and self.max_sandboxes is not None:
                        self.record_request(dispatched)
                    slot = min(slots)
                    slots.remove(slot)
                    self.event(
                        task,
                        "Assigned",
                        f"Worker {slot} acquired {task.name}",
                        worker=slot,
                        based_on=self.state["accepted"],
                    )
                    running[
                        pool.submit(self.assigned_worker, task, self.tree.copy())
                    ] = (
                        task,
                        slot,
                    )
                if not running:
                    if self.cleanup_error.is_set():
                        raise RuntimeError(
                            "Sandbox deletion failed. Check the Daytona dashboard."
                        )
                    if waiting:
                        raise ValueError("Unresolvable task dependencies")
                    break
                complete, _ = wait(running, return_when=FIRST_COMPLETED)
                for job in complete:
                    task, slot = running.pop(job)
                    slots.add(slot)
                    try:
                        self.integrate(task, job.result())
                        done.add(task.id)
                    except BudgetExhausted:
                        failed.add(task.id)
                        self.defer(task)
                    except Exception as exc:
                        failed.add(task.id)
                        self.event(task, "Rejected", str(exc))
                    self.checkpoint()
        if self.cleanup_error.is_set():
            raise RuntimeError("Sandbox deletion failed. Check the Daytona dashboard.")

    def worker(self, task, snapshot):
        original = snapshot[task.path]
        src = original.decode()
        fn = function(src, task.name)
        before, complexity = metrics(src)
        skill = self.skills.get(task.rule)
        test_path = (
            "test_shrinkray_"
            + hashlib.sha256(
                (task.path + ":" + task.name).encode() + original
            ).hexdigest()[:12]
            + ".py"
        )
        if test_path in snapshot:
            raise ValueError("Generated test path exists")
        self.event(
            task,
            "Probing",
            "Reading existing behavior",
            skill_used=bool(skill),
            skill=skill,
            before=before,
        )
        with self.runtime.open(snapshot) as box:
            cases = checks.inputs(fn)
            if task.rule == "dispatch" and len(cases[0]) == 1:
                for extra in [[[]], [{}]]:
                    if extra not in cases:
                        cases.append(extra)
            if self.model:
                cases += self.model.cases(fn, task, skill)
            tests, count = checks.characterize(box, task, cases)
            write(self.output / task.id / test_path, tests.decode())
            self.event(
                task,
                "Testing",
                f"Checking {count} new cases against original code",
                test_path=test_path,
                test_code=tests.decode(),
                cases=count,
            )
            box.put(test_path, tests)
            base = checks.suite(box, self.runner)
            if not base["ok"] or base["count"] < count + self.state["baseline"]:
                raise ValueError(
                    "Characterization failed or tests missing. " + base["log"]
                )
            guarded = "unhashable: guard" in skill and task.rule == "dispatch"
            feedback, attempts = "", []
            for i in range(2):
                self.event(
                    task,
                    "Refactoring",
                    f"Attempt {i+1} · {task.objective}",
                    original_tests=base,
                )
                lesson = ""
                if self.model:
                    new, lesson = self.model.change(src, fn, task, skill, feedback)
                else:
                    new = rewrite(src, fn, task.rule, guarded)
                after, branches = metrics(new)
                diff = "".join(
                    difflib.unified_diff(
                        src.splitlines(True),
                        new.splitlines(True),
                        "a/" + task.path,
                        "b/" + task.path,
                    )
                )
                self.event(
                    task,
                    "Verifying",
                    "Replaying frozen tests",
                    diff=diff,
                    after=after,
                    reduction=before - after,
                    branch_delta=complexity - branches,
                )
                if after >= before or branches > complexity:
                    result = dict(
                        ok=False,
                        log="No net code reduction or branch count increased",
                        count=0,
                    )
                else:
                    box.put(task.path, new.encode())
                    box.put(test_path, tests)
                    result = checks.suite(box, self.runner)
                attempts.append(dict(**result, diff=diff))
                self.event(
                    task,
                    "Verifying",
                    f'{result["count"]} tests run',
                    attempts=list(attempts),
                )
                if result["ok"] and result["count"] >= base["count"]:
                    write(self.output / task.id / "change.diff", diff)
                    self.event(
                        task,
                        "Proposed",
                        "Worker checks passed",
                        lesson=lesson,
                        summary=task.objective,
                    )
                    return Proposal(
                        original, new.encode(), test_path, tests, guarded, lesson
                    )
                feedback = result["log"]
                if not self.model:
                    if (
                        task.rule != "dispatch"
                        or guarded
                        or "unhashable type" not in feedback
                    ):
                        break
                    guarded = True
                self.event(task, "Retry", "Using test feedback to revise the patch")
            raise ValueError("Worker verification failed. " + feedback[-500:])

    def promote(self, task, p):
        return self.skills.publish(task, p.guarded)

    def verify_combined(self, candidate, task):
        with self.runtime.open(candidate) as box:
            return checks.suite(box, self.runner)

    def integrate(self, task, p):
        self.event(
            task, "Integrating", "Testing all accepted changes in a clean workspace"
        )
        if self.tree[task.path] != p.original or p.test_path in self.tree:
            raise ValueError("Stale proposal or test collision")
        candidate = dict(self.tree)
        candidate[task.path] = p.replacement
        if p.test_path:
            candidate[p.test_path] = p.tests
        row = self.state["tasks"][task.id]
        result = self.verify_combined(candidate, task)
        if not result["ok"] or result["count"] < self.state["passed"] + row["cases"]:
            raise ValueError("Combined suite failed. " + result["log"])
        self.tree = candidate
        self.update(
            accepted=self.state["accepted"] + 1,
            removed=self.state["removed"] + row["reduction"],
            branches=self.state["branches"] + row["branch_delta"],
            passed=result["count"],
            added=self.state["added"] + row["cases"],
        )
        try:
            published = self.promote(task, p)
        except OSError as exc:
            self.event(None, "Warning", "Could not save skill. " + str(exc))
            published = ""
        self.event(
            task,
            "Merged",
            f'{result["count"]} tests passed together',
            integration=result,
            skill_saved=published,
        )
