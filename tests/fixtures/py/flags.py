# run with -S or -I: no hook can load, the leftovers must still be found
import tempfile

tempfile.mkdtemp(prefix="sfx-flags-dir-")  # LEAK:py-flags-dir
open(tempfile.gettempdir() + "/sfx-flags-file", "w").close()  # LEAK:py-flags-file
