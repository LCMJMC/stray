# Args: what to do, and a folder outside Stray's own. Changes Stray's folders from inside the command.
import _winapi
import os
import subprocess
import sys

what, other = sys.argv[1:]
temp = os.environ["TEMP"]
log = os.path.join(os.environ["STRAY_DIR"], "log")


def write(path, text="keep me"):
    with open(path, "w") as f:
        f.write(text)


if what in ("t", "log"):
    place = temp if what == "t" else log
    mine = os.path.join(other, "mine")
    os.mkdir(mine)
    write(os.path.join(mine, "p1.log"))
    os.rename(place, os.path.join(other, "moved"))
    os.rename(mine, place)
elif what == "file":
    os.rmdir(temp)
    write(temp)
elif what == "junction":
    write(os.path.join(other, "keep.txt"))
    os.rmdir(temp)
    _winapi.CreateJunction(other, temp)
elif what == "names":
    write(os.path.join(temp, "only"), "x")
    write("\\\\?\\" + os.path.join(temp, "only."))
    write("\\\\?\\" + os.path.join(temp, "only "))
elif what == "denied":
    write(os.path.join(temp, "keep.txt"))
    subprocess.run(["icacls", temp, "/deny", "*S-1-1-0:(RD)"], check=True, stdout=subprocess.DEVNULL)
