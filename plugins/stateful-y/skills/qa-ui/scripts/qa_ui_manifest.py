#!/usr/bin/env python3
"""Deterministic Phase 0 manifests for the qa-ui skills.

These cover what the QA manifest cannot: a TypeScript front end and its HTTP contract with
a Python backend. Each subcommand exits non-zero with a message on stderr rather than
print a partial result. The project profile's Front end section gives the options.

Subcommands:

    ts-units     review units of the front-end source root, in the QA ``units`` format
    ts-imports   import graph between its directories, cycles, unused modules
    ts-patterns  the patterns the front end uses for each common concern
    contract     routes and response fields from OpenAPI, plus the API client and types index

Run from the repository root. Only ``contract`` imports the backend:

    python3 qa_ui_manifest.py ts-units --frontend-src <dir>
    uv run python qa_ui_manifest.py contract --frontend-src <dir> --client <file> \\
        --types <file> --app <module>:<attribute>
"""

from __future__ import annotations

import argparse
import importlib
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

RESOLVE_SUFFIXES = (".ts", ".tsx", ".d.ts")


class ManifestError(Exception):
    pass


def ts_files(base: Path) -> list[Path]:
    """List the ``.ts`` and ``.tsx`` files under ``base``."""
    return sorted(p for p in base.rglob("*") if p.suffix in {".ts", ".tsx"} and p.is_file())


def is_test_file(path: Path, src: Path) -> bool:
    """Whether a file is test code: ``*.test.ts(x)``, under ``__tests__/``, or under the source root's ``test`` folder."""
    rel = path.relative_to(src)
    return ".test." in path.name or "__tests__" in rel.parts or rel.parts[0] == "test"


def line_count(path: Path) -> int:
    """Count the lines of a file."""
    return len(path.read_text(encoding="utf-8").splitlines())


def group_of(path: Path, src: Path) -> str:
    """Directory of a file relative to the source root, ``(root)`` for top-level files."""
    rel = path.parent.relative_to(src)
    return "(root)" if rel == Path() else rel.as_posix()


def node_of(path: Path, src: Path) -> str:
    """First-level directory, or the file name for a top-level file (``App.tsx``)."""
    rel = path.relative_to(src)
    return rel.parts[0] if len(rel.parts) > 1 else rel.name


def read_changed(arg: str | None) -> set[str] | None:
    """Read CHANGED_FILES from a file or stdin, skipping the ``changed`` header line."""
    if arg is None:
        return None
    text = sys.stdin.read() if arg == "-" else Path(arg).read_text(encoding="utf-8")
    return {line.strip() for line in text.splitlines() if line.strip() and not line.startswith(("INCREMENTAL", "FULL"))}


def pack(files: list[Path], max_lines: int, max_files: int) -> list[list[tuple[Path, int]]]:
    """Greedy packing in path order, as the family ``units``."""
    batches, cur, cur_lines = [], [], 0
    for f in files:
        n = line_count(f)
        if cur and (cur_lines + n > max_lines or len(cur) >= max_files):
            batches.append(cur)
            cur, cur_lines = [], 0
        cur.append((f, n))
        cur_lines += n
    if cur:
        batches.append(cur)
    return batches


# --------------------------------------------------------------------------- #
# ts-units
# --------------------------------------------------------------------------- #


def cmd_ts_units(root: Path, args: argparse.Namespace) -> None:
    """Print the review units of the front-end source root."""
    src = root / args.frontend_src
    scope = root / (args.path or args.frontend_src)
    if not scope.is_dir():
        raise ManifestError(f"path filter {args.path} is not a directory")
    if not scope.resolve().is_relative_to(src.resolve()):
        raise ManifestError(f"path filter {args.path} is not under {args.frontend_src}")
    changed = read_changed(args.changed)
    groups: dict[str, list[Path]] = {}
    for f in ts_files(scope):
        if changed is not None and f.relative_to(root).as_posix() not in changed:
            continue
        groups.setdefault(group_of(f, src), []).append(f)
    n = 0
    for group, files in sorted(groups.items()):
        for i, batch in enumerate(pack(files, args.max_lines, args.max_files), 1):
            n += 1
            lines = sum(c for _, c in batch)
            listing = ", ".join(f.relative_to(root).as_posix() for f, _ in batch)
            print(f"UNIT\t{group}#{i}\tlines={lines}\tfiles={listing}")
    print(f"TOTAL\tunits={n}")


# --------------------------------------------------------------------------- #
# ts-imports
# --------------------------------------------------------------------------- #

COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'`])//[^\n]*", re.S)
STATEMENT = re.compile(r"\b(import|export)\s+(type\s+)?[^;]*?\bfrom\s*['\"]([^'\"]+)['\"]", re.S)
SIDE_EFFECT = re.compile(r"\bimport\s*['\"]([^'\"]+)['\"]")
DYNAMIC = re.compile(r"\bimport\s*\(\s*['\"]([^'\"]+)['\"]\s*\)")


def iter_specifiers(text: str):
    """Yield ``(specifier, type_only)`` for every import and re-export."""
    text = COMMENT.sub("", text)
    for m in STATEMENT.finditer(text):
        yield m.group(3), bool(m.group(2))
    for pattern in (SIDE_EFFECT, DYNAMIC):
        for m in pattern.finditer(text):
            yield m.group(1), False


def resolve(importer: Path, spec: str) -> Path | None:
    """Resolve a relative specifier as TypeScript does: a file before a folder's index."""
    base = importer.parent / spec
    if base.suffix and base.is_file():
        return base
    for suffix in RESOLVE_SUFFIXES:
        cand = base.with_name(base.name + suffix)
        if cand.is_file():
            return cand
    for suffix in RESOLVE_SUFFIXES:
        cand = base / f"index{suffix}"
        if cand.is_file():
            return cand
    return None


def strongly_connected(graph: dict[str, set[str]]) -> list[set[str]]:
    """Return the cycles of ``graph`` (Tarjan's strongly connected components of size > 1)."""
    index, low, stack, on, out, counter = {}, {}, [], set(), [], [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph.get(v, ()):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = set()
            while True:
                w = stack.pop()
                on.discard(w)
                comp.add(w)
                if w == v:
                    break
            if len(comp) > 1:
                out.append(comp)

    for v in sorted(graph):
        if v not in index:
            visit(v)
    return out


def cmd_ts_imports(root: Path, args: argparse.Namespace) -> None:
    """Print the import graph between source directories, for production code only."""
    src = root / args.frontend_src
    files = [f for f in ts_files(src) if not is_test_file(f, src)]
    edges: dict[tuple[str, str], list[int]] = {}  # (a, b) -> [imports, runtime imports]
    imported: set[Path] = set()
    unresolved: list[str] = []
    for f in files:
        a = node_of(f, src)
        for spec, type_only in iter_specifiers(f.read_text(encoding="utf-8")):
            if not spec.startswith("."):
                continue
            target = resolve(f, spec)
            if target is None:
                unresolved.append(f"  {f.relative_to(root).as_posix()}\t{spec!r}")
                continue
            if target.suffix not in {".ts", ".tsx"} or not target.resolve().is_relative_to(src.resolve()):
                continue
            if is_test_file(target.resolve(), src.resolve()):
                continue
            imported.add(target.resolve())
            b = node_of(target.resolve(), src.resolve())
            if a != b:
                count = edges.setdefault((a, b), [0, 0])
                count[0] += 1
                count[1] += 0 if type_only else 1

    print("EDGES (importer -> imported directory, or top-level file such as App.tsx;")
    print("       imports=N counts import statements; [type-only] = only `import type`)")
    for (a, b), (total, runtime) in sorted(edges.items()):
        print(f"  {a} -> {b}\timports={total}{'  [type-only]' if runtime == 0 else ''}")

    graph: dict[str, set[str]] = {}
    for (a, b), (_, runtime) in edges.items():
        if runtime:
            graph.setdefault(a, set()).add(b)
    print("CYCLES (runtime edges only)")
    cycles = strongly_connected(graph)
    for comp in cycles:
        print(f"  {' <-> '.join(sorted(comp))}")
    if not cycles:
        print("  none")

    print("NEVER_IMPORTED (no other module imports it; candidates for dead-module; entry points excluded)")
    never = [f for f in files if f.name not in args.entry_point and f.resolve() not in imported]
    for f in never:
        print(f"  {f.relative_to(root).as_posix()}")
    if not never:
        print("  none")

    print("UNRESOLVED (relative specifiers that resolve to no file)")
    for line in unresolved:
        print(line)
    if not unresolved:
        print("  none")


# --------------------------------------------------------------------------- #
# ts-patterns
# --------------------------------------------------------------------------- #

# Concerns a front end should handle one way, as (concern, pattern) per package an import
# names. A specifier matches the package itself or a path under it (`@mui/material/Button`).
PACKAGE_PATTERNS = {
    "axios": ("http client", "axios"),
    "ky": ("http client", "ky"),
    "superagent": ("http client", "superagent"),
    "@tanstack/react-query": ("server state", "react-query"),
    "react-query": ("server state", "react-query"),
    "swr": ("server state", "swr"),
    "@apollo/client": ("server state", "apollo"),
    "@reduxjs/toolkit/query": ("server state", "rtk query"),
    "redux": ("state management", "redux"),
    "@reduxjs/toolkit": ("state management", "redux"),
    "react-redux": ("state management", "redux"),
    "zustand": ("state management", "zustand"),
    "jotai": ("state management", "jotai"),
    "recoil": ("state management", "recoil"),
    "mobx": ("state management", "mobx"),
    "valtio": ("state management", "valtio"),
    "styled-components": ("styling", "styled-components"),
    "@emotion/styled": ("styling", "emotion"),
    "@emotion/react": ("styling", "emotion"),
    "@vanilla-extract/css": ("styling", "vanilla-extract"),
    "react-hook-form": ("forms", "react-hook-form"),
    "formik": ("forms", "formik"),
    "@tanstack/react-form": ("forms", "tanstack form"),
    "react-final-form": ("forms", "final-form"),
    "zod": ("schema validation", "zod"),
    "yup": ("schema validation", "yup"),
    "valibot": ("schema validation", "valibot"),
    "joi": ("schema validation", "joi"),
    "superstruct": ("schema validation", "superstruct"),
    "date-fns": ("dates", "date-fns"),
    "dayjs": ("dates", "dayjs"),
    "moment": ("dates", "moment"),
    "luxon": ("dates", "luxon"),
    "react-router": ("routing", "react-router"),
    "react-router-dom": ("routing", "react-router"),
    "@tanstack/react-router": ("routing", "tanstack router"),
    "wouter": ("routing", "wouter"),
    "recharts": ("charts", "recharts"),
    "chart.js": ("charts", "chart.js"),
    "react-chartjs-2": ("charts", "chart.js"),
    "victory": ("charts", "victory"),
    "plotly.js": ("charts", "plotly"),
    "react-plotly.js": ("charts", "plotly"),
    "d3": ("charts", "d3"),
}
# Prefixes for package families with many entry points, matched after PACKAGE_PATTERNS.
PACKAGE_PREFIXES = {"@nivo/": ("charts", "nivo"), "@visx/": ("charts", "visx"), "d3-": ("charts", "d3")}
# A stylesheet the project owns: a relative path, a root path, or a `@/` or `~/` alias. A
# stylesheet a package ships (`@fontsource/inter/index.css`) is not a styling choice.
STYLESHEET = re.compile(r"^(?:\.{1,2}/|/|[@~]/).*\.(css|scss|sass|less)$")
# Syntax a regex can find, as (concern, pattern, regex, .tsx files only).
SYNTAX_PATTERNS = [
    ("http client", "fetch", re.compile(r"(?<![\w.$])(?:(?:window|globalThis|self)\.)?fetch\s*\("), False),
    ("state management", "react context", re.compile(r"\bcreateContext\s*[<(]"), False),
    ("styling", "inline style", re.compile(r"\bstyle=\{\{"), True),
    (
        "components",
        "function declaration",
        re.compile(r"^[ \t]*(?:export\s+(?:default\s+)?)?function\s+[A-Z]\w*\s*[<(]", re.M),
        True,
    ),
    (
        "components",
        "arrow function",
        re.compile(
            r"^[ \t]*(?:export\s+)?const\s+[A-Z]\w*\s*(?::[^=\n]+)?=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::[^=\n]+)?=>",
            re.M,
        ),
        True,
    ),
    ("components", "class component", re.compile(r"\bextends\s+(?:React\.)?(?:Pure)?Component\b"), True),
    ("type declarations", "interface", re.compile(r"^[ \t]*(?:export\s+)?interface\s+\w+", re.M), False),
    (
        "type declarations",
        "object type alias",
        re.compile(r"^[ \t]*(?:export\s+)?type\s+\w+(?:<[^=\n]*>)?\s*=\s*\{", re.M),
        False,
    ),
    ("async style", "await", re.compile(r"\bawait\b"), False),
    ("async style", "then chain", re.compile(r"\.then\s*\("), False),
]
# Patterns an ESLint rule can enforce: the hub's exclusion rule allows at most one design
# finding for them, which proposes the rule.
TS_LINT_OWNED = {
    ("components", "function declaration"): "eslint react/function-component-definition",
    ("components", "arrow function"): "eslint react/function-component-definition",
    ("type declarations", "interface"): "eslint @typescript-eslint/consistent-type-definitions",
    ("type declarations", "object type alias"): "eslint @typescript-eslint/consistent-type-definitions",
    ("async style", "then chain"): "eslint promise/prefer-await-to-then",
}


def package_pattern(spec: str) -> tuple[str, str] | None:
    """Return the (concern, pattern) of an import specifier: a package name, or a stylesheet path."""
    if STYLESHEET.search(spec):
        return ("styling", "css module" if ".module." in spec else "global stylesheet")
    parts = spec.split("/")
    for n in range(len(parts), 0, -1):
        if (hit := PACKAGE_PATTERNS.get("/".join(parts[:n]))) is not None:
            return hit
    return next((hit for prefix, hit in PACKAGE_PREFIXES.items() if spec.startswith(prefix)), None)


def ts_pattern_sites(text: str, tsx: bool):
    """Yield (concern, pattern) once per site of a known pattern in one file."""
    code = COMMENT.sub("", text)
    # A type-only import loads no code, so it is no site of the package's pattern.
    for spec, type_only in iter_specifiers(text):
        if not type_only and (hit := package_pattern(spec)):
            yield hit
    for concern, pattern, regex, tsx_only in SYNTAX_PATTERNS:
        if tsx or not tsx_only:
            for _ in regex.finditer(code):
                yield (concern, pattern)


def cmd_ts_patterns(root: Path, args: argparse.Namespace) -> None:
    """Print each concern of production code with the patterns that handle it."""
    src = root / args.frontend_src
    found: dict[str, dict[str, dict[str, int]]] = {}  # concern -> pattern -> file -> sites
    for f in ts_files(src):
        # Declaration files hold ambient types (`interface ImportMetaEnv`), not code.
        if is_test_file(f, src) or f.name.endswith(".d.ts"):
            continue
        rel = f.relative_to(root).as_posix()
        for concern, pattern in ts_pattern_sites(f.read_text(encoding="utf-8"), f.suffix == ".tsx"):
            files = found.setdefault(concern, {}).setdefault(pattern, {})
            files[rel] = files.get(rel, 0) + 1

    # Every file of every pattern is listed: the kept pattern can be a less used one, so
    # reviewers may have to read every file of the most used pattern.
    def show(concern: str, pattern: str, files: dict[str, int]) -> str:
        lint = TS_LINT_OWNED.get((concern, pattern))
        return (
            f"{pattern}\tmodules={len(files)}\tsites={sum(files.values())}"
            f"{f'  [lint-owned: {lint}]' if lint else ''}\t{', '.join(sorted(files))}"
        )

    print("MIXED (concerns handled with more than one pattern; most modules first; read the sites to judge overlap)")
    mixed = sorted(c for c, patterns in found.items() if len(patterns) > 1)
    for concern in mixed:
        print(f"  {concern}")
        for pattern, files in sorted(found[concern].items(), key=lambda kv: (-len(kv[1]), kv[0])):
            print(f"    {show(concern, pattern, files)}")
    if not mixed:
        print("  none")
    print("SINGLE (concerns handled with one pattern)")
    single = sorted(c for c, patterns in found.items() if len(patterns) == 1)
    for concern in single:
        ((pattern, files),) = found[concern].items()
        print(f"  {concern}: {show(concern, pattern, files)}")
    if not single:
        print("  none")


# --------------------------------------------------------------------------- #
# contract
# --------------------------------------------------------------------------- #


def load_openapi(root: Path, app_path: str, env: list[str]) -> dict:
    """Import the app from an empty directory, so the settings read no ``.env``."""
    module_name, _, attribute = app_path.partition(":")
    if not attribute:
        raise ManifestError(f"--app {app_path} must be <module>:<attribute>")
    for item in env:
        name, _, value = item.partition("=")
        os.environ.setdefault(name, value)
    sys.path.insert(0, str(root / "src"))
    empty = Path(tempfile.mkdtemp(prefix="qa-ui-contract-"))
    os.chdir(empty)
    try:
        return getattr(importlib.import_module(module_name), attribute).openapi()
    except Exception as exc:
        raise ManifestError(f"importing {app_path} failed: {exc!r}") from exc
    finally:
        os.chdir(root)
        shutil.rmtree(empty, ignore_errors=True)


def ref_name(ref: str) -> str:
    """Return the schema name a ``$ref`` points to."""
    return ref.rsplit("/", 1)[-1]


def render(schema: dict) -> str:
    """Render a JSON schema as a short type string."""
    kind = schema.get("type", "any")
    if "$ref" in schema:
        rendered = ref_name(schema["$ref"])
    elif "anyOf" in schema:
        rendered = " | ".join(render(s) for s in schema["anyOf"])
    elif "allOf" in schema and len(schema["allOf"]) == 1:
        rendered = render(schema["allOf"][0])
    elif kind == "array":
        rendered = f"list[{render(schema.get('items', {}))}]"
    elif kind == "object" and isinstance(schema.get("additionalProperties"), dict):
        rendered = f"dict[str, {render(schema['additionalProperties'])}]"
    elif "enum" in schema:
        rendered = f"{kind} in {{{', '.join(map(str, schema['enum']))}}}"
    elif "const" in schema:
        rendered = f"{kind} = {schema['const']!r}"
    else:
        rendered = kind
    return rendered


def refs_in(schema: object) -> set[str]:
    """Return the names of every schema ``schema`` refers to."""
    if isinstance(schema, dict):
        found = {ref_name(schema["$ref"])} if "$ref" in schema else set()
        for value in schema.values():
            found |= refs_in(value)
        return found
    if isinstance(schema, list):
        return set().union(*(refs_in(v) for v in schema)) if schema else set()
    return set()


def response_schema(op: dict) -> dict | None:
    """Return the JSON schema of an operation's first 2xx response."""
    for code, resp in sorted(op.get("responses", {}).items()):
        if code.startswith("2"):
            return resp.get("content", {}).get("application/json", {}).get("schema")
    return None


def path_key(path: str) -> str:
    """Compare paths with every parameter collapsed to ``{}``."""
    return re.sub(r"\{[^}]*\}", "{}", path)


def balanced(text: str, start: int, open_ch: str = "<", close_ch: str = ">") -> int:
    """Index just past the bracket that closes the one at ``start``."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
    raise ManifestError(f"unbalanced {open_ch}{close_ch} at offset {start}")


FETCH = re.compile(r"^export\s+(?:async\s+)?function\s+(fetch\w+)\s*\(", re.M)
CALL_PATH = re.compile(r"apiGet\s*<.*?>\s*\(\s*([\"'`])(.*?)\1", re.S)
EXPORTED_TYPE = re.compile(r"^export\s+(interface|type|enum)\s+(\w+)", re.M)


def client_calls(client: Path) -> list[tuple[str, int, str, str]]:
    """List ``(function, line, path, returned type)`` for every ``fetch*`` in the client."""
    text = client.read_text(encoding="utf-8")
    starts = list(FETCH.finditer(text))
    calls = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[m.end() : end]
        promise = body.find("Promise<")
        returned = (
            body[promise + len("Promise") + 1 : balanced(body, promise + len("Promise")) - 1] if promise >= 0 else "?"
        )
        call = CALL_PATH.search(body)
        path = re.sub(r"\$\{[^}]*\}", "{}", call.group(2)).split("?", 1)[0] if call else "?"
        line = text.count("\n", 0, m.start()) + 1
        calls.append((m.group(1), line, path, returned))
    return calls


def cmd_contract(root: Path, args: argparse.Namespace) -> None:
    """Print the backend contract and the API client and types index."""
    client, types = Path(args.client), Path(args.types)
    for required in (client, types):
        if not (root / required).is_file():
            raise ManifestError(f"{required} not found; run from the repository root")
    calls = client_calls(root / client)
    unparsed = [fn for fn, _, path, _ in calls if path == "?"]
    if unparsed or not calls:
        raise ManifestError(
            f"{client}: expected exported fetch* functions that call apiGet<T>(path); unparsed: {unparsed}"
        )
    spec = load_openapi(root, args.app, args.env)
    schemas = spec.get("components", {}).get("schemas", {})

    print("ROUTE (method, path, 2xx response schema; from app.openapi())")
    reachable: set[str] = set()
    routes: dict[str, list[str]] = {}
    for path, ops in sorted(spec.get("paths", {}).items()):
        for method, op in sorted(ops.items()):
            schema = response_schema(op)
            print(f"  {method.upper()}\t{path}\tresponse={render(schema) if schema else 'none'}")
            routes.setdefault(path_key(path), []).append(f"{method.upper()} {path}")
            reachable |= refs_in(schema)
    pending = list(reachable)
    while pending:
        name = pending.pop()
        for ref in refs_in(schemas.get(name, {})) - reachable:
            reachable.add(ref)
            pending.append(ref)

    print("SCHEMA / FIELD / ENUM (every schema reachable from a 2xx response)")
    for name in sorted(reachable):
        schema = schemas.get(name, {})
        if "enum" in schema:
            print(f"  ENUM\t{name}\tvalues={', '.join(map(str, schema['enum']))}")
            continue
        props = schema.get("properties", {})
        required = set(schema.get("required", []))
        print(f"  SCHEMA\t{name}\tfields={len(props)}")
        for field, fschema in props.items():
            print(f"  FIELD\t{name}.{field}\ttype={render(fschema)}\trequired={'yes' if field in required else 'no'}")

    print(f"CLIENT (fetch* functions in {client}: function, line, path with parameters as {{}}, returned type)")
    for fn, line, path, returned in calls:
        print(f"  {fn}\t{client}:{line}\t{path}\treturns={returned}")

    print("UNSERVED (client paths no route serves)")
    unserved = [f"  {fn}\t{path}" for fn, _, path, _ in calls if path_key(path) not in routes]
    print("\n".join(unserved) if unserved else "  none")
    print("UNCALLED (routes no fetch* function calls)")
    called = {path_key(path) for _, _, path, _ in calls}
    uncalled = [f"  {r}" for key, rs in sorted(routes.items()) if key not in called for r in rs]
    print("\n".join(uncalled) if uncalled else "  none")

    print(f"TYPE (exported types in {types} and {client}: kind, name, file:line)")
    for source in (types, client):
        text = (root / source).read_text(encoding="utf-8")
        for m in EXPORTED_TYPE.finditer(text):
            print(f"  {m.group(1)}\t{m.group(2)}\t{source}:{text.count(chr(10), 0, m.start()) + 1}")


def main() -> int:
    """Run one subcommand and return its exit code."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--frontend-src", required=True, help="front-end source root, from the project profile")
    p = sub.add_parser("ts-units", parents=[shared])
    p.add_argument("--path", help="directory under the front-end source root")
    p.add_argument("--changed", help="file (or - for stdin) holding CHANGED_FILES; restricts units to them")
    p.add_argument("--max-lines", type=int, default=1800)
    p.add_argument("--max-files", type=int, default=5)
    p = sub.add_parser("ts-imports", parents=[shared])
    p.add_argument("--entry-point", action="append", default=[], help="file name that nothing imports by design")
    sub.add_parser("ts-patterns", parents=[shared])
    p = sub.add_parser("contract", parents=[shared])
    p.add_argument("--client", required=True, help="API client module")
    p.add_argument("--types", required=True, help="API types module")
    p.add_argument("--app", required=True, help="backend application, as <module>:<attribute>")
    p.add_argument("--env", action="append", default=[], help="NAME=value the application needs to import")
    args = parser.parse_args()

    root = Path.cwd()
    try:
        if not (root / args.frontend_src).is_dir():
            raise ManifestError(f"{args.frontend_src} not found; run from the repository root")
        {
            "ts-units": cmd_ts_units,
            "ts-imports": cmd_ts_imports,
            "ts-patterns": cmd_ts_patterns,
            "contract": cmd_contract,
        }[args.cmd](root, args)
    except ManifestError as exc:
        print(f"qa_ui_manifest {args.cmd}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Windows uses another encoding for pipes, and page titles or paths can hold any character.
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
