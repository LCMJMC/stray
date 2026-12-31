# Stray

Tests and scripts leave junk on your PC: temp folders nobody deletes, servers nobody stops. Everything still passes, so you only notice when the disk is full or a port is taken.

Stray shows you what a command left behind and the exact line of code that did it. Then it helps you fix it, and clears out the old mess.

![Stray running a test command. All tests pass, but it lists a folder, a file and a program that were left behind, each with its line of code and a fix.](docs/demo.png)

## Install

Needs Windows, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/) or pipx. Stray has no other dependencies and makes no network calls.

```
uv tool install git+https://github.com/LCMJMC/stray
```

With pipx: `pipx install git+https://github.com/LCMJMC/stray`. To update: `uv tool upgrade strays`. To remove it: `uv tool uninstall strays` (the package is called `strays`, the command `stray`).

## Three things it does

**Find it.** Put `stray` in front of any command.

```
stray npm test
```

**Fix it.** Add `--copy`, and the fixes go to your clipboard as a task you can paste to an AI coding assistant. It includes the command that checks the result.

```
stray --copy npm test
```

**Clear it out.** See what is old in your temp folder, and delete it if you say yes.

```
stray clean
```

## Details

`stray COMMAND` gives the command its own empty temp folder (through TEMP, TMP and TMPDIR) and looks at what is still in it afterwards. It never stops a program and never edits your code. The report goes to stderr, so the command's stdout can still be piped. Options go before the command:

- `--copy` copies the fixes. The text has file names, lines of your code and the command you ran, so look at it before you paste it somewhere public.
- `--clean` deletes that run's temp folder after the report, with everything in it, including anything the command moved there. It does not when programs from the run are still going or could not be checked, the command wrote files next to its temp folder, or the command moved or replaced the folder. The report then says why it was kept.
- `--strict` is for CI. The exit code is always the command's own, except that with `--strict` it is 97 when the command succeeded but left something behind. 2 is a usage error, or Stray could not make its own folder and did not run the command. 127 means the command was not found or could not be started.
- `--json FILE` writes the full report for a script.

If your command has the same name as one of Stray's own (`run`, `clean`, `explain`, `help`), write `stray run -- COMMAND`.

`stray clean` lists what nobody has made or changed in your temp folder for 7 days, and old folders Stray kept from its earlier runs. It deletes them only after you answer yes, and there is no undo.

- One new file anywhere inside a folder keeps the whole folder. So does a file in it that a program has open.
- Links are left alone, and never followed.
- It refuses to run when TEMP does not point to a folder named Temp or Tmp, or one inside it.
- `--days N` changes the 7 days, `--yes` skips the question, `--json FILE` writes down every name.

`stray explain [PROJECT_DIR]` finds lines in a project that likely made what is already in your temp folder, by matching how the names start. Another project could use the same names, so treat it as a lead. It only reads.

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
- Kept folders stay in `%LOCALAPPDATA%\stray` until you delete them. `stray clean` offers the old ones.
- Windows only.

## Status

Version 0.2, tested on one Windows 11 PC with NTFS. Not tested: symbolic links to folders, mounted volumes and other file systems. Stray is not a sandbox, so only run commands you trust.

`python tests/acceptance.py` runs the full check. It needs Node, npm and uv as well, and writes only to `tests/.work`.

## License

[MIT](LICENSE)
