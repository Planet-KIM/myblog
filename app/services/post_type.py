"""Post type shown in a card's kicker: essay, photo record, link note or short memo.

The type is read from the post body, so every list (home, archive, blog home,
search, tags) labels the same post the same way.
"""
import re

from app.services.plain_text import markdown_to_plain
from app.services.post_media import extract_first_image

#: Plain-text length under which a post with a link counts as a link note.
LINK_NOTE_MAX_CHARS = 900
#: Plain-text length under which a post counts as a short memo.
SHORT_NOTE_MAX_CHARS = 260

#: Post type (``detect_post_type``) -> the label shown in a card's kicker.
POST_TYPE_LABELS = {
    "essay": "에세이",
    "photo": "사진기록",
    "link": "링크노트",
    "note": "짧은메모",
}
DEFAULT_POST_TYPE_LABEL = POST_TYPE_LABELS["essay"]


def detect_post_type(text: str) -> str:
    """Classify a post body for card styling.

    Args:
        text: Markdown or HTML body.

    Returns:
        ``"photo"`` if it contains an image; otherwise ``"link"`` if it contains
        an http(s) URL and under 900 plain-text characters; otherwise
        ``"note"`` if under 260 characters; otherwise ``"essay"``.
    """
    plain = markdown_to_plain(text or "", max_len=8000)
    plain_len = len(plain)
    has_image = extract_first_image(text or "") is not None
    has_url = bool(re.search(r"https?://", text or ""))

    if has_image:
        return "photo"
    if has_url and plain_len < LINK_NOTE_MAX_CHARS:
        return "link"
    if plain_len < SHORT_NOTE_MAX_CHARS:
        return "note"
    return "essay"


def post_type_label(post_type: str) -> str:
    """Return the Korean kicker label for a post type.

    Args:
        post_type: A value returned by ``detect_post_type``.

    Returns:
        The label for that type, or the essay label for an unknown type.
    """
    return POST_TYPE_LABELS.get(post_type, DEFAULT_POST_TYPE_LABEL)
