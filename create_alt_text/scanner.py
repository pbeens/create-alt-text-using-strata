"""
Finds photos, and works out which still need a description.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import sidecar
from .paths import can_write, fs

MARKER_NAME = ".create-alt-text-catalog.json"
EXCLUDED_FOLDERS = {".picasaoriginals", "lightroom"}
EXTENSIONS = (".jpg", ".jpeg")


@dataclass(slots=True)
class Photo:
    """
    One photo. `relative` uses forward slashes and starts at the chosen folder.
    """

    relative: str
    size: int
    modified: int
    alt_text: str = ""

    @property
    def folder(self) -> str:
        """
        The photo's folder, relative to the chosen folder.
        """
        return self.relative.rpartition("/")[0]

    @property
    def name(self) -> str:
        """
        The exact filename, which is also its key in the sidecar.
        """
        return self.relative.rpartition("/")[2]


@dataclass
class Scan:
    """
    What a folder holds now.

    `blocked` photos cannot be saved to, and `problems` says why for each path.
    """

    described: list[Photo] = field(default_factory=list)
    pending: list[Photo] = field(default_factory=list)
    blocked: list[Photo] = field(default_factory=list)
    problems: dict[str, str] = field(default_factory=dict)


def inside_catalog(folder: Path) -> bool:
    """
    Report whether a folder is, or is inside, a catalog made by this tool.
    """
    return any(os.path.exists(fs(parent / MARKER_NAME)) for parent in (folder, *folder.parents))


def scan(root: Path, stopped: Callable[[], bool] = lambda: False, probe: bool = True,
         piccraft: bool = True) -> Scan:
    """
    Walk the tree and sort photos by whether their sidecar already has alt text.

    Links and junctions are not followed. Folders whose sidecar is invalid, or
    which cannot be written to, are reported and their photos are left alone.
    With `probe=False` the write test is left out, so nothing is created.
    With `piccraft=False` sidecars will not be written, so neither problem matters.
    """
    result = Scan()
    waiting = [""]
    while waiting and not stopped():
        relative = waiting.pop()
        folder = root / relative
        subfolders: list[str] = []
        photos: list[Photo] = []
        prefix = relative + "/" if relative else ""
        try:
            with os.scandir(fs(folder)) as entries:
                listing = list(entries)
        except OSError as exc:
            result.problems[relative or "."] = f"Folder could not be read: {exc.strerror}"
            continue
        if any(entry.name == MARKER_NAME for entry in listing):
            continue
        for entry in listing:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() not in EXCLUDED_FOLDERS and not entry.is_junction():
                        subfolders.append(prefix + entry.name)
                elif (entry.name.lower().endswith(EXTENSIONS) and not entry.name.startswith("._")
                        and entry.is_file(follow_symlinks=False)):
                    details = entry.stat(follow_symlinks=False)
                    photos.append(Photo(prefix + entry.name, details.st_size, details.st_mtime_ns))
            except OSError as exc:
                result.problems[prefix + entry.name] = f"Could not be read: {exc.strerror}"
        waiting.extend(sorted(subfolders, key=str.lower, reverse=True))
        if photos:
            photos.sort(key=lambda photo: photo.name.lower())
            _sort_photos(folder, relative or ".", photos, result, probe, piccraft)
    return result


def _sort_photos(folder: Path, label: str, photos: list[Photo], result: Scan, probe: bool,
                 piccraft: bool) -> None:
    """
    Add one folder's photos to the right list.
    """
    try:
        data, _ = sidecar.read(folder)
    except (sidecar.SidecarError, OSError) as exc:
        if not piccraft:
            result.pending.extend(photos)
            return
        result.problems[label] = str(exc)
        result.blocked.extend(photos)
        return
    pending = []
    for photo in photos:
        photo.alt_text = sidecar.alt_text(data, photo.name)
        (result.described if photo.alt_text else pending).append(photo)
    if pending and piccraft and probe and not can_write(folder):
        result.problems[label] = "Folder does not allow new files, so descriptions cannot be saved"
        result.blocked.extend(pending)
    else:
        result.pending.extend(pending)
