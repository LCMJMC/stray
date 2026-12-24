import json
import os
import socket
import sys
import time

s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen()
with open(sys.argv[1] + ".part", "w") as f:
    json.dump({"pid": os.getpid(), "port": s.getsockname()[1]}, f)
os.replace(sys.argv[1] + ".part", sys.argv[1])
time.sleep(120)
