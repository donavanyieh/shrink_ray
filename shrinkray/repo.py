"""Read a pinned Git tree. Build a review commit without touching HEAD or the user index."""

from __future__ import annotations

import io
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from .runtime import Snapshot


@dataclass
class Source:
    name: str
    sha: str
    files: Snapshot
    scope: set[str] | None = None
    repo: Path | None = None


def demo():
    root = Path(__file__).resolve().parents[1] / "examples" / "parcel"
    return Source(
        "parcel-service", "demo", {p.name: p.read_bytes() for p in root.glob("*.py")}
    )


def example(name):
    if name == "parcel":
        return demo()
    if name != "posy":
        raise ValueError("Unknown example")
    root = Path(__file__).resolve().parents[1] / "examples" / "posy"
    scope = {
        "arrangements.py",
        "delivery.py",
        "promotions.py",
        "dispatch_sheet.py",
        "sales.py",
        "workbench.py",
    }
    names = scope | {
        "app.py",
        "studio.py",
        "test_posy.py",
        "test_reports.py",
        "catalog.json",
    }
    files = {name: (root / name).read_bytes() for name in sorted(names)}
    return Source("Posy", "demo", files, scope=scope)


def git(repo, *args, data=None, env=None):
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=data,
        capture_output=True,
        env=env,
        timeout=60,
    )
    if proc.returncode:
        raise ValueError(
            proc.stderr.decode(errors="replace").strip() or "Git operation failed"
        )
    return proc.stdout


def load(repo, ref="HEAD", changed_only=False):
    repo = Path(repo).expanduser().resolve()
    root = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip())
    sha = (
        git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .decode()
        .strip()
    )
    scope = None
    if changed_only:
        parents = git(root, "rev-list", "--parents", "-n", "1", sha).decode().split()
        diff = (
            ["diff", "--name-only", "-z", parents[1], sha]
            if len(parents) > 1
            else ["ls-tree", "-r", "--name-only", "-z", sha]
        )
        scope = set(git(root, *diff).decode().split("\0"))
        scope.discard("")
    files = {}
    # Read original blobs so export-subst and export-ignore can't alter the baseline.
    entries = git(root, "ls-tree", "-rlz", sha).split(b"\0")
    blobs = []
    total = 0
    for entry in filter(None, entries):
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        if mode not in (b"100644", b"100755"):
            raise ValueError("Symlinks and submodules are unsupported in local mode")
        path = raw.decode()
        total += int(size)
        if total > 64 * 1024 * 1024 or len(blobs) >= 5000:
            raise ValueError("Local MVP supports up to 64 MiB and 5,000 tracked files")
        blobs.append((path, oid))
    stream = io.BytesIO(
        git(root, "cat-file", "--batch", data=b"".join(oid + b"\n" for _, oid in blobs))
    )
    for path, oid in blobs:
        header = stream.readline().split()
        if header[:2] != [oid, b"blob"]:
            raise ValueError("Missing blob for " + path)
        files[path] = stream.read(int(header[2]))
        stream.read(1)
    return Source(root.name, sha, files, scope, root)


def export(source, final, output, branch=None):
    """Generate a portable git diff, including new untracked tests."""
    changed = {k: v for k, v in final.items() if source.files.get(k) != v}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git(root, "init", "-q")
        for tree in (source.files, changed):
            for path, data in tree.items():
                dest = root / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            git(root, "-c", "core.autocrlf=false", "add", "-f", "--all")
            if tree is source.files:
                before = git(root, "write-tree").strip().decode()
        patch = git(root, "diff", "--cached", "--binary", "--no-ext-diff", before)
        (output / "changes.patch").write_bytes(patch)
        production = git(
            root,
            "diff",
            "--cached",
            "--binary",
            "--no-ext-diff",
            "--diff-filter=M",
            before,
        )
        (output / "production.patch").write_bytes(production)
        if branch and changed:
            repo = source.repo
            if not repo:
                raise ValueError("Branch creation needs a Git repository")
            git(repo, "check-ref-format", "--branch", branch)
            env = dict(os.environ, GIT_INDEX_FILE=str(root / "index"))
            git(repo, "read-tree", source.sha, env=env)
            git(
                repo,
                "apply",
                "--cached",
                "--whitespace=nowarn",
                "-",
                data=patch,
                env=env,
            )
            for path, data in changed.items():
                if git(repo, "show", ":" + path, env=env) != data:
                    raise ValueError("Branch bytes differ from the tested files")
            tree_id = git(repo, "write-tree", env=env).decode().strip()
            commit = (
                git(
                    repo,
                    "-c",
                    "user.name=ShrinkRay",
                    "-c",
                    "user.email=local@shrinkray.invalid",
                    "commit-tree",
                    tree_id,
                    "-p",
                    source.sha,
                    "-m",
                    "Simplify verified code paths",
                )
                .decode()
                .strip()
            )
            git(repo, "update-ref", "refs/heads/" + branch, commit, "")
            return commit
