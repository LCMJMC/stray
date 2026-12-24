import pathlib
import tempfile

import pytest


@pytest.fixture
def scratch():
    return tempfile.mkdtemp(prefix="sfx-pt-fixture-")  # LEAK:pt-fixture


def test_mkdtemp():
    tempfile.mkdtemp(prefix="sfx-pt-mkdtemp-")  # LEAK:pt-mkdtemp


def test_fixture(scratch):
    pathlib.Path(tempfile.gettempdir(), "sfx-pt-out.txt").write_text(scratch)  # LEAK:pt-write


def test_named():
    tempfile.NamedTemporaryFile(prefix="sfx-pt-named-", delete=False).close()  # LEAK:pt-named


def test_tmp_path(tmp_path):
    (tmp_path / "x").write_text("x")
