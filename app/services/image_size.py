"""Pixel sizes of uploaded images, so pages can reserve their space before they load.

A browser lays an ``<img>`` out at zero height until it knows the picture's
size, then pushes everything below it down. Giving the tag ``width`` and
``height`` lets it keep the right box from the first paint. Sizes are read from
the files under ``app/static/uploads`` when a post is shown; stored posts are
not changed.
"""
from __future__ import annotations

import functools
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

from app.services import content_blocks
from app.services.static_assets import STATIC_DIR

UPLOAD_URL_PREFIX = "/static/uploads/"
UPLOAD_DIR = STATIC_DIR / "uploads"
# Upload names are random and never reused (upload router), so a size stays true.
SIZE_CACHE_ENTRIES = 4096
# EXIF orientations that turn the picture on its side: shown width and height swap.
_SIDEWAYS_ORIENTATIONS = {5, 6, 7, 8}
_EXIF_ORIENTATION = 0x0112

# Quoted values are skipped whole, so a ">" inside an alt text does not end the tag.
# The tag is searched for within a bounded stretch after "<img", so a body full of
# unclosed tags or quotes cannot make the scan quadratic.
IMG_TAG = re.compile(r"""<img\b(?:[^<>"']|"[^"<]{0,4000}"|'[^'<]{0,4000}'){0,400}>""", re.IGNORECASE)
_ATTRIBUTE = re.compile(r"""\s([a-zA-Z][\w:-]*)\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+)""")


def upload_file(src: str) -> Path | None:
    """Return the file an upload URL points at, or None if it is not an upload.

    Args:
        src: An image address: a path or a full URL, with or without a query.

    Returns:
        The path under ``app/static/uploads``; None for other addresses and for
        paths that would leave that folder.
    """
    path = unquote(urlsplit(src or "").path)
    if not path.startswith(UPLOAD_URL_PREFIX):
        return None
    root = UPLOAD_DIR.resolve()
    target = (root / path[len(UPLOAD_URL_PREFIX):]).resolve()
    return target if root in target.parents else None


@functools.lru_cache(maxsize=SIZE_CACHE_ENTRIES)
def upload_image_size(src: str) -> tuple[int, int] | None:
    """Return the shown size of an uploaded image.

    Args:
        src: The image's address as written in the post.

    Returns:
        ``(width, height)`` in pixels as a browser shows it (EXIF rotation
        applied), or None if ``src`` is not an upload or cannot be read as an
        image.
    """
    target = upload_file(src)
    if target is None or not target.is_file():
        return None
    try:
        with Image.open(target) as image:
            width, height = image.size
            sideways = image.getexif().get(_EXIF_ORIENTATION) in _SIDEWAYS_ORIENTATIONS
    except (OSError, ValueError, SyntaxError):
        return None
    if width <= 0 or height <= 0:
        return None
    return (height, width) if sideways else (width, height)


def tag_attributes(tag: str) -> dict[str, str]:
    """Return an ``<img>`` tag's attributes, names lower-cased, quotes removed."""
    return {name.lower(): value.strip("\"'") for name, value in _ATTRIBUTE.findall(tag)}


def append_attributes(tag: str, added: str) -> str:
    """Return an ``<img>`` tag with more attributes written before its closing bracket.

    Args:
        tag: The whole tag, ending in ``>`` or ``/>``.
        added: The attributes to add, each with a leading space.

    Returns:
        The tag with ``added`` as its last attributes.
    """
    end = len(tag) - (2 if tag.endswith("/>") else 1)
    return tag[:end].rstrip() + added + tag[end:]


def _sized_tag(match: re.Match) -> str:
    """Return one ``<img>`` tag with ``width``/``height`` added where that is safe.

    A tag keeps its own sizing if it has a ``height`` or a ``style``. With only
    a numeric ``width`` (an image the author resized) the matching ``height``
    is added; with neither, the picture's own size.
    """
    tag = match.group(0)
    attrs = tag_attributes(tag)
    if "height" in attrs or "style" in attrs or "src" not in attrs:
        return tag
    size = upload_image_size(attrs["src"])
    if size is None:
        return tag
    width, height = size
    if "width" in attrs:
        if not attrs["width"].isdigit() or int(attrs["width"]) <= 0:
            return tag
        added = f' height="{round(int(attrs["width"]) * height / width)}"'
    else:
        added = f' width="{width}" height="{height}"'
    return append_attributes(tag, added)


def add_image_sizes(html: str | None) -> str | None:
    """Add ``width`` and ``height`` to the uploaded images of a post body.

    Args:
        html: Sanitised body HTML, or None.

    Returns:
        The same HTML with sizes on every uploaded ``<img>`` that had none;
        other tags, and ``html`` itself when empty, are returned unchanged.
    """
    if not html or "<img" not in html.lower():
        return html
    return IMG_TAG.sub(_sized_tag, html)


def block_image_sizes(raw_blocks: str | None) -> dict[str, list[int]]:
    """Return the sizes of the uploaded images used by a magazine layout.

    Args:
        raw_blocks: The post's content-blocks JSON.

    Returns:
        ``{src: [width, height]}`` for every image block whose file could be
        read; empty when there are none.
    """
    sizes: dict[str, list[int]] = {}
    for block in content_blocks.iter_blocks(content_blocks.parse(raw_blocks)):
        src = block.get("src") if block.get("type") == "image" else None
        if isinstance(src, str) and src not in sizes:
            size = upload_image_size(src)
            if size:
                sizes[src] = list(size)
    return sizes
