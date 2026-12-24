# A module changes on disk after it was imported, as when somebody edits during a long run.
import os
import sys
import time

sys.dont_write_bytecode = True
module = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edited_module.py")
one = "\ndef one():\n    return tempfile.mkdtemp(prefix='sfx-edited-one-')\n"
two = "\ndef two():\n    return tempfile.mkdtemp(prefix='sfx-edited-two-')\n"
with open(module, "w") as f:
    f.write("import tempfile\n" + one + two)
import edited_module  # noqa: E402
with open(module, "w") as f:
    f.write("import tempfile\n" + one.replace("one", "new") + one + two)
time.sleep(0.2)
edited_module.two()
