"""File-level model workflow. Only the coordinator chooses filenames and commands."""

from __future__ import annotations
import ast
import difflib
import hashlib
import re

from pathlib import Path

from . import suites
from .model import ChatModel
from .engine import Engine, Proposal, write
from .planner import Task, metrics

GUIDE = {
    "unittest": "Use unittest.TestCase and import the actual target module. Name each method test_TAG_description. Use self.assertEqual or another concrete assertion. No docstrings.",
    "pytest": "Use standalone def test_TAG_description functions, importing the target module. Use assert with explicit expected values.",
    "go": "Use the same package as the target with testing.T functions named TestTAGDescription. Compare explicit values and use t.Errorf or t.Fatalf containing the word mismatch on failure.",
    "node": "Use node:test and node:assert/strict, importing the target via its relative filename with extension. Use the project module system. Prefix each test title with TAG. No Jest or Vitest.",
}


def measures(src, runner):
    if suites.stack(runner) == "python":
        return metrics(src)
    lines = [
        line
        for line in src.splitlines()
        if line.strip() and not line.lstrip().startswith(("//", "/*", "*", "*/"))
    ]
    return len(lines), len(
        re.findall(r"\b(?:if|while|for|case|catch)\b", "\n".join(lines))
    )


def mutation_targets(source, runner):
    """Suggest unambiguous literal assignments in otherwise repeated code."""
    if runner not in ("unittest", "pytest"):
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    candidates = []
    for item in ast.walk(tree):
        if (isinstance(item, ast.Assign) and isinstance(item.value, ast.Constant)
                and item.lineno == item.end_lineno and isinstance(item.targets[0], ast.Name)):
            snippet = ast.get_source_segment(source, item)
            if snippet and len(snippet) < 95 and source.count(snippet) == 1:
                candidates.append(snippet)
                if len(candidates) == 8:
                    break
    return candidates


def edit(original, change):
    old, new = change["find"], change["replace"]
    if (
        not isinstance(old, str)
        or not isinstance(new, str)
        or not old.strip()
        or original.count(old) != 1
        or old == new
    ):
        raise ValueError(
            "Supply an exact unique find string and a different replacement"
        )
    return original.replace(old, new, 1)


def refactor_edit(original, change):
    """Allow a model to return a complete shorter module without echoing the original."""
    if "replacement_source" not in change:
        return edit(original, change)
    if "find" in change or "replace" in change:
        raise ValueError("Choose one replacement format")
    replacement = change["replacement_source"]
    if not isinstance(replacement, str) or not replacement.strip():
        raise ValueError("Supply a nonempty replacement file")
    return edit(original, {"find": original, "replace": replacement})


def native_inline(src, runner):
    # Only collapse a single-line local binding immediately returned on the next line.
    pattern = (
        r"^(?P<i>[ \t]+)(?:const|let|var) (?P<n>\w+)\s*=\s*(?P<v>[^;\n]+?);?[ \t]*\n(?P=i)return (?P=n);?[ \t]*$"
        if runner == "node"
        else r"^(?P<i>[ \t]+)(?P<n>\w+)\s*:=\s*(?P<v>[^\n]+?)\n(?P=i)return (?P=n)[ \t]*$"
    )
    m = re.search(pattern, src, re.M)
    if (
        not m
        or "//" in m["v"]
        or "/*" in m["v"]
        or re.search(r"\b" + re.escape(m["n"]) + r"\b", m["v"])
    ):
        return None
    prefix = src[: m.start()] + m["i"] + "return "
    suffix = (";" if runner == "node" else "") + src[m.end() :]
    return prefix + m["v"] + suffix, prefix + "0" + suffix


class AgentEngine(Engine):
    def __init__(self, *a, project_test=None, **kw):
        self.project_test = project_test
        super().__init__(*a, **kw)
        self.state["mode"] = "LLM tests" if self.model else "Existing tests"
        self.state["language"] = suites.stack(self.runner)
        self.state["project_test"] = project_test

    def make_plan(self):
        candidates = []
        for path, data in sorted(self.tree.items()):
            if (
                suites.language(path) != suites.stack(self.runner)
                or suites.is_test(path)
                or any(
                    x in ("tests", "fixtures", "__fixtures__") for x in Path(path).parts
                )
                or self.source.scope is not None
                and path not in self.source.scope
                or len(data) > 48000
            ):
                continue
            try:
                src = data.decode()
            except UnicodeError:
                continue
            if len(src.splitlines()) < 2:
                continue
            if not self.model and not native_inline(src, self.runner):
                continue
            candidates.append(
                Task(
                    "",
                    path,
                    Path(path).name,
                    "",
                    self.runner + "-verified",
                    len(src.splitlines()),
                    objective=(
                        "Simplify repeated logic"
                        if self.model
                        else "Inline a returned temporary"
                    ),
                )
            )
        candidates.sort(key=lambda t: -t.size)
        for i, t in enumerate(candidates):
            t.id = f"T{i+1:02}"
            t.priority = len(candidates) - i
        if self.model and candidates:
            if self.auto and isinstance(self.model, ChatModel):
                candidates, self.suggested = self.model.prioritize(
                    candidates[:60],
                    self.source,
                    cap=self.cap,
                    limit=self.limit,
                    sandbox_budget=self.max_sandboxes,
                )
            else:
                candidates = self.model.prioritize(candidates[:60], self.source)
        if not candidates:
            self.event(
                None,
                "Scan",
                "No eligible files. Check scope or configure --cloud for semantic changes.",
            )
        return candidates[: self.limit]

    def check(self, tree, prior=None, mutation=False):
        custom = self.project_test
        tracked = tree
        if custom:
            tracked = {k: v for k, v in tree.items() if k not in self.source.files}
        with self.runtime.open(tree) as box:
            res = suites.run(box, tracked, self.runner)
        if custom and not mutation and res["ok"]:
            original_files = {k: tree[k] for k in self.source.files}
            with self.runtime.open(original_files) as box:
                project = box.run(custom)
            res["ok"] = project.code == 0
            res["log"] += (
                "\nProject tests exited "
                + str(project.code)
                + "\n"
                + project.output[-2000:]
            )

        return suites.retains(res, prior) if prior else res

    def baseline(self):
        self.original_suite = self.check(self.tree)
        if not self.original_suite["ok"]:
            raise ValueError("Original suite failed. " + self.original_suite["log"])
        if not self.model and not self.original_suite["count"]:
            raise ValueError(
                "Offline Node/Go needs existing tests. Use --cloud to generate tests."
            )
        self.integrated = self.original_suite
        return self.original_suite

    def verify_combined(self, candidate, task):
        result = self.check(candidate, self.integrated)
        row = self.state["tasks"][task.id]
        if row.get("generated_ids"):
            suites.retains(result, {"ids": row["generated_ids"]})
        if result["ok"] and result["count"] >= self.integrated["count"]:
            self.next_suite = result
        return result

    def promote(self, task, p):
        self.integrated = self.next_suite
        if not self.model:
            return ""
        rule = task.rule
        # Share runner-specific verification guidance. Keep raw model lessons private to this run.
        text = f"---\nname: {rule}\ndescription: Verify a {self.runner} simplification\n---\n\n{GUIDE[self.runner]}\nExercise the public contract. Test a boundary and make sure the assertion catches an incorrect result. Preserve error behavior."
        write(self.skills.root / rule / "SKILL.md", text)
        return text

    def design(self, task, snapshot, src, digest, skill):
        path = suites.test_name(task.path, digest)
        if path in snapshot:
            raise ValueError("Generated test collision")
        tag = "SR" + digest
        targets = mutation_targets(src, self.runner)
        references = sorted(
            suites.test_paths(snapshot, self.runner),
            key=lambda k: (Path(task.path).stem not in k, len(k)),
        )
        examples = {
            k: snapshot[k][:2200].decode(errors="replace")
            for k in references[:2]
            if "shrinkray_" not in k
        }
        feedback = ""
        for turn in range(2):
            self.event(
                task,
                "Testing",
                (
                    "Designing tests"
                    if not turn
                    else "Repairing invalid tests before refactoring"
                ),
            )
            answer = self.model.ask(
                "Write an executable test file and one small deliberate logic bug for the original source. "
                'Return {"tests":"complete test file","mutation":{"find":"unique original substring","replace":"syntactically valid incorrect expression"}}. '
                "Use two or more distinct tests, including a boundary. Derive expected values independently. "
                "Exercise actual public behavior. No snapshots, stubs of the target, skipped tests, I/O, subprocesses or network. "
                "The mutation must change behavior, not compilation or imports. Use a unique one-line substring. "
                + ("For mutation.find copy one exact string from mutation_targets. Change only its literal value in mutation.replace and assert the affected result. "
                   "For a grouping field, select a different existing field in the input, never a missing key. An exception does not count as catching a bug. "
                   if targets else "")
                + GUIDE[self.runner].replace("TAG", tag),
                mutation_targets=targets,
                stage="tests",
                path=task.path,
                source=src,
                objective=task.objective,
                test_path=path,
                marker=tag,
                examples=examples,
                skill=skill,
                feedback=feedback,
                package=snapshot.get("package.json", b"")[:1500].decode(
                    errors="replace"
                ),
            )
            try:
                tests = answer["tests"].strip() + "\n"
                if tag not in tests or len(tests) > 24000:
                    raise ValueError("Use required test name marker " + tag)
                bug = edit(src, answer["mutation"])
                original = {**snapshot, path: tests.encode()}
                base = self.check(original, self.original_suite)
                observed = [n for n in base["ids"] if tag in n]
                if not base["ok"] or len(set(observed)) < 2:
                    raise ValueError(
                        "Need two named passing tests on the original. " + base["log"]
                    )
                self.event(
                    task,
                    "Mutation",
                    "Checking that a deliberate bug breaks a new assertion",
                    test_path=path,
                    test_code=tests,
                )
                broken = self.check(
                    {**original, task.path: bug.encode()}, mutation=True
                )
                hits = set(observed).intersection(broken["failed"])
                if (
                    broken["ok"]
                    or not hits
                    or not re.search(
                        r"AssertionError|ERR_ASSERTION|assert |mismatch",
                        broken["log"],
                        re.I,
                    )
                ):
                    raise ValueError(
                        "Generated assertions did not detect this mutation. "
                        + broken["log"]
                    )
                write(self.output / task.id / path, tests)
                self.event(
                    task,
                    "Frozen",
                    f"{len(observed)} tests frozen · deliberate bug caught",
                    cases=len(observed),
                    generated_ids=observed,
                    mutation=answer["mutation"],
                    mutation_log=broken["log"],
                    caught_by=sorted(hits),
                    original_tests=base,
                    tests_sha256=hashlib.sha256(tests.encode()).hexdigest(),
                )
                return path, tests, base, len(observed)
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                feedback = str(exc)[-2800:]
                self.event(task, "Test feedback", feedback)
        raise ValueError("Rejected before editing. " + feedback)

    def worker(self, task, snapshot):
        original = snapshot[task.path]
        src = original.decode()
        digest = hashlib.sha256(task.path.encode() + original).hexdigest()[:10]
        skill = self.skills.get(task.rule) if self.model else ""
        lines, branches = measures(src, self.runner)
        self.event(
            task,
            "Inspecting",
            "Reading " + task.path,
            skill=skill,
            skill_used=bool(skill),
            before=lines,
        )
        if self.model:
            path, tests, base, count = self.design(task, snapshot, src, digest, skill)
        else:
            path, tests, count = "", "", 0
            base = self.check(snapshot, self.original_suite)
            if not base["ok"]:
                raise ValueError("Current suite failed")
            proposed, bug = native_inline(src, self.runner)
            broken = self.check({**snapshot, task.path: bug.encode()})
            if broken["ok"] or not broken["failed"]:
                raise ValueError(
                    "Existing suite did not detect a changed return value. Use --cloud for new tests."
                )
            self.event(
                task,
                "Covered",
                "Existing tests caught a changed return value",
                cases=0,
                original_tests=base,
                mutation_log=broken["log"],
                caught_by=broken["failed"],
            )
        attempts = []
        feedback = ""
        for i in range(2 if self.model else 1):
            self.event(task, "Refactoring", f"Attempt {i+1} · {task.objective}")
            diff = ""
            try:
                lesson = ""
                if self.model:
                    out = self.model.ask(
                        "Reduce production code while preserving APIs, behavior, comments and readable formatting. "
                        'Return {"find":"unique exact source block","replace":"shorter block","lesson":"one transferable insight"}. '
                        'For broad duplication, you can instead return {"replacement_source":"complete revised file","lesson":"..."}. '
                        "Preserve all public entry points and their signatures. Use one contiguous edit. No minification, new dependencies or test edits. "
                        "If logic repeats across blocks, prefer replacement_source for the entire module. Keep the module docstring and exact literal values. "
                        'Return {"skip":"reason"} if no safe reduction.',
                        stage="refactor",
                        path=task.path,
                        source=src,
                        tests=tests,
                        goal=task.objective,
                        skill=skill,
                        previous_failure=feedback,
                    )
                    if "skip" in out:
                        raise RuntimeError(str(out["skip"]))
                    proposed = refactor_edit(src, out)
                    lesson = str(out.get("lesson", ""))[:500]
                after, complexity = measures(proposed, self.runner)
                diff = "".join(
                    difflib.unified_diff(
                        src.splitlines(True),
                        proposed.splitlines(True),
                        "a/" + task.path,
                        "b/" + task.path,
                    )
                )
                self.event(
                    task,
                    "Verifying",
                    "Replaying original and frozen tests",
                    diff=diff,
                    after=after,
                    reduction=lines - after,
                    branch_delta=branches - complexity,
                )
                if (
                    not proposed.strip()
                    or after >= lines
                    or complexity > branches
                    or len(proposed.strip()) >= len(src.strip())
                ):
                    raise ValueError(
                        "Require fewer production lines and characters without increasing branch count."
                    )
                tree = {**snapshot, task.path: proposed.encode()}
                if path:
                    tree[path] = tests.encode()
                res = self.check(tree, base)
            except (SyntaxError, KeyError, ValueError, TypeError) as exc:
                res = suites.results(False, [], str(exc))
            attempts.append(dict(**res, diff=diff))
            self.event(
                task,
                "Verified" if res["ok"] else "Retry",
                res["log"][-400:],
                attempts=list(attempts),
            )
            if res["ok"]:
                write(self.output / task.id / "change.diff", diff)
                self.event(
                    task,
                    "Proposed",
                    "Worker checks passed",
                    lesson=lesson,
                    summary=task.objective,
                )
                return Proposal(
                    original, proposed.encode(), path, tests.encode(), False, lesson
                )
            feedback = res["log"][-2500:]
        raise ValueError("Worker verification failed. " + feedback[-800:])
