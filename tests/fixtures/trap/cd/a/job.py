import tempfile


def go():
    return tempfile.mkdtemp(prefix="sfx-cd-a-")  # LEAK:cd-a
