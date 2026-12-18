from pathlib import Path

import pytest
from grid_console.config import Settings


def test_api_url_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GRID_API_URL", raising=False)
    assert Settings().grid_api_url == "http://127.0.0.1:8000"

    (tmp_path / ".env").write_text(
        "ALLOCATION_STRATEGY=partial\nGRID_API_URL=http://localhost:9000\n", encoding="utf-8"
    )
    assert Settings().grid_api_url == "http://localhost:9000"

    monkeypatch.setenv("GRID_API_URL", "https://grid.example.com")
    assert Settings().grid_api_url == "https://grid.example.com"
