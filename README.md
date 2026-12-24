# Stray

Tests and scripts often leave junk in your temp folder, and it slowly fills the disk. Stray tells you which line of code did it.

Put `stray run --` in front of a command on Windows. When the command ends, Stray lists every temp folder, temp file and background process it left behind, with the source line that made it.

```
> stray run -- npx vitest run
...
stray: 2 left behind, from 2 lines
  src/a.test.ts:16   1 folder   vp-xKGxIV
      const dir = await mkdtemp(join(tmpdir(), 'vp-'))
      fix: delete it when the test ends, for example afterEach(() => rmSync(dir, { recursive: true, force: true }))
  src/util.ts:10   1 folder   vt-mn6R4L
      return mkdtempSync(join(tmpdir(), o.prefix))
      called from src/a.test.ts:12
      fix: delete it when done, for example try { ... } finally { rmSync(path, { recursive: true, force: true }) }
  known caches, not counted: node-compile-cache
  traced 4 of 8 processes. Files written outside the temp folder are not seen.
  kept in C:/Users/you/AppData/Local/stray/cb203a/t (use --clean to delete them)
```

## Install

Needs Windows, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/) or pipx. Stray has no other dependencies and makes no network calls.

```
uv tool install git+https://github.com/LCMJMC/stray
```

With pipx: `pipx install git+https://github.com/LCMJMC/stray`. To remove it: `uv tool uninstall strays` (the package is called `strays`, the command `stray`).

Then try it on your own tests, for example `stray run -- npm test`.

## Use

```
stray run [--strict] [--json FILE] [--clean] -- COMMAND [ARGS...]
stray explain [PROJECT_DIR] [--json FILE]
```

`stray run` gives the command its own empty temp folder (through TEMP, TMP and TMPDIR) and looks at what is still in it afterwards. It never kills a process and never edits your code. The report goes to stderr, so the command's stdout can still be piped.

- Nothing is deleted unless you ask. If anything is left, or processes from the run are still going, the folder is kept and the report says where. `--clean` deletes that run's folder after the report, with everything in it, including anything the command moved there. It does not when such processes exist or could not be checked, the command wrote files next to its temp folder, or the command moved or replaced the folder. The report then says why it was kept.
- The exit code is the command's own. `--strict` changes one case: 97 when the command succeeded but left something behind. 2 is a usage error, or Stray could not make its own folder and did not run the command. 127 means the command was not found or could not be started.
- `--json FILE` writes the full report for a script or a coding agent.

`stray explain` looks at what is already in your temp folder and finds lines in a project that likely made it, by matching name prefixes. Another project could use the same prefix, so treat it as a lead. It only reads.

## How sure is the line?

A line with no mark is exact: it made the call, the text of that line contains the name of the call, and the code that ran matches the file on disk. Anything less is marked `(approximate)`. Examples: a dependency made the folder and the line shown is where your code called it, the file was edited during the run, Python may have run an old `.pyc`, a loader changed the code before it ran, a source map points to another file or does not fit the code that ran, two lines raced to make the same folder, or an event loop made the call later. Entries with no evidence are listed as `not traced`.

One thing is taken on trust: when a tool such as Vitest transforms a file and supplies a source map back to it, Stray checks that the mapped spot is a call of the right name, but it cannot check the map itself.

## What it does not see

- Files written outside the temp folder, including hardcoded paths such as `C:\Temp`, and tools that ignore TEMP.
- Source lines for Deno, Bun, .NET, Go, Rust or other native programs. Their leftovers are still found, but show as `not traced`. The same goes for code passed to `node -e`, and for programs that clear NODE_OPTIONS or PYTHONPATH.
- Processes started for the command by something already running, such as a Windows service or a scheduled task, and processes that ask Windows to leave the command's job.
- Source lines under Node's permission model. `stray run -- node --permission ...` runs untraced.

Also worth knowing:

- If the command itself starts `node --permission`, that inner Node can fail with `ERR_ACCESS_DENIED`, because it may not read Stray's hook.
- The hooks run inside your Node and Python programs. A program that inspects itself can notice them, for example through its loaded modules or its own audit hook. When a Node program dies from an uncaught file error, Node's message is the same, but the code excerpt above it is missing and a long stack can be one line shorter.
- Caches that tools keep in temp start empty inside a run, so the first seconds can be slower.
- Kept folders stay in `%LOCALAPPDATA%\stray` until you delete them.
- Windows only.

## Status

Version 0.1, tested on one Windows 11 PC with NTFS. Not tested: symbolic links to folders, mounted volumes and other file systems. Stray is not a sandbox, so only run commands you trust.

`python tests/acceptance.py` runs the full check. It needs Node, npm and uv as well, and writes only to `tests/.work`.

## License

[MIT](LICENSE)
