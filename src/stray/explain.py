"""stray explain: which lines of a project likely made what is already in %TEMP%. Read-only."""
import ast
import os
import re
import warnings
from collections import Counter

NODE = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
SKIP = {"node_modules", ".git", "dist", "build", "out", "coverage", "target", ".next", ".nuxt", ".svelte-kit",
        ".turbo", ".cache", ".output", ".vercel", ".tox", ".nox", "__pycache__", "site-packages", "venv", ".venv"}
# position of (prefix, suffix) when passed without a name
PYTHON = {"mkdtemp": (1, 0), "mkstemp": (1, 0), "TemporaryDirectory": (1, 0), "NamedTemporaryFile": (5, 4)}
_STRING = re.compile(r"""'((?:\\.|[^'\\\n])*)'|"((?:\\.|[^"\\\n])*)"|`((?:\\.|[^`\\])*)`""")


def source_files(project):
    for folder, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP and not os.path.isjunction(os.path.join(folder, d))
                   and not os.path.isfile(os.path.join(folder, d, "pyvenv.cfg"))]
        for f in files:
            if f.lower().endswith(NODE + (".py",)):
                yield os.path.join(folder, f)


def node_calls(text):
    """(line, prefix, suffix) of every mkdtemp call whose folder name starts with fixed text."""
    for m in re.finditer(r"\bmkdtemp(?:Disposable)?(?:Sync)?\s*\(", text):
        if text[text.rfind("\n", 0, m.start()) + 1:m.start()].lstrip().startswith(("//", "*", "/*")):
            continue
        i, depth, literal = m.end(), 0, None
        while i < min(len(text), m.end() + 1000):  # the first argument: its last string is the name
            c = text[i]
            s = _STRING.match(text, i) if c in "'\"`" else None
            if s:
                literal, i = next(g for g in s.groups() if g is not None), s.end()
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}" or c == "," and depth == 0:
                if depth == 0:
                    break
                depth -= 1
            elif c.isalnum() and literal is not None:
                literal = None  # something not fixed follows the string
            i += 1
        prefix = re.split(r"[\\/]|\$\{[^}]*\}", literal)[-1] if literal else ""
        if prefix:
            yield text.count("\n", 0, m.start()) + 1, prefix, ""


def python_calls(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", None))
        if name not in PYTHON:
            continue
        given = {k.arg: k.value for k in node.keywords}
        for key, at in zip(("prefix", "suffix"), PYTHON[name]):
            if at < len(node.args):
                given.setdefault(key, node.args[at])
        if "dir" in given and "gettempdir" not in ast.dump(given["dir"]):
            continue
        prefix, suffix = given.get("prefix"), given.get("suffix", ast.Constant(""))
        if all(isinstance(x, ast.Constant) and isinstance(x.value, (str, type(None))) for x in (prefix, suffix)) and prefix.value:
            yield node.lineno, prefix.value, suffix.value or ""


def cluster(name):
    """A guess at the fixed start of a temp name, or None."""
    if re.fullmatch(r"tmp[a-z0-9_]{8}(\..*)?", name):
        return "tmp"
    m = re.match(r"(.*?\w.*?[-.])([a-z0-9_]{8})$", name) or re.match(r"(.*\w.*[-_.])(\w{4,})(\.\w{1,8})?$", name) \
        or re.match(r"(.*\w[-_.])(\w{6})$", name)
    if m and (re.search(r"\d", m[2]) or re.search(r"[a-z][A-Z]|[A-Z][a-z]", m[2])):
        return m[1]
    return None


def explain(project, temp, size_of):
    calls = {}  # (random length, prefix, suffix) -> [(file, line)]
    for file in source_files(project):
        try:
            if os.path.getsize(file) > 2_000_000:
                continue
            with open(file, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        python = file.lower().endswith(".py")
        if ("prefix" if python else "mkdtemp") not in text and "mkdtemp" not in text and "mkstemp" not in text:
            continue
        for line, prefix, suffix in (python_calls if python else node_calls)(text):
            calls.setdefault((8 if python else 6, prefix, suffix), []).append((file, line))

    shapes = {(length, suffix) for length, _, suffix in calls}
    found, others, total = {}, Counter(), 0
    with os.scandir(temp) as entries:
        for entry in entries:
            total += 1
            hit = False
            for length, suffix in shapes:
                stem = entry.name[:len(entry.name) - len(suffix)]
                key = (length, stem[:-length], suffix)
                if entry.name.endswith(suffix) and key in calls and \
                        re.fullmatch("[a-z0-9_]+" if length == 8 else "[A-Za-z0-9]+", stem[-length:]):
                    found.setdefault(key, []).append(entry)
                    hit = True
            if not hit:
                others[cluster(entry.name)] += 1
    others.pop(None, None)
    matches = []
    for key, entries in found.items():
        size = sum(size_of(e.path) for e in entries)
        for file, line in calls[key]:
            matches.append({"file": file, "line": line, "prefix": key[1], "count": len(entries), "bytes": size,
                            "examples": [e.name for e in entries[:3]]})
    matches.sort(key=lambda m: (-m["count"], -m["bytes"], m["file"], m["line"]))
    return {"schema": 1, "temp_dir": temp, "project": project, "matches": matches,
            "unmatched": [{"prefix": p, "count": n} for p, n in others.most_common(10) if n > 1]}, \
        total, sum(map(len, found.values()))
