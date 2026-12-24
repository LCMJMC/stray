import os
import pathlib
import shutil
import sqlite3
import tempfile
from tempfile import mkdtemp, mkstemp

T = tempfile.gettempdir()
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, f"out-{os.getpid()}")


def at(name):
    return os.path.join(T, name)


os.mkdir(OUT)
for n in ("staged", "staged-move"):
    open(os.path.join(OUT, n), "w").close()

tempfile.mkdtemp(prefix="sfx-py-mkdtemp-")  # LEAK:py-mkdtemp
mkdtemp(prefix="sfx-py-from-", suffix=".d")  # LEAK:py-from
os.close(tempfile.mkstemp(prefix="sfx-py-mkstemp-")[0])  # LEAK:py-mkstemp
os.close(mkstemp(".tmp", "sfx-py-mkpos-")[0])  # LEAK:py-mkstemp-pos
tempfile.NamedTemporaryFile(prefix="sfx-py-named-", delete=False).close()  # LEAK:py-named
tempfile.mkdtemp(  # LEAK:py-multiline
    prefix="sfx-py-multiline-",
)
os.mkdir(at("sfx-py-mkdir"))  # LEAK:py-mkdir
os.makedirs(at("sfx-py-makedirs/a/b"))  # LEAK:py-makedirs
open(at("sfx-py-open.txt"), "w").close()  # LEAK:py-open
with open(at("sfx-py-append.log"), "a") as f:  # LEAK:py-append
    f.write("x")
open(at("sfx-py-x.bin"), "xb").close()  # LEAK:py-open-x
pathlib.Path(T, "sfx-py-text.txt").write_text("x")  # LEAK:py-write-text
pathlib.Path(T, "sfx-py-bytes.bin").write_bytes(b"x")  # LEAK:py-write-bytes
pathlib.Path(T, "sfx-py-pathdir").mkdir()  # LEAK:py-path-mkdir
pathlib.Path(T, "sfx-py-touch").touch()  # LEAK:py-touch
shutil.copy(__file__, at("sfx-py-copy.py"))  # LEAK:py-copy
shutil.copyfile(__file__, at("sfx-py-copyfile.py"))  # LEAK:py-copyfile
shutil.copytree(os.path.join(HERE, "..", "data"), at("sfx-py-copytree"))  # LEAK:py-copytree
os.rename(os.path.join(OUT, "staged"), at("sfx-py-renamed-in"))  # LEAK:py-rename-outside
shutil.move(os.path.join(OUT, "staged-move"), at("sfx-py-moved-in"))  # LEAK:py-move
sqlite3.connect(at("sfx-py-db.sqlite")).close()  # LEAK:py-sqlite

made = tempfile.mkdtemp(prefix="sfx-py-rsrc-")  # LEAK:py-rename-inside
os.replace(made, at("sfx-py-rdest"))

os.mkdir(at("sfx-py-again"))
os.rmdir(at("sfx-py-again"))
os.mkdir(at("sfx-py-again"))  # LEAK:py-again

# later writes to or inside an existing entry must not steal the attribution
owner = tempfile.mkdtemp(prefix="sfx-py-owner-")  # LEAK:py-owner
open(os.path.join(owner, "inner"), "w").close()
open(at("sfx-py-open.txt"), "w").close()
