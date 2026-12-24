import os
import subprocess
import sys
import time

ready, nonce = sys.argv[1:3]
server = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")
flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
subprocess.Popen([sys.executable, server, ready, nonce], creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # LEAK:surv-py
deadline = time.time() + 30
while not os.path.exists(ready) and time.time() < deadline:
    time.sleep(0.02)
