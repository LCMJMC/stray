import os
import subprocess
import sys

body = os.path.join(os.path.dirname(os.path.abspath(__file__)), "child_body.py")
subprocess.run([sys.executable, body, "direct"], check=True)
subprocess.run(f'"{sys.executable}" "{body}" shelled', shell=True, check=True)
