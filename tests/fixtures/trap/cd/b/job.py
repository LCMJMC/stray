import tempfile


def go():
    return tempfile.mkdtemp(prefix="sfx-cd-b-")
