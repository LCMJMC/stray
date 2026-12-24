# Args: path of the file to write, seen from the folder that holds the temp folder
import os
import sys
import tempfile

with open(os.path.join(os.path.dirname(tempfile.gettempdir()), sys.argv[1]), "w") as f:
    f.write("keep me")
