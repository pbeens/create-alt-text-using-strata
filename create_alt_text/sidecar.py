"""
Safe reading and writing of PicCraft `.piccraft.json` sidecars.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .paths import atomic_write, fs

SIDECAR_NAME = ".piccraft.json"
BACKUP_NAME = ".piccraft.json.bak"
SUPPORTED_VERSION = 1


class SidecarError(Exception):
    """
    The sidecar cannot be understood, so it must not be written to.
    """


def _unique_keys(pairs):
    """
    Refuse duplicate keys, because rewriting the file would drop one of them.
    """
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate keys")
    return result


def read(folder: Path) -> tuple[dict, bytes | None]:
    """
    Return the parsed sidecar and its original bytes (None when there is no file).
    """
    try:
        with open(fs(folder / SIDECAR_NAME), "rb") as stream:
            original = stream.read()
    except FileNotFoundError:
        return {"version": SUPPORTED_VERSION, "photos": {}}, None
    try:
        data = json.loads(original.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    except ValueError as exc:
        raise SidecarError(f"Invalid PicCraft sidecar: {exc}") from exc
    if not isinstance(data, dict):
        raise SidecarError("Invalid PicCraft sidecar: not a JSON object")
    version = data.get("version", SUPPORTED_VERSION)
    if type(version) is not int or version > SUPPORTED_VERSION:
        raise SidecarError(f"Unsupported PicCraft sidecar version: {version!r}")
    photos = data.setdefault("photos", {})
    if not isinstance(photos, dict):
        raise SidecarError("Invalid PicCraft sidecar: photos is not an object")
    for name, entry in photos.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("alt_text", ""), str):
            raise SidecarError(f"Invalid PicCraft sidecar entry: {name}")
    return data, original


def alt_text(data: dict, name: str) -> str:
    """
    Return a photo's existing alt text, or an empty string.
    """
    return data["photos"].get(name, {}).get("alt_text", "").strip()


def add_descriptions(folder: Path, descriptions: dict[str, str], backup_copy: Path | None) -> dict[str, str]:
    """
    Add descriptions for several photos in one write, and return those added.

    The sidecar is read again first, so text added since the scan is kept.
    `backup_copy` is where to keep the original, given only for the run's first
    change to this folder.
    """
    data, original = read(folder)
    added = {name: text for name, text in descriptions.items() if not alt_text(data, name)}
    if not added:
        return {}
    for name, text in added.items():
        data["photos"].setdefault(name, {})["alt_text"] = text
    if original is not None and backup_copy is not None:
        os.makedirs(fs(backup_copy.parent), exist_ok=True)
        atomic_write(backup_copy, original)
        atomic_write(folder / BACKUP_NAME, original)

    def check(written: bytes) -> None:
        """
        Confirm that the temporary file holds exactly what was intended.
        """
        if json.loads(written.decode("utf-8")) != data:
            raise SidecarError("The new sidecar did not read back correctly")

    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    atomic_write(folder / SIDECAR_NAME, text.encode("utf-8"), check)
    return added
