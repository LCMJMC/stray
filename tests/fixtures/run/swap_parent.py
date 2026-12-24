# Puts a junction where Stray's own folder was, leading to a folder with the same names in it.
import _winapi
import os
import sys

run_dir = os.environ["STRAY_DIR"]
root = os.path.dirname(run_dir)
decoy = os.path.join(sys.argv[1], os.path.basename(run_dir), "t")
os.makedirs(decoy)
with open(os.path.join(decoy, "sentinel.txt"), "w") as f:
    f.write("keep me")
os.rename(root, root + "-moved")
_winapi.CreateJunction(sys.argv[1], root)
