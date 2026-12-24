"""The Windows parts: finding and quoting the command, the job object, process details."""
import ctypes as C
import ctypes.wintypes as W
import os
import re
import socket
import subprocess

_k = C.WinDLL("kernel32", use_last_error=True)
_n = C.WinDLL("ntdll")
_ip = C.WinDLL("iphlpapi")
_k.CreateJobObjectW.restype = W.HANDLE
_k.CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]
_k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
_k.QueryInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p]
_k.OpenProcess.restype = W.HANDLE
_k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
_k.CloseHandle.argtypes = [W.HANDLE]
_k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
_k.GetProcessTimes.argtypes = [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4
_n.NtResumeProcess.argtypes = [W.HANDLE]
_n.NtQueryInformationProcess.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.ULONG, C.POINTER(W.ULONG)]
_k.CreateFileW.restype = W.HANDLE
_k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
_k.GetFileInformationByHandleEx.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
_k.IsProcessInJob.argtypes = [W.HANDLE, W.HANDLE, C.POINTER(W.BOOL)]
_k.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
_k.SetFileInformationByHandle.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
_ip.GetExtendedTcpTable.argtypes = [C.c_void_p, C.POINTER(W.DWORD), W.BOOL, W.ULONG, C.c_int, W.ULONG]


class _Pids(C.Structure):
    _fields_ = [("assigned", W.DWORD), ("n", W.DWORD), ("ids", C.c_size_t * 4096)]


class _Accounting(C.Structure):
    _fields_ = [("times", C.c_longlong * 4), ("faults", W.DWORD), ("total", W.DWORD),
                ("active", W.DWORD), ("terminated", W.DWORD)]


class _Basic(C.Structure):
    _fields_ = [("status", C.c_void_p), ("peb", C.c_void_p), ("affinity", C.c_void_p),
                ("priority", C.c_void_p), ("pid", C.c_void_p), ("parent", C.c_void_p)]


# ---- command ----

def find_command(name):
    """Full path of a command the way cmd.exe would find it, or None."""
    exts = [e.lower() for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e]
    if os.path.splitext(name)[1].lower() in exts:
        exts = [""]
    if os.path.dirname(name) or os.path.splitdrive(name)[0]:
        folders = [""]
    else:
        # PATH first, so a file in the current folder cannot take the place of a real tool.
        folders = [p.strip('"') for p in os.environ.get("PATH", "").split(os.pathsep) if p.strip('"')]
        folders.append(os.getcwd())
    for folder in folders:
        for ext in exts:
            path = os.path.join(folder, name + ext)
            if os.path.isfile(path):
                return os.path.abspath(path)
    return None


_META = re.compile(r'([()\][%!^"`<>&|;, *?])')


def command_line(path, args, typed):
    """(program, command line) for CreateProcess."""
    if os.path.splitext(path)[1].lower() in (".exe", ".com"):
        return path, subprocess.list2cmdline([typed, *args])
    # Everything else goes through cmd.exe, quoted by the rules of the cross-spawn package.
    # A batch file that only forwards %* has its arguments parsed a second time.
    twice = False
    if path.lower().endswith((".cmd", ".bat")):
        with open(path, encoding="utf-8", errors="replace") as f:
            body = f.read(100_000)
        twice = "%*" in body and not re.search(r"%(~[a-z$:]*)?[1-9]", body, re.I)
    parts = [_META.sub(r"^\1", os.path.normpath(path))]
    for arg in args:
        if "\n" in arg or "\r" in arg:
            raise ValueError("a line break in an argument cannot be passed to a .cmd or .bat file")
        if arg and not re.search(r'[\s"&|<>()^%!]', arg):
            parts.append(arg)  # a batch file sees the quotes, so if "%1"=="x" must not get any
            continue
        arg = re.sub(r'(\\*)"', r'\1\1\\"', arg)
        arg = '"' + re.sub(r"(\\+)$", r"\1\1", arg) + '"'
        for _ in range(1 + twice):
            arg = _META.sub(r"^\1", arg)
        parts.append(arg)
    shell = os.environ.get("COMSPEC") or os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
    return shell, 'cmd.exe /d /s /c "%s"' % " ".join(parts)


# ---- job ----

class Job:
    """Starts one command inside a new job object and can list what is still running in it."""

    def __init__(self, program, line):
        # The child is put in the job, not Stray itself: the launchers made by uv and venv hold
        # Stray in a kill-on-close job, and survivors would otherwise be killed along with it.
        self.handle = _k.CreateJobObjectW(None, None)
        self.child = subprocess.Popen(line, executable=program, creationflags=4)  # suspended
        process = int(self.child._handle)
        if self.handle and _may_break_away(process):
            limits = C.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            W.DWORD.from_buffer(limits, 16).value = 0x800  # JOB_OBJECT_LIMIT_BREAKAWAY_OK
            _k.SetInformationJobObject(self.handle, 9, limits, len(limits))
        self.watching = bool(self.handle and _k.AssignProcessToJobObject(self.handle, process))
        if _n.NtResumeProcess(process) != 0:
            self.child.kill()  # it never ran an instruction
            raise OSError("Windows did not let the command start")

    def started(self):
        info = _Accounting()
        _k.QueryInformationJobObject(self.handle, 1, C.byref(info), C.sizeof(info), None)
        return info.total or 1

    def alive(self):
        """Details of every process still in the job, without console hosts."""
        if not self.watching:
            return []
        info = _Pids()
        _k.QueryInformationJobObject(self.handle, 3, C.byref(info), C.sizeof(info), None)
        found = [_process(pid) for pid in info.ids[:info.n]]
        return [p for p in found if p and p["name"].lower() not in ("conhost.exe", "openconsole.exe")]


def _may_break_away(process):
    """Whether this process could start others outside its job if Stray added none."""
    inside = W.BOOL(True)
    _k.IsProcessInJob(process, None, C.byref(inside))
    if not inside:
        return True
    # ponytail: Windows only shows the limits of Stray's own job. Under a uv or venv launcher that is
    # the launcher's, so a job further out that does allow it counts as one that does not.
    limits = C.create_string_buffer(144)
    _k.QueryInformationJobObject(None, 9, limits, len(limits), None)
    return bool(W.DWORD.from_buffer(limits, 16).value & 0x800)


def _process(pid):
    h = _k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        name = C.create_unicode_buffer(32768)
        size = W.DWORD(len(name))
        _k.QueryFullProcessImageNameW(h, 0, name, C.byref(size))
        basic = _Basic()
        _n.NtQueryInformationProcess(h, 0, C.byref(basic), C.sizeof(basic), None)
        buf = C.create_string_buffer(70_000)
        line = ""
        if _n.NtQueryInformationProcess(h, 60, buf, len(buf), None) == 0:  # a UNICODE_STRING
            length = C.c_ushort.from_buffer(buf).value
            start = C.c_void_p.from_buffer(buf, C.sizeof(C.c_void_p)).value
            if start:
                line = C.string_at(start, length).decode("utf-16-le", "replace")
        t = [W.FILETIME() for _ in range(4)]
        _k.GetProcessTimes(h, *(C.byref(x) for x in t))
        if t[1].dwLowDateTime or t[1].dwHighDateTime:
            return None  # already ended
        created = ((t[0].dwHighDateTime << 32) + t[0].dwLowDateTime) / 1e7 - 11644473600
        return {"pid": pid, "name": os.path.basename(name.value) or "?", "command_line": line,
                "parent": basic.parent or 0, "created": created}
    finally:
        _k.CloseHandle(h)


def listening_ports():
    """{pid: sorted TCP ports it listens on}"""
    ports = {}
    # address family, words per row, position of the port and of the pid in a row
    for family, words, port_at, pid_at in ((socket.AF_INET, 6, 2, 5), (socket.AF_INET6, 14, 5, 13)):
        size = W.DWORD(0)
        for _ in range(5):
            buf = C.create_string_buffer(size.value + 4096)
            size = W.DWORD(len(buf))
            if _ip.GetExtendedTcpTable(buf, C.byref(size), False, family, 3, 0) == 0:
                table = C.cast(buf, C.POINTER(W.DWORD))
                for i in range(table[0]):
                    row = 1 + i * words
                    ports.setdefault(table[row + pid_at], set()).add(socket.ntohs(table[row + port_at] & 0xFFFF))
                break
    return {pid: sorted(p) for pid, p in ports.items()}


def change_time(path):
    """When a file or its details last changed. Unlike the modification time, programs cannot easily set it."""
    # read attributes only; share everything; open existing
    h = _k.CreateFileW(path, 0x80, 7, None, 3, 0x02000000, None)
    if h == W.HANDLE(-1).value:
        return float("inf")
    try:
        times = (C.c_longlong * 5)()  # FILE_BASIC_INFO: created, read, written, changed, attributes
        if not _k.GetFileInformationByHandleEx(h, 0, times, C.sizeof(times)):
            return float("inf")
        return times[3] / 1e7 - 11644473600
    finally:
        _k.CloseHandle(h)


def delete(path, made=None, wanted=lambda name: True):
    """Delete a file, a link itself, or a folder with the entries in it whose names are wanted.

    Each one is held open from the check until it is gone. Windows lets nobody rename, delete or replace
    a held folder or its parents, so a folder swapped for a link or for another folder is never entered.
    A folder that still has something in it stays. made is the lstat result the path has to have.
    ponytail: a raw reparse call can still turn a held empty folder into a junction. No tool does that.
    """
    # DELETE and read attributes; others may read and write but not delete; open existing; the link itself, and folders too
    h = _k.CreateFileW(path, 0x10080, 3, None, 3, 0x02200000, None)
    if h == W.HANDLE(-1).value:
        raise C.WinError(C.get_last_error())
    try:
        if made and not os.path.samestat(os.lstat(path), made):
            raise OSError(f"{path} was replaced")
        details = (W.DWORD * 2)()  # FILE_ATTRIBUTE_TAG_INFO: attributes, reparse tag
        if not _k.GetFileInformationByHandleEx(h, 9, details, C.sizeof(details)):
            raise C.WinError(C.get_last_error())
        if details[0] & 0x410 == 0x10:  # a folder, and not a link
            with os.scandir(path) as found:
                entries = [e.path for e in found if wanted(e.name)]
            for entry in entries:
                delete(entry)
        # Clearing the read-only flag first would also clear it on every other hard link of the file.
        flags = W.DWORD(0x1 | 0x2 | 0x10)  # delete, POSIX semantics, ignore the read-only flag
        if not _k.SetFileInformationByHandle(h, 21, C.byref(flags), C.sizeof(flags)):
            raise C.WinError(C.get_last_error())
    finally:
        _k.CloseHandle(h)


def enable_colour(stream):
    """True when the stream is a console that understands colour codes."""
    if os.environ.get("NO_COLOR") or not stream.isatty():
        return False
    try:
        import msvcrt
        handle, mode = W.HANDLE(msvcrt.get_osfhandle(stream.fileno())), W.DWORD()
        return bool(_k.GetConsoleMode(handle, C.byref(mode)) and _k.SetConsoleMode(handle, mode.value | 4))
    except (OSError, ValueError):
        return False
