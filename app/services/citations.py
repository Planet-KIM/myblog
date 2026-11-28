"""Numbered citations and reference lists for magazine posts.

A magazine post keeps its references in a block of type ``"refs"`` whose
``refText`` is the author's source: a ``# heading`` line, one reference per
line as ``key: text``, and BibTeX entries. In body text the author writes
``[@key]`` (or ``[@key1; @key2]``).

When a post is shown, :func:`number_citation_blocks` numbers the references in
the order they are first cited (reading order: pages in order, blocks top to
bottom then left to right), turns each ``[@key]`` into a linked ``[n]`` and
fills every reference block with its numbered list. The stored post keeps the
author's ``[@key]`` text, so adding a citation renumbers everything.

Everything the author typed is escaped here, and the generated markup uses
only tags and attributes the content sanitizer allows, so the result still goes
through :mod:`app.services.sanitize` like any other block.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any, Iterator

from app.services import content_blocks

REFS_BLOCK_TYPE = "refs"
#: Longest reference source read from one block; the rest is ignored.
MAX_SOURCE_CHARS = 40_000
#: Most references taken from one block.
MAX_REFERENCES = 300
#: Longest reference text put in a citation's tooltip.
TOOLTIP_CHARS = 300
#: Unclosed BibTeX entries tolerated before the rest of a source is read as plain lines.
MAX_UNCLOSED_ENTRIES = 3
#: Prefix of the ``id`` of a reference in the list (``cite-ref-<key>``).
REF_ID_PREFIX = "cite-ref-"

_KEY = r"[A-Za-z0-9][A-Za-z0-9_:.+-]{0,63}"
# [@key] or [@key1; @key2, @key3]: at most a short run, so the scan stays linear
_CITATION = re.compile(rf"\[@({_KEY}(?:\s*[;,]\s*@{_KEY}){{0,11}})\]")
_KEY_IN_CITATION = re.compile(rf"@?({_KEY})")
_KEYED_LINE = re.compile(rf"^({_KEY})\s*:\s+(\S.*)$")
_BIBTEX_START = re.compile(rf"@([A-Za-z]{{1,20}})\s*\{{\s*({_KEY})\s*,")
_BIBTEX_FIELD = re.compile(r"([A-Za-z][A-Za-z0-9_-]{0,30})\s*=\s*")
_TAG = re.compile(r"(<[^>]*>)")
_CODE_OPEN = re.compile(r"<(pre|code)\b", re.I)
_CODE_CLOSE = re.compile(r"</(pre|code)\s*>", re.I)
_URL = re.compile(r"https?://[^\s<>\"']+")
_URL_TRAILING = ".,;:)]"
_SPACES = re.compile(r"\s+")

_HEADING_STYLE = "font-size:15px;font-weight:700;margin:0 0 6px"
_ITEM_STYLE = "font-size:13px;line-height:1.6;color:#8a7c6d;margin:0 0 4px"


@dataclass
class Reference:
    """One entry of a reference list.

    Attributes:
        key: The citation key (``""`` for a line without one; it is listed but
            cannot be cited).
        text: The reference as plain text.
    """

    key: str
    text: str


@dataclass
class ReferenceList:
    """The parsed source of one reference block.

    Attributes:
        heading: Text of the ``# heading`` line, or ``""``.
        references: The entries, in source order.
    """

    heading: str
    references: list[Reference]


# ── BibTeX ───────────────────────────────────────────────────

def _balanced_end(text: str, start: int) -> int:
    """Find the index just past the brace group that opens at ``start``.

    Args:
        text: The source text.
        start: Index of an opening ``{``.

    Returns:
        Index after the matching ``}``, or -1 when the group never closes.
    """
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return -1


def _field_value(body: str, start: int) -> tuple[str, int]:
    """Read one BibTeX field value starting at ``start``.

    Args:
        body: The inside of a BibTeX entry.
        start: Index of the value's first character.

    Returns:
        The raw value (without its outer braces or quotes) and the index just
        past it.
    """
    if start < len(body) and body[start] == "{":
        end = _balanced_end(body, start)
        if end == -1:
            return body[start + 1:], len(body)
        return body[start + 1:end - 1], end
    if start < len(body) and body[start] == '"':
        end = body.find('"', start + 1)
        if end == -1:
            return body[start + 1:], len(body)
        return body[start + 1:end], end + 1
    end = body.find(",", start)
    end = len(body) if end == -1 else end
    return body[start:end], end


def _bibtex_fields(body: str) -> dict[str, str]:
    """Parse the ``name = value`` fields of one BibTeX entry.

    Args:
        body: The entry's text after ``@type{key,``.

    Returns:
        Field values by lower-case name, with braces removed and whitespace
        collapsed.
    """
    fields: dict[str, str] = {}
    position = 0
    while True:
        match = _BIBTEX_FIELD.search(body, position)
        if not match:
            return fields
        value, position = _field_value(body, match.end())
        cleaned = _SPACES.sub(" ", value.replace("{", "").replace("}", "")).strip()
        fields.setdefault(match.group(1).lower(), cleaned)


def _author_names(authors: str) -> str:
    """Format a BibTeX author list as "First Last, First Last".

    Args:
        authors: The ``author`` field ("Last, First and Last, First").

    Returns:
        The names separated by commas; "et al." for BibTeX's "others".
    """
    names = []
    for name in re.split(r"\s+and\s+", authors):
        name = name.strip()
        if not name:
            continue
        if name.lower() == "others":
            names.append("et al.")
        elif "," in name:
            last, _, first = name.partition(",")
            names.append(f"{first.strip()} {last.strip()}".strip())
        else:
            names.append(name)
    return ", ".join(names)


def format_bibtex(fields: dict[str, str]) -> str:
    """Write a BibTeX entry as one line: "Authors. Title. Venue, volume(number):pages, year. link".

    Args:
        fields: Field values by lower-case name (see :func:`_bibtex_fields`).

    Returns:
        The reference text; parts whose fields are missing are left out.
    """
    venue = fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or fields.get("howpublished") or ""
    volume = fields.get("volume", "")
    if volume and fields.get("number"):
        volume += f"({fields['number']})"
    pages = fields.get("pages", "").replace("--", "–")
    if volume and pages:
        volume += f":{pages}"
    published = ", ".join(part for part in (venue, volume or pages, fields.get("year", "")) if part)
    doi = fields.get("doi", "")
    link = f"https://doi.org/{doi}" if doi and not doi.startswith("http") else doi or fields.get("url", "")
    sentences = [_author_names(fields.get("author", "")), fields.get("title", ""), published]
    text = " ".join(part.rstrip(".") + "." for part in sentences if part)
    return f"{text} {link}".strip()


def _take_bibtex(source: str) -> tuple[list[tuple[int, Reference]], str]:
    """Pull the BibTeX entries out of a reference source.

    Args:
        source: The author's text.

    Returns:
        The entries with the offset each started at, and the source with every
        entry blanked out (so the line parser does not read them again).
    """
    entries: list[tuple[int, Reference]] = []
    rest = []
    position = 0
    unclosed = 0
    for match in _BIBTEX_START.finditer(source):
        if match.start() < position:
            continue
        end = _balanced_end(source, source.index("{", match.start()))
        if end == -1:
            # Each failed scan reads to the end of the source, so give up after a few.
            unclosed += 1
            if unclosed >= MAX_UNCLOSED_ENTRIES:
                break
            continue
        text = format_bibtex(_bibtex_fields(source[match.end():end - 1]))
        entries.append((match.start(), Reference(match.group(2), text or match.group(2))))
        rest.append(source[position:match.start()])
        rest.append("\n" * source.count("\n", match.start(), end))
        position = end
    rest.append(source[position:])
    return entries, "".join(rest)


# ── Source and citations ─────────────────────────────────────

def parse_references(source: Any) -> ReferenceList:
    """Parse the source text of a reference block.

    Args:
        source: The block's ``refText``. Lines are ``# heading``,
            ``key: reference text`` or a reference without a key; BibTeX
            entries may span lines. Anything that is not a string counts as
            empty, and only the first ``MAX_SOURCE_CHARS`` characters and
            ``MAX_REFERENCES`` entries are read.

    Returns:
        The heading and the entries in source order. When a key appears
        twice, later entries with it lose their key.
    """
    if not isinstance(source, str):
        return ReferenceList("", [])
    found, rest = _take_bibtex(source[:MAX_SOURCE_CHARS])
    heading = ""
    offset = 0
    for line in rest.split("\n"):
        start, offset = offset, offset + len(line) + 1
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            heading = heading or line.lstrip("#").strip()
            continue
        keyed = _KEYED_LINE.match(line)
        found.append((start, Reference(keyed.group(1), keyed.group(2).strip()) if keyed else Reference("", line)))
    found.sort(key=lambda item: item[0])

    seen: set[str] = set()
    references = []
    for _, reference in found[:MAX_REFERENCES]:
        if reference.key in seen:
            reference.key = ""
        elif reference.key:
            seen.add(reference.key)
        references.append(reference)
    return ReferenceList(heading, references)


def _text_segments(markup: str) -> Iterator[tuple[str, bool]]:
    """Split HTML into pieces, marking the text a citation may be written in.

    Args:
        markup: Block HTML.

    Yields:
        ``(piece, is_text)``; tags and text inside ``<pre>``/``<code>`` come
        out with ``is_text`` False and are passed through unchanged.
    """
    code_depth = 0
    for piece in _TAG.split(markup):
        if piece.startswith("<"):
            if _CODE_OPEN.match(piece):
                code_depth += 1
            elif _CODE_CLOSE.match(piece):
                code_depth = max(0, code_depth - 1)
            yield piece, False
        elif piece:
            yield piece, code_depth == 0


def cited_keys(markup: Any) -> list[str]:
    """List the citation keys in a block's HTML, in order of appearance.

    Args:
        markup: Block HTML (anything that is not a string has none).

    Returns:
        The keys, with repeats.
    """
    if not isinstance(markup, str) or "[@" not in markup:
        return []
    keys = []
    for piece, is_text in _text_segments(markup):
        if is_text:
            for match in _CITATION.finditer(piece):
                keys.extend(_KEY_IN_CITATION.findall(match.group(1)))
    return keys


def _citation_markup(keys: list[str], numbers: dict[str, int], texts: dict[str, str]) -> str:
    """Build the linked ``[n]`` markers for one ``[@…]`` citation.

    Args:
        keys: The keys cited together.
        numbers: Reference number by key.
        texts: Reference text by key (for the tooltip).

    Returns:
        ``<sup class="cite">[<a …>1</a>, <a …>3</a>]</sup>``, numbers ascending.
    """
    links = []
    for key in sorted(dict.fromkeys(keys), key=numbers.__getitem__):
        tooltip = html.escape(texts[key][:TOOLTIP_CHARS], quote=True)
        links.append(
            f'<a class="cite-link" href="#{REF_ID_PREFIX}{html.escape(key, quote=True)}" title="{tooltip}">{numbers[key]}</a>'
        )
    return f'<sup class="cite">[{", ".join(links)}]</sup>'


def link_citations(markup: str, numbers: dict[str, int], texts: dict[str, str]) -> str:
    """Replace the ``[@key]`` citations in a block's HTML with numbered links.

    Args:
        markup: Block HTML.
        numbers: Reference number by key.
        texts: Reference text by key.

    Returns:
        The HTML with every citation whose keys are all known replaced; a
        citation with an unknown key stays as typed, so the author sees it.
    """
    if "[@" not in markup:
        return markup

    def replace(match: re.Match) -> str:
        """Return the marker for one citation, or its own text when a key is unknown."""
        keys = _KEY_IN_CITATION.findall(match.group(1))
        if any(key not in numbers for key in keys):
            return match.group(0)
        return _citation_markup(keys, numbers, texts)

    return "".join(_CITATION.sub(replace, piece) if is_text else piece for piece, is_text in _text_segments(markup))


def _linked_text(text: str) -> str:
    """Escape reference text and make its http(s) URLs links.

    Args:
        text: Plain reference text.

    Returns:
        HTML with each URL wrapped in ``<a rel="noopener noreferrer">``.
    """
    parts = []
    position = 0
    for match in _URL.finditer(text):
        url = match.group(0).rstrip(_URL_TRAILING)
        if not url:
            continue
        parts.append(html.escape(text[position:match.start()]))
        safe = html.escape(url, quote=True)
        parts.append(f'<a href="{safe}" target="_blank" rel="noopener noreferrer">{safe}</a>')
        position = match.start() + len(url)
    parts.append(html.escape(text[position:]))
    return "".join(parts)


def reference_list_html(listing: ReferenceList, numbers: dict[str, int], by_key: bool = False) -> str:
    """Render a reference block's list.

    Args:
        listing: The parsed source.
        numbers: Reference number by key; entries without a number (no key)
            are listed after the numbered ones, unnumbered.
        by_key: Label entries with their key (``[lecun1998]``) instead of their
            number and keep the source order: the editor's preview, where the
            author needs the keys.

    Returns:
        The heading paragraph and one paragraph per reference, in number order
        (source order with ``by_key``).
    """
    parts = []
    if listing.heading:
        parts.append(f'<p class="cite-heading" style="{_HEADING_STYLE}">{html.escape(listing.heading)}</p>')
    ordered = listing.references if by_key else sorted(
        listing.references, key=lambda ref: numbers.get(ref.key, len(numbers) + 1)
    )
    for reference in ordered:
        number = numbers.get(reference.key)
        label = ""
        anchor = ""
        if reference.key and (by_key or number):
            shown = html.escape(reference.key) if by_key else number
            label = f'<span class="cite-num">[{shown}]</span> '
            anchor = f' id="{REF_ID_PREFIX}{html.escape(reference.key, quote=True)}"'
        parts.append(f'<p class="cite-item"{anchor} style="{_ITEM_STYLE}">{label}{_linked_text(reference.text)}</p>')
    return "".join(parts)


def preview_html(source: Any) -> str:
    """Render a reference source for the editor: entries in source order, labelled by key.

    Args:
        source: The block's ``refText``.

    Returns:
        The list HTML (see :func:`reference_list_html`).
    """
    listing = parse_references(source)
    order = {ref.key: index for index, ref in enumerate(listing.references, start=1) if ref.key}
    return reference_list_html(listing, order, by_key=True)


def _reading_order(data: Any) -> list[dict]:
    """List a layout's blocks in reading order: pages in order, top to bottom, then left to right."""
    ordered: list[dict] = []
    for blocks in content_blocks.iter_block_lists(data):
        dicts = [block for block in blocks if isinstance(block, dict)]
        ordered.extend(sorted(dicts, key=lambda block: (_position(block.get("y")), _position(block.get("x")))))
    return ordered


def _position(value: Any) -> float:
    """Return a block coordinate as a sortable number (0 for anything that is not one)."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value else 0.0


def number_citation_blocks(raw: str | None) -> str | None:
    """Number the citations and fill the reference blocks of a magazine post.

    Args:
        raw: content_blocks JSON.

    Returns:
        The JSON with every ``[@key]`` that names a listed reference replaced
        by its number and every reference block's ``content`` set to its
        numbered list. ``raw`` itself is returned when it has no reference
        block or cannot be decoded or encoded.
    """
    if not raw or f'"{REFS_BLOCK_TYPE}"' not in raw:
        return raw
    data = content_blocks.parse(raw)
    if data is None:
        return raw
    blocks = _reading_order(data)
    listings = [(block, parse_references(block.get("refText"))) for block in blocks if block.get("type") == REFS_BLOCK_TYPE]
    if not listings:
        return raw

    texts: dict[str, str] = {}
    for _, listing in listings:
        for reference in listing.references:
            if reference.key in texts:
                reference.key = ""       # a key defined in an earlier block wins
            elif reference.key:
                texts[reference.key] = reference.text

    numbers: dict[str, int] = {}
    body = [block for block in blocks if block.get("type") != REFS_BLOCK_TYPE]
    for block in body:
        for key in cited_keys(block.get("content")):
            if key in texts and key not in numbers:
                numbers[key] = len(numbers) + 1
    for key in texts:                    # references nobody cites are numbered last, in source order
        numbers.setdefault(key, len(numbers) + 1)

    for block in body:
        if isinstance(block.get("content"), str):
            block["content"] = link_citations(block["content"], numbers, texts)
    for block, listing in listings:
        block["content"] = reference_list_html(listing, numbers)
    return content_blocks.dumps(data) or raw
