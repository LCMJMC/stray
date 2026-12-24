import tempfile

tempfile.mkdtemp(prefix="sfx-venv-")  # LEAK:py-venv
