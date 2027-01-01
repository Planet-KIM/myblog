"""Topics for the archive: every user's categories grouped by name.

Categories belong to users (everyone has their own "일반"), so listing them
one by one on a page that shows all blogs repeats names and grows with every
sign-up. A topic is one name: it stands for all categories with that name,
whoever owns them. Each user's own parent/child tree is not used here; it is
shown on their blog home.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Optional

from app import models

#: Most topics the archive lists.
TOPIC_LIMIT = 12


@dataclass(frozen=True)
class Topic:
    """Categories that share a name.

    Attributes:
        key: The name folded for comparison (``topic_key``).
        name: The name as shown, in the spelling that has the most posts.
        category_id: One category of the group, used in links
            (``?category_id=``); any member selects the whole topic.
        post_count: Public posts filed directly under the group's categories.
    """

    key: str
    name: str
    category_id: int
    post_count: int


def topic_key(name: Optional[str]) -> str:
    """Fold a category name so that spellings of one topic compare equal.

    Args:
        name: A category name.

    Returns:
        The name with surrounding and repeated whitespace removed, case-folded.
    """
    return " ".join((name or "").split()).casefold()


def group_topics(
    categories: Iterable[models.BoardCategory],
    direct_counts: Mapping[int, int],
    limit: int = TOPIC_LIMIT,
    keep_key: Optional[str] = None,
) -> list[Topic]:
    """Group categories by name into the topics the archive lists.

    Args:
        categories: Every category.
        direct_counts: Public posts filed directly in each category, by id.
        limit: Most topics to return.
        keep_key: Key of the topic being viewed; it is listed even when it has
            no public post or falls outside ``limit``.

    Returns:
        Topics that have a public post, most posts first (then by name), cut to
        ``limit``, followed by the ``keep_key`` topic if it was left out.
    """
    groups: dict[str, list[models.BoardCategory]] = {}
    for category in categories:
        groups.setdefault(topic_key(category.name), []).append(category)

    topics = []
    for key, members in groups.items():
        if not key:
            continue
        counts = {category.id: int(direct_counts.get(category.id, 0) or 0) for category in members}
        # Shown spelling: the member with the most posts (the oldest on a tie).
        shown = min(members, key=lambda category: (-counts[category.id], category.id))
        topics.append(Topic(key, shown.name.strip(), min(counts), sum(counts.values())))

    topics.sort(key=lambda topic: (-topic.post_count, topic.key))
    listed = [topic for topic in topics if topic.post_count][:limit]
    if keep_key and all(topic.key != keep_key for topic in listed):
        listed += [topic for topic in topics if topic.key == keep_key]
    return listed


def topic_category_ids(categories: Iterable[models.BoardCategory], category_id: int) -> list[int]:
    """Find every category that belongs to the same topic as one category.

    Args:
        categories: Every category.
        category_id: Id of one category of the topic.

    Returns:
        Ids of all categories with that category's name, ascending; just
        ``[category_id]`` when no category has that id.
    """
    category_list = list(categories)
    selected = next((category for category in category_list if category.id == category_id), None)
    if selected is None:
        return [category_id]
    key = topic_key(selected.name)
    return sorted(category.id for category in category_list if topic_key(category.name) == key)
