"""Posts listed beside the CV (/main): the CV owner's public posts with one tag.

The CV is one person's page on a multi-user site, so the list is limited to
that person's account and to a tag they choose (their paper analyses), not
"whatever anyone posted lately".
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app import models

#: Most posts listed beside the CV.
CV_POST_LIMIT = 6


def tagged_public_posts(db: Session, handle: str, tag: str, limit: int = CV_POST_LIMIT) -> list[models.BoardPost]:
    """List a user's public posts that carry a tag, newest first.

    Args:
        db: Database session.
        handle: The author's handle.
        tag: Tag name the posts must carry.
        limit: Most posts returned.

    Returns:
        The posts (private ones are never included); empty when the handle or
        the tag does not exist.
    """
    return (
        db.query(models.BoardPost)
        .join(models.BoardPost.user)
        .filter(
            models.User.handle == handle,
            models.BoardPost.is_private == False,  # noqa: E712
            models.BoardPost.tags.any(models.Tag.name == tag),
        )
        .order_by(models.BoardPost.created_at.desc())
        .limit(limit)
        .all()
    )
