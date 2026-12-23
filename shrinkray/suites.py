"""Run native test suites. A passing process without the required tests is insufficient."""

from __future__ import annotations
import json
import re
from collections import Counter
from pathlib import PurePosixPath as Path

EXT = {
    ".py": "python",
    ".js": "node",
    ".mjs": "node",
    ".cjs": "node",
    ".ts": "node",
    ".mts": "node",
    ".cts": "node",
    ".go": "go",
}
SKIP = {
    "vendor",
    "node_modules",
    "dist",
    "build",
    "coverage",
    "migrations",
    ".venv",
    ".git",
    "__pycache__",
    "target",
    "out",
}


def language(path):
    p = Path(path)
    if SKIP.intersection(p.parts) or p.name.endswith((".d.ts", ".min.js", ".gen.go")):
        return None
    return EXT.get(p.suffix)


def is_test(path):
    p = Path(path)
    if p.suffix == ".go":
        return p.stem.endswith("_test")
    if p.suffix == ".py":
        return p.stem.startswith("test") or p.stem.endswith("_test")
    return bool(
        re.search(r"(^|[._-])(test|spec)([._-]|$)", p.stem)
        or "test" in p.parts[:-1]
        or "__tests__" in p.parts
    )


def choose(source, runner):
    if runner != "auto":
        return runner
    counts = Counter(
        language(k)
        for k in source.files
        if language(k)
        and not is_test(k)
        and (source.scope is None or k in source.scope)
    )
    if not counts:
        raise ValueError(
            "No supported production files in scope. Choose Python, JavaScript, TypeScript or Go."
        )
    largest = counts.most_common(1)[0][0]
    if largest == "python":
        configs = "\n".join(
            source.files.get(p, b"").decode(errors="replace")
            for p in ["pyproject.toml", "requirements.txt", "setup.cfg"]
        )
        if (
            "pytest" in configs
            or "pytest.ini" in source.files
            or any(
                re.search(rb"(?m)^(?:async )?def test_|^import pytest", data)
                for k, data in source.files.items()
                if language(k) == "python" and is_test(k)
            )
        ):
            return "pytest"
        return "unittest"
    return largest


def stack(runner):
    return "python" if runner in ("unittest", "pytest") else runner


def test_name(path, digest):
    p = Path(path)
    if p.suffix == ".py":
        return "test_shrinkray_" + digest + ".py"
    if p.suffix == ".go":
        return str(p.with_name("shrinkray_" + digest + "_test.go"))
    return str(p.with_name("shrinkray_" + digest + ".test" + p.suffix))


def test_paths(tree, runner):
    return sorted(k for k in tree if language(k) == stack(runner) and is_test(k))


def results(ok, ids, log, failed=None):
    return dict(
        ok=bool(ok), count=len(ids), ids=ids, failed=failed or [], log=log[-4000:]
    )


def run(box, tree, runner):
    files = test_paths(tree, runner)
    if not files:
        return results(True, [], "No existing tests detected.")
    if runner == "node":
        # Node 22 requires explicit type stripping before 22.18.
        flags = ["--experimental-strip-types"] if any(
            k.endswith((".ts", ".mts", ".cts")) for k in files
        ) else []
        proc = box.run(
            ["node", *flags, "--test", "--test-reporter=tap", *["./" + k for k in files]]
        )
        matched = re.findall(r"^(ok|not ok) \d+ - (.+)$", proc.output, re.M)
        ids = [
            name
            for status, name in matched
            if status == "ok" and not re.search(r"# (?:SKIP|TODO)", name)
        ]
        failed = [name for status, name in matched if status == "not ok"]
        # Node can report an empty file as a single passing test.
        ids = [name for name in ids if name.removeprefix("./") not in files]
    elif runner == "go":
        proc = box.run(["go", "test", "-count=1", "-json", "./..."])
        ids, failed, lines = [], [], []
        for line in proc.output.splitlines():
            try:
                data = json.loads(line)
            except ValueError:
                lines.append(line + "\n")
                continue
            if "Output" in data:
                lines.append(data["Output"])
            if "Test" in data and data["Action"] in ("pass", "fail"):
                (ids if data["Action"] == "pass" else failed).append(
                    data["Package"] + "/" + data["Test"]
                )
        proc.output = "".join(lines)
    elif runner == "pytest":
        proc = box.python(
            [
                "-m",
                "pytest",
                "-v",
                "--color=no",
                "--tb=short",
                "-o",
                "addopts=",
                *["./" + k for k in files],
            ]
        )
        ids = re.findall(r"^(.+?::.+?) PASSED\b", proc.output, re.M)
        failed = re.findall(r"^(.+?::.+?) FAILED\b", proc.output, re.M)
    else:
        proc = box.python(["-m", "unittest", "discover", "-v"])
        names = re.findall(
            r"^([\w]+ \(.+?\)) \.\.\. (ok|FAIL|ERROR)$", proc.output, re.M
        )
        ids = [name for name, status in names if status == "ok"]
        failed = [name for name, status in names if status == "FAIL"]
        for path in files:
            mod = ".".join(Path(path).with_suffix("").parts)
            if tree[path].strip() and "(" + mod + "." not in proc.output:
                return results(
                    False,
                    ids,
                    proc.output
                    + "\nUndiscovered module "
                    + path
                    + ". Try --runner pytest.",
                    failed,
                )
    if not ids and not proc.code:
        return results(
            False,
            [],
            proc.output
            + "\nNo passing test names collected. Check runner and discovery.",
            failed,
        )
    return results(proc.code == 0, ids, proc.output, failed)


def retains(result, prior):
    missing = Counter(prior["ids"]) - Counter(result["ids"])
    if missing:
        result["ok"] = False
        result["log"] += "\nMissing passing tests: " + str(list(missing)[:5])
    return result
