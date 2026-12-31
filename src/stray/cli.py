import argparse
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import time
from collections import Counter
from importlib.metadata import version

if sys.platform != "win32":
    sys.exit("Stray only works on Windows")   # before stray.win, which cannot be imported elsewhere

from stray import cleanup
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


HELP = """Stray finds what your commands leave behind on this PC, and the line of code that did it.

  stray npm test       Run a command. See which temp files and programs it
                       left behind, which line made each one, and how to fix it.
  stray clean          Clear out old temp files. Shows them and asks first.
  stray explain        Which lines of this project likely made what is already
                       in your temp folder. Only looks, changes nothing.

Before a command you can put:
  --copy               copy the fixes, ready to paste to an AI coding assistant
  --clean              delete what the command left in its temp folder
  --strict             fail (exit 97) when something was left, for CI
  --json FILE          write the full report to a file

"stray clean --help" shows the options of clean. If a command has the same name as
one of Stray's own, write: stray run -- COMMAND"""


def split_command(argv):
    """Stray's own words, and the command: what comes after -- or starts at the first word that is not an option."""
    at = 1
    while at < len(argv) and argv[at].startswith("-") and argv[at] != "--":
        at += 2 if argv[at] == "--json" else 1
    rest = argv[at:]
    return argv[:at], rest[1:] if rest[:1] == ["--"] else rest


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace", **({} if stream.isatty() else {"encoding": "utf-8"}))
    argv, command = sys.argv[1:], None
    if not argv or argv[0] in ("-h", "--help", "help"):
        return print(HELP)
    if argv[0] in ("-V", "--version"):
        return print("stray " + version("strays"))
    if argv[0] not in ("run", "explain", "clean"):
        argv.insert(0, "run")
    if argv[0] == "run":
        argv, command = split_command(argv)
    elif "--" in argv:
        at = argv.index("--")
        argv, command = argv[:at], argv[at + 1:]
    parser = argparse.ArgumentParser(
        prog="stray", allow_abbrev=False,
        description="Run a command and see which temp files and background processes it left behind, and which line made them.")
    sub = parser.add_subparsers(dest="action", required=True)
    run_p = sub.add_parser("run", allow_abbrev=False, usage="stray [run] [--copy] [--clean] [--strict] [--json FILE] [--] COMMAND [ARGS...]",
                           help="run a command and report what it leaves behind")
    run_p.add_argument("--strict", action="store_true", help="exit 97 when the command succeeds but leaves something behind")
    run_p.add_argument("--json", metavar="FILE", help="also write the report to FILE as JSON")
    run_p.add_argument("--clean", action="store_true", help="delete this run's temp folder after reporting")
    run_p.add_argument("--copy", action="store_true", help="copy the fixes to the clipboard, ready to paste to an AI coding assistant")
    explain_p = sub.add_parser("explain", allow_abbrev=False,
                               help="find lines in a project that likely made what is already in your temp folder (read-only)")
    explain_p.add_argument("project", nargs="?", default=".", metavar="PROJECT_DIR")
    explain_p.add_argument("--json", metavar="FILE", help="also write the result to FILE as JSON")
    clean_p = sub.add_parser("clean", allow_abbrev=False, help="delete what nobody has touched in your temp folder for days (asks first)")
    clean_p.add_argument("--days", type=int, default=7, metavar="N", help="only what was not touched for N days (default 7)")
    clean_p.add_argument("--yes", action="store_true", help="delete without asking")
    clean_p.add_argument("--json", metavar="FILE", help="also write every name to FILE as JSON")
    options = parser.parse_args(argv)
    if options.json:
        options.json = os.path.abspath(options.json)
        if os.path.isdir(options.json) or not os.path.isdir(os.path.dirname(options.json)):
            parser.error(f"cannot write {options.json}")
    if options.action != "run" and command is not None:
        parser.error(f"{options.action} does not run a command")
    if options.action == "explain":
        code = run_explain(options, explain_p)
    elif options.action == "clean":
        code = run_clean(options, clean_p)
    else:
        if not command:
            run_p.error("add the command to run, for example: stray npm test")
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
        if options.copy and left:
            say("  copied the fixes. Paste them to your AI coding assistant." if copy(fix_prompt(report))
                else "  could not copy the fixes to the clipboard")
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


def stop_for(source):
    """How to stop a process that was left running, or None when no line of the project started it."""
    if not source or source["via"]:
        return None
    call = "process.terminate()" if source["file"].lower().endswith((".py", ".pyw")) else "child.kill()"
    return f"stop it when done, for example {call}"


def fix_prompt(report):
    """The report as a task for a coding agent. Command lines of processes stay out: they can hold secrets."""
    cwd, texts = report["cwd"], {}
    for item in report["leftovers"]:
        if item["source"]:
            texts.setdefault((item["source"]["file"], item["source"]["line"]), item["source"]["text"])
    again = subprocess.list2cmdline(report["command"])
    out = [f"In {slashes(cwd)}, this command leaves things behind on the PC each time it runs: {again}", "",
           "Fix each one where it is made, so it is cleaned up even when a test fails. Do not change what the code does otherwise.", ""]
    for g in report["groups"]:
        out.append(f"- {place({**g, 'via': None}, cwd)} leaves {many(g['count'], 'item')} in the temp folder, like {clean(g['examples'][0])}")
        if texts[g["file"], g["line"]]:
            out.append(f"  code: {shorten(texts[g['file'], g['line']], 160)}")
        if g["callers"]:
            out.append("  called from " + ", ".join(f"{shown(c['file'], cwd)}:{c['line']}" for c in g["callers"][:8]))
        out.append(f"  idea: {clean(g['fix'])}")
    for p in report["survivors"]:
        out.append(f"- {clean(p['name'])} is still running" + (f", started at {place(p['source'], cwd)}" if p["source"] else ""))
        if stop_for(p["source"]):
            out.append(f"  idea: {stop_for(p['source'])}")
    unknown = [clean(i["name"]) for i in report["leftovers"] if not i["source"]]
    if unknown:
        out.append(f"- {many(len(unknown), 'item')} in the temp folder from an unknown line: {', '.join(unknown[:5])}")
    if any(g["confidence"] != "exact" for g in report["groups"]):
        out += ["", "A line marked (approximate) is a lead, not a fact. Check it first."]
    return "\n".join([*out, "", f"To check: stray run --strict -- {again}", "It ends with exit code 0 when nothing is left behind.", ""])


def copy(text):
    try:
        clip = os.path.join(os.environ["SystemRoot"], "System32", "clip.exe")
        return subprocess.run([clip], input=text.replace("\n", "\r\n").encode("utf-16-le"), capture_output=True, timeout=10).returncode == 0
    except (OSError, KeyError, subprocess.TimeoutExpired):
        return False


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
    red, green, yellow, blue, dim = ((lambda t, code=code: f"\x1b[{code}m{t}\x1b[0m") if colour else str
                                     for code in ("1;91", "1;92", "33", "1;94", "2"))
    cwd, leftovers, survivors = report["cwd"], report["leftovers"], report["survivors"]
    counts = report["processes"]
    if not leftovers and not survivors:
        extra = f", {many(len(report['caches']), 'known cache')}: {note}" if report["caches"] else f" ({note})" if note else ""
        say(green("stray: nothing left behind") + extra + ("" if watching else ". Background processes could not be checked."))
        return
    parts = []
    if leftovers:
        lines = len(report["groups"])
        parts.append(f"{many(len(leftovers), 'thing')} left behind" + (f", from {many(lines, 'line')} of code" if lines else ""))
    if survivors:
        parts.append(f"{many(len(survivors), 'program')} still running")
    say(red("stray: " + "; ".join(parts)))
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
        say("  " + "   ".join(x for x in (blue(place(source, cwd)), many(g["count"], what),
                                          size_text(sum(i["bytes"] for i in items)), examples) if x))
        if source["text"]:
            say("      " + shorten(source["text"], 160))
        if g["callers"]:
            more = len(g["callers"]) - 8
            say("      called from " + ", ".join(
                f"{shown(c['file'], cwd)}:{c['line']}" + (f" ({c['count']} of {g['count']})" if c["count"] < g["count"] else "")
                for c in g["callers"][:8]) + (f" and {many(more, 'more line')}" if more > 0 else ""))
        say(yellow(f"      fix: {clean(g['fix'])}"))
    unknown = [clean(i["name"]) for i in leftovers if not i["source"]]
    if unknown:
        say(f"  not traced: {len(unknown)} ({', '.join(unknown[:5])}{', ...' if len(unknown) > 5 else ''})")
    for p in survivors:
        ports = ", ".join(f"port {n}" for n in p["ports"])
        start = "started at " + blue(place(p["source"], cwd)) if p["source"] else shorten(p["command_line"], 120)
        say("  still running: " + ", ".join(x for x in (f"{clean(p['name'])} pid {p['pid']}", ports, start) if x))
        if stop_for(p["source"]):
            say(yellow(f"      fix: {stop_for(p['source'])}"))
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


# ---- clean ----

def run_clean(options, parser):
    if options.days < 1:
        parser.error("--days has to be 1 or more")
    temp = os.path.realpath(os.environ.get("TEMP") or os.environ.get("TMP") or os.path.expanduser(r"~\AppData\Local\Temp"))
    if not cleanup.is_temp(temp):
        parser.error(f"{slashes(temp)} does not look like a temp folder, so nothing in it is deleted")
    before = time.time() - options.days * 86400
    if sys.stderr and sys.stderr.isatty():
        say("Looking through your temp folder...")
    old, skipped = cleanup.plan(long(temp), before)
    kept = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "stray")
    runs = cleanup.plan(long(os.path.realpath(kept)), before, cleanup.is_run_dir)[0] if os.path.isdir(kept) else []
    days, everything = many(options.days, "day"), old + runs
    size = sum(i["bytes"] for i in everything)
    print(f"stray: {many(len(old), 'thing')} in {slashes(temp)} not touched for {days}" + (f", {size_text(size)}" if size_text(size) else ""))
    groups = {}
    for item in old:
        groups.setdefault(explaining.cluster(item["name"]), []).append(item)
    other = groups.pop(None, [])
    other += [i for items in groups.values() if len(items) == 1 for i in items]
    ranked = sorted(((p, items) for p, items in groups.items() if len(items) > 1), key=lambda g: (-sum(i["bytes"] for i in g[1]), -len(g[1]), g[0]))
    rows = [(items, clean(prefix) + "*") for prefix, items in ranked[:10]]
    other += [i for _, items in ranked[10:] for i in items]
    if other:
        other.sort(key=lambda i: (-i["bytes"], i["name"]))
        rows.append((other, "other names, like " + ", ".join(shorten(i["name"], 30) for i in other[:3])))
    if runs:
        rows.append((runs, "kept by Stray from earlier runs"))
    for items, name in rows:
        print(f"  {len(items):>6}  {size_text(sum(i['bytes'] for i in items)) or '< 1 MB':>8}  {name}")
    alone = [text for text in (f"{skipped['newer']} used in the last {days}" if skipped["newer"] else "",
                               many(skipped["link"], "link") if skipped["link"] else "",
                               f"{skipped['unreadable']} that could not be read" if skipped["unreadable"] else "") if text]
    if alone:
        print("  left alone: " + ", ".join(alone))
    result = {"schema": 1, "temp_dir": temp, "days": options.days, "skipped": skipped, "deleted": False,
              "old": [{"name": i["name"], "bytes": i["bytes"], "newest": int(i["newest"])} for i in everything]}
    if everything and confirmed(options, len(everything)):
        result["deleted"] = True
        still, freed = Counter(), 0
        for item, row in zip(everything, result["old"]):
            row["kept"] = why = cleanup.remove(item, before)
            still[why] += 1
            freed += 0 if why else item["bytes"]
        print(f"stray: deleted {many(still.pop(None, 0), 'thing')}" + (f", {size_text(freed)}" if size_text(freed) else "")
              + "".join(f". {n} {why}, left alone" for why, n in still.items() if why != "gone"))
    if options.json:
        write_json(options.json, result)
    return 0


def confirmed(options, count):
    if options.yes:
        return True
    if not (sys.stdin and sys.stdin.isatty()):
        print("  Nothing was deleted. Add --yes to delete them.")
        return False
    try:
        yes = input(f"Delete {'it' if count == 1 else f'all {count}'}? This cannot be undone. [y/N] ").strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        yes = False
    if not yes:
        print("Nothing was deleted.")
    return yes
