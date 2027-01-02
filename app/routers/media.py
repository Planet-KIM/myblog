"""Smaller copies of uploaded images: ``GET /img/v1/<width>/<upload path>.webp``.

Pages offer these addresses in ``<img srcset>`` (``services/image_variants.py``
writes them); the browser asks for the one that fits. A copy is made on its
first request and kept in the container, so later requests only send a file.

The route only reads uploads. It is open to everyone, like ``/static/uploads``
itself, and answers only for the fixed widths of an existing image.
"""
from __future__ import annotations

import logging
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from app.services import image_variants
from app.services.image_size import UPLOAD_URL_PREFIX

logger = logging.getLogger(__name__)

router = APIRouter(tags=["media"])

# A copy's address never shows different bytes (upload names are random and the
# address carries a version), so browsers may keep it without asking again.
COPY_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
    # Same hardening as the uploads themselves (services/upload_static.py).
    "Content-Security-Policy": "sandbox",
    "X-Content-Type-Options": "nosniff",
}
NO_STORE = {"Cache-Control": "no-store"}


@router.get(image_variants.URL_PREFIX + "{width}/{path:path}")
def image_copy(width: int, path: str):
    """Send the WebP copy of an upload at one of its allowed widths.

    Args:
        width: The copy's width in pixels.
        path: The upload's path under ``static/uploads`` followed by ``.webp``.

    Returns:
        The WebP file, cacheable for a year. When the copy cannot be made
        (unreadable file, full disk) a temporary redirect to the original, so
        the page still shows the picture.

    Raises:
        HTTPException: 404 when the upload does not exist or has no copy at
            that width.
    """
    if not path.endswith(image_variants.COPY_SUFFIX):
        raise HTTPException(status_code=404)
    relative = path[: -len(image_variants.COPY_SUFFIX)]
    try:
        copy = image_variants.copy_file(relative, width)
    except image_variants.VariantError as error:
        logger.warning("image copy failed for %s at %s: %s", relative, width, error)
        return RedirectResponse(UPLOAD_URL_PREFIX + quote(relative), status_code=307, headers=NO_STORE)
    if copy is None:
        raise HTTPException(status_code=404)
    return FileResponse(copy, media_type="image/webp", headers=COPY_HEADERS)
