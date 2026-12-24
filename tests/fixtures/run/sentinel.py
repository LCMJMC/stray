import _winapi
import os
import sys
import tempfile

d = tempfile.mkdtemp(prefix="sfx-sent-py-")
_winapi.CreateJunction(sys.argv[1], os.path.join(d, "nested"))
_winapi.CreateJunction(sys.argv[1], os.path.join(tempfile.gettempdir(), "sfx-sent-pyj"))
os.link(os.path.join(sys.argv[1], "ro.txt"), os.path.join(d, "hard-link"))
