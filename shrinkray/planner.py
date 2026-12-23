"""Find refactoring opportunities and turn them into a bounded task graph."""

from __future__ import annotations

import ast
import io
import tokenize
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from textwrap import indent

RULES = {
    "dispatch": "Replace repeated equality checks with a lookup",
    "predicate": "Collapse a boolean return ladder",
    "temporary": "Return the expression directly",
    "coalesce": "Combine branches with the same result",
    "semantic": "Simplify a long function while preserving its contract",
}


@dataclass
class Task:
    id: str
    path: str
    name: str
    module: str
    rule: str
    size: int
    priority: int = 0
    depends: list[str] = field(default_factory=list)
    objective: str = ""


def metrics(src):
    lines = set()
    ignore = {
        tokenize.ENCODING,
        tokenize.COMMENT,
        tokenize.ENDMARKER,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
    }
    for token in tokenize.generate_tokens(io.StringIO(src).readline):
        if token.type not in ignore:
            lines.add(token.start[0])
    branches = sum(
        isinstance(
            n,
            (
                ast.If,
                ast.IfExp,
                ast.For,
                ast.While,
                ast.ExceptHandler,
                ast.comprehension,
                ast.match_case,
            ),
        )
        for n in ast.walk(ast.parse(src))
    )
    return len(lines), branches


def function(src, name):
    return next(
        n
        for n in ast.parse(src).body
        if isinstance(n, ast.FunctionDef) and n.name == name
    )


def body(fn):
    nodes = fn.body
    if ast.get_docstring(fn, clean=False) is not None:
        nodes = nodes[1:]
    return nodes


def returns(node):
    return isinstance(node, ast.Return) and node.value is not None


def dispatch(nodes):
    if (
        len(nodes) < 4
        or not returns(nodes[-1])
        or not isinstance(nodes[-1].value, ast.Constant)
    ):
        return
    pairs, var = {}, None
    for stmt in nodes[:-1]:
        if not (
            isinstance(stmt, ast.If)
            and not stmt.orelse
            and len(stmt.body) == 1
            and returns(stmt.body[0])
            and isinstance(stmt.body[0].value, ast.Constant)
        ):
            return
        cond = stmt.test
        if not (
            isinstance(cond, ast.Compare)
            and len(cond.ops) == 1
            and isinstance(cond.ops[0], ast.Eq)
            and isinstance(cond.left, ast.Name)
            and isinstance(cond.comparators[0], ast.Constant)
            and isinstance(cond.comparators[0].value, str)
        ):
            return
        key = cond.comparators[0].value
        if key in pairs or (var and var != cond.left.id):
            return
        var = cond.left.id
        pairs[key] = stmt.body[0].value.value
    return var, pairs, nodes[-1].value.value


def rule_for(fn):
    nodes = body(fn)
    if dispatch(nodes):
        return "dispatch"
    if len(nodes) < 2 or not returns(nodes[-1]):
        return
    prev, last = nodes[-2:]
    if (
        isinstance(prev, ast.Assign)
        and len(prev.targets) == 1
        and isinstance(prev.targets[0], ast.Name)
        and isinstance(last.value, ast.Name)
        and prev.targets[0].id == last.value.id
        and prev.lineno != last.lineno
    ):
        return "temporary"
    if (
        isinstance(prev, ast.If)
        and not prev.orelse
        and len(prev.body) == 1
        and returns(prev.body[0])
        and isinstance(prev.body[0].value, ast.Constant)
        and isinstance(last.value, ast.Constant)
        and type(prev.body[0].value.value) is bool
        and last.value.value is (not prev.body[0].value.value)
    ):
        return "predicate"
    if len(nodes) >= 3:
        a, b = nodes[-3:-1]
        if all(
            isinstance(x, ast.If)
            and not x.orelse
            and len(x.body) == 1
            and returns(x.body[0])
            for x in (a, b)
        ) and ast.dump(a.body[0]) == ast.dump(b.body[0]):
            return "coalesce"


def rewrite(src, fn, rule, guarded=False):
    """Only splice the matched statements. Preserve surrounding comments and formatting."""
    nodes = body(fn)
    if rule == "dispatch":
        var, pairs, default = dispatch(nodes)
        entries = "\n".join(f"    {k!r}: {v!r}," for k, v in pairs.items())
        code = "values = {\n" + entries + "\n}\n"
        lookup = f"return values.get({var}, {default!r})"
        if var == "values":
            code = code.replace("values =", "_lookup =")
            lookup = lookup.replace("values.get", "_lookup.get")
        code += (
            f"try:\n    {lookup}\nexcept TypeError:\n    return {default!r}"
            if guarded
            else lookup
        )
    elif rule == "predicate":
        nodes = nodes[-2:]
        cond = ast.unparse(nodes[0].test)
        code = (
            ("return bool(" if nodes[0].body[0].value.value else "return not (")
            + cond
            + ")"
        )
    elif rule == "temporary":
        nodes = nodes[-2:]
        code = "return " + ast.unparse(nodes[0].value)
    elif rule == "coalesce":
        nodes = nodes[-3:-1]
        code = (
            f"if ({ast.unparse(nodes[0].test)}) or ({ast.unparse(nodes[1].test)}):\n    "
            + ast.unparse(nodes[0].body[0])
        )
    else:
        raise ValueError("This task requires a model")
    lines = src.splitlines(keepends=True)
    start, end = nodes[0].lineno - 1, nodes[-1].end_lineno
    if (
        any("#" in line or ";" in line for line in lines[start:end])
        or start < fn.lineno
    ):
        raise ValueError("Protected comments or inline statements")
    pad = lines[start][: nodes[0].col_offset]
    newline = "\r\n" if "\r\n" in src else "\n"
    lines[start:end] = [indent(code, pad).replace("\n", newline) + newline]
    return "".join(lines)


def plan(source, limit, model=None):
    candidates = []
    for path, data in sorted(source.files.items()):
        p = PurePosixPath(path)
        if (
            p.suffix != ".py"
            or p.name.startswith(("test_", "__"))
            or p.stem.endswith("_test")
            or any(
                part
                in ("tests", "test", "vendor", "migrations", ".venv", "build", "dist")
                for part in p.parts
            )
            or len(data) > 200000
            or source.scope is not None
            and path not in source.scope
        ):
            continue
        parts = p.with_suffix("").parts
        module = ".".join(parts[1:] if parts[0] == "src" else parts)
        if not all(x.isidentifier() for x in module.split(".")):
            continue
        try:
            src = data.decode()
            tree = ast.parse(src)
        except (UnicodeError, SyntaxError, ValueError):
            continue
        funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        for fn in funcs:
            args = fn.args
            if (
                fn.decorator_list
                or args.kwonlyargs
                or args.vararg
                or args.kwarg
                or len(args.posonlyargs + args.args) > 3
                or sum(f.name == fn.name for f in funcs) > 1
                or any(
                    isinstance(n, (ast.Yield, ast.YieldFrom, ast.Global, ast.Nonlocal))
                    for n in ast.walk(fn)
                )
            ):
                continue
            size = fn.end_lineno - fn.lineno + 1
            rule = rule_for(fn)
            if not rule and model and 7 <= size <= 100:
                rule = "semantic"
            if not rule:
                continue
            candidates.append(
                Task("", path, fn.name, module, rule, size, size, objective=RULES[rule])
            )
    candidates.sort(key=lambda t: -t.priority)
    for i, task in enumerate(candidates):
        task.id = f"T{i+1:02}"
    if model and candidates:
        candidates = model.prioritize(candidates[:60], source)
    chosen = candidates[:limit]
    # Keep one writer per file. Inter-file dependencies use the integration test gate.
    last = {}
    for task in chosen:
        if task.path in last:
            task.depends.append(last[task.path])
        last[task.path] = task.id
    return chosen
