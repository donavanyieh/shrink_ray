"""Validate the runner on the committed tree without generation or edits."""

from . import suites


def check(source, runner, runtime, command):
    code = [
        k
        for k, data in source.files.items()
        if suites.language(k) == suites.stack(runner)
        and not suites.is_test(k)
        and (source.scope is None or k in source.scope)
        and len(data) <= 48000
        and len(data.splitlines()) >= 2
    ]
    print(
        f"{source.name} @ {source.sha[:10]} · {len(code)} potential source files · {runner}"
    )
    if not code:
        print(
            "No supported source in this scope. Check --ref, --changed-only and --runner."
        )
        return 1
    with runtime.open(source.files) as box:
        if runner in ("node", "go"):
            name = "node" if runner == "node" else "go"
            tool = box.run([name, "--version" if name == "node" else "version"])
            if tool.code:
                raise ValueError("Unable to start " + name + ". " + tool.output)
            print(tool.output.strip())
        if command:
            proc = box.run(command)
            if proc.code:
                print(proc.output[-3000:])
                return 1
            print(
                "Project command passed. Generated tests will run separately with node:test."
            )
            return 0
        result = suites.run(box, source.files, runner)
    if not result["ok"]:
        print(result["log"])
        print("Original suite failed. Check dependencies, runner and test discovery.")
        return 1
    if not result["count"]:
        print(
            "No tests discovered. Model mode can propose new tests. Original behavior remains unverified."
        )
        return 0
    print(f"{result['count']} passing tests discovered. No model requests or edits.")
    return 0
