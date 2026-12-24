import os
import tempfile


def test_tmp_path(tmp_path):
    (tmp_path / "x").write_text("x")


def test_context():
    with tempfile.TemporaryDirectory(prefix="sfx-clean-pt-") as d:
        open(os.path.join(d, "x"), "w").close()
