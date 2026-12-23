"""Pictures from outside: what people attach, and photos from the web."""

from __future__ import annotations

import io

from PIL import Image, UnidentifiedImageError

# Pillow knows dozens of formats, and most of its security holes are in the rare ones. We need four.
FORMATS = ("PNG", "JPEG", "WEBP", "GIF")


def open_picture(data: bytes) -> Image.Image | None:
    """The picture, read to the end. None when it isn't one of ours, is broken, or is absurdly large."""
    try:
        image = Image.open(io.BytesIO(data), formats=FORMATS)
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    return image
