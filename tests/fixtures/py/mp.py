import multiprocessing
import tempfile
from concurrent.futures import ProcessPoolExecutor


def work(label):
    tempfile.mkdtemp(prefix=f"sfx-mp-{label}-")  # LEAK:py-mp


if __name__ == "__main__":
    p = multiprocessing.Process(target=work, args=("proc",))
    p.start()
    p.join()
    with multiprocessing.Pool(2) as pool:
        pool.map(work, ["pa", "pb"])
    with ProcessPoolExecutor(1) as ex:
        list(ex.map(work, ["ex"]))
