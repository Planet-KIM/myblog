"""Which posts the portal home shows in each section, and what to call them.

Above the post list the home has three showcase sections: cover stories
(the most read posts that have an image), "요즘 많이 읽는 글" (the next most
read) and the magazine shelf (page-layout posts with an image). "Most read"
means read lately: views count for less as a post ages
(``recent_reading_score``), so an old hit does not hold the cover for good. A post appears
in at most one of them, and the list below leaves out what they already show.

Two rules keep the home fair and worth opening. A showcase place goes only to
a post with a title of its own and a body of some length, so a test post with
many views does not become the cover. And one author does not fill the page:
each showcase section takes one post per author, preferring authors the
sections above have not shown, and the list takes a few per author. Both caps
loosen only when other authors have nothing left to show.

A post without a title of its own is labelled with the start of its body; a
post with neither a title nor any body text is left off the home altogether.
The title rules here are shared with the post pages, feeds and meta tags,
including whether a post page's header prints the title at all.
"""
import html
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Protocol, Sequence

from app.services.bilingual import pick_language
from app.services.content_blocks import first_heading_html, parse as parse_content_blocks
from app.services.plain_text import strip_tags

PLACEHOLDER_TITLES = {"untitled", "제목 없음"}
UNTITLED_LABEL = "제목 없음"
FALLBACK_TITLE_CHARS = 60
COVER_LIMIT = 3
POPULAR_LIMIT = 2
MAGAZINE_LIMIT = 3
#: Days after which a post's views count half as much for the showcase ranking.
READING_HALF_LIFE_DAYS = 30
#: Plain-text length a post's body needs for a showcase place.
SHOWCASE_MIN_CHARS = 150
#: Posts one author gets across the showcase sections before the cap loosens.
SHOWCASE_AUTHOR_CAP = 1
#: Posts one author gets in the home list before the cap loosens.
LIST_AUTHOR_CAP = 3


class LabelledPost(Protocol):
    """A post as the home sees it once the router has decorated it."""

    id: int
    user_id: int
    thumbnail: Optional[str]
    display_title: Optional[str]
    has_own_title: bool
    page_count: int
    body_chars: int
    view_count: int
    created_at: datetime


def own_title(title: Optional[str], show_title: Optional[bool] = True) -> Optional[str]:
    """Return the title the author gave the post, if there is a real one.

    Args:
        title: The stored title.
        show_title: False when the author hid the title on the post page.

    Returns:
        The trimmed title, or None when it is empty, hidden, or an editor
        placeholder such as "Untitled".
    """
    cleaned = (title or "").strip()
    if show_title is False or not cleaned or cleaned.lower() in PLACEHOLDER_TITLES:
        return None
    return cleaned


def strip_leading_title(text: str, title: Optional[str]) -> str:
    """Drop ``title`` from the start of ``text`` (magazine bodies open with their title).

    Args:
        text: Plain-text preview of the body.
        title: The post's title.

    Returns:
        ``text`` without the title and the separators after it, or ``text``
        unchanged when it does not start with the title.
    """
    if title and text.startswith(title):
        return text[len(title):].lstrip(" ·:—-")
    return text


def fallback_title(preview: str, limit: int = FALLBACK_TITLE_CHARS) -> Optional[str]:
    """Make a title from the start of the body for a post without one.

    Args:
        preview: Plain-text preview of the body.
        limit: Longest title to return, in characters, before cutting at a word.

    Returns:
        The text itself when short enough, else its first ``limit`` characters
        cut back to a word boundary with "…"; None when there is no text.
    """
    text = preview.rstrip(".").strip()
    if not text:
        return None
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,·") + "…"


def title_label(title: Optional[str]) -> str:
    """Return the title to print for a post: its own title, else ``UNTITLED_LABEL``.

    Used where there is no body text to name the post after (navigation
    links, page titles, feeds), so a stored placeholder such as "Untitled"
    reads as "제목 없음" instead.
    """
    return own_title(title) or UNTITLED_LABEL


def _comparable_text(markup: str) -> str:
    """Return ``markup`` as plain text for comparing titles.

    Tags are removed, entities decoded, ``{{ko||en}}`` pairs reduced to one
    language, Hangul NFC-normalized, whitespace collapsed and case folded.
    """
    text = pick_language(html.unescape(strip_tags(markup)))
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def layout_opens_with_title(layout: Any, title: Optional[str]) -> bool:
    """Tell whether a magazine layout's first page opens with the post's title.

    Magazine covers usually print the title in a large heading block, so a
    header title above the viewer would show it twice in a row.

    Args:
        layout: The decoded content_blocks value the viewer draws, or None.
        title: The stored title.

    Returns:
        True when the topmost heading on the first page reads the same as the
        post's own title; False for placeholder titles or no heading.
    """
    own = own_title(title)
    heading = first_heading_html(layout) if layout is not None else ""
    return bool(own and heading) and _comparable_text(heading) == _comparable_text(own)


def header_shows_title(title: Optional[str], show_title: Optional[bool], layout: Any = None) -> bool:
    """Decide whether a post page's header prints the title.

    The header keeps its ``<h1>`` either way (screen readers and search
    engines read it); this only decides whether readers see it.

    Args:
        title: The stored title.
        show_title: False when the author turned the title off.
        layout: The decoded layout the page's viewer draws, or None for a
            post shown as HTML.

    Returns:
        False when the author turned the title off or the layout's first page
        already opens with it, else True.
    """
    return show_title is not False and not layout_opens_with_title(layout, title)


@dataclass(frozen=True)
class CardLabel:
    """What a post card shows as its title and its preview line.

    Attributes:
        title: The post's own title, else the start of its body; None when
            it has neither.
        has_own_title: True when ``title`` is the author's title.
        preview: The body text without the title it opens with; "" when the
            title was made from the body (it would only repeat it).
    """

    title: Optional[str]
    has_own_title: bool
    preview: str


def label_card(title: Optional[str], show_title: Optional[bool], preview: str) -> CardLabel:
    """Decide a post card's title and preview line.

    Magazine bodies open with their title, so the preview drops it; a post
    without a real title is named after the start of its body instead.

    Args:
        title: The stored title.
        show_title: False when the author hid the title on the post page.
        preview: Plain-text preview of the body ("" when it has no text).

    Returns:
        The card's title, whether it is the author's, and its preview line.
    """
    own = own_title(title, show_title)
    if own:
        return CardLabel(own, True, strip_leading_title(preview, own))
    return CardLabel(fallback_title(preview), False, "")


def page_count(content_blocks: Optional[str]) -> int:
    """Count the pages of a magazine layout.

    Args:
        content_blocks: The stored layout JSON (v3 ``{"pages": [...]}``, an
            older single page, or a bare block list).

    Returns:
        The number of pages, 1 for the older single-page formats, and 0 when
        there is no layout or it cannot be decoded.
    """
    data = parse_content_blocks(content_blocks)
    if isinstance(data, dict) and isinstance(data.get("pages"), list):
        return len(data["pages"])
    if (isinstance(data, dict) and isinstance(data.get("blocks"), list)) or (isinstance(data, list) and data):
        return 1
    return 0


@dataclass
class HomeShowcase:
    """The posts picked for the home's showcase sections.

    Attributes:
        covers: Cover stories, shown as a carousel.
        popular: "요즘 많이 읽는 글".
        magazines: The magazine shelf.
    """

    covers: list = field(default_factory=list)
    popular: list = field(default_factory=list)
    magazines: list = field(default_factory=list)

    @property
    def shown_ids(self) -> set[int]:
        """Ids of every post the showcase sections show."""
        return {p.id for p in self.covers + self.popular + self.magazines}


def recent_reading_score(views: int, age_days: float, half_life_days: float = READING_HALF_LIFE_DAYS) -> float:
    """Weigh a post's views by how new the post is.

    Args:
        views: Total views of the post.
        age_days: Days since the post was written (a negative age counts as 0).
        half_life_days: Age at which the views count half as much.

    Returns:
        ``views`` halved once for every ``half_life_days`` of age.
    """
    return views * 0.5 ** (max(age_days, 0.0) / half_life_days)


def rank_by_recent_reading(posts: Sequence[LabelledPost], now: datetime) -> list:
    """Order posts for the showcase: most read lately first.

    Args:
        posts: Decorated posts (``view_count`` and ``created_at`` set).
        now: The current time, in the same clock as ``created_at`` (time zone
            information on either is ignored).

    Returns:
        The posts by ``recent_reading_score``, highest first; newer first on ties.
    """
    now = now.replace(tzinfo=None)

    def age_days(post: LabelledPost) -> float:
        """Return the post's age in days."""
        return (now - post.created_at.replace(tzinfo=None)).total_seconds() / 86400

    return sorted(
        posts,
        key=lambda p: (recent_reading_score(p.view_count, age_days(p)), p.created_at.replace(tzinfo=None)),
        reverse=True,
    )


def spread_authors(ranked: Sequence[LabelledPost], limit: int, shown: Counter, cap: int) -> list:
    """Pick posts in rank order without letting one author take every place.

    The first pass takes each post whose author has fewer than ``cap`` posts
    in ``shown``. If places are still free, the cap goes up by one and the
    posts passed over get another turn, so the result is the plain top
    ``limit`` only when a single author is all there is.

    Args:
        ranked: Candidate posts, best first.
        limit: Most posts to pick.
        shown: Posts already picked per author (``user_id``); updated in place,
            so sections picked later see what earlier ones showed.
        cap: Posts an author may have in ``shown`` on the first pass.

    Returns:
        Up to ``limit`` posts, in the order they have in ``ranked``.
    """
    picked_ids: set[int] = set()
    remaining = list(ranked)
    while remaining and len(picked_ids) < limit:
        passed_over = []
        for post in remaining:
            if len(picked_ids) < limit and shown[post.user_id] < cap:
                picked_ids.add(post.id)
                shown[post.user_id] += 1
            else:
                passed_over.append(post)
        remaining = passed_over
        cap += 1
    return [post for post in ranked if post.id in picked_ids]


def is_showcase_worthy(post: LabelledPost) -> bool:
    """Tell whether a post may take a showcase place.

    Args:
        post: A decorated post.

    Returns:
        True when the author gave it a title and the body has at least
        ``SHOWCASE_MIN_CHARS`` characters of text.
    """
    return bool(post.has_own_title) and post.body_chars >= SHOWCASE_MIN_CHARS


def pick_showcase(most_read: Sequence[LabelledPost], magazines: Sequence[LabelledPost]) -> HomeShowcase:
    """Split candidate posts into the showcase sections, each post at most once.

    Only posts that pass ``is_showcase_worthy`` are considered, and authors are
    spread by ``spread_authors`` with one count shared by the three sections.

    Args:
        most_read: Posts ordered by reading, most read first
            (``rank_by_recent_reading``).
        magazines: Magazine posts, newest first.

    Returns:
        Up to ``COVER_LIMIT`` covers (most read, with an image), then up to
        ``POPULAR_LIMIT`` of the next most read, then up to ``MAGAZINE_LIMIT``
        magazines with an image.
    """
    shown: Counter = Counter()
    worthy = [p for p in most_read if is_showcase_worthy(p)]
    covers = spread_authors([p for p in worthy if p.thumbnail], COVER_LIMIT, shown, SHOWCASE_AUTHOR_CAP)
    taken = {p.id for p in covers}
    popular = spread_authors([p for p in worthy if p.id not in taken], POPULAR_LIMIT, shown, SHOWCASE_AUTHOR_CAP)
    taken |= {p.id for p in popular}
    shelf = spread_authors(
        [p for p in magazines if p.id not in taken and p.thumbnail and p.page_count and is_showcase_worthy(p)],
        MAGAZINE_LIMIT,
        shown,
        SHOWCASE_AUTHOR_CAP,
    )
    return HomeShowcase(covers=covers, popular=popular, magazines=shelf)


def list_posts(
    candidates: Sequence[LabelledPost],
    skip_ids: set[int],
    limit: int,
    author_cap: Optional[int] = None,
) -> list:
    """Pick the posts for the home's list below the showcases.

    Args:
        candidates: Posts in the order the list should show them.
        skip_ids: Posts already shown above.
        limit: Most posts to return.
        author_cap: Posts one author gets before others run out
            (``spread_authors``); None keeps the plain order, for lists the
            reader asked for (a search, a category, the following feed).

    Returns:
        Up to ``limit`` candidates that are not in ``skip_ids`` and have
        something to call them.
    """
    listable = [p for p in candidates if p.id not in skip_ids and p.display_title]
    if author_cap is None:
        return listable[:limit]
    return spread_authors(listable, limit, Counter(), author_cap)
