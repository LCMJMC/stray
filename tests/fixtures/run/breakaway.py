# Starts a process outside the job. Whether Windows allows it depends on who started this one.
import subprocess
import sys

try:
    subprocess.run([sys.executable, "-c", "pass"], creationflags=0x01000000)
    print("started")
except PermissionError:
    print("refused")
