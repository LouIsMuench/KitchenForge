"""Size-bounded reading of multipart uploads.

Starlette spools large uploads to a temporary file, but `UploadFile.read()`
without a size pulls the whole thing into memory before any limit can be
checked. On a Raspberry Pi that is the easiest way to exhaust RAM, so uploads
are read in chunks and abandoned as soon as they pass the limit.
"""

from __future__ import annotations

from fastapi import UploadFile

CHUNK_BYTES = 1024 * 1024


class UploadTooLarge(Exception):
    """The upload exceeded the allowed size. Maps to HTTP 422."""


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read an upload, raising `UploadTooLarge` once it exceeds `max_bytes`."""
    if file.size is not None and file.size > max_bytes:
        raise UploadTooLarge
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(CHUNK_BYTES):
        total += len(chunk)
        if total > max_bytes:
            raise UploadTooLarge
        chunks.append(chunk)
    return b"".join(chunks)
