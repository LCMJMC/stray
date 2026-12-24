import os
import tempfile


def scratch(label):
    return tempfile.mkdtemp(prefix=f"sfx-pydep-{label}-")


def save(label):
    with open(os.path.join(tempfile.gettempdir(), f"sfx-pydep-{label}.json"), "w") as f:
        f.write("{}")
