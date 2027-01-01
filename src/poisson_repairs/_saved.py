"""What goes around a file a command saves: one writer at a time."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator


@contextlib.contextmanager
def one_writer(folder: str) -> Iterator[None]:
    """Hold a lock on `folder` itself. Of two runs that each read a file there and write it back,
    the second then reads what the first wrote. A run waits for the one that holds the lock. No
    lock file is made, and the system lets the lock go when its process ends, however it ends.

    Where the system, or the file system the folder is on, has no such lock, none is held."""
    handle: int | None = None
    try:
        with contextlib.suppress(ImportError, OSError):
            import fcntl

            handle = os.open(folder, os.O_RDONLY)
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        if handle is not None:
            os.close(handle)
