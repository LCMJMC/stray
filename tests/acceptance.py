#!/usr/bin/env python3
"""Stray acceptance test. One command:

    python tests/acceptance.py

Builds the package into a private venv, installs vitest and pytest for the tests only,
copies the fixtures to tests/.work/, checks that they really leak what the manifest
says, then runs them under `stray run` and prints one table. Exit 1 if any bar is missed.

Options: --validate-only (no stray), --only TEXT (case ids containing TEXT),
--phase NAME (only that phase), -v (print every failure). STRAY_CMD=path\\to\\stray.exe tests an existing install.
"""
import argparse
import ctypes
import hashlib
import json
import os
import random
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
WORK = TESTS / ".work"
PROJ = WORK / "proj"
LAD = WORK / "local app"          # stands in for %LOCALAPPDATA% (the space is deliberate)
OUT = WORK / "out"
TOOL = WORK / "tool env"          # stray's own venv (space: NODE_OPTIONS must quote the preload)
TVENV = WORK / "test venv"        # pytest lives here

sys.path.insert(0, str(TESTS / "fixtures"))
import manifest  # noqa: E402

REAL_TEMP = Path(os.environ.get("TEMP") or tempfile.gettempdir())
# names any program may leave in temp by design
CACHES = re.compile(r"pytest-of-.*|node-compile-cache")

results = {}   # bar name -> [passed, total, [failure text]]
TOOLS = {}


def bar(name, ok, detail="", need=1.0):
    r = results.setdefault(name, [0, 0, [], need])
    r[1] += 1
    if ok:
        r[0] += 1
    else:
        r[2].append(detail)
    return ok


# ---------------------------------------------------------------- setup

def rmtree(path):
    """Delete a folder of our own. shutil.rmtree does not follow junctions."""
    def retry(func, p, exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    if os.path.lexists(path):
        shutil.rmtree(path, onexc=retry)


def sh(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", **kw)
    if r.returncode:
        sys.exit(f"setup failed: {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")


def venv_python(venv):
    return venv / "Scripts" / "python.exe"


def setup(need_stray):
    py = Path(sys._base_executable).resolve()
    node, npm, uv = shutil.which("node"), shutil.which("npm"), shutil.which("uv")
    if not (node and npm and uv):
        sys.exit("setup failed: node, npm and uv must be on PATH")
    WORK.mkdir(exist_ok=True)
    if not (TESTS / "node_modules" / "vitest").is_dir():
        sh(npm, "install", "--no-audit", "--no-fund", cwd=TESTS)
    if not venv_python(TVENV).exists():
        sh(uv, "venv", "--python", py, TVENV)
    if not (TVENV / "Lib" / "site-packages" / "pytest").is_dir():
        sh(uv, "pip", "install", "--python", venv_python(TVENV), "pytest")

    stray = os.environ.get("STRAY_CMD")
    if need_stray and not stray:
        if not venv_python(TOOL).exists():
            sh(uv, "venv", "--python", py, TOOL)
        sh(uv, "pip", "install", "--python", venv_python(TOOL), "--no-cache", "--reinstall-package", "strays", REPO)
        stray = str(TOOL / "Scripts" / "stray.exe")

    py314 = py.parent.parent / "Python314" / "python.exe"
    TOOLS.update({
        "py": str(py), "vpy": str(venv_python(TVENV)), "node": node, "npm": "npm", "uv": uv,
        "py314": str(py314) if py314.exists() else None,
        "vitest": str(TESTS / "node_modules" / "vitest" / "vitest.mjs"),
        "npm_cli": str(Path(npm).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"),
        "stray": stray,
    })

    for d in (PROJ, LAD, OUT):
        rmtree(d)
    shutil.copytree(TESTS / "fixtures", PROJ, ignore=shutil.ignore_patterns("__pycache__", "fake_deps", "pydep"))
    shutil.copytree(TESTS / "fixtures" / "fake_deps", PROJ / "node_modules")
    shutil.copytree(TESTS / "fixtures" / "pydep", PROJ / "py" / "site-packages")
    (PROJ / "package.json").write_text('{"name": "sfx-proj", "private": true}\n')
    (PROJ / "pytest.ini").write_text("[pytest]\n")
    bin_dir = PROJ / "npm" / "node_modules" / ".bin"
    bin_dir.mkdir(parents=True)
    # the shim npm itself writes for a package bin
    (bin_dir / "argdump.cmd").write_bytes(
        b'@ECHO off\r\nGOTO start\r\n:find_dp0\r\nSET dp0=%~dp0\r\nEXIT /b\r\n:start\r\nSETLOCAL\r\nCALL :find_dp0\r\n\r\n'
        b'IF EXIST "%dp0%\\node.exe" (\r\n  SET "_prog=%dp0%\\node.exe"\r\n) ELSE (\r\n  SET "_prog=node"\r\n'
        b'  SET PATHEXT=%PATHEXT:;.JS;=;%\r\n)\r\n\r\n'
        b'endLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & "%_prog%"  "%dp0%\\..\\..\\argdump.cjs" %*\r\n')
    (PROJ / "npm" / "plain.cmd").write_bytes(b'@echo off\r\nnode "%~dp0argdump.cjs" %*\r\n')
    OUT.mkdir()
    LAD.mkdir()


def base_env(**extra):
    env = dict(os.environ)
    for k in list(env):
        if k.upper() in ("NODE_OPTIONS", "PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING", "PYTHONHOME",
                         "FORCE_COLOR", "NO_COLOR", "VIRTUAL_ENV", "NODE_TEST_CONTEXT", "LOCALAPPDATA"):
            del env[k]
    env["LOCALAPPDATA"] = str(LAD)
    env["npm_config_update_notifier"] = "false"
    env.update(extra)
    return env


def fill(cmd):
    out = []
    for c in cmd:
        m = re.fullmatch(r"\{(\w+)\}", c)
        if m:
            c = TOOLS[m.group(1)]
            if c is None:
                return None
        out.append(c)
    return out


_n = [0]


def run(args, cwd=PROJ, env=None, stdin=b"", timeout=120):
    """Run to completion with stdio on files: a surviving grandchild cannot hold a pipe open."""
    _n[0] += 1
    base = OUT / str(_n[0])
    base.with_suffix(".in").write_bytes(stdin)
    with open(base.with_suffix(".in"), "rb") as i, open(base.with_suffix(".out"), "wb") as o, \
            open(base.with_suffix(".err"), "wb") as e:
        p = subprocess.Popen(args, cwd=cwd, env=env or base_env(), stdin=i, stdout=o, stderr=e)
        try:
            code = p.wait(timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)  # our own tree
            code = "timeout"
    return code, base.with_suffix(".out").read_bytes(), base.with_suffix(".err").read_bytes()


class Run:
    def __init__(self, cmd, cwd=PROJ, flags=(), env=None, stdin=b"", tail=()):
        jpath = OUT / f"report-{_n[0] + 1}.json"
        args = [TOOLS["stray"], "run", *flags, "--json", str(jpath), "--", *cmd, *tail]
        self.code, self.out, self.err = run(args, cwd, env, stdin)
        self.json, self.error = {}, ""
        try:
            self.json = json.loads(jpath.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            self.error = f"no JSON report ({type(e).__name__}); exit {self.code}; stderr: " \
                         f"{self.err[-600:].decode('utf-8', 'replace')!r}"
        self.leftovers = self.json.get("leftovers") or []
        self.survivors = self.json.get("survivors") or []


# ---------------------------------------------------------------- helpers

_lines = {}


def lines(rel):
    if rel not in _lines:
        _lines[rel] = (PROJ / rel).read_text(encoding="utf-8").split("\n")
    return _lines[rel]


def marked(rel, tag, marker):
    pat = re.compile(rf"{tag}:{re.escape(marker)}(?![\w-])")
    hits = [i for i, t in enumerate(lines(rel), 1) if pat.search(t)]
    assert len(hits) == 1, f"{tag}:{marker} found {len(hits)} times in {rel}"
    return hits[0]


def same_file(a, rel):
    try:
        return os.path.samefile(a, PROJ / rel)
    except (OSError, TypeError, ValueError):
        return False


def right_line(src, item):
    return bool(item["file"]) and same_file(src.get("file"), item["file"]) \
        and src.get("line") == marked(item["file"], "LEAK", item["marker"])


def where(src):
    if not src:
        return "null"
    return f"{Path(str(src.get('file'))).name}:{src.get('line')} {src.get('confidence')}"


def check_exact(case_id, what, src, item):
    """The worst bug: a wrong line labelled exact."""
    if src and src.get("confidence") == "exact":
        ok = item is not None and right_line(src, item)
        bar("0 wrong lines labelled exact", ok, f"{case_id} {what}: said {where(src)}")


def names_in(folder):
    try:
        return sorted(e for e in os.listdir(folder) if not CACHES.fullmatch(e))
    except OSError:
        return []


def assign(expected, names):
    """Match leftover names to manifest rows. Returns [(item, [names])], unmatched names."""
    left = list(names)
    got = []
    for item in expected:
        hit = [n for n in left if re.fullmatch(item["name"], n)][: item["n"]]
        for n in hit:
            left.remove(n)
        got.append((item, hit))
    return got, left


# ---------------------------------------------------------------- phases

def validate(cases):
    """Without stray, each program leaks exactly what the manifest says."""
    for c in cases:
        cmd = fill(c["cmd"])
        if cmd is None:
            continue
        private = WORK / "v" / c["id"]
        rmtree(private)
        private.mkdir(parents=True)
        env = base_env(TEMP=str(private), TMP=str(private), TMPDIR=str(private))
        cmd[0] = shutil.which(cmd[0]) or cmd[0]
        code, out, err = run(cmd, PROJ / c["cwd"], env)
        time.sleep(0.3 if c["id"] == "clean-brief-child" else 0)
        found = names_in(private)
        got, extra = assign(c["leftovers"], found)
        ok = code == c["exit"] and not extra and all(len(h) == i["n"] for i, h in got)
        for item in c["leftovers"]:
            if item["file"]:
                marked(item["file"], "LEAK", item["marker"])
            if item["caller"]:
                marked(item["caller_file"], "CALL", item["caller"])
        bar("fixtures leak exactly what the manifest says", ok,
            f"{c['id']}: exit {code} (want {c['exit']}), extra {extra}, "
            f"short {[i['name'] for i, h in got if len(h) != i['n']]} {err[-400:].decode('utf-8', 'replace')!r}")


def leak_cases(cases):
    for c in cases:
        cmd = fill(c["cmd"])
        if cmd is None:
            print(f"  skipped {c['id']}: interpreter not installed")
            continue
        cid = c["id"]
        r = Run(cmd, PROJ / c["cwd"])
        by_name = {x.get("name"): x for x in r.leftovers}
        got, extra = assign(c["leftovers"], list(by_name))
        bar("exit code passthrough", r.code == c["exit"], f"{cid}: exit {r.code}, want {c['exit']}. {r.error}")
        bar("no unexpected leftovers in leak cases", not extra, f"{cid}: {extra}")
        for name in extra:
            check_exact(cid, name, by_name[name].get("source"), None)
        for item, hits in got:
            for i in range(item["n"]):
                name = hits[i] if i < len(hits) else None
                bar("100% of seeded leftovers detected", name is not None,
                    f"{cid}: {item['name']} missing. {r.error}")
                src = by_name[name].get("source") if name else None
                label = f"{cid} {item['marker'] or item['name']}"
                want = f"{item['file']}:{marked(item['file'], 'LEAK', item['marker'])}" if item["file"] else "no file"
                check_exact(cid, label, src, item)
                if item["kind"] == "ordinary":
                    bar(">=95% exact and correct (ordinary leaks)",
                        bool(src) and src.get("confidence") == "exact" and right_line(src, item),
                        f"{label}: want {want}, got {where(src)}", need=0.95)
                if item["kind"] == "via" and name:
                    bar("dependency leaks: project line, via, approximate",
                        bool(src) and right_line(src, item) and src.get("confidence") == "approximate"
                        and bool(src.get("via")), f"{label}: want {want}, got {where(src)} via {src and src.get('via')}")
                if item["kind"] == "untraced" and name:
                    bar("python -S / -I: detected, source null", src is None, f"{label}: got {where(src)}")
                if item["caller"] and name:
                    line = marked(item["caller_file"], "CALL", item["caller"])
                    callers = (src or {}).get("callers") or []
                    bar("shared helper: callers name the call site",
                        any(x.get("line") == line and same_file(x.get("file"), item["caller_file"]) for x in callers),
                        f"{label}: want caller line {line}, got {[x.get('line') for x in callers]}")
                if src and src.get("confidence") == "exact" and item["file"] and right_line(src, item):
                    bar("source.text is the trimmed line on disk",
                        src.get("text") == lines(item["file"])[src["line"] - 1].strip(),
                        f"{label}: {src.get('text')!r}")
        procs = r.json.get("processes") or {}
        if not c["traced"]:
            bar("python -S / -I: not counted as traced", procs.get("traced") == 0 and procs.get("started", 0) >= 1,
                f"{cid}: {procs}")
        else:
            bar("processes: 1 <= traced <= started", 1 <= procs.get("traced", 0) <= procs.get("started", 0),
                f"{cid}: {procs}")
        bar("report never crashes, goes to stderr",
            bool(r.json) and b"Traceback" not in r.err and b"stray:" in r.err and b"stray:" not in r.out,
            f"{cid}: {r.error or r.err[-400:]!r}")
        bar("no colour codes when not a tty", b"\x1b[" not in r.err or cid.startswith("vitest"), f"{cid}")


def clean_cases(cases):
    for c in cases:
        cmd = fill(c["cmd"])
        r = Run(cmd, PROJ / c["cwd"])
        ok = bool(r.json) and r.code == c["exit"] and not r.leftovers and not r.survivors
        bar("0 leftovers on clean controls", ok,
            f"{c['id']}: exit {r.code}, leftovers {[x.get('name') for x in r.leftovers]}, "
            f"survivors {[x.get('command_line') for x in r.survivors]} {r.error}")
        run_dir = Path(r.json["temp_dir"]).parent if r.json.get("temp_dir") else None
        if not r.json.get("caches"):  # a by-design cache left in t is something left: the folder stays
            bar("empty run: per-run folder removed", bool(run_dir) and not run_dir.exists()
                and r.json.get("temp_kept") is False, f"{c['id']}: {run_dir}")
        if c["id"].startswith(("clean-node-", "clean-py-")) and "test" not in c["id"] and not c["exit"]:
            text = r.err.decode("utf-8", "replace").strip()
            bar("clean run prints one short line", len(text.splitlines()) == 1 and len(text) < 200,
                f"{c['id']}: {text[:300]!r}")


def alive(pid):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return code.value == 259


def survivor(label, parent_cmd, marker_file, marker, nonce, flags=(), extra_args=()):
    ready = OUT / f"ready-{nonce}.json"
    r = Run(parent_cmd, flags=flags, tail=[str(ready), nonce, *extra_args])
    info = None
    try:
        info = json.loads(ready.read_text())
        pid, port = info["pid"], info["port"]
        try:
            socket.create_connection(("127.0.0.1", port), 2).close()
            up = alive(pid)
        except OSError:
            up = False
        mine = [s for s in r.survivors if s.get("pid") == pid]
        s = mine[0] if mine else {}
        group = f"survivor ({label}): PID and command line"
        bar(group, bool(mine) and nonce in (s.get("command_line") or ""),
            f"pid {pid}: {r.survivors or r.error}")
        bar(f"survivor ({label}): listening port", port in (s.get("ports") or []), f"port {port}: {s.get('ports')}")
        bar(f"survivor ({label}): still alive afterwards", up, f"pid {pid}")
        bar(f"survivor ({label}): no other survivors", len(r.survivors) == len(mine),
            f"{[x.get('command_line') for x in r.survivors]}")
        src = s.get("source")
        item = L_item(marker_file, marker)
        check_exact(f"survivor-{label}", "spawn", src, item)
        bar(f"survivor ({label}): spawn line found", bool(src) and right_line(src, item),
            f"want {marker_file}:{marked(marker_file, 'LEAK', marker)}, got {where(src)}")
        bar(f"survivor ({label}): visible in the terminal report",
            str(pid).encode() in r.err and str(port).encode() in r.err, f"{r.err[-500:]!r}")
    except (OSError, ValueError, KeyError) as e:
        bar(f"survivor ({label}): PID and command line", False, f"server never came up: {e} {r.err[-400:]!r}")
    finally:
        if info and alive(info["pid"]):
            # stop only the server we started: it must still answer on the port it told us
            try:
                socket.create_connection(("127.0.0.1", info["port"]), 2).close()
                os.kill(info["pid"], 9)
            except OSError:
                pass
    return r


def L_item(file, marker):
    return manifest.L("", file, marker)


def survivors():
    for i in range(10):
        r = survivor("node", [TOOLS["node"], "surv/parent.cjs"], "surv/parent.cjs", "surv-node", f"sfxnonce-n{i}")
        bar("exit code passthrough", r.code == 0, f"survivor run {i}: exit {r.code}")
    for i in range(3):
        survivor("python", [TOOLS["py"], "surv/parent.py"], "surv/parent.py", "surv-py", f"sfxnonce-p{i}")
    r = survivor("strict+clean", [TOOLS["node"], "surv/parent.cjs"], "surv/parent.cjs", "surv-node",
                 "sfxnonce-s", flags=("--strict", "--clean"), extra_args=("leak",))
    bar("--strict: 97 only when exit 0 and something is left", r.code == 97, f"survivor+leftover: {r.code}")
    bar("--clean keeps the folder while survivors exist",
        bool(r.json.get("temp_dir")) and Path(r.json["temp_dir"]).is_dir() and r.json.get("temp_kept") is True,
        f"{r.json.get('temp_dir')} kept={r.json.get('temp_kept')}")
    r = survivor("strict-only-survivor", [TOOLS["node"], "surv/parent.cjs"], "surv/parent.cjs", "surv-node",
                 "sfxnonce-t", flags=("--strict",))
    bar("--strict: 97 only when exit 0 and something is left", r.code == 97, f"survivor, no leftover: {r.code}")
    bar("folder kept for survivors is mentioned", r.json["temp_dir"].replace("\\", "/").encode() in r.err, f"{r.err!r}")


def lookalikes():
    """Sources that depend on who won a race or got which pid, so the manifest cannot list them."""
    for i in range(5):
        r = Run([TOOLS["py"], "trap/race.py"])
        for x in r.leftovers:
            check_exact("race", x["name"], x["source"], L_item("trap/race.py", "race-" + x["name"].split("-")[-1]))
        bar("racing lines: all folders detected", len(r.leftovers) == 30, f"{len(r.leftovers)} {r.error}")
    r = Run([TOOLS["py"], "surv/twins.py"])
    try:
        pids = {pid: marker for marker, pid in json.loads(r.out).items()}
        bar("same command from three lines: 3 survivors", len(r.survivors) == 3, f"{r.survivors}")
        for s in r.survivors:
            item = L_item("surv/twins.py", pids[s["pid"]]) if s["pid"] in pids else None
            check_exact("twins", s["pid"], s["source"], item)
            if item:
                bar("same command from three lines: Popen lines found", right_line(s["source"] or {}, item),
                    f"want {item['marker']}, got {where(s['source'])}")
    finally:
        while any(alive(s["pid"]) for s in r.survivors):  # they end by themselves
            time.sleep(0.2)


def old_bytecode():
    """Python runs a cached copy although the text has changed: its time and size are the same."""
    module = PROJ / "run" / "oldcode.py"
    text = "import tempfile\ntempfile.mkdtemp(prefix='sfx-old-%s-')\ntempfile.mkdtemp(prefix='sfx-old-%s-')\n"
    for how in ("timestamp", "unchecked-hash"):
        module.write_text(text % ("a", "b"))
        sh(TOOLS["py"], "-m", "compileall", "-q", "-f", "--invalidation-mode", how, module)
        info = module.stat()
        time.sleep(0.05)
        module.write_text(text % ("b", "a"))
        os.utime(module, ns=(info.st_atime_ns, info.st_mtime_ns))
        r = Run([TOOLS["py"], "-c", "import oldcode"], PROJ / "run")
        bar("old bytecode: both folders detected", len(r.leftovers) == 2, f"{how}: {r.leftovers} {r.error}")
        for x in r.leftovers:
            src = x["source"] or {}
            right = 2 if x["name"].startswith("sfx-old-b") else 3
            bar("0 wrong lines labelled exact", src.get("confidence") != "exact" or src.get("line") == right,
                f"old bytecode, {how}, {x['name']}: said {where(src)}")


def exit_codes():
    node = [TOOLS["node"], "run/exit.cjs"]
    big = [TOOLS["py"], "run/bigexit.py"]
    table = [  # (cmd, strict, expected)
        (node + ["0"], False, 0), (node + ["7"], False, 7), (node + ["throw"], False, 1),
        (node + ["0", "leak"], False, 0), (node + ["7", "leak"], False, 7),
        (node + ["0"], True, 0), (node + ["0", "leak"], True, 97), (node + ["7", "leak"], True, 7),
        (node + ["throw", "leak"], True, 1),
        ([TOOLS["node"], "run/jest.cjs", "mine"], True, 97), ([TOOLS["node"], "run/jest.cjs", "haste-map-1"], True, 0),
        *(([TOOLS["node"], "run/jest.cjs", inside, name], True, want) for name, inside, want in (
            ("node-compile-cache", "mine", 97), ("node-compile-cache", "v24.14.0-x64-cf738c9d", 0),
            ("v8-compile-cache", "mine", 97), ("v8-compile-cache", "x64", 0),
            ("playwright-transform-cache", "mine", 97), ("playwright-transform-cache", "0c", 0),
            ("pytest-of-me", "mine", 97), ("pytest-of-me", "pytest-0", 0), ("pytest-of-me", "", 0),
            ("tsx-cache-" + os.environ["USERNAME"], "17973-479c", 0))),
        (big + ["0xC0000005"], False, 0xC0000005), (big + ["0xC0000005", "leak"], True, 0xC0000005),
        (big + ["0xFFFFFFFF"], False, 0xFFFFFFFF), (big + ["97"], False, 97),
    ]
    for cmd, strict, want in table:
        r = Run(cmd, flags=("--strict",) if strict else ())
        child = 0 if want == 97 and strict else want  # JSON records the command's own code
        name = "--strict: 97 only when exit 0 and something is left" if strict else "exit code passthrough"
        bar(name, r.code == want and r.json.get("exit_code") == child,
            f"{cmd[1:]} strict={strict}: exit {r.code}, json {r.json.get('exit_code')}, want {want}")
    s = TOOLS["stray"]
    for args, want in ((["run"], 2), (["run", "--"], 2), (["bogus"], 127), (["--nope", "node"], 2), (["clean", "--days", "0"], 2), (["clean", "--", "node"], 2), (["run", "--nope", "--", "node"], 2),
                       (["run", "--", "sfx-no-such-command"], 127)):
        code, _, err = run([s, *args])
        bar("usage error 2, command not found 127", code == want and b"Traceback" not in err,
            f"{args}: {code} {err[-200:]!r}")
    code, out, err = run([s, "run", "--", TOOLS["py"], "-c", "print('ran')"], env=base_env(LOCALAPPDATA=str(TESTS / "acceptance.py")))
    bar("unusable LOCALAPPDATA: one line, exit 2", code == 2 and not out and len(err.splitlines()) == 1, f"{code} {out} {err[-300:]!r}")
    code, _, err = run([s, "run", "--", "./run/secret.py"])
    bar("a script Windows cannot start is not called missing", code == 127 and b"python ./run/secret.py" in err, f"{code} {err!r}")


ARGS = ["a b", "a&b", "c|d", "100%", "%PATH%", "e^f", 'say "hi"', "(x)", 'q"&echo INJECTED', "<in>",
        "bang!", "", "trail\\", "a=b;c,d", "--", "--clean", "\u00e9\u2603"]


def dumped(out):
    try:
        return json.loads(out.decode("utf-8").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return out[-300:]


def arguments():
    npm = PROJ / "npm"
    name = "special arguments arrive intact"
    r = Run([TOOLS["node"], "argdump.cjs"], npm, tail=ARGS)
    bar(name, dumped(r.out) == ARGS, f"node.exe: {dumped(r.out)}")
    r = Run([r"node_modules\.bin\argdump.cmd"], npm, tail=ARGS)
    bar(name, dumped(r.out) == ARGS, f"node_modules/.bin shim: {dumped(r.out)} {r.error}")
    # through npm: the reference is npm itself, started without cmd.exe in front of it
    _, out, _ = run([TOOLS["node"], TOOLS["npm_cli"], "run", "args", "--silent", "--", *ARGS], npm)
    ref = dumped(out)
    if ref != ARGS:
        print(f"  note: npm itself changes some arguments, comparing against what npm delivers: {ref}")
    r = Run(["npm", "run", "args", "--silent", "--"], npm, tail=ARGS)
    bar(name, dumped(r.out) == ref, f"npm run: {dumped(r.out)} {r.error}")
    simple = ["a b", "a&b", "c|d", "e^f", "(x)", "plain", "x=y"]
    r = Run([r".\plain.cmd"], npm, tail=simple)
    bar(name, dumped(r.out) == simple, f"plain .cmd: {dumped(r.out)} {r.error}")
    (npm / "compare.cmd").write_bytes(b"@if %1==apply (echo same) else echo different\r\n")
    r = Run([r".\compare.cmd"], npm, tail=["apply"])
    bar("a batch file sees a plain argument without quotes", r.out.strip() == b"same", f"{r.out!r}")


def tree_hash(root):
    """Names, kinds and file contents under root, without entering junctions."""
    out = {}
    stack = [str(root)]
    while stack:
        with os.scandir(stack.pop()) as it:
            for e in it:
                if os.path.isjunction(e.path) or e.is_symlink():
                    out[e.path] = "link"
                elif e.is_dir(follow_symlinks=False):
                    out[e.path] = "dir"
                    stack.append(e.path)
                else:
                    out[e.path] = hashlib.sha256(Path(e.path).read_bytes()).hexdigest()
    return out


def stdio_and_behaviour():
    name = "wrapped stdout is byte-identical"
    stdin = bytes(range(256)) * 300
    env_dir = WORK / "v" / "bytes"
    env_dir.mkdir(parents=True, exist_ok=True)
    plain = run([TOOLS["node"], "run/bytes.cjs"], env=base_env(TEMP=str(env_dir), TMP=str(env_dir)), stdin=stdin)
    r = Run([TOOLS["node"], "run/bytes.cjs"], stdin=stdin)
    bar(name, r.out == plain[1] and len(r.out) > len(stdin), f"node: {len(r.out)} vs {len(plain[1])} bytes")

    for label, cmd, extra in (
            ("node preload changes nothing a program can see", [TOOLS["node"], "run/behave.cjs"],
             {"NODE_OPTIONS": "--require " + str(PROJ / "run" / "user-preload.cjs").replace("\\", "/")}),
            ("python hook changes nothing a program can see", [TOOLS["py"], "run/behave.py", "a", "b"],
             {"PYTHONPATH": str(PROJ / "run" / "usersite")})):
        env = base_env(**extra, TEMP=str(env_dir), TMP=str(env_dir), TMPDIR=str(env_dir))
        code, out, _ = run(cmd, env=env)
        r = Run(cmd, env=base_env(**extra))
        a, b = out.decode("utf-8", "replace").splitlines(), r.out.decode("utf-8", "replace").splitlines()
        diff = [(x, y) for x, y in zip(a, b) if x != y][:4]
        bar(label, code == 0 and r.code == 0 and a == b and not r.leftovers,
            f"exit {code}/{r.code}, lines {len(a)}/{len(b)}, first differences {diff} "
            f"leftovers {[x.get('name') for x in r.leftovers]} {r.err[-300:]!r}")

    names = "console.log(Object.keys(process.env).filter((k) => /^sfx/i.test(k)).join())"
    r = Run([TOOLS["node"], "-e", names], env=base_env(sfxMixedCase="1", sfx_lower="2"))
    bar("names of environment variables keep their case", sorted(r.out.decode().strip().split(",")) == ["sfxMixedCase", "sfx_lower"], f"{r.out!r}")
    # With -e: Node lets the preload through by itself when the program is a file.
    for flags, env in ((["--permission"], base_env()), ([], base_env(NODE_OPTIONS="--permission"))):
        r = Run([TOOLS["node"], *flags, "-e", "process.exit(5)"], env=env)
        bar("node --permission starts as it does without stray", r.code == 5, f"{r.code} {r.err[-400:]!r}")
    plain = run([TOOLS["py"], "run/breakaway.py"])[1]
    r = Run([TOOLS["py"], "run/breakaway.py"])
    bar("leaving the job is allowed exactly when it is without stray", bool(plain) and r.out == plain, f"{r.out!r} vs {plain!r}")
    r = Run([TOOLS["node"], "run/uncaught.cjs"])
    bar("uncaught fs error does not mention stray's files", r.code == 1 and b"ENOENT" in r.err and b"preload" not in r.err, f"{r.err[:400]!r}")
    r = Run([TOOLS["py"], "run/secret.py"])
    kept = [p for p in Path(r.json["temp_dir"]).parent.rglob("*") if p.is_file()]
    bar("arguments of finished processes are not kept on disk", bool(kept) and not any(b"sfx-hunter2" in p.read_bytes() for p in kept), f"{kept}")
    r = Run([TOOLS["node"], "node/helper.cjs"])
    want = {marked("node/helper.cjs", "CALL", f"helper-{w}") for w in ("one", "two", "three")}
    got = {c["line"] for g in r.json["groups"] for c in g["callers"]}
    bar("report names every caller of a shared helper", want <= got and all(b"helper.cjs:%d" % n in r.err for n in want), f"want {want} got {got}")

    env = base_env(NO_COLOR="1")
    r = Run([TOOLS["node"], "node/odd.cjs"], env=env)
    bar("odd names with a legacy-codepage stderr do not crash", r.code == 0 and len(r.leftovers) == 2
        and b"Traceback" not in r.err and b"\x1b[" not in r.err, f"{r.code} {r.err[-400:]!r}")


def cleaning():
    name = "--clean: sentinels outside the run folder unchanged"
    outside = WORK / "outside"
    rmtree(outside)
    (outside / "sub").mkdir(parents=True)
    (outside / "keep.txt").write_text("keep me")
    (outside / "sub" / "deep.bin").write_bytes(os.urandom(2048))
    (outside / "ro.txt").write_text("read only")
    os.chmod(outside / "ro.txt", stat.S_IREAD)
    other = LAD / "stray" / "sfx-neighbour" / "t"
    other.mkdir(parents=True, exist_ok=True)
    (other / "other-run.txt").write_text("another run's file")
    (LAD / "sfx-sibling.txt").write_text("sibling")

    def snapshot():
        return (tree_hash(outside), tree_hash(PROJ / "run"), tree_hash(other),
                (LAD / "sfx-sibling.txt").read_text(), os.stat(outside / "ro.txt").st_mode)

    before = snapshot()
    for cmd in ([TOOLS["node"], "run/sentinel.cjs", str(outside)], [TOOLS["py"], "run/sentinel.py", str(outside)]):
        r = Run(cmd, flags=("--clean",))
        bar(name, snapshot() == before and r.code == 0 and len(r.leftovers) >= 2,
            f"{cmd[1]}: exit {r.code}, leftovers {len(r.leftovers)} {r.error}")
        kinds = {x.get("name"): x.get("kind") for x in r.leftovers}
        bar("junction leftovers are kind=link and sizes do not follow them",
            "link" in kinds.values() and sum(x.get("bytes", 0) for x in r.leftovers) < 1000,
            f"{[(x.get('name'), x.get('kind'), x.get('bytes')) for x in r.leftovers]}")
        run_dir = Path(r.json["temp_dir"]).parent if r.json.get("temp_dir") else None
        bar("--clean removes the per-run folder", bool(run_dir) and not run_dir.exists()
            and r.json.get("temp_kept") is False, f"{run_dir}")

    lad, decoy = WORK / "swapped-lad", WORK / "decoy"
    for d in (lad, decoy):
        rmtree(d)
        d.mkdir()
    r = Run([TOOLS["py"], "run/swap_parent.py", str(decoy)], flags=("--clean",), env=base_env(LOCALAPPDATA=str(lad)))
    kept = list(decoy.glob("*/t/sentinel.txt"))
    bar("--clean deletes nothing when its folder was replaced", r.code == 0 and len(kept) == 1
        and b"not deleted" in r.err, f"{r.code} {kept} {r.err[-300:]!r}")
    for flags, name in (((), "beside.txt"), (("--clean",), "beside.txt"), (("--clean",), "log/mine.txt")):
        r = Run([TOOLS["py"], "run/beside.py", name], flags=flags)
        kept = Path(r.json["temp_dir"]).parent / name
        bar("a file written next to the temp folder is kept", kept.is_file() and b"not deleted" in r.err,
            f"{flags} {kept} {r.err[-300:]!r}")

    replacing()
    meddling()

    r = Run([TOOLS["node"], "run/exit.cjs", "0", "leak"])
    temp_dir = r.json.get("temp_dir") or ""
    entry = (r.leftovers or [{}])[0]
    bar("default run keeps leftovers and says where",
        r.json.get("temp_kept") is True and os.path.isdir(entry.get("path") or "?")
        and "kept" in r.err.decode("utf-8", "replace") and "--clean" in r.err.decode("utf-8", "replace"),
        f"{temp_dir} {r.err[-300:]!r}")
    bar("run folder is <LOCALAPPDATA>/stray/<id>/t",
        bool(temp_dir) and Path(temp_dir).name == "t" and Path(temp_dir).parent.parent == LAD / "stray",
        temp_dir)
    keys = {"schema", "command", "cwd", "exit_code", "duration_s", "temp_dir", "temp_kept", "processes",
            "leftovers", "survivors", "caches", "groups"}
    bar("JSON has the contract's fields", keys <= set(r.json) and r.json.get("schema") == 1
        and {"name", "path", "kind", "bytes", "source"} <= set(entry)
        and {"file", "line", "confidence", "api", "text", "callers", "via"} <= set(entry.get("source") or {}),
        f"missing {keys - set(r.json)}; entry {entry}")


def fresh(folder):
    rmtree(folder)
    folder.mkdir()
    return folder


def replacing():
    """The command puts something else in the place of Stray's own folders."""
    for what, flags in (("t", ("--clean",)), ("log", ()), ("file", ()), ("junction", ("--clean",))):
        lad, other = fresh(WORK / "replaced-lad"), fresh(WORK / "other")
        r = Run([TOOLS["py"], "run/replace.py", what, str(other)], flags=("--strict", *flags), env=base_env(LOCALAPPDATA=str(lad)))
        kept = [p for root in (lad, other) for p in root.rglob("*") if p.is_file() and p.read_bytes() == b"keep me"]
        bar("what the command put in place of Stray's folders is kept, and said", kept and r.code == 97
            and b"not deleted" in r.err and b"left behind" not in r.err, f"{what}: {r.code} {kept} {r.err[-300:]!r}")

    r = Run([TOOLS["py"], "run/replace.py", "names", ""], flags=("--strict", "--clean"))
    bar("names that end in a dot or a space are listed, sized and deleted",
        sorted((x["name"], x["bytes"]) for x in r.leftovers) == [("only", 1), ("only ", 7), ("only.", 7)]
        and r.code == 97 and r.json["temp_kept"] is False, f"{r.code} {r.leftovers} {r.err[-300:]!r}")

    lad = fresh(WORK / "replaced-lad")
    r = Run([TOOLS["py"], "run/replace.py", "denied", ""], flags=("--strict",), env=base_env(LOCALAPPDATA=str(lad)))
    temp, = lad.glob("stray/*/t")
    sh("icacls", temp, "/remove:d", "*S-1-1-0")
    bar("a temp folder that cannot be listed is not called empty", r.code == 97 and b"nothing left" not in r.err
        and (temp / "keep.txt").is_file(), f"{r.code} {r.err[-300:]!r}")


def meddling():
    """Something changes the folders while Stray is deleting them."""
    def meddle(what, *flags):
        lad, other = fresh(WORK / "meddled-lad"), fresh(WORK / "other")
        code, _, err = run([TOOLS["py"], "run/meddle.py", what, str(other), "run", *flags, "--", TOOLS["py"], "-c",
                            "import os, sys; sys.argv[1:] and open(os.environ['TEMP'] + '/leak', 'w').close()", *flags],
                           env=base_env(LOCALAPPDATA=str(lad), PYTHONPATH=str(REPO / "src")))
        kept = [p.name for root in (lad, other) for p in root.rglob("*") if p.is_file() and p.read_bytes() == b"keep me"]
        return kept, f"{what}: {code} {kept} {err[-400:]!r}", err

    for what in ("late", "beside", "start"):
        kept, detail, err = meddle(what)
        bar("a file that arrives while Stray deletes its empty folder is kept, and said",
            len(kept) == 1 and (b"could not delete" in err or b"kept" in err), detail)
    for what in ("swap", "swap-parent"):
        kept, detail, err = meddle(what, "--clean")
        bar("a folder swapped for a link while --clean runs is not followed", len(kept) == 1 and b"meddled" in err, detail)
    kept, detail, err = meddle("unwatched", "--clean")
    bar("nothing is deleted when running processes cannot be checked", b"kept, because" in err
        and len(list((WORK / "meddled-lad").glob("stray/*/t/leak"))) == 1, detail)


def ctrl_c():
    """A helper in its own hidden console starts stray, then presses Ctrl+C for that console."""
    helper = WORK / "ctrlc_helper.py"
    helper.write_text(r'''
import ctypes, json, os, subprocess, sys, time
k = ctypes.windll.kernel32
k.SetConsoleCtrlHandler(None, False)
ready, result, *cmd = sys.argv[1:]
with open(result + ".err", "wb") as err:
    p = subprocess.Popen(cmd, stdout=err, stderr=err)
    k.SetConsoleCtrlHandler(None, True)
    end = time.time() + 30
    while not os.path.exists(ready) and time.time() < end:
        time.sleep(0.05)
    time.sleep(0.3)
    k.GenerateConsoleCtrlEvent(0, 0)
    try:
        code = p.wait(30)
    except subprocess.TimeoutExpired:
        p.kill(); code = "timeout"
with open(result, "w") as f:
    json.dump(code, f)
''')
    ready, result, jpath = OUT / "sigint-ready", OUT / "sigint-code", OUT / "sigint.json"
    si = subprocess.STARTUPINFO()
    si.dwFlags = subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    try:
        subprocess.run([TOOLS["py"], str(helper), str(ready), str(result), TOOLS["stray"], "run", "--json", str(jpath),
                        "--", TOOLS["node"], "run/sigint.cjs", str(ready)], cwd=PROJ, env=base_env(),
                       creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si, timeout=90)
        code = json.loads(result.read_text())
        report = json.loads(jpath.read_text(encoding="utf-8"))
        ok = code == 5 and len(report["leftovers"]) == 1
        detail = f"exit {code}, leftovers {len(report['leftovers'])}"
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        ok, detail = False, f"{type(e).__name__}: {e}"
    bar("Ctrl+C: child handles it, stray still reports", ok, detail)


def explain():
    project = PROJ / "explain"
    fake = WORK / "fake temp"
    rmtree(fake)
    fake.mkdir()
    rng = random.Random(1)
    node_abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    py_abc = "abcdefghijklmnopqrstuvwxyz0123456789_"

    def tail(shape):
        return "".join(rng.choices(node_abc, k=6) if shape == "node" else rng.choices(py_abc, k=8))

    counts = {}
    for i, (_, marker, prefix, shape, suffix) in enumerate(manifest.EXPLAIN):
        counts[marker] = 3 + i
        for _n_ in range(counts[marker]):
            (fake / (prefix + tail(shape) + suffix)).mkdir()
        # decoys: same prefix, wrong shape
        (fake / (prefix + "not-a-random-suffix-at-all")).mkdir()
        (fake / (prefix + "ab")).mkdir()
    for _n_ in range(40):
        (fake / ("sfx-other-tool-" + tail("node"))).mkdir()
    for n in range(10000):
        (fake / f"noise{n % 7}-{tail('node')}").touch()
    before = (tree_hash(fake), tree_hash(project))
    jpath = OUT / "explain.json"
    start = time.time()
    env = base_env(TEMP=str(fake), TMP=str(fake), TMPDIR=str(fake))
    code, out, err = run([TOOLS["stray"], "explain", str(project), "--json", str(jpath)], PROJ, env)
    took = time.time() - start
    try:
        rep = json.loads(jpath.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rep = {}
    matches = rep.get("matches") or []
    for rel, marker, prefix, _, _ in manifest.EXPLAIN:
        line = marked("explain/" + rel, "LEAK", marker)
        hit = [m for m in matches if m.get("line") == line and same_file(m.get("file"), "explain/" + rel)]
        bar("explain: >=90% of seeded prefixes on the right line", bool(hit), f"{prefix} -> {rel}:{line}", need=0.9)
        if hit:
            bar("explain: counts exclude wrong-shaped names", hit[0].get("count") == counts[marker],
                f"{prefix}: {hit[0].get('count')} != {counts[marker]}")
    bar("explain: changes nothing", (tree_hash(fake), tree_hash(project)) == before and code == 0,
        f"exit {code} {err[-300:]!r}")
    text = (out + err).decode("utf-8", "replace")
    bar("explain: says 'likely', lists unmatched clusters", "likely" in text.lower()
        and any("sfx-other-tool" in (u.get("prefix") or "") for u in rep.get("unmatched") or []),
        f"unmatched {rep.get('unmatched')!r:.300}")
    bar("explain: 10,000+ entries in under 30 s", took < 30 and code == 0, f"{took:.1f}s exit {code}")
    print(f"  explain took {took:.1f}s on {len(os.listdir(fake))} entries")


def easy():
    """The short forms, the help, and the text that --copy puts on the clipboard (which is not touched here)."""
    s, node = TOOLS["stray"], TOOLS["node"]
    for args in ([], ["--help"], ["help"]):
        code, out, err = run([s, *args])
        bar("stray alone explains itself", code == 0 and b"stray npm test" in out and not err, f"{args}: {code} {err!r}")
    code, out, _ = run([s, "--version"])
    bar("--version", code == 0 and re.fullmatch(rb"stray \d+\.\d+\.\d+\s*", out), f"{code} {out!r}")
    leak = [node, "run/exit.cjs", "0", "leak"]
    for args, want in ((leak, 0), (["--strict", *leak], 97), (["run", "--strict", *leak], 97), (["run", "--strict", "--", *leak], 97)):
        code, _, err = run([s, *args])
        bar("run and -- can be left out", code == want and b"1 thing left behind" in err, f"{args}: {code} {err[-300:]!r}")
    code, out, _ = run([s, TOOLS["py"], "-c", "import sys; print(sys.argv[1:])", "--", "--strict", "--json", "run"])
    bar("what follows the command belongs to the command", code == 0 and b"['--', '--strict', '--json', 'run']" in out, f"{code} {out!r}")
    r = Run(leak)
    path = OUT / "prompt.json"
    path.write_text(json.dumps(r.json), encoding="utf-8")
    code, out, err = run([str(venv_python(TOOL)), "-c", "import json, sys; from stray.cli import fix_prompt; "
                          "sys.stdout.reconfigure(encoding='utf-8'); print(fix_prompt(json.load(open(sys.argv[1], encoding='utf-8'))))", str(path)])
    g = (r.json.get("groups") or [{}])[0]
    bar("--copy names the line, the idea and the check", code == 0 and f"run/exit.cjs:{g.get('line')} leaves 1 item".encode() in out
        and b"idea: " in out and b"stray run --strict -- " in out, f"{code} {out!r} {err[-300:]!r}")


def cleaning_temp():
    """stray clean, only ever on a folder made here."""
    fake, outside, lad = WORK / "clean" / "Temp", WORK / "clean" / "outside", WORK / "clean" / "local"
    rmtree(WORK / "clean")
    for folder in (fake, outside, lad / "stray"):
        folder.mkdir(parents=True)
    (outside / "precious.txt").write_text("keep me")
    env = base_env(TEMP=str(fake), TMP=str(fake), LOCALAPPDATA=str(lad))
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
    k.SetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    k.CloseHandle.argtypes = [ctypes.c_void_p]

    def age(path, days=30, change=True):
        """Set all four times, inside first. Without change, the change time still tells the truth."""
        if path.is_dir() and not path.is_junction():
            for child in path.iterdir():
                age(child, days)
        t = int((time.time() - days * 86400 + 11644473600) * 1e7)
        h = k.CreateFileW(str(path), 0x100, 7, None, 3, 0x02200000, None)
        info = (ctypes.c_longlong * 5)(t, t, t, t if change else 0, 0)
        assert k.SetFileInformationByHandle(h, 0, info, ctypes.sizeof(info)), ctypes.get_last_error()
        k.CloseHandle(h)

    def folder(name, days=30, **kw):
        (fake / name / "sub").mkdir(parents=True)
        (fake / name / "sub" / "a.txt").write_text("x" * 100)
        age(fake / name, days, **kw)
        return fake / name

    olds = [folder(f"proj-a1B2c{n}") for n in range(3)] + [folder("odd name")]
    (fake / "old.log").write_text("x")
    age(fake / "old.log")
    olds.append(fake / "old.log")
    olds += [lad / "stray" / "0a1b2c"]
    olds[-1].mkdir()
    age(olds[-1])
    news = [folder("today", 0), folder("moved in today", change=False), folder("six days", 6), lad / "stray" / "not mine"]
    news[-1].mkdir()
    age(news[-1])
    fresh_inside = folder("new file deep inside")
    (fresh_inside / "sub" / "late.txt").write_text("x")
    age(fresh_inside / "sub")
    age(fresh_inside)
    k_late = fresh_inside / "sub" / "late.txt"
    os.utime(k_late)   # only this file is new
    news.append(fresh_inside)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(fake / "link"), str(outside)], capture_output=True, check=True)
    age(fake / "link")
    news.append(fake / "link")
    holder = folder("link inside")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(holder / "j"), str(outside)], capture_output=True, check=True)
    age(holder)
    olds.append(holder)
    busy = folder("busy")
    s = TOOLS["stray"]

    before = tree_hash(WORK / "clean")
    code, out, err = run([s, "clean"], env=env)
    bar("clean: deletes nothing without a yes", code == 0 and tree_hash(WORK / "clean") == before and b"--yes" in out
        and b"proj-*" in out, f"{code} {out!r} {err[-300:]!r}")
    code, _, err = run([str(venv_python(TOOL)), "-c", "import sys; sys.stdin = None; sys.argv = ['stray', 'clean']; from stray.cli import main; main()"], env=env)
    bar("clean: deletes nothing when it cannot ask", code == 0 and tree_hash(WORK / "clean") == before, f"{code} {err[-300:]!r}")
    for bad in (str(outside), os.path.expanduser("~"), "C:\\"):
        code, _, err = run([s, "clean"], env=base_env(TEMP=bad, TMP=bad, LOCALAPPDATA=str(lad)))
        bar("clean: refuses a folder that is not a temp folder", code == 2 and b"does not look like" in err, f"{bad}: {code} {err[-300:]!r}")
    jpath = OUT / "clean.json"
    with open(busy / "sub" / "a.txt", "rb"):
        code, out, err = run([s, "clean", "--yes", "--json", str(jpath)], env=env)
    bar("clean: deletes what is old", code == 0 and not [p for p in olds if os.path.lexists(p)],
        f"{code} {[p.name for p in olds if os.path.lexists(p)]} {out!r} {err[-300:]!r}")
    bar("clean: keeps what is new, moved in, or a link", all(os.path.lexists(p) for p in news), f"{[p.name for p in news if not os.path.lexists(p)]}")
    bar("clean: keeps a folder whole when a file in it is open", (busy / "sub" / "a.txt").is_file() and b"1 in use" in out, f"{out!r}")
    bar("clean: never follows a link", (outside / "precious.txt").read_text() == "keep me")
    bar("clean: leaves nothing of its own", not list(fake.glob(".stray-*")), f"{list(fake.iterdir())}")
    kept = {i["name"]: i["kept"] for i in json.loads(jpath.read_text(encoding="utf-8"))["old"]}
    bar("clean: JSON says what happened to each", kept.get("busy") == "in use" and kept.get("old.log", 1) is None, f"{kept}")


def real_temp_names():
    return {e for e in os.listdir(REAL_TEMP) if e.lower().startswith("sfx-")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--only", help="only fixture cases whose id contains this; skips the other phases")
    ap.add_argument("--phase", help="only the phase with this name")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="replace", line_buffering=True)
    setup(not a.validate_only)
    cases = [c for c in manifest.CASES if not a.only or a.only in c["id"]]
    clean = [c for c in manifest.CLEAN if not a.only or a.only in c["id"]]
    seeded = sum(i["n"] for c in cases for i in c["leftovers"])
    print(f"{len(cases)} leak cases ({seeded} seeded leftovers), {len(clean)} clean controls")

    if a.phase:
        cases = clean = []
    before = real_temp_names()
    print("validating fixtures without stray ...")
    validate(cases + clean)
    if not a.validate_only:
        print("leak cases ...")
        leak_cases(cases)
        print("clean controls ...")
        clean_cases(clean)
        if not a.only:
            for phase in (survivors, lookalikes, old_bytecode, exit_codes, arguments, stdio_and_behaviour, cleaning, ctrl_c, explain, easy, cleaning_temp):
                if a.phase and phase.__name__ != a.phase:
                    continue
                print(f"{phase.__name__} ...")
                try:
                    phase()
                except Exception as e:  # a broken phase is a failed bar, not a lost table
                    bar(f"phase {phase.__name__} completed", False, f"{type(e).__name__}: {e}")
    new = real_temp_names() - before
    bar("real %TEMP% gains no fixture entries", not new, f"{sorted(new)[:10]}")

    print()
    width = max(len(n) for n in results)
    missed = 0
    for name, (ok, total, failures, need) in results.items():
        passed = ok >= need * total - 1e-9
        missed += not passed
        print(f"{'PASS' if passed else 'FAIL'}  {name:<{width}}  {ok}/{total}")
        for f in failures if a.verbose else failures[: 0 if passed and need == 1 else 6]:
            print(f"        - {f}"[:900])
        if not a.verbose and len(failures) > 6:
            print(f"        ... {len(failures) - 6} more (-v)")
    print(f"\n{len(results) - missed} of {len(results)} bars met")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
