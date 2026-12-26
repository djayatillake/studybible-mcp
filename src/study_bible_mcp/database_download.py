"""Serve the live database file without dropping the server's SQLite locks.

SQLite marks a database as in use with POSIX locks, which belong to the process:
when the process closes any descriptor of the file, all its locks on it go, those
of its open SQLite connections included. Starlette's FileResponse opens and closes
the file for every download. The next outside process to use the database, such as
a repair patch, then believes nobody else has it open and deletes the -wal and
-shm files the server is still using, and lookups fail with "database disk image
is malformed" until a restart.

So the file is opened for downloads once and that descriptor is never closed.
Downloads share it and read by position. Nothing else in the server may open and
close the database file except through SQLite.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import AsyncIterator, Mapping
from email.utils import formatdate
from pathlib import Path

import anyio
from starlette.requests import Request
from starlette.responses import FileResponse, Response, StreamingResponse

CHUNK_SIZE = 256 * 1024
SINGLE_RANGE = re.compile(r"bytes=(\d*)-(\d*)", re.IGNORECASE)

# (device, inode) -> descriptor. A database moved into the old one's place is a
# new file and gets its own entry. The old descriptor stays open: SQLite still
# has that file open too, until the restart that follows a swap.
_descriptors: dict[tuple[int, int], int] = {}
_opening = threading.Lock()


def _shared_descriptor(path: Path) -> int:
    """The process's one download descriptor of ``path``. Never close it."""
    with _opening:
        info = os.stat(path)
        descriptor = _descriptors.get((info.st_dev, info.st_ino))
        if descriptor is None:
            descriptor = os.open(path, os.O_RDONLY)
            info = os.fstat(descriptor)
            # setdefault: if the file was swapped since the stat for one that is
            # already here, the spare is left open rather than closed
            descriptor = _descriptors.setdefault((info.st_dev, info.st_ino), descriptor)
        return descriptor


def _requested_range(value: str, size: int) -> tuple[int, int] | None:
    """The (start, end) of a single byte range, end exclusive; None to send it all.

    An empty span (start >= end) cannot be satisfied. A header with several ranges
    or none that can be read is ignored, as RFC 9110 allows.
    """
    match = SINGLE_RANGE.fullmatch(value.strip())
    if not match or match.groups() == ("", ""):
        return None
    first, last = match.groups()
    if not first:
        return max(0, size - int(last)), size
    if last and int(last) < int(first):
        return None
    return int(first), min(int(last) + 1, size) if last else size


async def _read(descriptor: int, start: int, end: int) -> AsyncIterator[bytes]:
    while start < end:
        chunk = await anyio.to_thread.run_sync(
            os.pread, descriptor, min(CHUNK_SIZE, end - start), start
        )
        if not chunk:
            raise RuntimeError("The database file became shorter during a download")
        start += len(chunk)
        yield chunk


async def database_response(
    request: Request, path: Path, filename: str, media_type: str, headers: Mapping[str, str]
) -> Response:
    """The database file as a download: whole, or the one range asked for.

    Raises FileNotFoundError if there is no file.
    """
    if not hasattr(os, "pread"):  # Windows, where SQLite does not use POSIX locks
        return FileResponse(path, filename=filename, media_type=media_type, headers=headers)

    descriptor = await anyio.to_thread.run_sync(_shared_descriptor, path)
    info = os.fstat(descriptor)
    size = info.st_size
    etag = f'"{info.st_mtime_ns:x}-{size:x}"'
    modified = formatdate(info.st_mtime, usegmt=True)
    headers = {
        **headers,
        "accept-ranges": "bytes",
        "content-disposition": f'attachment; filename="{filename}"',
        "etag": etag,
        "last-modified": modified,
    }

    status, start, end = 200, 0, size
    wanted = request.headers.get("range")
    if wanted and request.headers.get("if-range", etag) in (etag, modified):
        span = _requested_range(wanted, size)
        if span:
            start, end = span
            if start >= end:
                return Response(status_code=416, headers={"content-range": f"bytes */{size}"})
            status = 206
            headers["content-range"] = f"bytes {start}-{end - 1}/{size}"
    headers["content-length"] = str(end - start)

    if request.method == "HEAD":
        return Response(status_code=status, headers=headers, media_type=media_type)
    return StreamingResponse(
        _read(descriptor, start, end), status_code=status, headers=headers, media_type=media_type
    )
