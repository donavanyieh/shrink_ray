"""CLI and localhost dashboard entry point."""

from __future__ import annotations

import argparse
import shlex
import os
from pathlib import Path
import sys

from .repo import example, load
from .engine import Engine
from .runtime import LocalRuntime
from .agent import AgentEngine
from .suites import choose
from . import cloud


def main():
    p = argparse.ArgumentParser(description="ShrinkRay | Test-first code reduction")
    p.add_argument(
        "command",
        nargs="?",
        choices=["serve", "run", "demo", "check", "doctor"],
        default="serve",
    )
    p.add_argument(
        "repository",
        nargs="?",
        help="Trusted local Git repository. Defaults to the bundled example.",
    )
    p.add_argument(
        "--example",
        choices=["parcel", "posy"],
        help="Bundled example to analyze without launching its app",
    )
    p.add_argument("--ref", default="HEAD", help="Commit or ref to use as baseline")
    p.add_argument(
        "--changed-only",
        action="store_true",
        help="Limit edits to files touched by ref vs its first parent",
    )
    p.add_argument(
        "--project-test",
        help="Existing Node project test command, e.g. npm test. Use with --cloud or check.",
    )
    p.add_argument(
        "--copy-node-modules",
        action="store_true",
        help="Copy installed root node_modules into each temporary workspace",
    )
    p.add_argument(
        "--daytona", action="store_true", help="Execute in fresh Daytona sandboxes"
    )
    p.add_argument("--daytona-image", help="Name of a Linux snapshot on app.daytona.io")
    p.add_argument(
        "--openrouter", action="store_true",
        help="Check OpenRouter with doctor or pair with --daytona",
    )
    p.add_argument(
        "--cloud", action="store_true",
        help="Use OpenRouter for planning, tests and refactoring, and Daytona for execution",
    )
    p.add_argument(
        "--verify",
        action="store_true",
        help="Verify the model before opening the dashboard. The run checks Daytona using its integration sandbox.",
    )
    p.add_argument(
        "--workers",
        default="auto",
        choices=["auto"] + [str(i) for i in range(1, 9)],
        help="Planner-selected concurrency by default, or fixed slots",
    )
    p.add_argument(
        "--max-sandboxes",
        type=int,
        help="Task sandbox limit, excluding integration (dashboard default 5, cloud CLI default 3)",
    )
    p.add_argument("--limit", type=int, default=12)
    p.add_argument(
        "--timeout", type=int, default=30, help="Seconds per test/probe process"
    )
    p.add_argument(
        "--runner", choices=["auto", "unittest", "pytest", "go", "node"], default="auto"
    )
    p.add_argument(
        "--home",
        type=Path,
        default=Path(os.getenv("SHRINKRAY_HOME", "~/.shrinkray")),
    )
    p.add_argument("--branch", help="Create a new local review branch on run only")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="Open dashboard in browser")
    args = p.parse_args()
    if args.example and (
        args.repository
        or args.changed_only
        or args.ref != "HEAD"
        or args.branch
        or args.command == "doctor"
    ):
        p.error("Use --example without a repository, Git options or doctor")
    args.cloud = args.cloud or (args.openrouter and args.daytona)
    args.openrouter = args.openrouter or args.cloud
    args.daytona = args.daytona or args.cloud
    if args.verify and (args.command != "serve" or not args.cloud):
        p.error("--verify requires serve --cloud")
    if args.command == "doctor":
        if args.repository or not (args.openrouter or args.daytona):
            p.error("Use doctor --cloud, doctor --daytona or doctor --openrouter without a repository")
    elif args.openrouter and not args.daytona:
        p.error("Use --cloud to run OpenRouter tasks in Daytona sandboxes")
    if args.daytona_image and not args.daytona:
        p.error("--daytona-image requires --daytona or --cloud")
    if args.daytona and args.copy_node_modules:
        p.error(
            "Use a Daytona snapshot with Linux dependencies instead of --copy-node-modules"
        )
    if args.command == "check" and args.openrouter:
        p.error("Use check REPO --daytona for repository preflight without inference")
    if args.command in ("run", "check") and not (args.repository or args.example):
        p.error("Pass a local repository or use the demo command")
    if args.command == "demo" and args.repository:
        p.error("Use run for a repository")
    if args.branch and args.command != "run":
        p.error("--branch requires run")
    if args.workers != "auto":
        args.workers = int(args.workers)
    if args.max_sandboxes is None:
        if args.command == "serve":
            args.max_sandboxes = 5
        elif args.daytona:
            args.max_sandboxes = 3
    if args.max_sandboxes is not None and args.max_sandboxes < 1:
        p.error("--max-sandboxes must be a positive integer")
    if args.timeout <= 0 or not 1 <= args.limit <= 100:
        p.error("Use 1–8 workers, 1–100 tasks and a positive timeout")
    try:
        source = (
            load(args.repository, args.ref, args.changed_only)
            if args.repository
            else example(args.example or "parcel")
        )
        if args.daytona or args.openrouter:
            cloud.ensure_shareable(source.files)
        args.runner = choose(source, args.runner)
        model = cloud.openrouter() if args.openrouter else None
        command = shlex.split(args.project_test) if args.project_test else None
        if command and (
            (not model and args.command != "check") or args.runner != "node"
        ):
            p.error("--project-test requires the Node runner and either --cloud or check")
        modules = None
        if args.copy_node_modules:
            if not source.repo or not (source.repo / "node_modules").is_dir():
                p.error(
                    "--copy-node-modules requires an installed root node_modules folder"
                )
            modules = source.repo / "node_modules"
        key = cloud.credential("DAYTONA_API_KEY") if args.daytona else None

        def runtime():
            if args.daytona:
                return cloud.DaytonaRuntime(key, args.timeout, args.daytona_image)
            return LocalRuntime(args.timeout, modules)

        if args.command == "doctor":
            return cloud.doctor(model, runtime() if args.daytona else None)
        if args.verify and cloud.doctor(model, None):
            return 1
        args.model_label = getattr(model, "model", None)
        if model:
            print("OpenRouter ·", model.model, flush=True)
        print("Execution:", "Daytona" if args.daytona else "Local", flush=True)
        if args.command == "check":
            from .preflight import check

            return check(source, args.runner, runtime(), command)
        impl = AgentEngine if model or args.runner in ("node", "go") else Engine
        print(
            "Runner", args.runner, "·", "LLM tests" if model else "offline", flush=True
        )

        def create(task_limit=None):
            return impl(
                source,
                args.home.expanduser().resolve(),
                args.workers,
                task_limit if task_limit is not None else args.limit,
                runtime(),
                model,
                args.runner,
                args.branch,
                max_sandboxes=task_limit if task_limit is not None else args.max_sandboxes,
                **({"project_test": command} if command else {}),
            )

        if args.command == "serve":
            from .server import serve

            serve(create, source, args)
            return 0
        engine = create()
        state = engine.run()
        print(f"Workers {state['workers']} · {state['worker_mode']}")
        if state["max_sandboxes"] is not None:
            print(
                "Task sessions requested",
                state["sandbox_requests"],
                "of",
                state["max_sandboxes"],
                "· Deferred",
                state["deferred"],
            )
        for t in state["tasks"].values():
            print(
                f"{t['id']}  {t['stage']:9} {t['path']} → {t['name']}  {t['message']}"
            )
        print(
            f"{state['status']} · {state['accepted']} merged · {state['removed']} production lines removed · {state['passed']} tests"
        )
        print("Run directory", engine.output)
        if state.get("branch"):
            print("Review branch", state["branch"], state["commit"])
        if state.get("error"):
            print(state["error"], file=sys.stderr)
            return 1
        return 0
    except (ValueError, OSError, KeyError, RuntimeError) as e:
        p.error(str(e))


if __name__ == "__main__":
    sys.exit(main())
