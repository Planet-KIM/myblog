"""Portal recommendations: blogs to discover, related posts and curated links.

Ranking is done with plain SQL aggregates (shared tags, recency) and, for the
blogs to discover, a daily rotation; there is no personalised model.
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any


#: A blog counts as active when it has a public post newer than this many days.
ACTIVE_BLOG_DAYS = 90
#: Most blogs considered for one day's picks (the most recently active ones).
BLOG_POOL = 200


def rotate_daily(items: list, day: date) -> list:
    """Shuffle items the same way for everyone on one day, differently the next.

    Args:
        items: Items in a stable order (the result depends on it).
        day: The day that decides the shuffle.

    Returns:
        A new list with the items in that day's order.
    """
    shuffled = list(items)
    random.Random(day.isoformat()).shuffle(shuffled)
    return shuffled


def get_recommended_blogs(db, viewer=None, limit: int = 5) -> list[dict[str, Any]]:
    """Pick the blogs shown as "오늘의 작가" on the home.

    Every blog with a public post in the last ``ACTIVE_BLOG_DAYS`` days has
    the same chance: the active blogs are put in the day's order
    (``rotate_daily``), so the picks change daily and do not favour whoever
    posts most. Less recent blogs follow, newest activity first, only when
    the active ones do not fill ``limit``.

    Args:
        db: Database session.
        viewer: The logged-in user, or None. Their own blog and the blogs
            they already follow are left out.
        limit: Most blogs to return.

    Returns:
        Up to ``limit`` dicts with ``user`` (the blog's owner) and
        ``post_count`` (their public posts).
    """
    from sqlalchemy import func

    from app import models

    last_post_at = func.max(models.BoardPost.created_at)
    q = (
        db.query(models.User, func.count(models.BoardPost.id).label("post_count"), last_post_at.label("last_post_at"))
        .join(
            models.BoardPost,
            (models.BoardPost.user_id == models.User.id)
            & (models.BoardPost.is_private == False),  # noqa: E712
        )
        .filter(models.User.handle.isnot(None))
        .group_by(models.User.id)
    )

    exclude_ids: set[int] = set()
    if viewer is not None:
        exclude_ids.add(viewer.id)
        exclude_ids |= {
            row.author_user_id
            for row in db.query(models.AuthorFollow)
            .filter(models.AuthorFollow.user_id == viewer.id)
            .all()
        }
    if exclude_ids:
        q = q.filter(~models.User.id.in_(exclude_ids))

    rows = q.order_by(last_post_at.desc(), models.User.id.asc()).limit(BLOG_POOL).all()

    now = models.now_kst().replace(tzinfo=None)
    cutoff = now - timedelta(days=ACTIVE_BLOG_DAYS)
    active = [row for row in rows if row.last_post_at and row.last_post_at.replace(tzinfo=None) >= cutoff]
    quiet = [row for row in rows if row not in active]
    # Shuffle from one fixed order (by id) so every worker gives the same picks.
    todays = rotate_daily(sorted(active, key=lambda row: row[0].id), now.date()) + quiet
    return [{"user": row[0], "post_count": row.post_count} for row in todays[:limit]]


def get_related_posts(db, post, limit: int = 4) -> list:
    """태그를 공유하는 다른 공개 글(블로그 경계 없이).

    공유 태그 수 → 최신 순으로 정렬한다. 글에 태그가 없으면 빈 목록을 반환해
    호출부가 '같은 블로그의 다른 글'로 폴백하게 한다.
    """
    from sqlalchemy import func
    from sqlalchemy.orm import joinedload

    from app import models

    tag_ids = [t.id for t in (post.tags or [])]
    if not tag_ids:
        return []

    shared = func.count(models.Tag.id).label("shared")
    rows = (
        db.query(models.BoardPost, shared)
        .join(models.BoardPost.tags)
        .filter(models.Tag.id.in_(tag_ids))
        .filter(models.BoardPost.id != post.id)
        .filter(models.BoardPost.is_private == False)  # noqa: E712
        .options(joinedload(models.BoardPost.user))
        .group_by(models.BoardPost.id)
        .order_by(shared.desc(), models.BoardPost.created_at.desc())
        .limit(limit)
        .all()
    )
    return [p for (p, _shared) in rows]


def get_curated_home_recommendations() -> list[dict[str, Any]]:
    """
    홈 화면 추천 슬롯용 수동 큐레이션 데이터.
    추후 DB/관리자 페이지 연동 전까지 기본값으로 사용한다.
    """
    return [
        {
            "title": "Substack",
            "url": "https://substack.com/",
            "summary": "독립 뉴스레터/블로그 생태계",
            "kind": "newsletter_platform",
        },
        {
            "title": "Medium",
            "url": "https://medium.com/",
            "summary": "큐레이션 중심 읽기 경험",
            "kind": "blog_platform",
        },
        {
            "title": "Ghost",
            "url": "https://ghost.org/",
            "summary": "오너십 중심 퍼블리싱 플랫폼",
            "kind": "publishing_platform",
        },
        {
            "title": "Hashnode",
            "url": "https://hashnode.com/",
            "summary": "개발자 블로그/시리즈 중심",
            "kind": "dev_blog_platform",
        },
    ]
