import sys
import tempfile

tempfile.mkdtemp(prefix=f"sfx-pychild-{sys.argv[1]}-")  # LEAK:py-child
