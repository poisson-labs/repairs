"""What goes around a file a command saves: one writer at a time, and a print that cannot make a
saved run look like a failed one."""

from __future__ import annotations

import contextlib
import os
import sys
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


def say_done(text: str) -> None:
    """Print what a run that has saved its file says. The file is there whatever becomes of the
    print, so an output that fails, such as a pipe its reader has closed, is not an error."""
    if sys.stdout is None:  # the run was started with its standard output closed
        return
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except (OSError, ValueError):
        # The text stays in the buffer, and Python writes it again as it ends: a second failure
        # there would give the run an exit code of its own.
        with contextlib.suppress(OSError, ValueError):
            output = sys.stdout.fileno()
            nowhere = os.open(os.devnull, os.O_WRONLY)
            os.dup2(nowhere, output)
            os.close(nowhere)
