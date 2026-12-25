"""For all tests, also those in the folders below."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pdfthai import savedsignatures


@pytest.fixture(autouse=True)
def no_signatures_yet(tmp_path_factory, monkeypatch):
    """Tests remember signatures in a folder of their own, never in that of the person who runs them."""
    kept = tmp_path_factory.mktemp("kept") / "signatures"
    monkeypatch.setattr(savedsignatures, "folder", lambda: kept)
    return kept
