import ctypes
import sys
import tempfile

if len(sys.argv) > 2:
    tempfile.mkdtemp(prefix="sfx-exit-")
exit_process = ctypes.windll.kernel32.ExitProcess
exit_process.argtypes = [ctypes.c_uint]
exit_process(int(sys.argv[1], 0))
