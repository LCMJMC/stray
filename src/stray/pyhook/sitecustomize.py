# Loaded into every Python process of a run through PYTHONPATH. It notes which
# source line created each top-level entry of the redirected temp folder and
# which line started each child process. Every failure here is swallowed.
# Plain old syntax on purpose: this must load in any Python 3.
import os
import sys


def _install(run_dir):
    import atexit
    import time
    from _thread import allocate_lock, get_ident
    from itertools import islice

    temp = os.path.join(run_dir, "t") + os.sep
    temp_key = os.path.normcase(temp)
    log = os.path.join(run_dir, "log", "p%d.log" % os.getpid())
    # event -> position of the created path in its arguments. Only the events right before a
    # system call: tempfile, shutil and pathlib all end up in one of these.
    creates = {
        "os.mkdir": 0, "open": 0, "os.rename": 1, "os.symlink": 1, "os.link": 1,
        "_winapi.CopyFile2": 1, "_winapi.CreateJunction": 1, "sqlite3.connect": 0,
    }
    # Events fire before the call, which may still fail. Each item waits for proof:
    # [number, name, thread, time before, time after, expected file id, tries left]
    pending = []
    busy = set()
    lock = allocate_lock()
    state = {"count": 0, "moved": False}

    def write(event):
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0))
        try:
            os.write(fd, (ascii(event) + "\n").encode("ascii"))
        finally:
            os.close(fd)

    def inside(path):
        # Path below the temp folder, as a list of names.
        if isinstance(path, int):
            return []
        path = os.fsdecode(path)
        if path.startswith("file:"):  # sqlite URI
            path = path[5:].split("?")[0]
            if path.startswith("///"):
                path = path[3:]
        path = os.path.abspath(path)
        if path.startswith("\\\\?\\"):
            path = path[4:]
        if os.path.normcase(path[:len(temp)]) != temp_key:
            return []
        return [part for part in path[len(temp):].split(os.sep) if part]

    def span_of(frame):
        # (line, end line, column, end column) of the call being made. Python 3.11 and later.
        try:
            return next(islice(frame.f_code.co_positions(), frame.f_lasti // 2, None))
        except Exception:
            return None

    def file_of(frame):
        file = frame.f_code.co_filename
        if file.startswith("<") or os.path.isabs(file):
            return file
        if not state["moved"]:
            return os.path.abspath(file)
        # Relative to the folder that was current when it was loaded. The module may still know.
        full = frame.f_globals.get("__file__")
        if isinstance(full, str) and os.path.isabs(full) and full.endswith(os.sep + os.path.normpath(file)):
            return full
        return "<%s>" % file

    def stack_from(frame):
        frames = []
        while frame is not None and len(frames) < 60:
            name = frame.f_code.co_name
            if name in ("__init__", "__new__", "__call__", "__enter__"):
                name = type(frame.f_locals.get("self")).__name__
            frames.append((file_of(frame), frame.f_lineno, name, span_of(frame)))
            frame = frame.f_back
        return frames

    def confirm(frame, me=None):
        # me: the thread that is here now, so its earlier calls are over. None: all are over.
        for item in pending[:]:
            number, name, thread, before, after, expected, tries = item
            made, sure = False, True
            try:
                info = os.lstat(temp + name)
                if expected is not None:
                    made = info.st_ino == expected
                else:
                    # Made later than the call: by something else. A file made again soon after a
                    # delete gets its old creation time back from Windows, but not its old mtime.
                    born = getattr(info, "st_birthtime", info.st_ctime)
                    made = born <= after + 1
                    sure = any(before - 0.05 <= t <= after + 1 for t in (born, info.st_mtime))
            except OSError:
                pass
            item[6] = tries - 1
            if made:
                write({"k": "ino", "id": number, "ino": str(info.st_ino), "sure": sure})
            elif me is None or thread == me:
                write({"k": "failed", "id": number})
            elif tries > 1:  # else unknown: the other thread is slow, or gone
                continue
            pending.remove(item)

    class Pid(object):
        # Stands in for Popen.pid. subprocess sets it right after the process has started,
        # which is the only moment that ties a process id to a source line for certain.
        def __get__(self, popen, owner=None):
            try:
                return popen.__dict__["pid"]
            except (AttributeError, KeyError):
                raise AttributeError("pid")

        def __set__(self, popen, pid):
            popen.__dict__["pid"] = pid
            guarded(started, pid, "Popen")

        def __delete__(self, popen):
            popen.__dict__.pop("pid", None)

    def started(frame, pid, api):
        if (frame.f_code.co_name == "_execute_child") != (api == "Popen"):
            return  # a pid set by hand, or the CreateProcess inside Popen
        write({"k": "spawn", "t": time.time(), "pid": pid, "ppid": os.getpid(), "api": api, "stack": stack_from(frame)})

    def handle(frame, event, args):
        confirm(frame, get_ident())
        if frame is None:
            return  # Python itself, before any code runs
        if event == "os.chdir":
            state["moved"] = True
        elif event == "subprocess.Popen":
            popen = sys.modules["subprocess"].Popen
            if "pid" not in popen.__dict__:
                popen.pid = Pid()
        elif event == "_winapi.CreateProcess":
            started(frame, None, "CreateProcess")
        if event not in creates:
            return
        if event == "open":
            mode, flags = args[1], args[2]
            if not (set(mode) & set("wax") if mode else (flags or 0) & os.O_CREAT):
                return
        names = inside(args[creates[event]])
        if not names:
            return
        name, expected = names[0], None
        moved = event == "os.rename"
        # Below the top level these calls only work inside an entry that is there already.
        if len(names) > 1 or not moved and os.path.lexists(temp + name):
            return
        if moved or event == "os.link":
            try:
                expected = os.lstat(args[0]).st_ino
            except OSError:
                return  # nothing to rename or link: it will fail
        before = time.time()
        state["count"] += 1
        write({"k": "new", "id": state["count"], "t": before, "name": name, "ino": None,
               "api": event.split(".")[-1], "moved": moved, "stack": stack_from(frame)})
        pending.append([state["count"], name, get_ident(), before, time.time(), expected, 100])

    def guarded(function, *args):
        me = get_ident()
        if me in busy:
            return
        busy.add(me)
        try:
            # Only here, because looking up a frame is an audit event too.
            try:
                frame = sys._getframe(2)  # what called the hook
            except ValueError:
                frame = None
            if lock.acquire(True, 1):  # rather a missing line than a program that hangs
                try:
                    function(frame, *args)
                finally:
                    lock.release()
        except Exception:
            pass
        finally:
            busy.discard(me)

    others = ("subprocess.Popen", "_winapi.CreateProcess", "os.chdir")

    def hook(event, args):
        if pending or event in creates or event in others:
            guarded(handle, event, args)

    write({"k": "proc", "pid": os.getpid(), "ppid": os.getppid(),
           "lib": os.path.dirname(os.path.abspath(os.__file__))})
    atexit.register(guarded, confirm)
    sys.addaudithook(hook)


def _chain():
    # Step aside and load the sitecustomize that would have been found without Stray.
    here = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p)) != here]
    mine = sys.modules.pop("sitecustomize", None)
    try:
        import sitecustomize  # noqa: F401
    except ImportError as e:
        if getattr(e, "name", None) != "sitecustomize":
            raise
    finally:
        if mine is not None:
            sys.modules.setdefault("sitecustomize", mine)


try:
    if os.environ.get("STRAY_DIR") and hasattr(sys, "addaudithook"):
        _install(os.environ["STRAY_DIR"])
except Exception:
    pass
_chain()
