"""Check the reviewed, bundled patch against seeded and generated florist orders."""

import argparse
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def measure():
    from studio import CATALOG, PICKUP, Studio
    from dispatch_sheet import dispatch_windows
    from sales import sales_mix
    from workbench import prep_sheet

    shop = Studio("comparison.db")
    rng = random.Random(12345)
    original = shop.list()
    days = sorted({r["day"] for r in original})
    results = []

    def record(rows):
        values = [prep_sheet(rows), dispatch_windows(rows), sales_mix(rows)]
        results.append(
            hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()
        )

    for day in days:
        record([r for r in original if r["day"] == day])
    for number in range(1000):
        rows = []
        for i in range(number % 37):
            row = dict(
                rng.choice(original),
                id=i + 1,
                paid=bool(rng.getrandbits(1)),
                day="2026-12-19",
                qty=rng.randint(1, 20),
                address=f"{rng.randint(1, 8)} Garden Walk",
                recipient="Example",
            )
            for k, options in (
                ("size", "sizes"),
                ("zone", "zones"),
                ("stage", "stages"),
                ("slot", "slots"),
                ("occasion", "occasions"),
                ("code", "codes"),
                ("bouquet", "flowers"),
            ):
                row[k] = rng.choice(list(CATALOG[options]))
            if row["zone"] == PICKUP:
                row.update(address="", recipient="")
            rows.append(dict(Studio.validate(row), id=i + 1))
        record(rows)
    print(json.dumps(results))


def compare(patch):
    source = ROOT.parent / "examples" / "posy"
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        for path in list(source.glob("*.py")) + [source / "catalog.json"]:
            shutil.copyfile(path, work / path.name)
        shutil.copyfile(__file__, work / "compare.py")

        def run(*args):
            return subprocess.check_output(args, cwd=work, text=True)

        run("git", "init", "-q")
        before = json.loads(run(sys.executable, "compare.py", "--measure"))
        run("git", "apply", "--check", str(patch))
        run("git", "apply", str(patch))
        run(sys.executable, "-m", "unittest", "-q")
        after = json.loads(run(sys.executable, "compare.py", "--measure"))
        if before != after:
            raise SystemExit("Report outputs changed")
        print(
            f"All {len(before)} order sets matched across preparation, dispatch and sales."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "patch",
        type=Path,
        nargs="?",
        default=ROOT / "changes.patch",
        help="Only use a reviewed and trusted Posy patch. It will execute locally.",
    )
    args = parser.parse_args()
    if args.measure:
        measure()
    else:
        compare(args.patch.expanduser().resolve())
