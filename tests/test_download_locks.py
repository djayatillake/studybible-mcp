"""Downloading the live database leaves the server's SQLite locks in place.

POSIX drops all of a process's locks on a file when the process closes any
descriptor of it. The server used to open and close its own database for each
download, so the next outside process to use the database (a repair patch)
believed nobody else had it open and deleted the -wal and -shm files that the
server was still using. Lookups then failed with "database disk image is
malformed" until a restart (26 December 2026).
"""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from study_bible_mcp import server

URL = "/download/study_bible.db"
OUTSIDE_WRITER = """
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute("UPDATE lexicon SET word = 'after'")
conn.commit()
conn.close()
"""


def _create(path: Path, word: str = "before") -> None:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE lexicon (word TEXT, filler BLOB)")
    conn.executemany("INSERT INTO lexicon VALUES (?, randomblob(3000))", [(word,)] * 200)
    conn.commit()
    conn.close()


@pytest.fixture
def database(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "study_bible.db"
    _create(path)
    monkeypatch.setattr(server, "get_db_path", lambda: path)
    return path


@pytest.fixture
def client(database) -> TestClient:
    return TestClient(Starlette(routes=server._make_shared_routes()))


# This test must not open the database file itself (read_bytes, say): closing it
# would drop this process's locks, which is the fault under test.
@pytest.mark.skipif(os.name != "posix", reason="POSIX locks")
@pytest.mark.parametrize("headers", [{}, {"Range": "bytes=0-99"}], ids=["whole", "range"])
def test_an_outside_writer_leaves_the_servers_wal_alone_after_a_download(
    database, client, headers
):
    conn = sqlite3.connect(database)
    try:
        words = "SELECT DISTINCT word FROM lexicon"
        assert conn.execute(words).fetchall() == [("before",)]
        wal = database.with_name(database.name + "-wal")
        assert wal.exists()

        for _ in range(2):
            assert client.get(URL, headers=headers).status_code in (200, 206)
        subprocess.run([sys.executable, "-c", OUTSIDE_WRITER, str(database)], check=True)

        assert wal.exists(), "the outside writer deleted the -wal file the server is using"
        assert conn.execute(words).fetchall() == [("after",)]
        assert conn.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    finally:
        conn.close()


def test_the_whole_file_is_sent(database, client):
    content = database.read_bytes()
    response = client.get(URL)

    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-length"] == str(len(content))
    assert response.headers["content-type"] == "application/x-sqlite3"
    assert response.headers["content-disposition"] == 'attachment; filename="study_bible.db"'
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["x-data-license-notice"] == server.DATABASE_LICENSE_NOTICE


def test_head_sends_the_headers_without_the_file(database, client):
    response = client.head(URL)

    assert response.status_code == 200
    assert response.content == b""
    assert response.headers["content-length"] == str(database.stat().st_size)
    assert response.headers["etag"] == client.get(URL).headers["etag"]


def test_a_broken_off_download_can_be_resumed(database, client):
    content = database.read_bytes()
    size = len(content)
    etag = client.head(URL).headers["etag"]

    for value, start, end in (
        ("bytes=100-299", 100, 300),
        (f"bytes={size - 50}-", size - 50, size),
        ("bytes=-50", size - 50, size),
        (f"bytes=10-{size + 1000}", 10, size),
    ):
        response = client.get(URL, headers={"Range": value, "If-Range": etag})
        assert response.status_code == 206, value
        assert response.headers["content-range"] == f"bytes {start}-{end - 1}/{size}"
        assert response.headers["content-length"] == str(end - start)
        assert response.content == content[start:end], value
        assert response.headers["x-data-license-notice"] == server.DATABASE_LICENSE_NOTICE

    beyond = client.get(URL, headers={"Range": f"bytes={size}-"})
    assert beyond.status_code == 416
    assert beyond.headers["content-range"] == f"bytes */{size}"


def test_a_file_changed_since_is_sent_whole(database, client):
    response = client.get(URL, headers={"Range": "bytes=100-", "If-Range": '"an-older-file"'})

    assert response.status_code == 200
    assert response.content == database.read_bytes()


@pytest.mark.parametrize("value", ["bytes=0-9,20-29", "bytes=9-0", "bytes=-", "lines=0-9"])
def test_a_range_it_does_not_serve_is_ignored(database, client, value):
    response = client.get(URL, headers={"Range": value})

    assert response.status_code == 200
    assert response.content == database.read_bytes()


def test_a_replaced_database_is_the_one_sent(database, client):
    assert client.get(URL).content == database.read_bytes()
    replacement = database.with_name("study_bible.db.new")
    _create(replacement, word="replacement")
    os.replace(replacement, database)

    assert client.get(URL).content == database.read_bytes()


def test_a_missing_database_is_a_404(database, client):
    database.unlink()
    assert client.get(URL).status_code == 404
