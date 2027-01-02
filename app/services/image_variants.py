"""Smaller WebP copies of uploaded images, so a page downloads the size it shows.

An upload is stored once, at the size its author gave it (often 1600-3000 px
wide), and was sent whole to every screen. This module lists narrower copies of
an upload for an ``<img srcset>`` and makes each one the first time it is asked
for (``routers/media.py`` serves them). The browser then picks the copy that
fits the image's box and the screen's pixel density.

The original file is only read. Copies live in a folder inside the container
(``IMAGE_VARIANT_DIR``, by default under the system temp folder), never in the
project folder; when that folder is emptied they are simply made again.

What can be asked for is fixed: the widths in ``LADDER`` that are narrower than
the picture (for a JPEG or WebP, clearly narrower: ``LOSSY_MAX_SHARE``), plus
the picture's own width for a PNG (a WebP copy of a PNG is several times
smaller). Anything else is refused, so requests cannot fill the folder or keep
the server resizing.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from markupsafe import Markup, escape
from PIL import Image, ImageOps

from app.services import content_blocks
from app.services.image_size import (
    IMG_TAG,
    UPLOAD_DIR,
    UPLOAD_URL_PREFIX,
    append_attributes,
    tag_attributes,
    upload_file,
    upload_image_size,
)

# Widths a copy can have, in pixels. 320 covers a list thumbnail on a phone,
# 1920 a full text column on a high-density laptop screen, 2560 a photo across
# a whole magazine page on such a screen.
LADDER = (320, 640, 960, 1280, 1920, 2560)
# The address of a copy is URL_PREFIX + width + "/" + path under uploads + COPY_SUFFIX.
# The "v1" changes when the way copies are made changes (browsers keep a copy for a year).
URL_PREFIX = "/img/v1/"
COPY_SUFFIX = ".webp"
CACHE_DIR = Path(os.environ.get("IMAGE_VARIANT_DIR") or Path(tempfile.gettempdir()) / "image-variants")
WEBP_QUALITY = 82
# libwebp effort 0-6: 4 is its default trade of time for size.
WEBP_METHOD = 4
# Formats copies are made from. GIF and AVIF are left as they are.
_SOURCE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
# Formats stored without loss: re-encoding them at full width still saves most of the bytes.
_LOSSLESS_SUFFIXES = {".png"}
# A JPEG or WebP is only copied at widths up to this share of its own width. A copy
# closer to the original saves little (measured on the site's WebP uploads: a copy
# at 80% of the width has 80% of the bytes) and is one more lossy encoding of it.
LOSSY_MAX_SHARE = 0.75
# A picture with more pixels than this is not resized (memory while decoding).
MAX_SOURCE_PIXELS = 30_000_000
SOURCE_CACHE_ENTRIES = 4096

# How wide a body image is drawn, for its ``sizes`` (static/css/writer-journey.css,
# .reading-column): the column is 720px wide at most with 24px of padding on each
# side, 16px on each side under 768px. These are upper bounds; a little too wide
# only means a slightly larger copy.
BODY_COLUMN_PX = 672
BODY_GUTTER_PX = 32
BODY_WIDE_FROM_PX = 768
# The thumbnail of a linked post's card (static/css/post-link.css, .plc-thumb): at
# most 200px wide, filled by cropping, so a wide picture is drawn a little wider.
CARD_THUMB_SIZES = "300px"
# What comes right before that thumbnail's <img> (templates/_post_card.html).
_CARD_THUMB_OPENING = 'class="plc-thumb">'
# The magazine block that holds a linked post's card (services/post_links.py).
_CARD_BLOCK_TYPE = "postcard"

# One copy is made at a time per worker: bounds memory and avoids making the same file twice.
_MAKE_LOCK = threading.Lock()


class VariantError(Exception):
    """A copy that is allowed could not be made (unreadable file, full disk)."""


@dataclass(frozen=True)
class _Source:
    """An upload that copies can be made from.

    Attributes:
        path: The file under ``app/static/uploads``.
        width: Its shown width in pixels (EXIF rotation applied).
        lossless: Whether the file's format stores pixels without loss (PNG).
    """

    path: Path
    width: int
    lossless: bool


@functools.lru_cache(maxsize=SOURCE_CACHE_ENTRIES)
def _source(src: str) -> _Source | None:
    """Return the upload behind an image address, if copies can be made from it.

    Args:
        src: The image's address as written in a post or a card.

    Returns:
        The source, or None when ``src`` is not an upload, is not a PNG, JPEG or
        WebP, is animated, is too large, or cannot be read.
    """
    path = upload_file(src)
    if path is None or path.suffix.lower() not in _SOURCE_SUFFIXES:
        return None
    size = upload_image_size(src)
    if size is None or size[0] * size[1] > MAX_SOURCE_PIXELS:
        return None
    try:
        with Image.open(path) as image:
            if getattr(image, "is_animated", False):
                return None
    except (OSError, ValueError, SyntaxError):
        return None
    return _Source(path=path, width=size[0], lossless=path.suffix.lower() in _LOSSLESS_SUFFIXES)


def _copy_widths(source: _Source) -> list[int]:
    """Return the widths a source can be copied at, narrowest first."""
    limit = source.width if source.lossless else source.width * LOSSY_MAX_SHARE
    widths = [width for width in LADDER if width < source.width and width <= limit]
    if source.lossless and source.width <= LADDER[-1]:
        widths.append(source.width)
    return widths


def copy_url(src: str, width: int) -> str:
    """Return the address of the copy of an upload at a width.

    Args:
        src: The upload's address.
        width: The copy's width in pixels.

    Returns:
        A site-relative address served by ``routers/media.py``.
    """
    relative = upload_file(src).relative_to(UPLOAD_DIR.resolve()).as_posix()
    return f"{URL_PREFIX}{width}/{quote(relative)}{COPY_SUFFIX}"


@functools.lru_cache(maxsize=SOURCE_CACHE_ENTRIES)
def srcset(src: str | None) -> str:
    """Return the ``srcset`` value that offers an upload at several widths.

    The answer is remembered per address: list pages ask for the same
    thumbnails on every request.

    Args:
        src: The image's address.

    Returns:
        ``"<copy> 320w, <copy> 640w, ..."``, ending with the original itself
        when it is no wider than the widest copy and not a PNG. Empty when
        ``src`` is not an upload copies can be made from, or when the original
        would be the only entry.
    """
    source = _source(src) if src else None
    if source is None:
        return ""
    entries = [f"{copy_url(src, width)} {width}w" for width in _copy_widths(source)]
    if not entries:
        return ""
    # The original closes the list unless its address would break the list's syntax.
    if not source.lossless and source.width <= LADDER[-1] and not any(mark in src for mark in " ,"):
        entries.append(f"{src} {source.width}w")
    return ", ".join(entries)


def responsive_attrs(src: str | None, sizes: str) -> Markup:
    """Return the ``srcset`` and ``sizes`` attributes for an ``<img>`` in a template.

    Templates call it as ``{{ responsive_attrs(post.thumbnail, "104px") }}``
    inside the tag, next to ``src`` (which stays the original address).

    Args:
        src: The image's address.
        sizes: The ``sizes`` value: how wide the image is drawn, as CSS lengths
            with optional media conditions.

    Returns:
        `` srcset="..." sizes="..."`` (with a leading space), or an empty
        string when the image has no copies.
    """
    candidates = srcset(src)
    if not candidates:
        return Markup("")
    return Markup(f' srcset="{escape(candidates)}" sizes="{escape(sizes)}"')


def _body_sizes(width: str | None) -> str:
    """Return the ``sizes`` value of an image in a post body.

    Args:
        width: The tag's ``width`` attribute: the size the author set, or the
            picture's own width (``image_size.add_image_sizes``); None if absent.

    Returns:
        The column width on wide screens and the screen width less the gutters
        on narrow ones, or the image's own width where that is smaller.
    """
    narrow = f"calc(100vw - {BODY_GUTTER_PX}px)"
    if width and width.isdigit() and 0 < int(width) < BODY_COLUMN_PX:
        return f"(min-width: {int(width) + BODY_GUTTER_PX}px) {int(width)}px, {narrow}"
    return f"(min-width: {BODY_WIDE_FROM_PX}px) {BODY_COLUMN_PX}px, {narrow}"


def _with_sources(match: re.Match) -> str:
    """Return one ``<img>`` tag of a post body with its ``srcset`` and ``sizes``.

    The thumbnail of a linked post's card is recognised by its wrapper and gets
    that card's ``sizes``; any other image needs a numeric ``width``.
    """
    tag = match.group(0)
    attrs = tag_attributes(tag)
    if "srcset" in attrs or "src" not in attrs:
        return tag
    before = match.string[max(0, match.start() - len(_CARD_THUMB_OPENING)):match.start()]
    if before == _CARD_THUMB_OPENING:
        sizes = CARD_THUMB_SIZES
    elif attrs.get("width", "").isdigit():
        sizes = _body_sizes(attrs["width"])
    else:
        return tag
    # str(): joining a plain string to Markup would escape the tag itself.
    return append_attributes(tag, str(responsive_attrs(attrs["src"], sizes)))


def add_image_sources(html: str | None) -> str | None:
    """Add ``srcset`` and ``sizes`` to the uploaded images of a post body.

    Run it on sanitised HTML (the sanitiser removes ``srcset``), after
    ``image_size.add_image_sizes``, whose ``width`` attribute says how wide
    each image is drawn. Tags that already have a ``srcset`` and images
    without copies are left as they are; ``src`` is never changed.

    With a ``srcset`` the browser takes an image's own width from ``sizes``,
    not from the file. A body image is therefore only given one when its tag
    has a numeric ``width`` that pins how wide it is drawn; an image sized by
    a ``style`` keeps its original alone. The thumbnail of a linked post's
    card is sized by its stylesheet and always gets one.

    Args:
        html: Sanitised HTML (a post body or a linked post's card), or None.

    Returns:
        The HTML with the attributes added; ``html`` itself when empty.
    """
    if not html or "<img" not in html.lower():
        return html
    return IMG_TAG.sub(_with_sources, html)


def add_card_block_sources(raw_blocks: str | None) -> str | None:
    """Add ``srcset`` and ``sizes`` to the linked posts' cards of a magazine layout.

    Args:
        raw_blocks: The post's sanitised content-blocks JSON.

    Returns:
        The JSON with each card block's thumbnail offered as smaller copies;
        ``raw_blocks`` itself when nothing changed or it cannot be decoded.
    """
    data = content_blocks.parse(raw_blocks)
    changed = False
    for block in content_blocks.iter_blocks(data):
        content = block.get("content") if block.get("type") == _CARD_BLOCK_TYPE else None
        if isinstance(content, str):
            block["content"] = add_image_sources(content)
            changed = changed or block["content"] != content
    return (content_blocks.dumps(data) or raw_blocks) if changed else raw_blocks


def block_image_sources(raw_blocks: str | None) -> dict[str, str]:
    """Return the ``srcset`` of each uploaded image used by a magazine layout.

    Args:
        raw_blocks: The post's content-blocks JSON.

    Returns:
        ``{src: srcset}`` for every image block that has copies; empty when
        there are none.
    """
    sources: dict[str, str] = {}
    for block in content_blocks.iter_blocks(content_blocks.parse(raw_blocks)):
        src = block.get("src") if block.get("type") == "image" else None
        if isinstance(src, str) and src not in sources:
            candidates = srcset(src)
            if candidates:
                sources[src] = candidates
    return sources


def _cache_file(source: _Source, width: int) -> Path:
    """Return where the copy of a source at a width is kept.

    The name is made from the file's path, size and modification time, so a
    file that is replaced gets new copies.
    """
    stat = source.path.stat()
    key = f"{source.path}|{stat.st_size}|{stat.st_mtime_ns}|{width}|q{WEBP_QUALITY}m{WEBP_METHOD}"
    return CACHE_DIR / (hashlib.sha256(key.encode()).hexdigest()[:40] + COPY_SUFFIX)


def _make_copy(source: _Source, width: int, target: Path) -> None:
    """Write the WebP copy of a source at a width.

    The copy is written to a temporary file and then renamed, so a reader never
    sees half a file.

    Args:
        source: The upload.
        width: The copy's width in pixels (no wider than the source).
        target: Where the copy goes.

    Raises:
        OSError: The source cannot be read or the copy cannot be written.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(source.path) as opened:
        image = ImageOps.exif_transpose(opened)
        profile = image.info.get("icc_profile")
        if image.mode not in ("RGB", "RGBA"):
            transparent = "A" in image.mode or "transparency" in image.info
            image = image.convert("RGBA" if transparent else "RGB")
        if width < image.width:
            image = image.resize((width, max(1, round(image.height * width / image.width))), Image.LANCZOS)
        handle, temporary = tempfile.mkstemp(dir=CACHE_DIR, suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as out:
                image.save(out, "WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD, icc_profile=profile)
            os.replace(temporary, target)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise


def copy_file(relative_path: str, width: int) -> Path | None:
    """Return the file of an upload's copy at a width, making it if needed.

    Args:
        relative_path: The upload's path under ``static/uploads``.
        width: The width asked for.

    Returns:
        The WebP file, or None when there is no such upload or that width is
        not one of its copies.

    Raises:
        VariantError: The copy is allowed but could not be made.
    """
    source = _source(UPLOAD_URL_PREFIX + quote(relative_path))
    if source is None or width not in _copy_widths(source):
        return None
    try:
        target = _cache_file(source, width)
        if not target.is_file():
            with _MAKE_LOCK:
                if not target.is_file():
                    _make_copy(source, width, target)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise VariantError(str(error)) from error
    return target
