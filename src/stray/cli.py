import argparse
import json
import os
import re
import secrets
import signal
import stat
import sys
import time
from collections import Counter

if sys.platform != "win32":
    sys.exit("Stray only works on Windows")   # before stray.win, which cannot be imported elsewhere

from stray import explain as explaining
from stray import win
from stray.trace import Trace, is_under

HERE = os.path.dirname(os.path.abspath(__file__))
LEFT = 97
STARTERS = {".ps1": "powershell -File", ".py": "python", ".js": "node", ".mjs": "node", ".cjs": "node", ".ts": "node", ".sh": "bash"}

# Folders that tools keep in temp on purpose, to reuse them next time: name, reason, and what at
# least one entry in it has to look like. An empty folder is matched as "": pytest leaves one.
CACHES = (
    (r"pytest-of-.+", "pytest keeps the tmp_path folders of its last 3 runs here", r"(pytest-.+)?"),
    (r"node-compile-cache", "Node's compile cache", r"v\d+\..+"),
    (r"v8-compile-cache(-.+)?", "compile cache of the v8-compile-cache package", r"x64|arm64|ia32"),
    (r"jest", "Jest's transform cache", r"(jest-transform-cache|haste-map|perf-cache)-.+"),
    (r"tsx-(cache-)?" + re.escape(os.environ.get("USERNAME") or "?"), "tsx's transform cache", None),
    (r"jiti", "jiti's transform cache", r".+\.[cm]?js"),
    (r"playwright-transform-cache(-.+)?", "Playwright's transform cache", r"[0-9a-f]{2}"),
)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace", **({} if stream.isatty() else {"encoding": "utf-8"}))
    argv, command = sys.argv[1:], None
    if "--" in argv:
        at = argv.index("--")
        argv, command = argv[:at], argv[at + 1:]
    parser = argparse.ArgumentParser(
        prog="stray", allow_abbrev=False,
        description="Run a command and see which temp files and background processes it left behind, and which line made them.")
    sub = parser.add_subparsers(dest="action", required=True)
    run_p = sub.add_parser("run", allow_abbrev=False, usage="stray run [--strict] [--json FILE] [--clean] -- COMMAND [ARGS...]",
                           help="run a command and report what it leaves behind")
    run_p.add_argument("--strict", action="store_true", help="exit 97 when the command succeeds but leaves something behind")
    run_p.add_argument("--json", metavar="FILE", help="also write the report to FILE as JSON")
    run_p.add_argument("--clean", action="store_true", help="delete this run's temp folder after reporting")
    explain_p = sub.add_parser("explain", allow_abbrev=False,
                               help="find lines in a project that likely made what is already in your temp folder (read-only)")
    explain_p.add_argument("project", nargs="?", default=".", metavar="PROJECT_DIR")
    explain_p.add_argument("--json", metavar="FILE", help="also write the result to FILE as JSON")
    options = parser.parse_args(argv)
    if options.json:
        options.json = os.path.abspath(options.json)
        if os.path.isdir(options.json) or not os.path.isdir(os.path.dirname(options.json)):
            parser.error(f"cannot write {options.json}")
    if options.action == "explain":
        if command is not None:
            explain_p.error("explain does not run a command")
        code = run_explain(options, explain_p)
    else:
        if not command:
            run_p.error("put -- and then the command, for example: stray run -- npm test")
        code = run(options, command)
    sys.stdout.flush()
    # Windows codes are unsigned 32-bit; sys.exit only takes the signed form.
    sys.exit(code - 2**32 if code >= 2**31 else code)


# ---- run ----

def say(text=""):
    try:
        print(text, file=sys.stderr, flush=True)
    except OSError:
        pass  # nobody is reading


def run(options, command):
    program = win.find_command(command[0])
    if not program:
        name = clean(command[0])
        if os.path.isfile(command[0]):
            starter = STARTERS.get(os.path.splitext(command[0])[1].lower())
            say(f"stray: Windows cannot start {name} by itself" + (f", try: {starter} {name}" if starter else ""))
        else:
            say(f"stray: command not found: {name}")
        return 127
    try:
        program, line = win.command_line(program, command[1:], command[0])
    except ValueError as e:
        say(f"stray: {e}")
        return 2
    cwd = os.getcwd()
    try:
        run_dir, made = make_run_dir()
    except OSError as e:
        say(f"stray: could not make its folder, so the command was not run: {clean(str(e))}")
        return 2
    temp = os.path.join(run_dir, "t")
    # Ctrl+C reaches the command directly. Stray stays to report.
    signal.signal(signal.SIGINT, lambda *_: None)
    signal.signal(signal.SIGBREAK, lambda *_: None)
    begin = time.monotonic()
    try:
        set_env(run_dir, temp, command)
        job = win.Job(program, line)
    except OSError as e:
        gone = remove_run_dir(run_dir, made, False)
        say(f"stray: could not start {clean(command[0])}: {e}" + ("" if gone else f" (kept {slashes(run_dir)}, which is not empty)"))
        return 127
    code = job.child.wait()
    duration = time.monotonic() - begin
    left = True
    try:
        report = build_report(job, run_dir, made, cwd)
        report = {"schema": 1, "command": command, "cwd": cwd, "exit_code": code, "duration_s": round(duration, 3), **report}
        left = bool(report["leftovers"] or report["survivors"])
        note = finish_run_dir(report, run_dir, made, options.clean, job.watching)
        report["temp_kept"] = os.path.lexists(report["temp_dir"])
        print_report(report, job.watching, note)
        if options.json:
            write_json(options.json, report)
    except Exception as e:  # the command's own result matters more than the report
        say(f"stray: the report failed ({type(e).__name__}: {clean(str(e))}). Its folder was {slashes(run_dir)}")
    return LEFT if options.strict and code == 0 and left else code


def make_run_dir():
    """Returns the new folder, and the lstat result of it and of the two in it, to know them again."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    base = os.path.join(base, "stray")
    os.makedirs(base, exist_ok=True)
    base = os.path.realpath(base)
    while True:
        run_dir = os.path.join(base, secrets.token_hex(3))
        try:
            os.mkdir(run_dir)
        except FileExistsError:
            continue
        inside = [os.path.join(run_dir, name) for name in ("t", "log")]
        for folder in inside:
            os.mkdir(folder)
        return run_dir, {folder: os.lstat(folder) for folder in (run_dir, *inside)}


def set_env(run_dir, temp, command):
    """Set the variables in this process, for the command to inherit.

    Handing over a copy of os.environ would change the names of all the others to upper case.
    """
    env = os.environ
    env.update(TEMP=temp, TMP=temp, TMPDIR=temp, STRAY_DIR=run_dir)
    preload = '--require "%s"' % slashes(os.path.join(HERE, "preload.cjs"))
    # Node's permission model would refuse to load the hook, and the program would not start.
    limited = re.search(r"(?<![\w-])--(experimental-)?permission(?![\w-])", " ".join([*command, env.get("NODE_OPTIONS", "")]))
    if not limited and preload not in env.get("NODE_OPTIONS", ""):
        env["NODE_OPTIONS"] = f"{preload} {env.get('NODE_OPTIONS', '')}".strip()
    hook = os.path.join(HERE, "pyhook")
    env["PYTHONPATH"] = os.pathsep.join(p for p in (hook, env.get("PYTHONPATH")) if p)


def build_report(job, run_dir, made, cwd):
    deadline = time.monotonic() + 1
    while (alive := job.alive()) and time.monotonic() < deadline:
        time.sleep(0.05)
    for folder in made:
        if not is_same(folder, made[folder]) and (folder == run_dir or os.path.lexists(folder)):
            raise RuntimeError(f"the command moved or replaced {slashes(folder)}, so it was not checked and not deleted")
    temp = os.path.join(run_dir, "t")
    trace = Trace(run_dir, cwd)
    leftovers, caches = [], []
    for entry in scan(long(temp)):  # the long form also reaches names that end in a dot or a space
        kind = "link" if is_link(entry) else "dir" if entry.is_dir(follow_symlinks=False) else "file"
        why = next((why for name, why, holds in CACHES if kind == "dir" and re.fullmatch(name, entry.name, re.I)
                    and (not holds or any(re.fullmatch(holds, name, re.I) for name in [e.name for e in scan(entry.path)] or [""]))), None)
        if why:
            caches.append({"name": entry.name, "why": why})
            continue
        try:
            source = trace.entry_source(entry.name, os.lstat(entry.path))
        except FileNotFoundError:
            continue  # deleted a moment ago
        leftovers.append({"name": entry.name, "path": os.path.join(temp, entry.name), "kind": kind, "bytes": size_of(entry.path), "source": source})
    ports = win.listening_ports() if alive else {}
    survivors = [{"pid": p["pid"], "name": p["name"], "command_line": p["command_line"], "ports": ports.get(p["pid"], []),
                  "source": trace.process_source(p, alive)} for p in alive]
    started = job.started()
    return {"temp_dir": temp, "temp_kept": True, "processes": {"started": started, "traced": min(trace.traced, started)},
            "leftovers": leftovers, "survivors": survivors, "caches": caches, "groups": group(leftovers)}


def group(leftovers):
    groups = {}
    for item in leftovers:
        if item["source"]:
            groups.setdefault((item["source"]["file"], item["source"]["line"]), []).append(item)
    rows = []
    for (file, line), items in sorted(groups.items(), key=lambda g: (-len(g[1]), -sum(i["bytes"] for i in g[1]), g[0])):
        sources = [i["source"] for i in items]
        worst = next((s for s in sources if s["confidence"] != "exact"), sources[0])
        # Every place that led here, so fixing one call of a shared helper does not look like the end.
        callers = Counter((c["file"], c["line"]) for s in sources for c in s["callers"])
        rows.append({"file": file, "line": line, "confidence": worst["confidence"], "api": worst["api"], "count": len(items),
                     "examples": [i["name"] for i in items[:3]], "fix": fix_for(worst, items[0]["kind"]),
                     "callers": [{"file": f, "line": n, "count": count} for (f, n), count in sorted(callers.items(), key=lambda c: (-c[1], c[0]))]})
    return rows


def fix_for(source, kind):
    if source["via"]:
        return f"{source['via']} made it: look for its close, dispose or cleanup call, or an option for its temp folder"
    test = re.search(r"(^|[._-])(test|spec)s?([._-]|$)|__tests__", os.path.basename(source["file"]), re.I)
    # Only a variable that holds the path itself, not a handle or a helper function.
    name = re.match(r"(?:export\s+)?(?:const|let|var)?\s*([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:await\s+)?(?:[\w$]+\.)*mkdtemp(?:Sync)?\(",
                    source["text"])
    if source["file"].lower().endswith((".py", ".pyw")):
        if source["api"] == "TemporaryDirectory":
            return "use it in a with block, so it is deleted at the end"
        if test:
            return "use pytest's tmp_path instead, or delete it when the test ends"
        if kind == "dir":
            return "use with tempfile.TemporaryDirectory() as path: so it is deleted at the end"
        return "delete it in a finally block, for example os.unlink(path)"
    call = "rmSync(%s, { recursive: true, force: true })" % (name[1] if name else "path")
    if test:
        return f"delete it when the test ends, for example afterEach(() => {call})"
    return f"delete it when done, for example try {{ ... }} finally {{ {call} }}"


# ---- files ----

def is_link(entry):
    return entry.is_symlink() or entry.is_junction()


def scan(folder):
    """What is in a folder. Nothing if it is gone, but an error if it cannot be read."""
    try:
        with os.scandir(folder) as entries:
            return sorted(entries, key=lambda e: e.name)
    except FileNotFoundError:
        return []


def size_of(path):
    """Bytes in a file or folder, never following links."""
    try:
        info = os.lstat(path)
        if os.path.isjunction(path) or not stat.S_ISDIR(info.st_mode):
            return info.st_size if stat.S_ISREG(info.st_mode) else 0
    except OSError:
        return 0
    total, folders = 0, [long(path)]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if is_link(entry):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                    else:
                        total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            pass
    return total


def long(path):
    """Form of a path without the 260 character limit."""
    return path if path.startswith("\\\\") else "\\\\?\\" + os.path.abspath(path)


def is_same(path, made):
    """Whether this path still leads to the folder that Stray made, whose lstat result was made."""
    try:
        return os.path.samestat(os.lstat(path), made)
    except OSError:
        return False


def is_trace(name):
    return bool(re.fullmatch(r"n\d+\.jsonl|p\d+\.log", name))


def remove_run_dir(run_dir, made, clean_up):
    """Delete the folders made by make_run_dir. True when they are gone.

    Without clean_up the temp folder has to be empty: a file that came just now stops it. So does
    anything unknown next to the temp folder.
    """
    steps = {"t": lambda name: clean_up, "log": is_trace, "": lambda name: False}
    try:
        for name, wanted in steps.items():
            path = os.path.join(run_dir, name).rstrip("\\")
            if os.path.lexists(path):
                win.delete(long(path), made[path], wanted)
    except (OSError, RecursionError):
        pass
    return not os.path.lexists(run_dir)


def finish_run_dir(report, run_dir, made, clean_up, watching):
    """Remove the folder when allowed. Returns the closing line of the report."""
    where = slashes(report["temp_dir"])
    empty = not (report["leftovers"] or report["caches"] or scan(report["temp_dir"]))
    if report["survivors"]:
        # They still have it as their temp folder.
        if clean_up:
            return f"not deleted, because processes are still running: {where}"
        return f"kept for the processes still running: {where}" if empty else f"kept in {where}"
    if not watching:
        return f"kept, because a process may still be using it: {where}"
    if ({e.name for e in scan(run_dir)} - {"t", "log"}
            or not all(is_trace(e.name) for e in scan(os.path.join(run_dir, "log")))):
        return f"not deleted, because the command also wrote next to its temp folder, in {slashes(run_dir)}"
    if empty or clean_up:
        if not remove_run_dir(run_dir, made, clean_up):
            return f"could not delete everything in {slashes(run_dir)}"
        return None if empty else "deleted this run's temp folder"
    return f"kept in {where} (use --clean to delete them)"


def write_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    except OSError as e:
        say(f"stray: could not write {path}: {e}")


# ---- text ----

def clean(text):
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "?", text.replace("\t", " "))


def slashes(path):
    return clean(path.replace("\\", "/"))


def shown(path, cwd):
    return slashes(os.path.relpath(path, cwd) if is_under(path, os.path.realpath(cwd)) else path)


def shorten(text, limit):
    text = clean(text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def many(n, one, more=None):
    return f"{n} {one if n == 1 else more or one + 's'}"


def size_text(n):
    return "" if n < 1e6 else f"{n / 1e6:.0f} MB" if n < 1e9 else f"{n / 1e9:.1f} GB"


def place(source, cwd):
    text = f"{shown(source['file'], cwd)}:{source['line']}"
    if source["confidence"] != "exact":
        text += " (approximate)"
    if source["via"]:
        text += f" (through {clean(source['via'])})"
    return text


def print_report(report, watching, note):
    colour = win.enable_colour(sys.stderr)
    bold = (lambda t: f"\x1b[1m{t}\x1b[0m") if colour else str
    dim = (lambda t: f"\x1b[2m{t}\x1b[0m") if colour else str
    cwd, leftovers, survivors = report["cwd"], report["leftovers"], report["survivors"]
    counts = report["processes"]
    if not leftovers and not survivors:
        extra = f", {many(len(report['caches']), 'known cache')}: {note}" if report["caches"] else f" ({note})" if note else ""
        say(f"stray: nothing left behind{extra}" + ("" if watching else ". Background processes could not be checked."))
        return
    parts = []
    if leftovers:
        lines = len(report["groups"])
        parts.append(f"{len(leftovers)} left behind" + (f", from {many(lines, 'line')}" if lines else ""))
    if survivors:
        parts.append(f"{len(survivors)} still running")
    say(bold("stray: " + "; ".join(parts)))
    by_line = {}
    for item in leftovers:
        if item["source"]:
            by_line.setdefault((item["source"]["file"], item["source"]["line"]), []).append(item)
    for g in report["groups"]:
        items = by_line[g["file"], g["line"]]
        source = next((i["source"] for i in items if i["source"]["confidence"] != "exact"), items[0]["source"])
        kinds = {i["kind"] for i in items}
        what = {"dir": "folder", "file": "file", "link": "link"}[kinds.pop()] if len(kinds) == 1 else "item"
        examples = ", ".join(clean(n) for n in g["examples"]) + (", ..." if g["count"] > 3 else "")
        say("  " + "   ".join(x for x in (bold(place(source, cwd)), many(g["count"], what),
                                          size_text(sum(i["bytes"] for i in items)), examples) if x))
        if source["text"]:
            say("      " + dim(shorten(source["text"], 160)))
        if g["callers"]:
            more = len(g["callers"]) - 8
            say("      called from " + ", ".join(
                f"{shown(c['file'], cwd)}:{c['line']}" + (f" ({c['count']} of {g['count']})" if c["count"] < g["count"] else "")
                for c in g["callers"][:8]) + (f" and {many(more, 'more line')}" if more > 0 else ""))
        say(f"      fix: {clean(g['fix'])}")
    unknown = [clean(i["name"]) for i in leftovers if not i["source"]]
    if unknown:
        say(f"  not traced: {len(unknown)} ({', '.join(unknown[:5])}{', ...' if len(unknown) > 5 else ''})")
    for p in survivors:
        ports = ", ".join(f"port {n}" for n in p["ports"])
        start = f"started at {place(p['source'], cwd)}" if p["source"] else shorten(p["command_line"], 120)
        say("  still running: " + ", ".join(x for x in (f"{clean(p['name'])} pid {p['pid']}", ports, start) if x))
    if report["caches"]:
        say("  known caches, not counted: " + ", ".join(clean(c["name"]) for c in report["caches"]))
    if not watching:
        say("  Background processes could not be checked.")
    say(dim(f"  traced {counts['traced']} of {many(counts['started'], 'process', 'processes')}. "
            "Files written outside the temp folder are not seen."))
    if note:
        say(f"  {note}")


# ---- explain ----

def run_explain(options, parser):
    project = os.path.realpath(options.project)
    if not os.path.isdir(project):
        parser.error(f"not a folder: {options.project}")
    temp = os.path.realpath(os.environ.get("TEMP") or os.environ.get("TMP") or r"~\AppData\Local\Temp")
    if not os.path.isdir(temp):
        parser.error(f"no temp folder at {temp}")
    result, total, hits = explaining.explain(project, temp, size_of)
    matches = result["matches"]
    print(f"stray: {hits} of {many(total, 'entry', 'entries')} in {slashes(temp)} likely came from this project")
    for m in matches:
        print(f"  {shown(m['file'], project)}:{m['line']}   " + "   ".join(
            x for x in (many(m["count"], "entry", "entries"), size_text(m["bytes"]), f"named {clean(m['prefix'])}*") if x))
    if matches:
        print("  Likely, not certain: another project could use the same names. Nothing was deleted.")
    if result["unmatched"]:
        print("  biggest groups with no matching line here:")
        for u in result["unmatched"]:
            print(f"    {u['count']:>6}  {clean(u['prefix'])}*")
    if options.json:
        write_json(options.json, result)
    return 0
