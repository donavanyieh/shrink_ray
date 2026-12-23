"""Run a reviewed Posy patch in a disposable directory with fresh sample data."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path, help="Reviewed Posy production.patch")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    patch = args.patch.expanduser().resolve()
    if not patch.is_file():
        parser.error(f"Missing patch file {patch}")
    source = Path(__file__).resolve().parent
    rules = {
        "arrangements.py",
        "delivery.py",
        "promotions.py",
        "dispatch_sheet.py",
        "sales.py",
        "workbench.py",
    }
    with TemporaryDirectory(prefix="posy-preview-") as tmp:
        work = Path(tmp)
        for filename in rules | {
            "app.py",
            "studio.py",
            "catalog.json",
            "test_posy.py",
            "test_reports.py",
        }:
            shutil.copyfile(source / filename, work / filename)
        shutil.copytree(source / "static", work / "static")

        def run(*command, **kwargs):
            return subprocess.run(command, check=True, cwd=work, **kwargs)

        run("git", "init", "-q")
        # Limit this shortcut to the ordinary code-only patch for the example.
        diff = patch.read_bytes()
        summary = run(
            "git", "apply", "--numstat", "-z", "-", input=diff, stdout=subprocess.PIPE
        )
        paths = {
            row.split(b"\t", 2)[-1].decode()
            for row in summary.stdout.split(b"\0")
            if row
        }
        if not paths or not paths.issubset(rules):
            parser.error(
                "Choose the Posy Code only download with changes to the order rules."
            )
        run("git", "apply", "--check", "-", input=diff)
        run("git", "apply", "-", input=diff)
        print("Applied changes to", ", ".join(sorted(paths)), flush=True)
        run(sys.executable, "-m", "unittest", "-q")
        html = work / "static" / "index.html"
        html.write_text(
            html.read_text(encoding="utf-8").replace(
                ">Posy</div>",
                '>Posy <span class="pill Ready">Patch preview</span></div>',
            ),
            encoding="utf-8",
        )
        run(
            sys.executable,
            "app.py",
            "--db",
            str(work / "preview.db"),
            "--port",
            str(args.port),
            *(["--open"] if args.open else []),
        )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Could not open the preview. {error}")
