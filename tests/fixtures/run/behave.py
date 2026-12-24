# Must print the same with and without the hook. Leaves nothing behind.
import builtins
import json
import os
import sys
import tempfile
import traceback

out = {"usersite": getattr(builtins, "SFX_USER_SITE", None), "path": sys.path, "argv": sys.argv[1:]}
missing = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-such-dir", "x")
for name, call in (("mkdir", lambda: os.mkdir(missing)), ("open", lambda: open(missing, "w"))):
    try:
        call()
    except OSError as e:
        out[name] = [type(e).__name__, e.errno, [f"{os.path.basename(f.filename)}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)]]
with tempfile.TemporaryDirectory(prefix="sfx-clean-behave-") as d:
    open(os.path.join(d, "x"), "w").close()
print(json.dumps(out, indent=1))
