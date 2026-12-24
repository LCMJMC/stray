# The same relative script name means another file after a chdir.
import os
import runpy
import tempfile

os.chdir("a")
go = runpy.run_path("job.py")["go"]
os.chdir("../b")
go()
tempfile.mkdtemp(prefix="sfx-cd-main-")  # LEAK:cd-main
