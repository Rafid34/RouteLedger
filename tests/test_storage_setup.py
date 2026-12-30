import sqlite3
from contextlib import closing


def test_sqlite_write_survives_reconnect(tmp_path):
    database = tmp_path / "setup.sqlite3"
    with closing(sqlite3.connect(database)) as writer:
        writer.execute("CREATE TABLE probe (value INTEGER NOT NULL)")
        writer.execute("INSERT INTO probe (value) VALUES (?)", (42,))
        writer.commit()

    with closing(sqlite3.connect(database)) as reader:
        assert reader.execute("SELECT value FROM probe").fetchall() == [(42,)]
