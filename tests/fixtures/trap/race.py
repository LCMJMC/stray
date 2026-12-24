# Two lines race to make the same folder. Its name then says which one won.
import os
import tempfile
import threading

won = {}


def first(barrier, path):
    barrier.wait()
    try:
        os.mkdir(path)  # LEAK:race-first
        won[path] = "first"
    except FileExistsError:
        pass


def second(barrier, path):
    barrier.wait()
    try:
        os.mkdir(path)  # LEAK:race-second
        won[path] = "second"
    except FileExistsError:
        pass


for i in range(30):
    b, p = threading.Barrier(2), os.path.join(tempfile.gettempdir(), "sfx-race-%d" % i)
    threads = [threading.Thread(target=f, args=(b, p)) for f in (first, second)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
for p, winner in won.items():
    os.rename(p, "%s-%s" % (p, winner))
