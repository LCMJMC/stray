import tempfile
from tempfile import mkdtemp as make_dir


def mkdtemp_for(label):
    return tempfile.mkdtemp(prefix=f"sfx-trap-pywrap-{label}-")  # LEAK:trap-pywrap


mkdtemp_for("a")  # tempfile.mkdtemp happens inside
make_dir(prefix="sfx-trap-pyalias-")  # LEAK:trap-pyalias
