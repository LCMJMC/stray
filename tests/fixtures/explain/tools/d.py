import tempfile
from tempfile import TemporaryDirectory, mkdtemp

mkdtemp(prefix="sfx-ex-py-dir-")  # LEAK:ex-py-dir
tempfile.mkstemp(prefix='sfx-ex-py-file-')  # LEAK:ex-py-file
tempfile.NamedTemporaryFile(delete=False, prefix="sfx-ex-py-named-")  # LEAK:ex-py-named
TemporaryDirectory(prefix="sfx-ex-py-tmpdir-")  # LEAK:ex-py-tmpdir
tempfile.mkstemp(suffix=".json", prefix="sfx-ex-py-suffix-")  # LEAK:ex-py-suffix
