# Two lines making folders from many threads at once.
import tempfile
from concurrent.futures import ThreadPoolExecutor


def one(i):
    return tempfile.mkdtemp(prefix="sfx-pool-one-")  # LEAK:pool-one


def two(i):
    return tempfile.mkdtemp(prefix="sfx-pool-two-")  # LEAK:pool-two


with ThreadPoolExecutor(8) as ex:
    for i in range(20):
        ex.submit(one, i)
        ex.submit(two, i)
