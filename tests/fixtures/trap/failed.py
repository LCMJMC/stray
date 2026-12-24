# Calls that fail, and then something else makes the entry.
import os
import subprocess
import tempfile

T = tempfile.gettempdir()
p = os.path.join(T, "sfx-failed-nested")
try:
    open(os.path.join(p, "index"), "w")
except FileNotFoundError:
    subprocess.run(["cmd", "/c", "mkdir", p], check=True)  # LEAK:failed-nested

p = os.path.join(T, "sfx-failed-flag")


def refuse(path, flags):
    raise OSError("refused")


try:
    open(p, "xb", opener=refuse)
except OSError:
    os.system('echo hi> "%s"' % p)  # LEAK:failed-flag

p = os.path.join(T, "sfx-failed-name")
try:
    os.rename(p + "-missing", p)
except OSError:
    subprocess.run(["cmd", "/c", "mkdir", p], check=True)  # LEAK:failed-name
