import subprocess
import sys
import tempfile

tempfile.mkdtemp(prefix="sfx-secret-")
subprocess.run([sys.executable, "-c", "pass", "--password", "sfx-hunter2"])
