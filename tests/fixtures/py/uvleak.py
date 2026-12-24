import tempfile

tempfile.mkdtemp(prefix="sfx-uv-")  # LEAK:py-uv
