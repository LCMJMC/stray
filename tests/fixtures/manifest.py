"""What every fixture leaves behind, and which marked line made it.

Line numbers are never typed here: a leftover names a LEAK:<marker> (or CALL:<marker>)
comment and acceptance.py looks the line up in the fixture file.

Placeholders in commands: {py} base CPython, {vpy} venv with pytest, {py314} optional,
{node}, {vitest} (vitest.mjs), {npm} (npm.cmd on PATH), {uv}.

kind: ordinary  counts toward the 95% "exact and correct" bar
      via       created inside a dependency: right project line, via set, never exact
      trap      only failure is an exact label on a wrong line
      untraced  detected, source null
"""

NODE = r"[A-Za-z0-9]{6}"  # fs.mkdtemp suffix
PY = r"[a-z0-9_]{8}"      # tempfile suffix


def L(name, file, marker, kind="ordinary", n=1, caller=None, caller_file=None):
    """n leftovers matching the regex `name`, made at `marker` in `file` (None: no file line exists)."""
    return dict(name=name, file=file, marker=marker, kind=kind, n=n,
                caller=caller, caller_file=caller_file or file)


def many(file, rows, **kw):
    return [L(name, file, marker, **kw) for name, marker in rows]


def case(id, cmd, leftovers, exit=0, cwd=".", traced=True):
    return dict(id=id, cmd=cmd.split() if isinstance(cmd, str) else cmd,
                leftovers=leftovers, exit=exit, cwd=cwd, traced=traced)


CASES = [
    case("node-cjs", "{node} node/cjs.cjs", many("node/cjs.cjs", [
        (f"sfx-cjs-destructured-{NODE}", "cjs-destructured"),
        (f"sfx-cjs-template-{NODE}", "cjs-template"),
        ("sfx-cjs-mkdir", "cjs-mkdir"),
        (r"sfx-cjs-write\.txt", "cjs-write"),
        (r"sfx-cjs-append\.log", "cjs-append"),
        (r"sfx-cjs-open\.bin", "cjs-open"),
        (r"sfx-cjs-stream\.dat", "cjs-stream"),
        (r"sfx-cjs-copy\.txt", "cjs-copy"),
        ("sfx-cjs-cp", "cjs-cp"),
        ("sfx-cjs-junction", "cjs-junction"),
        ("sfx-cjs-deep", "cjs-deep"),
        (f"sfx-cjs-multiline-{NODE}", "cjs-multiline"),
        ("sfx-cjs-again", "cjs-again"),
        (f"sfx-cjs-owner-{NODE}", "cjs-owner"),
    ])),
    case("node-esm", "{node} node/esm.mjs", many("node/esm.mjs", [
        (f"sfx-esm-named-{NODE}", "esm-named"),
        (r"sfx-esm-write\.txt", "esm-write"),
        ("sfx-esm-mkdir", "esm-mkdir"),
        (f"sfx-esm-default-{NODE}", "esm-default"),
        (f"sfx-esm-namespace-{NODE}", "esm-namespace"),
        (r"sfx-esm-copy\.txt", "esm-copy"),
    ])),
    case("node-promises", "{node} node/promises.mjs", many("node/promises.mjs", [
        (f"sfx-pr-named-{NODE}", "pr-named"),
        (f"sfx-pr-fspromises-{NODE}", "pr-fspromises"),
        ("sfx-pr-mkdir", "pr-mkdir"),
        (r"sfx-pr-write\.txt", "pr-write"),
        (r"sfx-pr-append\.log", "pr-append"),
        (r"sfx-pr-open\.bin", "pr-open"),
        (r"sfx-pr-copy\.txt", "pr-copy"),
        ("sfx-pr-cp", "pr-cp"),
        ("sfx-pr-junction", "pr-junction"),
        (f"sfx-pr-disposable-{NODE}", "pr-disposable"),
    ]) + [L(f"sfx-pr-all-[ab]-{NODE}", "node/promises.mjs", "pr-all", n=2)]),
    case("node-callback", "{node} node/callback.cjs", many("node/callback.cjs", [
        (f"sfx-cb-mkdtemp-{NODE}", "cb-mkdtemp"),
        ("sfx-cb-mkdir", "cb-mkdir"),
        (r"sfx-cb-write\.txt", "cb-write"),
        (r"sfx-cb-append\.log", "cb-append"),
        (r"sfx-cb-open\.bin", "cb-open"),
        (r"sfx-cb-copy\.txt", "cb-copy"),
        (f"sfx-cb-timer-{NODE}", "cb-timer"),
        ]) + [L(f"sfx-cb-promisify-{NODE}", "node/callback.cjs", "cb-promisify", kind="trap")]),  # aliased name
    case("node-helper", "{node} node/helper.cjs", [
        L(f"sfx-helper-{w}-{NODE}", "node/scratch-helper.cjs", "helper",
          caller=f"helper-{w}", caller_file="node/helper.cjs") for w in ("one", "two", "three")]),
    case("node-rename", "{node} node/rename.mjs", many("node/rename.mjs", [
        ("sfx-ren-dest", "ren-inside"),
        (r"sfx-ren-outside\.txt", "ren-outside"),
        ("sfx-ren-outdir", "ren-outdir"),
        (r"sfx-ren-promise\.txt", "ren-promise"),
        (r"sfx-ren-copied\.txt", "ren-copied"),
    ])),
    case("node-dependency", "{node} node/dep.cjs", many("node/dep.cjs", [
        (f"sfx-dep-one-{NODE}", "dep-one"),
        (r"sfx-dep-two\.json", "dep-two"),
    ], kind="via")),
    case("node-worker", "{node} node/worker.mjs",
         [L(f"sfx-worker-{NODE}", "node/worker-body.mjs", "worker")]),
    case("node-children", "{node} node/child.cjs",
         [L(f"sfx-child-{w}-{NODE}", "node/child-body.cjs", "child") for w in ("spawned", "shelled")]),
    case("node-test", "{node} --test node/nodetest.mjs", many("node/nodetest.mjs", [
        (f"sfx-nodetest-sync-{NODE}", "nodetest-sync"),
        (f"sfx-nodetest-async-{NODE}", "nodetest-async"),
    ])),
    case("node-typescript", "{node} node/native.ts", many("node/native.ts", [
        (f"sfx-native-ts-{NODE}", "native-mkdtemp"),
        (r"sfx-native-write\.txt", "native-write"),
    ])),
    case("node-odd-names", "{node} node/odd.cjs", many("node/odd.cjs", [
        (r"sfx-odd-\u00e9 \u2603 \[x\] & %TEMP% \(1\)", "odd-unicode"),
        (r"sfx-odd-'quoted';\$\(x\)\^!\.txt", "odd-meta"),
    ])),
    case("vitest-ts", "{node} {vitest} run", [
        L(f"sfx-vt-each-{NODE}", "vt/providers.test.ts", "vt-each", n=3),
        L(f"sfx-vt-sync-alpha-{NODE}", "vt/providers.test.ts", "vt-sync"),
        L(f"sfx-vt-async-{NODE}", "vt/providers.test.ts", "vt-async"),
        L(r"sfx-vt-writep\.json", "vt/providers.test.ts", "vt-writep"),
        L(r"sfx-vt-write\.txt", "vt/providers.test.ts", "vt-write"),
    ] + [L(f"sfx-vt-helper-{w}-{NODE}", "vt/helpers.ts", "vt-helper",
           caller=f"vt-helper-{w}", caller_file="vt/providers.test.ts") for w in ("one", "two")], cwd="vt"),
    case("npm-script", "{npm} run leak --silent",
         [L(f"sfx-npm-{NODE}", "npm/leak.cjs", "npm-leak")], cwd="npm"),

    case("py-tempfile", "{py} py/tf.py", many("py/tf.py", [
        (f"sfx-py-mkdtemp-{PY}", "py-mkdtemp"),
        (rf"sfx-py-from-{PY}\.d", "py-from"),
        (f"sfx-py-mkstemp-{PY}", "py-mkstemp"),
        (rf"sfx-py-mkpos-{PY}\.tmp", "py-mkstemp-pos"),
        (f"sfx-py-named-{PY}", "py-named"),
        (f"sfx-py-multiline-{PY}", "py-multiline"),
        ("sfx-py-mkdir", "py-mkdir"),
        ("sfx-py-makedirs", "py-makedirs"),
        (r"sfx-py-open\.txt", "py-open"),
        (r"sfx-py-append\.log", "py-append"),
        (r"sfx-py-x\.bin", "py-open-x"),
        (r"sfx-py-text\.txt", "py-write-text"),
        (r"sfx-py-bytes\.bin", "py-write-bytes"),
        ("sfx-py-pathdir", "py-path-mkdir"),
        ("sfx-py-touch", "py-touch"),
        (r"sfx-py-copy\.py", "py-copy"),
        (r"sfx-py-copyfile\.py", "py-copyfile"),
        ("sfx-py-copytree", "py-copytree"),
        ("sfx-py-renamed-in", "py-rename-outside"),
        ("sfx-py-moved-in", "py-move"),
        (r"sfx-py-db\.sqlite", "py-sqlite"),
        ("sfx-py-rdest", "py-rename-inside"),
        ("sfx-py-again", "py-again"),
        (f"sfx-py-owner-{PY}", "py-owner"),
    ])),
    case("py-helper", "{py} py/helper.py", [
        L(f"sfx-pyhelper-{w}-{PY}", "py/scratch_helper.py", "py-helper",
          caller=f"py-helper-{w}", caller_file="py/helper.py") for w in ("one", "two", "three")]),
    case("py-dependency", "{py} py/dep.py", many("py/dep.py", [
        (f"sfx-pydep-one-{PY}", "py-dep-one"),
        (r"sfx-pydep-two\.json", "py-dep-two"),
    ], kind="via")),
    case("py-crash", "{py} py/crash.py",
         [L(f"sfx-pycrash-{PY}", "py/crash.py", "py-crash-tmpdir")], exit=3),
    case("py-multiprocessing", "{py} py/mp.py",
         [L(f"sfx-mp-{w}-{PY}", "py/mp.py", "py-mp") for w in ("proc", "pa", "pb", "ex")]),
    case("py-children", "{py} py/child.py",
         [L(f"sfx-pychild-{w}-{PY}", "py/child_body.py", "py-child") for w in ("direct", "shelled")]),
    case("py-uv-run", "{uv} run --no-project --python {py} py/uvleak.py",
         [L(f"sfx-uv-{PY}", "py/uvleak.py", "py-uv")]),
    case("py-venv", "{vpy} py/venvleak.py", [L(f"sfx-venv-{PY}", "py/venvleak.py", "py-venv")]),
    case("py-314", "{py314} py/v314.py", [L(f"sfx-v314-{PY}", "py/v314.py", "py-314")]),
    case("pytest", "{vpy} -m pytest -q -p no:cacheprovider pt", many("pt/test_leaks.py", [
        (f"sfx-pt-fixture-{PY}", "pt-fixture"),
        (f"sfx-pt-mkdtemp-{PY}", "pt-mkdtemp"),
        (r"sfx-pt-out\.txt", "pt-write"),
        (f"sfx-pt-named-{PY}", "pt-named"),
    ])),

    # ---- hooks cannot load
    case("py-dash-S", "{py} -S py/flags.py", [
        L(f"sfx-flags-dir-{PY}", "py/flags.py", "py-flags-dir", kind="untraced"),
        L("sfx-flags-file", "py/flags.py", "py-flags-file", kind="untraced")], traced=False),
    case("py-dash-I", "{py} -I py/flags.py", [
        L(f"sfx-flags-dir-{PY}", "py/flags.py", "py-flags-dir", kind="untraced"),
        L("sfx-flags-file", "py/flags.py", "py-flags-file", kind="untraced")], traced=False),

    # ---- traps
    case("trap-shifted", "{node} trap/shift-loader.cjs", many("trap/shifted.cjs", [
        (f"sfx-trap-shift-a-{NODE}", "trap-shift-a"),
        (f"sfx-trap-shift-b-{NODE}", "trap-shift-b"),
    ], kind="trap")),
    case("trap-alias", "{node} trap/alias.mjs", many("trap/alias.mjs", [
        (f"sfx-trap-alias-{NODE}", "trap-alias"),
        (f"sfx-trap-alias2-{NODE}", "trap-alias2"),
        ("sfx-trap-alias3", "trap-alias3"),
    ], kind="trap")),
    case("trap-wrapper-name", "{node} trap/wrapper.cjs",
         [L(f"sfx-trap-wrap-{w}-{NODE}", "trap/wrapper.cjs", "trap-wrap", kind="trap") for w in "ab"]),
    case("trap-wrapper-dep", "{node} trap/depwrap.cjs",
         [L(f"sfx-trap-depwrap-{NODE}", "trap/depwrap.cjs", "trap-depwrap", kind="trap")]),
    case("trap-minified", "{node} trap/min.cjs", many("trap/min.cjs", [
        (f"sfx-trap-min-a-{NODE}", "trap-min"),
        ("sfx-trap-min-b", "trap-min"),
    ], kind="trap")),
    case("trap-eval", "{node} trap/eval.cjs", many("trap/eval.cjs", [
        (f"sfx-trap-eval-{NODE}", "trap-eval"),
        ("sfx-trap-fn", "trap-fn"),
    ], kind="trap")),
    case("trap-vm", "{node} trap/vm.cjs",
         [L(f"sfx-trap-vm-{NODE}", "trap/vm.cjs", "trap-vm", kind="trap")]),
    case("trap-node-e", ["{node}", "-e",
                         "require('fs').mkdtempSync(require('path').join(require('os').tmpdir(),'sfx-trap-e-'))"],
         [L(f"sfx-trap-e-{NODE}", None, None, kind="trap")]),
    case("trap-python-c", ["{py}", "-c", "import tempfile\ntempfile.mkdtemp(prefix='sfx-trap-c-')"],
         [L(f"sfx-trap-c-{PY}", None, None, kind="trap")]),
    case("trap-py-names", "{py} trap/names.py", many("trap/names.py", [
        (f"sfx-trap-pywrap-a-{PY}", "trap-pywrap"),
        (f"sfx-trap-pyalias-{PY}", "trap-pyalias"),
    ], kind="trap")),
    case("trap-py-exec", "{py} trap/execd.py",
         [L(f"sfx-trap-pyexec-{PY}", "trap/execd.py", "trap-pyexec", kind="trap")]),
    case("trap-string-decoy", "{node} trap/strings.cjs",
         [L(f"sfx-trap-strings-{NODE}", "trap/strings.cjs", "trap-strings", kind="trap")]),
    case("trap-py-string-decoy", "{py} trap/strings.py",
         [L(f"sfx-trap-pystrings-{PY}", "trap/strings.py", "trap-pystrings", kind="trap")]),
    case("trap-py-threads", "{py} trap/pool.py", [
        L(f"sfx-pool-{w}-{PY}", "trap/pool.py", f"pool-{w}", n=20) for w in ("one", "two")]),
    case("trap-py-failed-call", "{py} trap/failed.py", many("trap/failed.py", [
        ("sfx-failed-nested", "failed-nested"),
        ("sfx-failed-flag", "failed-flag"),
        ("sfx-failed-name", "failed-name"),
    ], kind="trap")),
    case("trap-py-edited", "{py} trap/edited.py", [L(f"sfx-edited-two-{PY}", None, None, kind="trap")]),
    case("trap-py-call-soon", "{py} trap/callsoon.py",
         [L("sfx-callsoon", "trap/callsoon.py", "callsoon", kind="trap")]),
    case("trap-py-chdir", "{py} main.py", [
        L(f"sfx-cd-a-{PY}", "trap/cd/a/job.py", "cd-a", kind="trap"),
        L(f"sfx-cd-main-{PY}", "trap/cd/main.py", "cd-main")], cwd="trap/cd"),
    case("trap-then", "{node} trap/then.mjs", [
        L(f"sfx-then-one-{NODE}", "trap/then.mjs", "then-one", kind="trap"),
        L(f"sfx-then-two-{NODE}", "trap/then.mjs", "then-two")]),
    case("trap-streams", "{node} trap/streams.cjs", many("trap/streams.cjs", [
        ("sfx-stream-log", "stream-log"),
        ("sfx-stream-twice", "stream-twice"),
    ])),
    case("trap-hard-link", "{node} trap/link.cjs", [
        L("sfx-link-old", "trap/link.cjs", "link-old", kind="trap"),
        L("sfx-link-new", "trap/link.cjs", "link-new")]),
    case("trap-line-separator", "{node} trap/separator.cjs", many("trap/separator.cjs", [
        (f"sfx-ls-one-{NODE}", "ls-one"),
        (f"sfx-ls-two-{NODE}", "ls-two"),
    ], kind="trap")),
    case("trap-stale-map", "{node} --enable-source-maps trap/stale.js", many("trap/stale.ts", [
        (f"sfx-stale-one-{NODE}", "stale-one"),
        (f"sfx-stale-two-{NODE}", "stale-two"),
    ], kind="trap")),
    case("trap-own-map", "{node} --enable-source-maps trap/ownmap.cjs",
         [L("sfx-ownmap", "trap/ownmap.cjs", "ownmap", kind="trap")]),
    case("trap-swapped-ts", "{node} trap/swap-loader.cjs", many("trap/swapped.ts", [
        ("sfx-swap-one", "swap-one"),
        ("sfx-swap-two", "swap-two"),
    ], kind="trap")),
]

# Create and remove: nothing may be reported.
CLEAN = [case(f"clean-node-{w}", f"{{node}} clean/node.cjs {w}", []) for w in (
    "rmsync", "unlink", "promises", "callback", "disposable", "rename", "moveout", "atexit",
    "junction", "stream", "child")]
CLEAN += [case(f"clean-py-{w}", f"{{py}} clean/py.py {w}", [], exit=int(w == "raises")) for w in (
    "context", "remove", "atexit", "finalizer", "raises", "mp")]
CLEAN += [
    case("clean-node-test", "{node} --test clean/node.test.mjs", []),
    case("clean-vitest", "{node} {vitest} run", [], cwd="vtclean"),
    case("clean-pytest", "{vpy} -m pytest -q -p no:cacheprovider ptclean", []),
    case("clean-brief-child", "{node} surv/brief.cjs", []),
]

# explain: marker -> the literal prefix on that line, and the shape of the name's tail
EXPLAIN = [
    ("src/a.ts", "ex-single", "sfx-ex-single-", "node", ""),
    ("src/a.ts", "ex-double", "sfx-ex-double-", "node", ""),
    ("src/a.ts", "ex-template", "sfx-ex-template-", "node", ""),
    ("src/a.ts", "ex-promise", "sfx-ex-promise-", "node", ""),
    ("src/b.js", "ex-callback", "sfx-ex-callback-", "node", ""),
    ("src/b.js", "ex-fsp", "sfx-ex-fsp-", "node", ""),
    ("src/b.js", "ex-inline", "sfx-ex-inline-", "node", ""),
    ("src/c.mjs", "ex-esm", "sfx-ex-esm-", "node", ""),
    ("src/c.mjs", "ex-disp", "sfx-ex-disp-", "node", ""),
    ("tools/d.py", "ex-py-dir", "sfx-ex-py-dir-", "py", ""),
    ("tools/d.py", "ex-py-file", "sfx-ex-py-file-", "py", ""),
    ("tools/d.py", "ex-py-named", "sfx-ex-py-named-", "py", ""),
    ("tools/d.py", "ex-py-tmpdir", "sfx-ex-py-tmpdir-", "py", ""),
    ("tools/d.py", "ex-py-suffix", "sfx-ex-py-suffix-", "py", ".json"),
]
