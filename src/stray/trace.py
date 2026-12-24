"""Turns the notes written by the two hooks into "this source line made it"."""
import ast
import glob
import hashlib
import importlib.util
import json
import os
import re
import struct
import subprocess
from urllib.parse import unquote

from stray import win

LIBRARY = {"node_modules", "site-packages", "dist-packages", ".venv", "venv", ".yarn", ".pnpm-store"}
# Parts of Python's library that make files or processes when called, unlike an event loop,
# which runs code that was handed over on some other line.
MAKERS = {"os", "tempfile", "shutil", "pathlib", "subprocess", "multiprocessing", "asyncio", "sqlite3",
          "zipfile", "tarfile", "gzip", "bz2", "lzma", "codecs"}
# Node removes the types from a TypeScript file and adds a last line before it runs it.
_STRIP = r"""
const text = require('fs').readFileSync(process.argv[1], 'utf8')
for (const t of [text, text.replace(/^\uFEFF/, '')]) {
  const script = require('module').stripTypeScriptTypes(t) + '\n\n//# sourceURL=' + process.argv[2]
  console.log(require('crypto').createHash('sha256').update(script).digest('hex'))
}"""
_FRAME = re.compile(r"^\s*at (?:async )?(?:(.*?) \()??((?:file://|node:|internal/|[A-Za-z]:[\\/]|\\\\).*?):(\d+):(\d+)\)?$")


def project_root(cwd):
    """The git root above cwd, else the nearest package root, else cwd."""
    package = None
    folder = cwd
    while True:
        if os.path.exists(os.path.join(folder, ".git")):
            return folder
        if package is None and any(os.path.isfile(os.path.join(folder, f)) for f in ("package.json", "pyproject.toml")):
            package = folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return package or cwd
        folder = parent


def file_of(name):
    """Path of a file as V8 names it, which may be a file: URL."""
    name = name.split("?")[0]
    if name.startswith("file:///"):
        name = unquote(name[8:])
    elif name.startswith("file://"):
        name = unquote(name[5:])
    return os.path.realpath(name)


def typescript_hashes(file, name, node):
    """Hashes of what this Node runs for a TypeScript file it knows by this name."""
    if os.path.basename(node).lower() != "node.exe":
        return []  # Electron and the like would open their own app
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "STRAY_DIR")}
    try:
        return subprocess.run([node, "-e", _STRIP, file, name], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=20, text=True).stdout.split()
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def maybe_old_bytecode(file, info, changed):
    """Whether Python may have run an older version of this file from its bytecode cache.

    It takes a cached copy for current when the time and size of the source match, or always
    when the copy says not to check. Neither proves that the text is still the same.
    """
    folder = os.path.dirname(importlib.util.cache_from_source(file))
    stem = os.path.splitext(os.path.basename(file))[0]
    for path in glob.glob(os.path.join(glob.escape(folder), glob.escape(stem) + ".*.pyc")):
        try:
            with open(path, "rb") as f:
                flags, mtime, size = struct.unpack("<4xIII", f.read(16))
            made = os.stat(path).st_mtime
        except (OSError, struct.error):
            return True
        current = (mtime, size) == (int(info.st_mtime) & 0xFFFFFFFF, info.st_size & 0xFFFFFFFF)
        if made < changed and (flags == 1 or flags == 0 and current):
            return True
    return False


def is_under(path, folder):
    return os.path.normcase(path).startswith(os.path.normcase(folder).rstrip(os.sep) + os.sep)


class Trace:
    def __init__(self, run_dir, cwd):
        self.root = os.path.realpath(project_root(os.path.realpath(cwd)))
        self.began = os.stat(run_dir).st_birthtime
        self.new, self.spawns, self.parents, self.libs = [], [], {}, []
        self.texts, self.calls, self.stripped = {}, {}, {}
        for path in glob.glob(os.path.join(glob.escape(run_dir), "log", "*")):
            self._load(path)
        self.traced = len(self.parents)
        self.new = [e for e in self.new if not e.get("failed")]
        self.new.sort(key=lambda e: e["t"])
        self.spawns.sort(key=lambda e: e["t"])

    def _load(self, path):
        parse = json.loads if path.endswith(".jsonl") else ast.literal_eval
        by_id = {}
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    event = parse(line)
                    kind = event["k"]
                except (ValueError, SyntaxError, KeyError, TypeError):
                    continue  # a line cut short when its process was killed
                if kind == "proc":
                    self.parents[event["pid"]] = event["ppid"]
                    if "lib" in event:
                        self.libs.append(os.path.realpath(event["lib"]))
                elif kind == "new":
                    self.new.append(event)
                    by_id[event.get("id")] = event
                elif kind == "ino" and event["id"] in by_id:
                    by_id[event["id"]].update(ino=event["ino"], sure=event["sure"])
                elif kind == "failed" and event["id"] in by_id:
                    by_id[event["id"]]["failed"] = True
                elif kind == "spawn":
                    self.spawns.append(event)

    # ---- which event ----

    def entry_source(self, name, info):
        """The line that made the entry now called name, whose lstat result is info."""
        def called(events):
            return [e for e in events if e["name"].lower() == name.lower()]
        same = [e for e in self.new if e["ino"] is not None and (int(e["ino"]) ^ info.st_ino) & (2**64 - 1) == 0]
        unsure = [e for e in called(self.new) if e["ino"] is None]
        # Hard links share one file id, so a link call only counts for the name it made.
        links = [e for e in same if e["api"] in ("link", "linkSync")]
        rest = [e for e in same if e not in links]
        # The file id survives renames, so the first maker wins over a later rename.
        made = called(links) or [e for e in rest if not e["moved"]] or rest
        if made:
            # Two lines racing to make the same entry both saw it missing just before.
            spots = [(s["file"], s["line"]) for s in map(self._source, made + unsure) if s]
            # Which of several hard links is which is only known by name.
            mixed = info.st_nlink > 1 and (not called(same) or any(e["moved"] for e in same))
            return self._source(made[-1], sure=len(set(spots)) <= 1 and not mixed and made[-1].get("sure", True))
        # The process ended before the entry could be checked: a good guess, not proof.
        if not unsure:
            return None
        # Names made by Python's tempfile are random, so one event for this name is proof.
        frame = (self._frames(unsure[0]) or [None])[0]
        random = len(unsure) == 1 and frame and frame[0] == "runtime" and frame[3] in ("mkdtemp", "_mkstemp_inner")
        return self._source(unsure[-1], sure=random)

    def process_source(self, process, alive):
        """The line that started a process, or that started its nearest known ancestor."""
        by_pid = {p["pid"]: p for p in alive}
        pid, sure, seen, child = process["pid"], True, set(), float("inf")
        while pid and pid not in seen:
            seen.add(pid)
            known = by_pid.get(pid)
            # Pids are reused: a note older than the process, or newer than its child, is about another one.
            hits = [e for e in self.spawns if e["pid"] == pid and e["t"] <= child + 0.5
                    and (not known or e["t"] >= known["created"] - 0.05)]
            if not hits and known:
                # Started without a noted pid, for example by multiprocessing. Only the time says so.
                hits = [e for e in self.spawns if e["pid"] is None and e["ppid"] == known["parent"]
                        and -5 <= e["t"] - known["created"] <= 0.05]
                sure = False
            if hits:
                return self._source(hits[-1], sure)
            if known:
                child = known["created"]
            pid, sure = known["parent"] if known else self.parents.get(pid), False
        return None

    # ---- which line ----

    def _frames(self, event):
        """[(kind, file, line, function, column or call span)], innermost first; kind is runtime, library, project or none."""
        stack = event["stack"]
        if not isinstance(stack, str):
            return [(self._kind(f), os.path.realpath(f) if os.path.isfile(f) else f, n, name, span)
                    for f, n, name, span in stack]
        frames = []
        for text in stack.split("\n"):
            m = _FRAME.match(text)
            if m:
                if m[2].startswith(("node:", "internal/")):
                    frames.append(("runtime", m[2], 0, m[1] or "", 0))
                    continue
                file = file_of(m[2])
                if os.path.basename(file) != "preload.cjs" or not is_under(file, os.path.dirname(os.path.realpath(__file__))):
                    frames.append((self._kind(file), file, int(m[3]), m[1] or "", int(m[4])))
            elif text.lstrip().startswith("at ") and not text.endswith("(<anonymous>)"):
                frames.append(("none", text.strip(), 0, "", 0))  # eval and the like: no file to show
        return frames

    def _kind(self, file):
        if file.startswith("<frozen "):
            return "runtime"
        if not os.path.isfile(file):
            return "none"
        file = os.path.realpath(file)
        if any(is_under(file, lib) and not is_under(file, os.path.join(lib, "site-packages")) for lib in self.libs):
            return "runtime"
        if is_under(file, self.root) and not LIBRARY & set(os.path.relpath(file, self.root).lower().split(os.sep)):
            return "project"
        return "library"

    def _source(self, event, sure=True):
        frames = self._frames(event)
        first = next((i for i, f in enumerate(frames) if f[0] != "runtime"), None)
        if first is None:
            return None
        api = event.get("api")
        python = not isinstance(event["stack"], str)
        if python and not self._makes(frames[:first]):
            sure = False
        elif first and (api is None or python):
            # What the user called is the outermost runtime function, for example
            # TemporaryDirectory rather than the mkdir inside it.
            api = re.sub(r" \[as .*", "", frames[first - 1][3]).split(".")[-1].replace("new ", "") or api
        api = api or "spawn"
        project = [f for f in frames[first:] if f[0] == "project"]
        direct = frames[first]
        shown = project[0] if project else next((f for f in frames[first:] if f[0] == "library"), None)
        if shown is None:
            return None
        text = self._text(shown[1], shown[2])
        exact = (sure and shown is direct and re.search(r"(?<![\w$])%s(?![\w$])" % re.escape(api), text)
                 and self._ran_from_disk(event, direct, api))
        callers = []
        for f in project:
            spot = {"file": f[1], "line": f[2]}
            if f[1:3] != shown[1:3] and spot not in callers:
                callers.append(spot)
        return {"file": shown[1], "line": shown[2], "confidence": "exact" if exact else "approximate", "api": api,
                "text": text[:300], "callers": callers[:3], "via": package_of(direct[1]) if direct[0] == "library" else None}

    def _makes(self, frames):
        """Whether these frames of Python's library lead straight from the user's call to the event."""
        for _, file, _, name, _ in frames:
            lib = next((lib for lib in self.libs if is_under(file, lib)), None)
            module = os.path.relpath(file, lib) if lib else file.removeprefix("<frozen ")
            if re.split(r"[\\/.>]", module)[0] not in MAKERS or name == "_run":  # asyncio's Handle._run
                return False
        return True

    def _ran_from_disk(self, event, frame, api):
        """Whether the code that ran is what the file on disk has at that line.

        Generated code can carry the name of a real file, and a transpiler without a source
        map moves lines. Then the line on disk may mention the call and still be the wrong one.
        """
        _, file, line, _, place = frame
        text = self._read(file)
        # JavaScript also ends a line at these, and editors do not all agree on them.
        if re.search("\r(?!\n)|[\u2028\u2029]", text):
            return False
        info = os.stat(file)
        # The change time also moves when a tool puts the old modification time back.
        changed = max(info.st_mtime, info.st_birthtime, win.change_time(file))
        edited = changed > self.began  # maybe after it was loaded
        if not isinstance(event["stack"], str):
            return not edited and not maybe_old_bytecode(file, info, changed) and self._is_python_call(file, line, place, api)
        at = event.get("at")
        # Code from another file was built earlier, and the source may have changed since.
        if not at or os.path.normcase(file_of(at["file"])) != os.path.normcase(file):
            return False
        bare = text.removeprefix("\ufeff")
        rows = bare.split("\n")
        if line > len(rows):
            return False
        as_is = at["hash"] in [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in (text, bare)]
        if (at["line"], at["col"]) == (line, place):
            # No source map was involved: the script itself has to match.
            if as_is or not at.get("node"):
                return as_is
            key = file, at["file"], at["node"]
            if key not in self.stripped:
                self.stripped[key] = typescript_hashes(*key)
            return at["hash"] in self.stripped[key]
        # A source map gave this line. When the file ran as it is, the line it ran is the other one.
        if as_is or edited:
            return False
        rest = rows[line - 1].encode("utf-16-le")[2 * (place - 1):].decode("utf-16-le", "replace")
        return re.match(r"(?:[\w$]+\s*\??\.\s*)*%s(?![\w$])" % re.escape(api), rest) is not None

    def _is_python_call(self, file, line, span, api):
        """Whether the file has a call of api at this line and, when known, at exactly this span."""
        if file not in self.calls:
            try:
                tree = ast.parse(self._read(file).removeprefix("\ufeff"))
                self.calls[file] = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                self.calls[file] = []
        for call in self.calls[file]:
            name = call.func
            if (name.attr if isinstance(name, ast.Attribute) else getattr(name, "id", None)) != api:
                continue
            if not span:
                if call.lineno <= line <= call.end_lineno:
                    return True
                continue
            # For a method on a later line than its object, Python starts the span at the method name.
            starts = ((call.lineno, call.col_offset), (name.end_lineno, name.end_col_offset - len(api.encode())))
            if (span[0], span[2]) in starts and (span[1], span[3]) == (call.end_lineno, call.end_col_offset):
                return True
        return False

    def _read(self, file):
        if file not in self.texts:
            try:
                with open(file, encoding="utf-8", errors="replace", newline="") as f:
                    self.texts[file] = f.read()
            except OSError:
                self.texts[file] = ""
        return self.texts[file]

    def _text(self, file, line):
        lines = self._read(file).removeprefix("\ufeff").split("\n")
        return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def package_of(file):
    """Package name of a dependency file, or None when it is simply a file elsewhere."""
    parts = file.split(os.sep)
    lower = [p.lower() for p in parts]
    for folder in ("node_modules", "site-packages", "dist-packages"):
        if folder in lower:
            rest = parts[len(lower) - lower[::-1].index(folder):]
            return "/".join(rest[:2]) if rest[0].startswith("@") else os.path.splitext(rest[0])[0]
    return None
