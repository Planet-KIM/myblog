"""Post type shown in a card's kicker: essay, photo record, link note or short memo.

The type is read from the post body, so every list (home, archive, blog home,
search, tags) labels the same post the same way.
"""
import re

from app.services.plain_text import markdown_to_plain
from app.services.post_media import count_images

#: A post with fewer plain-text characters per image than this is a photo record.
PHOTO_MAX_CHARS_PER_IMAGE = 400
#: Plain-text length under which a post with a link counts as a link note.
LINK_NOTE_MAX_CHARS = 900
#: Plain-text length under which a post counts as a short memo.
SHORT_NOTE_MAX_CHARS = 260

_URL = re.compile(r"https?://")

#: Post type (``detect_post_type``) -> the label shown in a card's kicker.
POST_TYPE_LABELS = {
    "essay": "에세이",
    "photo": "사진기록",
    "link": "링크노트",
    "note": "짧은메모",
}
DEFAULT_POST_TYPE_LABEL = POST_TYPE_LABELS["essay"]


def classify_post(chars: int, image_count: int, has_url: bool) -> str:
    """Classify a post from the size of its text and the images in it.

    A long piece with a few figures is an essay; a post is a photo record only
    when the pictures outweigh the words.

    Args:
        chars: Length of the body as plain text.
        image_count: Number of images in the body.
        has_url: Whether the body contains an http(s) URL.

    Returns:
        ``"photo"`` when there are images and under 400 characters for each;
        otherwise ``"link"`` with a URL and under 900 characters; otherwise
        ``"note"`` under 260 characters; otherwise ``"essay"``.
    """
    if image_count and chars < PHOTO_MAX_CHARS_PER_IMAGE * image_count:
        return "photo"
    if has_url and chars < LINK_NOTE_MAX_CHARS:
        return "link"
    if chars < SHORT_NOTE_MAX_CHARS:
        return "note"
    return "essay"


def has_url(text: str) -> bool:
    """Tell whether a post body contains an http(s) URL."""
    return bool(_URL.search(text or ""))


def detect_post_type(text: str) -> str:
    """Classify a post body for card styling.

    Args:
        text: Markdown or HTML body.

    Returns:
        The type ``classify_post`` gives for the body's plain-text length,
        image count and links.
    """
    text = text or ""
    return classify_post(len(markdown_to_plain(text, max_len=None)), count_images(text), has_url(text))


def post_type_label(post_type: str) -> str:
    """Return the Korean kicker label for a post type.

    Args:
        post_type: A value returned by ``detect_post_type``.

    Returns:
        The label for that type, or the essay label for an unknown type.
    """
    return POST_TYPE_LABELS.get(post_type, DEFAULT_POST_TYPE_LABEL)
