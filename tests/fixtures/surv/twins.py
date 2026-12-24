# The same command started from three lines. Prints which pid came from which marker.
import json
import os
import subprocess
import sys

code = "import sys, time; time.sleep(float(sys.argv[1]))"
cmd = [sys.executable, "-c", '"%s"' % code, "4"]
line = subprocess.list2cmdline([sys.executable, "-c", code, "4"])
pids = {}
pids["twin-a"] = subprocess.Popen(line).pid  # LEAK:twin-a
pids["twin-b"] = subprocess.Popen(line).pid  # LEAK:twin-b
os.spawnv(os.P_NOWAIT, sys.executable, cmd)
print(json.dumps(pids))
