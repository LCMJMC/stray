import tempfile


def scratch(name):
    return tempfile.mkdtemp(prefix=f"sfx-pyhelper-{name}-")  # LEAK:py-helper
