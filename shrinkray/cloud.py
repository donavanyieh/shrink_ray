"""OpenRouter and Daytona. Both API clients stay on the host."""

from __future__ import annotations
import getpass
import threading
import hashlib
import io
import math
import os
import shlex
import sys
import tarfile
import uuid
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from .model import ChatModel
from .runtime import Result

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DAYTONA_URL = "https://app.daytona.io/api"
DEFAULT_MODEL = "openai/gpt-4.1-mini"


# Always anchor configuration at the installed ShrinkRay project, never the target checkout.
ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def setting(name):
    """Read a single literal setting without exporting secrets to subprocesses."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError:
        raise ValueError("Save the ShrinkRay .env file as UTF-8.") from None
    for line in reversed(lines):
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if not sep or key.strip() != name:
            continue
        value = value.strip()
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"Check quotes for {name} in the ShrinkRay .env file.")
            return value[1:-1].strip()
        return value
    return ""


def credential(name):
    value = setting(name)
    if not value and sys.stdin is not None and sys.stdin.isatty():
        value = getpass.getpass(name + " (hidden): ").strip()
    if not value:
        raise ValueError(
            "Missing "
            + name
            + ". Set it in ShrinkRay’s .env or enter it in your terminal."
        )
    if not value.isascii() or not value.isprintable() or " " in value:
        raise ValueError(f"Malformed {name}. Check the key for whitespace.")
    return value


def openrouter():
    return ChatModel(
        url=OPENROUTER_URL,
        model=setting("SHRINKRAY_OPENROUTER_MODEL") or DEFAULT_MODEL,
        key=credential("OPENROUTER_API_KEY"),
    )


def ensure_shareable(snapshot):
    for path in snapshot:
        name = PurePosixPath(path).name.lower()
        if (
            name
            in {
                ".npmrc",
                ".pypirc",
                ".netrc",
                "id_ed25519",
                "id_rsa",
                "credentials.json",
                ".env",
            }
            or name.startswith(".env.")
            and name not in {".env.example", ".env.sample", ".env.template"}
            or name.endswith((".pem", ".key", ".p12", ".pfx"))
        ):
            raise ValueError(
                "Potential credential file in snapshot: "
                + path
                + ". Use a sanitized commit."
            )


def safe(path):
    p = PurePosixPath(path)
    if (
        not p.parts
        or p.is_absolute()
        or ".." in p.parts
        or "\\" in path
        or "\x00" in path
    ):
        raise ValueError("Invalid sandbox path")
    return str(p)


def archive(snapshot):
    ensure_shareable(snapshot)
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz", compresslevel=3) as tar:
        for path, blob in snapshot.items():
            item = tarfile.TarInfo(safe(path))
            item.size = len(blob)
            item.mode = 0o644
            tar.addfile(item, io.BytesIO(blob))
    return data.getvalue()


class DaytonaBox:
    def __init__(self, sandbox, timeout):
        self.sandbox = sandbox
        self.root = "/tmp/sr-" + uuid.uuid4().hex
        self.timeout = timeout

    def populate(self, blob, snapshot):
        # The archive survives all stages of this task. Each test invocation gets
        # a clean checkout populated from it plus controller-owned overlays.
        self.base = snapshot.copy()
        self.bundle = self.root + ".tar.gz"
        self.digest = hashlib.sha256(blob).hexdigest()
        self.sandbox.fs.create_folder(self.root, "700", request_timeout=30)
        self.sandbox.fs.upload_file(blob, self.bundle, timeout=60)

    @contextmanager
    def stage(self, snapshot):
        ensure_shareable(snapshot)
        checkout = DaytonaBox(self.sandbox, self.timeout)
        checkout.root = self.root + "/stage-" + uuid.uuid4().hex
        self.sandbox.fs.create_folder(checkout.root, "700", request_timeout=30)
        try:
            check = self.run(["sha256sum", self.bundle])
            if check.code or check.output.split()[:1] != [self.digest]:
                raise RuntimeError("Base archive changed or sha256sum unavailable")
            result = checkout.run(["tar", "-xzf", self.bundle, "-C", checkout.root])
            if result.code:
                raise RuntimeError("Daytona snapshot needs tar. " + result.output[-350:])
            for path in self.base.keys() - snapshot.keys():
                result = checkout.run(["rm", "-f", "--", safe(path)])
                if result.code:
                    raise RuntimeError("Cannot prepare isolated project check")
            for path, content in snapshot.items():
                if self.base.get(path) != content:
                    checkout.put(path, content)
            yield checkout
        finally:
            # The path is fully generated here and is never chosen by a model.
            removed = self.run(["rm", "-rf", "--", checkout.root])
            if removed.code:
                raise RuntimeError("Stage cleanup failed")

    def put(self, path, data):
        self.sandbox.fs.upload_file(data, self.root + "/" + safe(path), timeout=60)

    def python(self, args):
        return self.run(["python3", "-B", *args])

    def run(self, argv):
        env = {
            "PYTHONPATH": self.root + ":" + self.root + "/src",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
            "CI": "true",
            "NO_COLOR": "1",
        }
        if argv[0] == "go":
            env.update(GOTOOLCHAIN="local", GOPROXY="off", GOFLAGS="-mod=readonly")
        # Daytona executes a shell string. Quote each argument and capture test stderr.
        result = self.sandbox.process.exec(
            shlex.join(argv) + " 2>&1",
            cwd=self.root,
            env=env,
            timeout=self.timeout,
        )
        if result.exit_code is None:
            raise RuntimeError("Daytona returned no process exit status")
        return Result(result.exit_code, (result.result or "")[-2000000:])


@contextmanager
def client(key):
    try:
        from daytona import Daytona, DaytonaConfig
        from daytona.v0 import CreateSandboxFromSnapshotParams, DaytonaError
    except ImportError as exc:
        raise ValueError(
            "Install the SDK with python -m pip install -r requirements-daytona.txt"
        ) from exc
    # The SDK's v0 namespace targets app.daytona.io. Keep this key on that host.
    endpoint = os.getenv("DAYTONA_V0_API_URL", "").strip().rstrip("/")
    if endpoint and endpoint != DAYTONA_URL:
        raise ValueError("Unset DAYTONA_V0_API_URL to use " + DAYTONA_URL)
    try:
        with Daytona(DaytonaConfig(api_key=key, otel_enabled=False)) as api:
            def create(**options):
                params = CreateSandboxFromSnapshotParams(**options)
                return api.v0.create(params, timeout=60)

            yield create
    except DaytonaError as exc:
        # SDK exceptions may contain sensitive request details.
        if exc.status_code == 401:
            raise RuntimeError(
                "Daytona rejected DAYTONA_API_KEY. Check https://app.daytona.io/dashboard/keys"
            ) from None
        if exc.status_code == 403:
            raise RuntimeError("Daytona denied the operation. Check sandbox permissions.") from None
        raise RuntimeError(f"Daytona request failed ({type(exc).__name__})") from None


class BudgetExhausted(RuntimeError):
    """No further Daytona create requests are allowed for this run."""


class CreationBudget:
    """Monotonic, thread-safe ledger. Only one integration creation is exempt."""

    def __init__(self, limit):
        if type(limit) is not int or limit < 1:
            raise ValueError("Sandbox budget must be a positive integer")
        self.limit = limit
        self.used = 0
        self.integration_reserved = False
        self.lock = threading.Lock()

    def reserve(self, integration=False):
        with self.lock:
            if integration:
                if self.integration_reserved:
                    raise BudgetExhausted("Integration sandbox already requested")
                self.integration_reserved = True
            else:
                if self.used >= self.limit:
                    raise BudgetExhausted("Run sandbox budget exhausted")
                self.used += 1
            return self.used


class DaytonaRuntime:
    def __init__(self, key, timeout=30, image=None, factory=client):
        self.key = key
        self.timeout = timeout
        self.image = image
        self.factory = factory
        self.notify = None
        self.budget = CreationBudget(3)
        self.on_reservation = None
        self._active = threading.local()

    def report(self, stage, sid):
        print("[Daytona]", stage, sid, flush=True)
        if self.notify:
            self.notify(stage, sid)

    @contextmanager
    def open(self, snapshot):
        # Standalone checks and doctor have no enclosing scheduler session.
        active = getattr(self._active, "box", None)
        if active is not None:
            with active.stage(snapshot) as checkout:
                yield checkout
        else:
            with self.session(snapshot, one_shot=True) as box, box.stage(
                snapshot
            ) as checkout:
                yield checkout

    @contextmanager
    def session(self, snapshot, one_shot=False, *, integration=False):
        if getattr(self._active, "box", None) is not None:
            raise RuntimeError("Nested Daytona session")
        blob = archive(snapshot)
        # One client per task or integration session avoids sharing an SDK event loop across threads.
        with self.factory(self.key) as create:
            # Count attempts before sending. A lost response may still mean a billable machine.
            # Never refund a reservation on failure, timeout or deletion.
            used = self.budget.reserve(integration)
            if self.on_reservation and not integration:
                self.on_reservation(used)
            lifetime = (
                max(300, 3 * self.timeout + 120)
                if one_shot
                else max(1800, 12 * self.timeout + 720)
            )
            sb = create(
                snapshot=self.image,
                language="python",
                public=False,
                ephemeral=True,
                labels={"app": "shrinkray"},
                network_block_all=True,
                ttl_minutes=math.ceil(lifetime / 60),
            )
            try:
                self.report("Created", sb.id)
                box = DaytonaBox(sb, self.timeout)
                box.populate(blob, snapshot)
                self._active.box = box
                yield box
            finally:
                self._active.box = None
                try:
                    sb.delete(timeout=60, wait=True)
                except Exception:
                    self.report("Cleanup failed", sb.id)
                    raise
                self.report("Deleted", sb.id)


def doctor(model, runtime):
    """A very small real request per enabled service. No user code is loaded."""
    failed = False
    if model:
        try:
            reply = model.ask(
                'Return only the JSON object {"ready":true}.', purpose="connection test"
            )
            if reply.get("ready") is not True:
                raise ValueError("Unexpected model response. Check JSON compatibility.")
            print("PASS · OpenRouter replied with valid JSON · " + model.model, flush=True)
        except Exception as e:
            failed = True
            print("FAIL · OpenRouter ·", str(e), file=sys.stderr)
    if runtime:
        try:
            with runtime.open({"sample.txt": b"ShrinkRay"}) as box:
                result = box.python(
                    [
                        "-c",
                        "import pathlib; assert pathlib.Path('sample.txt').read_text()=='ShrinkRay'; print('SR_READY')",
                    ]
                )
                if result.code or "SR_READY" not in result.output:
                    raise ValueError(
                        "Need a Linux snapshot with python3 and tar. "
                        + result.output[-400:]
                    )
            print(
                "PASS · Daytona upload, Python execution and sandbox deletion",
                flush=True,
            )
        except Exception as e:
            failed = True
            print("FAIL · Daytona ·", str(e), file=sys.stderr)
    return int(failed)
