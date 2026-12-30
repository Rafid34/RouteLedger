import pytest


@pytest.fixture(autouse=True)
def isolated_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUTELEDGER_DB_PATH", str(tmp_path / "ledger.sqlite3"))
    monkeypatch.setenv("ROUTELEDGER_CAP_USD", "0.02")
