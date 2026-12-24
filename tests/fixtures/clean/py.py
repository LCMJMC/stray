import atexit
import multiprocessing
import os
import shutil
import sys
import tempfile


def work(_):
    with tempfile.TemporaryDirectory(prefix="sfx-clean-mpy-"):
        pass


def main(way):
    if way == "context":
        with tempfile.TemporaryDirectory(prefix="sfx-clean-py-") as d:
            open(os.path.join(d, "x"), "w").close()
        with tempfile.NamedTemporaryFile(prefix="sfx-clean-pyn-") as f:
            f.write(b"x")
    elif way == "remove":
        fd, p = tempfile.mkstemp(prefix="sfx-clean-pys-")
        os.close(fd)
        os.remove(p)
        d = tempfile.mkdtemp(prefix="sfx-clean-pyd-")
        shutil.copy(__file__, d)
        shutil.rmtree(d)
    elif way == "atexit":
        d = tempfile.mkdtemp(prefix="sfx-clean-pya-")
        atexit.register(shutil.rmtree, d)
    elif way == "finalizer":
        main.keep = tempfile.TemporaryDirectory(prefix="sfx-clean-pyf-")  # never closed, removed at exit
    elif way == "raises":
        d = tempfile.mkdtemp(prefix="sfx-clean-pyr-")
        try:
            raise RuntimeError("boom")
        finally:
            os.rmdir(d)
    elif way == "mp":
        with multiprocessing.Pool(2) as pool:
            pool.map(work, range(4))


if __name__ == "__main__":
    main(sys.argv[1])
