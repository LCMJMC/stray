# Args: what to do, a folder outside Stray's own, then Stray's arguments. Runs Stray, and changes its
# folders at the moment it deletes them.
import _winapi
import os
import sys

from stray import cli, win

what, other = sys.argv[1:3]
remove, Job = cli.remove_run_dir, win.Job


def write(path):
    with open(path, "w") as f:
        f.write("keep me")


def meddled_remove(run_dir, *rest):
    if what == "late":
        write(os.path.join(run_dir, "t", "late.txt"))
    elif what in ("beside", "start"):
        write(os.path.join(run_dir, "late.txt"))
    elif what.startswith("swap"):
        place = os.path.join(run_dir, "t") if what == "swap" else os.path.dirname(run_dir)
        inside = os.path.join(other, os.path.relpath(os.path.join(run_dir, "t"), place))
        os.makedirs(inside, exist_ok=True)
        write(os.path.join(inside, "leak"))
        done = []

        def on_event(event, args):
            if event == "os.scandir" and str(args[0]).endswith("\\t") and not done:
                done.append(1)
                print("meddled", file=sys.stderr)
                try:
                    os.rename(place, place + "-moved")
                    _winapi.CreateJunction(other, place)
                except OSError:
                    pass  # Stray holds it
        sys.addaudithook(on_event)
    return remove(run_dir, *rest)


def meddled_job(*args):
    if what == "start":
        raise OSError("not today")
    job = Job(*args)
    job.watching = job.watching and what != "unwatched"
    return job


cli.remove_run_dir, win.Job = meddled_remove, meddled_job
sys.argv[1:] = sys.argv[3:]
cli.main()
