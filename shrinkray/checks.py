"""Capture observed behavior in standalone, replayable unittest cases."""

from __future__ import annotations

import ast
import json
import re


def inputs(fn):
    params = fn.args.posonlyargs + fn.args.args
    if not params:
        return [[]]
    options = []
    for arg in params:
        tag = ast.unparse(arg.annotation) if arg.annotation else ""
        pool = {
            "str": ["", "standard", " X ", "0"],
            "int": [0, 1, -1, 10, 100],
            "float": [0.0, 1.25, -1.0],
            "bool": [False, True],
            "list": [[], [1, 2]],
            "dict": [{}, {"a": 1}],
        }.get(tag, ["", "unknown", 0, 1, None, [], {}])
        values = []
        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Compare)
                and isinstance(node.left, ast.Name)
                and node.left.id == arg.arg
            ):
                for c in node.comparators:
                    if isinstance(c, ast.Constant) and type(c.value) in (
                        str,
                        int,
                        float,
                    ):
                        values.append(c.value)
                        if type(c.value) in (int, float):
                            values.extend([c.value - 1, c.value + 1])
        options.append((pool + values)[:32])
    base = [values[0] for values in options]
    rows = [base]
    for j, values in enumerate(options):
        for value in values:
            row = base.copy()
            row[j] = value
            rows.append(row)
    rows.extend([[values[i % len(values)] for values in options] for i in range(1, 7)])
    return list({repr(r): r for r in rows}.values())[:42]


PROBE = """
import importlib, json, ast, math
target = getattr(importlib.import_module(MODULE), NAME)
def plain(x):
    if type(x) in (list,tuple):
        return all(plain(v) for v in x)
    if type(x) is dict:
        return all(plain(k) and plain(v) for k,v in x.items())
    return type(x) in (str,bytes,int,bool,type(None)) or type(x) is float and math.isfinite(x)
observed = []
for args in CASES:
    argtext = repr(args)
    try:
        result = target(*args)
    except (ValueError, TypeError, KeyError, IndexError, ZeroDivisionError, AttributeError, OverflowError) as exc:
        if type(exc).__module__ == 'builtins':
            observed.append([argtext, 'error', type(exc).__name__])
    except Exception:
        continue
    else:
        if plain(result) and len(repr(result)) <= 1000:
            observed.append([argtext, 'value', repr(result)])
print('SHRINKRAY_CASES=' + json.dumps(observed))
"""


def characterize(box, task, cases):
    command = f"MODULE={task.module!r}\nNAME={task.name!r}\nCASES={cases!r}\n" + PROBE
    result = box.python(["-c", command])
    if result.code:
        raise ValueError("Behavior probe failed. " + result.output[-650:])
    marker = next(
        (
            line
            for line in reversed(result.output.splitlines())
            if line.startswith("SHRINKRAY_CASES=")
        ),
        None,
    )
    if not marker:
        raise ValueError("No behavior captured")
    rows = json.loads(marker.split("=", 1)[1])
    if not any(row[1] == "value" for row in rows):
        raise ValueError("No successful sample. Needs custom inputs.")
    code = [
        '"""Observed before refactoring. Review these cases with the production change."""',
        "import unittest",
        f"from {task.module} import {task.name} as subject",
        "",
        "CASES = [",
    ]
    for args, kind, expected in rows:
        code.append(f"    ({args}, {expected}),")
    code += [
        "]",
        "",
        "",
        f"class Test{task.id}Behavior(unittest.TestCase):",
        "    pass",
        "",
        "",
        "def make_test(args, expected):",
        "    def check(self):",
        "        if isinstance(expected, type) and issubclass(expected, Exception):",
        "            with self.assertRaises(expected):",
        "                subject(*args)",
        "        else:",
        "            actual = subject(*args)",
        "            self.assertIs(type(actual), type(expected))",
        "            self.assertEqual(actual, expected)",
        "    return check",
        "",
        "",
        "for i, case in enumerate(CASES):",
        f'    setattr(Test{task.id}Behavior, f"test_case_{{i:02}}", make_test(*case))',
        "",
    ]
    return ("\n".join(code)).encode(), len(rows)


DISCOVER = """
import unittest, sys, json
suite = unittest.defaultTestLoader.discover('.', pattern='test*.py')
def modules(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from modules(item)
        else:
            yield item.__class__.__module__
names = sorted(set(modules(suite)))
result = unittest.TextTestRunner().run(suite)
print('SHRINKRAY_TESTS=' + json.dumps([result.testsRun - len(result.skipped) - len(result.expectedFailures), names]))
sys.exit(0 if result.wasSuccessful() else 1)
"""


def suite(box, runner):
    result = box.python(
        ["-m", "pytest", "-q", "--disable-warnings"]
        if runner == "pytest"
        else ["-c", DISCOVER]
    )
    log = result.output
    names = []
    if runner == "unittest":
        count = 0
        if "SHRINKRAY_TESTS=" in log:
            log, raw = log.rsplit("SHRINKRAY_TESTS=", 1)
            # Some providers concatenate stdout before stderr. Keep any traceback
            # after the marker so a failed candidate can use it on retry.
            details,_,after=raw.partition("\n")
            count, names = json.loads(details)
            log+=after
        elif result.code == 0:
            return {"ok": False, "count": 0, "log": "Missing unittest results"}
    else:
        count = sum(map(int, re.findall(r"(\d+) passed", log)))
    empty = result.code == 5 and "no tests ran" in log and runner == "pytest"
    return {
        "ok": result.code == 0 or empty,
        "count": count,
        "log": log[-3000:],
        "modules": names,
    }
