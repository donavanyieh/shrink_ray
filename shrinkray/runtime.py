"""Workers own a workspace for their entire lifetime. No provider SDK in the scheduler."""

from __future__ import annotations

import os
import signal
import shutil
import site
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol, ContextManager

Snapshot = dict[str, bytes]


@dataclass
class Result:
    code: int
    output: str


class Workspace(Protocol):
    def put(self, path: str, data: bytes) -> None: ...
    def python(self, args: list[str]) -> Result: ...
    def run(self, argv: list[str]) -> Result: ...


class Runtime(Protocol):
    def open(self, snapshot: Snapshot) -> ContextManager[Workspace]: ...


class LocalBox:
    """Separate working directory for trusted code only. This is not a security boundary."""

    def __init__(self, root: Path, timeout: int):
        self.root = root
        self.timeout = timeout

    def put(self, path, data):
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts or "\\" in path:
            raise ValueError("Invalid relative path")
        dest = self.root / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.resolve().is_relative_to(self.root.resolve()):
            raise ValueError("Path escapes workspace")
        dest.write_bytes(data)

    def python(self, args):
        return self.run([sys.executable, "-B", *args])

    def run(self, argv):
        # Windows installs npm as a .cmd launcher, which Popen won't resolve by name.
        if os.name == "nt" and argv[0] == "npm":
            argv = [shutil.which("npm.cmd") or "npm", *argv[1:]]
        env = {
            k: os.environ[k]
            for k in ("PATH", "LANG", "SYSTEMROOT", "LC_ALL")
            if k in os.environ
        }
        paths = [str(self.root), str(self.root / "src")]
        if site.ENABLE_USER_SITE:
            paths.append(site.getusersitepackages())
        env.update(
            HOME=str(self.root.parent),
            TMPDIR=str(self.root.parent),
            PYTHONHASHSEED="0",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=os.pathsep.join(paths),
            PYTHONNOUSERSITE="1",
        )
        if argv[0] == "go":
            env.update(
                GOCACHE=os.environ.get(
                    "GOCACHE", str(Path.home() / ".cache" / "go-build")
                ),
                GOMODCACHE=os.environ.get(
                    "GOMODCACHE", str(Path.home() / "go" / "pkg" / "mod")
                ),
                GOTOOLCHAIN="local",
                GOPROXY="off",
                GOFLAGS="-mod=readonly",
            )
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen(
                argv,
                cwd=self.root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                proc.wait(timeout=self.timeout)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    proc.kill()
                proc.wait()
                return Result(124, f"Timed out after {self.timeout}s")
            log.seek(0, 2)
            log.seek(max(0, log.tell() - 2000000))
            # Native Windows runners emit CRLF. Keep line-based test IDs portable.
            output = log.read().decode(errors="replace").replace("\r\n", "\n")
            return Result(proc.returncode, output)


class LocalRuntime:
    def __init__(self, timeout=30, modules=None):
        self.modules = modules
        self.timeout = timeout

    @contextmanager
    def open(self, snapshot):
        with tempfile.TemporaryDirectory(prefix="shrinkray-") as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            box = LocalBox(root, self.timeout)
            for path, data in snapshot.items():
                box.put(path, data)
            if self.modules:
                shutil.copytree(self.modules, root / "node_modules", symlinks=True)
            yield box
