"""
Small filesystem helpers shared by the other modules.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path


def fs(path: Path) -> str:
    """
    Return a path string that Windows accepts beyond its 260-character limit.
    """
    text = os.path.abspath(path)
    if sys.platform != "win32" or text.startswith("\\\\?\\"):
        return text
    if text.startswith("\\\\"):
        return "\\\\?\\UNC\\" + text[2:]
    return "\\\\?\\" + text


def atomic_write(path: Path, data: bytes, check=None, flush: bool = True) -> None:
    """
    Write through a temporary file in the same folder, then replace in one step.

    `check` receives the bytes read back from the temporary file and may raise
    to abandon the write, leaving the original file as it was. Use `flush=False`
    for files that can be made again, such as progress.
    """
    handle, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=fs(path.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            if flush:
                stream.flush()
                os.fsync(stream.fileno())
        if check is not None:
            with open(temporary, "rb") as stream:
                check(stream.read())
        _replace(temporary, fs(path))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _replace(temporary: str, destination: str) -> None:
    """
    Replace a file, waiting briefly if another program has it open.
    """
    for attempt in range(5):
        try:
            os.replace(temporary, destination)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.1)


def can_write(folder: Path) -> bool:
    """
    Report whether a new file can really be created in a folder.

    Windows attributes and `os.access` are not reliable for this, so it creates
    a temporary file and removes it at once.
    """
    try:
        with tempfile.TemporaryFile(prefix=".piccraft.json.", suffix=".tmp", dir=fs(folder)):
            return True
    except OSError:
        return False
