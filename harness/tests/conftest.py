import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def offline_tokens(monkeypatch):
    """tiktoken downloads its tables. Tests must not depend on the network."""
    import tiktoken

    def unavailable(_name):
        raise OSError("offline")

    monkeypatch.setattr(tiktoken, "get_encoding", unavailable)
