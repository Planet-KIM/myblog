"""Table of contents of a Markdown post, listed on the server.

static/js/reading_enhancements.js builds the table of contents from the
article's h2/h3 headings and puts it above the article. When the page is
painted before that script has run, the box arrives late and pushes the
article down (more than a screen on a phone). The post page therefore draws
the same box in its HTML (templates/_post_toc.html) from the entries listed
here, with the headings' ids already in place; the script then swaps its own,
wired-up box in for it.

The rules below mirror the script (``collectSections``): keep them in step.
"""
from __future__ import annotations

import html as html_module
import re
from dataclasses import dataclass

from app.services.bilingual import has_pairs, pick_language

# The script lists headings only when the article has at least this many h2/h3.
TOC_MIN_HEADINGS = 3

# An opening or closing h2/h3 tag. Neither class can run past the next "<", so a
# body full of unclosed tags is still scanned once (see ``_headings``).
_HEADING_TAG = re.compile(r"<(/?)(h[23])\b[^<>]*>", re.IGNORECASE)
_TAG = re.compile(r"<[^<>]*>")
_ID_ATTRIBUTE = re.compile(r"""\sid\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+)""", re.IGNORECASE)
# What the script turns into "-" when it makes an id: anything but ASCII word
# characters and Hangul syllables.
_NOT_SLUG = re.compile(r"[^A-Za-z0-9_가-힣]+")


@dataclass(frozen=True)
class TocEntry:
    """One heading in the table of contents.

    Attributes:
        level: 2 for an h2, 3 for an h3.
        anchor: The id the script gives the heading (its link target).
        text: The heading's text: the Korean side of a bilingual heading.
        text_en: The English side of a bilingual heading, else None.
    """

    level: int
    anchor: str
    text: str
    text_en: str | None = None


def _text(fragment: str) -> str:
    """Return the text of an HTML fragment, as the DOM's ``textContent`` trimmed."""
    return html_module.unescape(_TAG.sub("", fragment)).strip()


@dataclass(frozen=True)
class _Heading:
    """An h2/h3 element found in a body.

    Attributes:
        level: 2 or 3.
        open_end: Index just past the opening tag.
        inner: The HTML between the tags.
        own_id: The id the opening tag already has, or None.
    """

    level: int
    open_end: int
    inner: str
    own_id: str | None


def _headings(body_html: str) -> list[_Heading]:
    """Find the h2/h3 elements of a body in one pass.

    A lazy ``<h2>(.*?)</h2>`` pattern rescans the rest of the text from every
    opening tag that is never closed, which is quadratic; this walks the tags
    once instead.

    Args:
        body_html: Article HTML.

    Returns:
        The headings in document order. An opening tag that is followed by
        another opening tag is dropped.
    """
    found: list[_Heading] = []
    opened: re.Match | None = None
    for match in _HEADING_TAG.finditer(body_html):
        closing, tag = match.group(1), match.group(2).lower()
        if not closing:
            opened = match
        elif opened and opened.group(2).lower() == tag:
            own_id = _ID_ATTRIBUTE.search(opened.group(0))
            found.append(_Heading(
                level=int(tag[1]),
                open_end=opened.end(),
                inner=body_html[opened.end():match.start()],
                own_id=html_module.unescape(own_id.group(1).strip("\"'")) or None if own_id else None,
            ))
            opened = None
    return found


def table_of_contents(body_html: str | None) -> tuple[str | None, list[TocEntry]]:
    """List the headings of a post's table of contents and give them their ids.

    The script gives each listed heading without an id one made from its text;
    doing the same here lets the links of the server-drawn box work before the
    script runs, and the script keeps an id it finds.

    Args:
        body_html: The sanitised article HTML as the page sends it.

    Returns:
        ``(html, entries)``: the body with an ``id`` on every listed heading
        that had none, and one entry per h2/h3 that has text, in document
        order. With fewer than ``TOC_MIN_HEADINGS`` headings the body is
        returned unchanged and the list is empty.
    """
    if not body_html:
        return body_html, []
    headings = _headings(body_html)
    if len(headings) < TOC_MIN_HEADINGS:
        return body_html, []
    entries: list[TocEntry] = []
    used: set[str] = set()
    pieces: list[str] = []
    copied = 0
    for index, heading in enumerate(headings):
        bilingual = has_pairs(heading.inner)
        text = _text(pick_language(heading.inner, "ko")) if bilingual else _text(heading.inner)
        if not text:
            continue
        anchor = _NOT_SLUG.sub("-", text.lower()).strip("-") or f"section-{index}"
        if anchor in used:
            anchor = f"{anchor}-{index}"
        used.add(anchor)
        if heading.own_id:
            anchor = heading.own_id
        else:
            # The slug holds only ASCII word characters, Hangul and "-": safe in an attribute.
            pieces.append(body_html[copied:heading.open_end - 1] + f' id="{anchor}"')
            copied = heading.open_end - 1
        entries.append(TocEntry(
            level=heading.level,
            anchor=anchor,
            text=text,
            text_en=_text(pick_language(heading.inner, "en")) if bilingual else None,
        ))
    pieces.append(body_html[copied:])
    return "".join(pieces), entries
