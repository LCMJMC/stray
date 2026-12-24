import os
import tempfile

d = tempfile.TemporaryDirectory(prefix="sfx-pycrash-")  # LEAK:py-crash-tmpdir
open(os.path.join(d.name, "x"), "w").close()
os._exit(3)
