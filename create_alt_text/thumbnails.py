"""
Thumbnail creation, in memory only. Source photos are only ever opened for reading.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .paths import fs

ORIENTATION_TAG = 0x0112


def prepare(source: Path, max_edge: int, quality: int) -> tuple[str, bytes]:
    """
    Return the photo's SHA-256 and an upright JPEG thumbnail.

    The photo is read from disk once. No EXIF is copied, so the thumbnail does
    not carry a location.
    """
    with open(fs(source), "rb") as stream:
        content = stream.read()
    try:
        # Pillow's JPEG reader also accepts the multi-picture form that some cameras use.
        opened = Image.open(io.BytesIO(content), formats=["JPEG"])
    except UnidentifiedImageError:
        raise ValueError("it is empty, damaged or not really a JPEG") from None
    with opened as image:
        profile = image.info.get("icc_profile") if image.mode == "RGB" else None
        orientation = image.getexif().get(ORIENTATION_TAG)
        # Shrinking before rotating lets the JPEG decoder skip unneeded detail.
        image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        upright = image if orientation in (None, 1) else ImageOps.exif_transpose(image)
        output = io.BytesIO()
        options = {"icc_profile": profile} if profile else {}
        upright.convert("RGB").save(output, "JPEG", quality=quality, **options)
    return hashlib.sha256(content).hexdigest(), output.getvalue()
