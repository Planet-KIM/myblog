"""Board routes under ``/board``: writing, reading and managing posts.

Covers the per-user category manager, the new/edit/delete post flow for
both editors (Milkdown Markdown and TipTap magazine layouts), the post list
and detail pages, generated Open Graph/cover/starter thumbnails, comments,
saved magazine layout templates and user reports. Also holds the helpers
that derive a post title and a plain-text preview from the editor content.

Post bodies are stored as submitted and sanitized only when rendered.
"""
from typing import Optional
import logging
import re
from uuid import uuid4
from pathlib import Path
from datetime import datetime
from urllib.parse import quote, urlsplit

from fastapi import (
    APIRouter, Depends, Form, HTTPException, Request
)
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy import or_, func
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import models
from app.auth_utils import get_current_user, get_current_user_optional
from app.routers.upload.router import normalize_draft_id, prune_unused_uploads, relocate_draft_files
from app.routers.api import parse_tag_field, process_post_tags, recount_tags
from app.services.layout_quota import ensure_layout_budget, ensure_template_slot
from app.services.profile import author_matches, public_author_name
from app.services.sanitize import sanitize_html, sanitize_content_blocks
from app.services.content_blocks import has_layout, parse as parse_content_blocks
from app.services.citations import MAX_SOURCE_CHARS as REFERENCES_MAX_CHARS, number_citation_blocks, preview_html as references_preview_html
from app.services.csp import mark_editor_page
from app.services.category_limits import (
    category_count_error,
    category_placement_error,
    category_text_error,
    category_text_limits,
    clean_category_text,
)
from app.services.email_verification import is_verified, require_verified
from app.services.spellcheck_access import effective_level
from app.services.ratelimit import enforce
from app.services.seo import post_jsonld, breadcrumb_jsonld, post_meta
from app.services.static_assets import asset_version
from app.services.bilingual import has_pairs, pick_language
from app.services.image_size import add_image_sizes, block_image_sizes
from app.services.image_variants import add_card_block_sources, add_image_sources, block_image_sources, responsive_attrs
from app.services.plain_text import block_html_to_lines, drop_elements, markdown_line_text, markdown_to_plain, strip_tags
from app.services.post_media import extract_first_image
from app.services.post_toc import table_of_contents
from app.services.post_type import detect_post_type, post_type_label
from app.services.reading_time import estimate_reading_minutes
from app.services.home_sections import UNTITLED_LABEL, header_shows_title, label_card, title_label
from app.services.post_links import (
    build_post_card,
    card_block_ids,
    card_paragraph_ids,
    linking_posts,
    load_linked_posts,
    refresh_card_blocks,
    relabel_card_paragraphs,
    relabel_markdown_card_lines,
    replace_card_paragraphs,
    strip_card_block_snapshots,
    strip_card_snapshots,
)
from app.services.recommendations import get_related_posts
from app.config import settings
from app.services.category_counts import rollup_category_counts
from app.services.category_topics import group_topics, topic_category_ids, topic_key

router = APIRouter(prefix="/board", tags=["board"])

templates = Jinja2Templates(directory="app/templates")

logger = logging.getLogger(__name__)


templates.env.globals["asset_ver"] = asset_version
templates.env.globals["responsive_attrs"] = responsive_attrs
templates.env.globals["category_text_limits"] = category_text_limits
templates.env.filters["title_label"] = title_label


# ------------------------------------------------------------
# Markdown 첫 줄 제목 추출
# ------------------------------------------------------------
def extract_title_from_markdown(content: str) -> str:
    """Derive a post title from Markdown source.

    Uses the first line that is neither blank nor an image, with leading
    ``#`` markers and inline Markdown formatting removed.

    Args:
        content: Markdown source of the post.

    Returns:
        That line as plain text, cut to 200 characters, or ``UNTITLED_LABEL``.
    """
    import html as html_module

    lines = content.splitlines()
    for line in lines:
        line = line.strip()
        # 이미지나 빈 줄 건너뛰기
        if not line or line.startswith("!["):
            continue

        if line.startswith("#"):
            line = line.lstrip("#").strip()

        # **·__·링크 등 인라인 Markdown 제거 (선형 시간; Python-Markdown 은 '[' 반복에 2차 시간)
        plain = strip_tags(markdown_line_text(line), "")
        plain = html_module.unescape(plain).strip()

        if plain:
            return plain[:200]

    return UNTITLED_LABEL


# ------------------------------------------------------------
# HTML 에서 제목 추출 (TipTap용)
# ------------------------------------------------------------
# 제목 후보 요소의 여는/닫는 태그 (선형 탐색을 위해 따로 찾는다)
_HEADING_OPEN = re.compile(r"<h[1-3][^<>]*>")
_HEADING_CLOSE = re.compile(r"</h[1-3]>")
_PARAGRAPH_OPEN = re.compile(r"<p[^<>]*>")
_PARAGRAPH_CLOSE = re.compile(r"</p>")


def _first_element_text(html: str, opening: re.Pattern, closing: re.Pattern) -> str:
    """Plain text of the first element that ``opening`` starts and ``closing`` ends.

    Finds the first opening tag, then the first closing tag after it: the
    match the lazy regex ``<open>(.*?)</close>`` found, in linear time instead
    of rescanning the rest of the body from every opening tag (when the first
    opening tag has no closing tag after it, no later one has either).

    Args:
        html: HTML text.
        opening: Pattern of the opening tag.
        closing: Pattern of the closing tag.

    Returns:
        The element's text with tags removed and entities decoded, or "" when
        there is no such element.
    """
    import html as html_module

    start = opening.search(html)
    end = closing.search(html, start.end()) if start else None
    if not end:
        return ""
    return html_module.unescape(strip_tags(html[start.end():end.start()], "")).strip()


def extract_title_from_html(html: str) -> str:
    """Take a post title from HTML: the first h1-h3, else the first paragraph.

    Args:
        html: HTML body (TipTap).

    Returns:
        That element's text, cut to 200 characters, or ``UNTITLED_LABEL``.
    """
    for opening, closing in ((_HEADING_OPEN, _HEADING_CLOSE), (_PARAGRAPH_OPEN, _PARAGRAPH_CLOSE)):
        plain = _first_element_text(html, opening, closing)
        if plain:
            return plain[:200]
    return UNTITLED_LABEL


# ------------------------------------------------------------
# Milkdown 최상단 1줄 제목 추출
# ------------------------------------------------------------
def extract_title_from_milkdown_top_line(
    content_html: Optional[str],
    content: Optional[str] = None,
) -> str:
    """Take a post title from Milkdown content: its first meaningful line.

    Code, images, editor boilerplate and leftover tag fragments are skipped.

    Args:
        content_html: Rendered HTML, if any.
        content: Markdown source, used when there is no HTML.

    Returns:
        That line, cut to 200 characters, or ``UNTITLED_LABEL``.
    """
    import html as html_module

    source = (content_html or content or "").strip()
    if not source:
        return UNTITLED_LABEL

    # 1) entity decode
    text = html_module.unescape(source)

    # 2) 코드/스타일 블록 제거 (제목 후보에서 제외)
    text = drop_elements(text, replacement="\n")

    # 3) 줄 경계 보존 + 나머지 태그 제거
    text = block_html_to_lines(text, "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    boilerplate_phrases = (
        "여기에 내용을 작성하세요.",
        "type here...",
        "print(\"hello world\")",
        "print('hello world')",
    )

    in_code_fence = False
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if re.match(r"^```", line):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue

        if line.startswith("#"):
            line = line.lstrip("#").strip()
        if not line:
            continue

        if re.match(r"^!\[[^\]]*\]\([^)]+\)", line):
            continue

        lower_line = line.lower()
        if any(phrase in lower_line for phrase in boilerplate_phrases):
            continue

        # 저장 중 섞인 태그 잔재 문자열 방어
        if "data-text-color" in lower_line or "<span" in lower_line or "</span" in lower_line:
            continue

        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            return cleaned[:200]

    return UNTITLED_LABEL


def derive_title(
    editor_type: Optional[str],
    content_html: Optional[str],
    content: Optional[str],
    lang: str = "ko",
) -> str:
    """Derive a post title from its body in one language.

    Bilingual ``{{ko||en}}`` pairs are reduced to ``lang`` first, so the title
    never carries the pair markup; then the extractor for the editor type runs.

    Args:
        editor_type: ``"tiptap"``, ``"milkdown"`` or anything else for Markdown.
        content_html: HTML body, if any.
        content: Source body (HTML or Markdown), if any.
        lang: ``"ko"`` (stored title) or ``"en"`` (English title on the post page).

    Returns:
        The title as plain text, or ``UNTITLED_LABEL``.
    """
    html_one = pick_language(content_html, lang) if content_html else content_html
    source_one = pick_language(content, lang) if content else content
    if editor_type == "tiptap":
        return extract_title_from_html(html_one or source_one)
    if editor_type == "milkdown":
        return extract_title_from_milkdown_top_line(html_one, source_one)
    return extract_title_from_markdown(source_one)


# ------------------------------------------------------------
# Markdown to plain text preview (마크다운 기호 제거)
# ------------------------------------------------------------
def create_preview(
    content_html: Optional[str],
    content: Optional[str] = None,
    max_length: int = 200,
) -> str:
    """Make a card preview: plain text from an HTML/Markdown body.

    Every step is linear in the body length; it runs on each list and post
    page view.

    Args:
        content_html: HTML body, if any.
        content: Source body, used when there is no HTML.
        max_length: Cut the text at a word boundary near this length and add
            ``...``.

    Returns:
        The preview, or "" when there is no text.
    """
    import html as html_module

    source = (content_html or content or "").strip()
    if not source:
        return ""

    text = html_module.unescape(source)

    # 코드/스크립트/스타일 블록 제거
    text = drop_elements(text, replacement="\n")
    text = re.sub(r"```[\s\S]*?```", "\n", text)
    text = pick_language(text)  # 이중 언어 {{ko||en}} 은 한국어만

    # 블록 경계 보존 + 잔여 태그 제거 및 공백 정리
    text = block_html_to_lines(text, " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        return ""

    if len(text) > max_length:
        text = text[:max_length].rsplit(" ", 1)[0] + "..."

    return text


# ------------------------------------------------------------
# 다른 글 카드 (글 연결)
# ------------------------------------------------------------
def site_hosts(request: Request) -> set[str]:
    """Host names under which links count as links to this site.

    Args:
        request: The incoming request.

    Returns:
        The request's host name and SITE_BASE_URL's, when set (no ports).
    """
    hosts = {request.url.hostname, urlsplit(settings.SITE_BASE_URL or "").hostname}
    return {h for h in hosts if h}


def render_post_cards(
    db: Session,
    ids: list[int],
    viewer: Optional[models.User],
    english: bool = True,
) -> dict[int, str]:
    """Render the cards (templates/_post_card.html) for linked posts.

    Args:
        db: Database session.
        ids: Linked post ids.
        viewer: The reader; posts they may not open get the unavailable card.
        english: Give bilingual posts their English title and preview too.

    Returns:
        Post id -> card HTML.
    """
    macro = templates.env.get_template("_post_card.html").module.post_link_card
    posts = load_linked_posts(db, ids, viewer)
    cards = {}
    for post_id in dict.fromkeys(ids):
        post = posts.get(post_id)
        card = None
        if post:
            title_en = None
            if english and (has_pairs(post.content_html) or has_pairs(post.content)):
                title_en = derive_title(post.editor_type, post.content_html, post.content, "en")
            card = build_post_card(post, title_en)
        cards[post_id] = str(macro(card, post_id, english))
    return cards


# ------------------------------------------------------------
# normal 기본 카테고리 자동 생성
# ------------------------------------------------------------
def ensure_default_category(db: Session, user: models.User):
    """사용자(블로그 소유자)별 기본 '일반' 카테고리를 보장한다."""
    normal = (
        db.query(models.BoardCategory)
        .filter_by(name="일반", user_id=user.id)
        .first()
    )
    if not normal:
        normal = models.BoardCategory(
            name="일반",
            description="기본 카테고리 (자동 생성)",
            parent_id=None,   # 최상위
            user_id=user.id,
        )
        db.add(normal)
        db.commit()
        db.refresh(normal)
    return normal


# ============================================================
# ★ 카테고리 페이지 (항상 최상단)
# ============================================================
@router.get("/categories", response_class=HTMLResponse)
def category_list(
    request: Request,
    created: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Render the user's category manager.

    Creates the user's default category first if it is missing. Post counts
    include posts in sub-categories.

    Args:
        request: The incoming request.
        created: When set, show the "category created" message.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        The ``board_categories.html`` page.

    Raises:
        HTTPException: 401 if not logged in.
    """
    ensure_default_category(db, current_user)

    categories = (
        db.query(models.BoardCategory)
        .filter(models.BoardCategory.user_id == current_user.id)
        .order_by(models.BoardCategory.created_at.asc())
        .all()
    )

    count_rows = (
        db.query(models.BoardPost.category_id, func.count(models.BoardPost.id))
        .group_by(models.BoardPost.category_id)
        .all()
    )
    direct_post_count_map = {row[0]: row[1] for row in count_rows}
    post_count_map = rollup_category_counts(categories, direct_post_count_map)

    return templates.TemplateResponse(
        request,
        "board_categories.html",
        {
            "request": request,
            "categories": categories,
            "post_count_map": post_count_map,
            "current_user": current_user,
            "error": None,
            "success": "Category created successfully!" if created else None,
        },
    )


@router.post("/categories", response_class=HTMLResponse)
def category_create(
    request: Request,
    name: str = Form(...),
    description: Optional[str] = Form(None),
    parent_id: Optional[str] = Form(None),  # ★ 폼에서 넘어오는 parent_id (문자열)
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Create a category in the user's blog, optionally under a parent.

    The name and description are NFC-normalized and trimmed, then held to
    the category limits (``app/services/category_limits.py``): name and
    description length, categories per user and tree depth.

    Args:
        request: The incoming request.
        name: Category name; required and unique within the user's
            categories.
        description: Optional description.
        parent_id: Id of one of the user's categories, or empty for a
            top-level category.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to ``/board/categories?created=1`` on success, or the
        category page again with an error message (status 200) when the name
        is empty, too long or taken, the description is too long, the parent
        is invalid, or the user is at the category count or depth limit.

    Raises:
        HTTPException: 401 if not logged in.
    """

    ensure_default_category(db, current_user)

    name = clean_category_text(name)
    description = clean_category_text(description)
    error: Optional[str] = None

    # ─────────────────────────────────────────
    # 1) 기본 검증: 이름 필수, 이름·설명 길이
    # ─────────────────────────────────────────
    if not name:
        error = "Category name is required."
    else:
        error = category_text_error(name, description)

    # ─────────────────────────────────────────
    # 2) 중복 이름 체크 (본인 블로그 범위 내에서만)
    # ─────────────────────────────────────────
    if not error:
        exists = (
            db.query(models.BoardCategory)
            .filter(
                models.BoardCategory.name == name,
                models.BoardCategory.user_id == current_user.id,
            )
            .first()
        )
        if exists:
            error = "Category already exists."

    # ─────────────────────────────────────────
    # 3) parent_id 해석 (빈 문자열이면 최상위, 본인 소유만 허용)
    # ─────────────────────────────────────────
    parent = None
    if not error:
        if parent_id not in (None, ""):
            try:
                parent_id = int(parent_id)
            except ValueError:
                error = "Invalid parent category."
            else:
                parent = (
                    db.query(models.BoardCategory)
                    .filter(
                        models.BoardCategory.id == parent_id,
                        models.BoardCategory.user_id == current_user.id,
                    )
                    .first()
                )
                if not parent:
                    error = "Parent category not found."

    # 개수·깊이 한도 (본인 카테고리 기준)
    if not error:
        own_categories = db.query(models.BoardCategory).filter(models.BoardCategory.user_id == current_user.id).all()
        error = category_count_error(len(own_categories)) or category_placement_error(
            own_categories, None, parent.id if parent else None
        )

    # ─────────────────────────────────────────
    # 4) 에러 있으면 다시 리스트 렌더
    # ─────────────────────────────────────────
    if error:
        categories = (
            db.query(models.BoardCategory)
            .filter(models.BoardCategory.user_id == current_user.id)
            .order_by(models.BoardCategory.created_at.asc())
            .all()
        )
        count_rows = (
            db.query(models.BoardPost.category_id, func.count(models.BoardPost.id))
            .group_by(models.BoardPost.category_id)
            .all()
        )
        direct_post_count_map = {row[0]: row[1] for row in count_rows}
        post_count_map = rollup_category_counts(categories, direct_post_count_map)

        return templates.TemplateResponse(
            request,
            "board_categories.html",
            {
                "request": request,
                "categories": categories,
                "post_count_map": post_count_map,
                "current_user": current_user,
                "error": error,
                "success": None,
            },
        )

    # ─────────────────────────────────────────
    # 5) 실제 카테고리 생성 (소유자 + parent_id 반영)
    # ─────────────────────────────────────────
    category = models.BoardCategory(
        name=name,
        description=description or None,
        parent_id=parent.id if parent else None,
        user_id=current_user.id,
    )
    db.add(category)
    db.commit()

    return RedirectResponse("/board/categories?created=1", status_code=303)


# ============================================================
# ★ 카테고리 이동 (Drag & Drop API)
# ============================================================
class CategoryMoveRequest(BaseModel):
    """JSON body for moving a category in the tree.

    Attributes:
        category_id: The category to move.
        new_parent_id: The new parent category, or None for top level.
    """

    category_id: int
    new_parent_id: Optional[int] = None

@router.post("/categories/move")
def category_move(
    req: CategoryMoveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Move one of the user's categories under a new parent (drag and drop).

    Args:
        req: The category and its new parent.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        ``{"status": "success"}``.

    Raises:
        HTTPException: 401 if not logged in; 404 if the category or the new
            parent is not one of the user's categories; 400 if the move would
            put a category inside itself or one of its descendants, or make
            the tree deeper than ``CATEGORY_MAX_DEPTH``.
    """
    category = db.query(models.BoardCategory).filter(
        models.BoardCategory.id == req.category_id,
        models.BoardCategory.user_id == current_user.id,
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Prevent circular dependency (e.g. moving parent into its own child)
    if req.new_parent_id == req.category_id:
        raise HTTPException(status_code=400, detail="Cannot move category into itself")

    if req.new_parent_id:
        # 새 부모도 반드시 본인 소유여야 함
        current_parent = db.query(models.BoardCategory).filter(
            models.BoardCategory.id == req.new_parent_id,
            models.BoardCategory.user_id == current_user.id,
        ).first()
        if not current_parent:
            raise HTTPException(status_code=404, detail="Parent category not found")
        while current_parent:
            if current_parent.id == req.category_id:
                raise HTTPException(status_code=400, detail="Cannot move a category into its own descendant")
            if current_parent.parent_id:
                current_parent = db.query(models.BoardCategory).filter(
                    models.BoardCategory.id == current_parent.parent_id,
                    models.BoardCategory.user_id == current_user.id,
                ).first()
            else:
                break

    own_categories = db.query(models.BoardCategory).filter(models.BoardCategory.user_id == current_user.id).all()
    depth_error = category_placement_error(own_categories, category.id, req.new_parent_id or None)
    if depth_error:
        raise HTTPException(status_code=400, detail=depth_error)

    category.parent_id = req.new_parent_id
    db.commit()
    return {"status": "success"}


# ============================================================
# ★ 카테고리 삭제
# ============================================================
@router.post("/categories/{category_id}/delete")
def category_delete(
    category_id: int,
    reassign_to: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Delete one of the user's categories.

    Posts in the category must be moved to another of the user's categories
    via ``reassign_to``. Child categories are attached to the deleted
    category's parent.

    Args:
        category_id: The category to delete.
        reassign_to: Id of the category that receives its posts; required when
            the category has posts.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        ``{"status": "success", "deleted_id": category_id}``.

    Raises:
        HTTPException: 401 if not logged in; 404 if the category is not the
            user's; 400 for the default category, or when the category has
            posts and ``reassign_to`` is missing, not an integer, not one of
            the user's categories, or the category itself.
    """
    category = db.query(models.BoardCategory).filter(
        models.BoardCategory.id == category_id,
        models.BoardCategory.user_id == current_user.id,
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    if category.name in ("일반", "normal"):
        raise HTTPException(status_code=400, detail="Cannot delete the default category")

    post_count = db.query(models.BoardPost).filter(
        models.BoardPost.category_id == category_id
    ).count()

    if post_count > 0:
        if not reassign_to:
            raise HTTPException(
                status_code=400,
                detail=f"Category has {post_count} post(s). Provide reassign_to.",
            )
        try:
            reassign_id = int(reassign_to)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid reassign_to value")

        target = db.query(models.BoardCategory).filter(
            models.BoardCategory.id == reassign_id,
            models.BoardCategory.user_id == current_user.id,
        ).first()
        if not target:
            raise HTTPException(status_code=400, detail="Reassign target not found")
        if target.id == category_id:
            raise HTTPException(status_code=400, detail="Cannot reassign to the same category")

        db.query(models.BoardPost).filter(
            models.BoardPost.category_id == category_id
        ).update({"category_id": reassign_id})

    # 자식 카테고리를 삭제 카테고리의 부모로 re-parent (고아 방지)
    db.query(models.BoardCategory).filter(
        models.BoardCategory.parent_id == category_id
    ).update({"parent_id": category.parent_id})
    db.flush()

    db.delete(category)
    db.commit()
    return {"status": "success", "deleted_id": category_id}


# ============================================================
# ★ 카테고리 이름 변경
# ============================================================
class CategoryRenameRequest(BaseModel):
    """JSON body for renaming a category.

    Attributes:
        name: The new name.
    """

    name: str


@router.post("/categories/{category_id}/rename")
def category_rename(
    category_id: int,
    req: CategoryRenameRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Rename one of the user's categories.

    Args:
        category_id: The category to rename.
        req: The new name; NFC-normalized and trimmed.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        ``{"status": "success", "id": category_id, "name": <new name>}``.

    Raises:
        HTTPException: 401 if not logged in; 400 if the name is empty or longer
            than ``CATEGORY_NAME_MAX_CHARS``; 404 if the category is not the
            user's; 409 if the user already has a category with that name.
    """
    name = clean_category_text(req.name)
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    too_long = category_text_error(name)
    if too_long:
        raise HTTPException(status_code=400, detail=too_long)

    category = db.query(models.BoardCategory).filter(
        models.BoardCategory.id == category_id,
        models.BoardCategory.user_id == current_user.id,
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    existing = db.query(models.BoardCategory).filter(
        models.BoardCategory.name == name,
        models.BoardCategory.user_id == current_user.id,
        models.BoardCategory.id != category_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Category name already exists")

    category.name = name
    db.commit()
    return {"status": "success", "id": category_id, "name": category.name}


# ============================================================
# ★ 이미지 임시 업로드 폴더 이전 로직
# ============================================================
def relocate_draft_images(post: models.BoardPost, draft_id: str, db: Session) -> None:
    """
    새 글 작성 시 임시로 YYYY/MM/draft_<draft_id> 에 저장된 이미지를
    YYYY/MM/<post_id> 로 이동시키고, URL을 업데이트합니다.
    """
    if not post.content:
        return

    # Match: /static/uploads/<user_id>/<YYYY>/<MM>/draft_<draft_id>/<filename>
    # Note: re.escape ensures draft_id is safe just in case.
    pattern = re.compile(rf"/static/uploads/({post.user_id})/(\d{{4}}/\d{{2}})/draft_{re.escape(draft_id)}/([^)\s\"']+)")
    
    mapping = {}
    raw_content = post.content or ""
    raw_html = post.content_html or ""
    union_text = raw_content + "\n" + raw_html
    
    # Path to the uploads directory relative to this file
    UPLOAD_ROOT = Path(__file__).resolve().parent.parent.parent / "static" / "uploads"
    
    for m in pattern.finditer(union_text):
        old_url = m.group(0)
        uid = m.group(1)
        year_month = m.group(2)
        filename = m.group(3)
        
        new_url = f"/static/uploads/{uid}/{year_month}/{post.id}/{filename}"
        mapping[old_url] = new_url
        
        # 파일 이동 처리
        src_path = UPLOAD_ROOT / uid / year_month / f"draft_{draft_id}" / filename
        if src_path.exists():
            dest_dir = UPLOAD_ROOT / uid / year_month / str(post.id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_path = dest_dir / filename
            try:
                src_path.rename(dest_path)
            except FileExistsError:
                pass
                
    if mapping:
        for old, new in sorted(mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
            raw_content = raw_content.replace(old, new)
            raw_html = raw_html.replace(old, new)
        post.content = raw_content
        post.content_html = raw_html
        db.commit()

    # draft 폴더 삭제 (이동 후 비어있으면 정리)
    import shutil
    for uid in {m.group(1) for m in pattern.finditer(union_text)}:
        for ym in {m.group(2) for m in pattern.finditer(union_text)}:
            draft_dir = UPLOAD_ROOT / uid / ym / f"draft_{draft_id}"
            if draft_dir.exists():
                shutil.rmtree(draft_dir, ignore_errors=True)


# ============================================================
# ★ 새 글 작성 (/new)
# ============================================================
@router.get("/new", response_class=HTMLResponse)
def board_new(
    request: Request,
    editor: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Show the editor chooser or the new-post editor.

    Args:
        request: The incoming request.
        editor: ``"milkdown"`` or ``"tiptap"``; any other value (or none) shows
            the editor chooser.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        ``board_select_editor.html``, or the chosen editor page
        (``board_new_clean.html`` for Milkdown, ``board_new_tiptap.html`` for
        TipTap) with the user's categories, a fresh draft id, popular tags
        and the user's spell-check level (the editor hides what it does not
        allow). Editor pages get the CSP that allows inline ``<style>``
        (``csp.mark_editor_page``).

    Raises:
        HTTPException: 401 if not logged in.
    """
    # 에디터 선택 안 했으면 선택 페이지로
    if editor not in ("milkdown", "tiptap"):
        return templates.TemplateResponse(
            request,
            "board_select_editor.html",
            {"request": request, "current_user": current_user},
        )

    normal = ensure_default_category(db, current_user)

    categories = (
        db.query(models.BoardCategory)
        .filter(models.BoardCategory.user_id == current_user.id)
        .order_by(models.BoardCategory.created_at.asc())
        .all()
    )

    template_name = "board_new_tiptap.html" if editor == "tiptap" else "board_new_clean.html"
    mark_editor_page(request)   # 편집기의 <style> 허용 (app/services/csp.py)
    popular_tags = (
        db.query(models.Tag)
        .filter(models.Tag.count > 0)
        .order_by(models.Tag.count.desc(), models.Tag.name.asc())
        .limit(12)
        .all()
    )

    return templates.TemplateResponse(
        request,
        template_name,
        {
            "request": request,
            "categories": categories,
            "normal_category_id": normal.id,
            "current_user": current_user,
            "draft_id": str(uuid4()),
            "tags_value": "",
            "popular_tags": popular_tags,
            "spellcheck_level": effective_level(current_user),
        },
    )


def _after_save_redirect(post_id: int, publish_held: bool) -> RedirectResponse:
    """Redirect after saving a post: to the post, or to email verification when publishing was held.

    Args:
        post_id: The saved post.
        publish_held: True when the user asked to publish but the post was
            saved private because their email is not verified.

    Returns:
        A 303 redirect.
    """
    if publish_held:
        return RedirectResponse(f"/auth/verify-email?reason=publish&next=/board/{post_id}", status_code=303)
    return RedirectResponse(f"/board/{post_id}", status_code=303)


def _without_card_snapshots(content, content_html, content_blocks):
    """Empty the linked-post cards a magazine editor saved in a post's bodies.

    The post page and the editor draw each card from its post id, so the
    stored copy (the linked post's title and preview) is not needed; kept, it
    would outlive the linked post turning private (search, RSS, previews).

    Args:
        content: Submitted text body (the magazine editor sends its HTML here).
        content_html: Submitted HTML body.
        content_blocks: Submitted layout JSON.

    Returns:
        The three values with card markup emptied (None stays None).
    """
    return (
        strip_card_snapshots(content),
        strip_card_snapshots(content_html),
        strip_card_block_snapshots(content_blocks),
    )


def _relabel_card_lines(content, content_html, hosts):
    """Save a neutral label instead of the linked post's title on Markdown card lines.

    Only for Markdown posts: there a paragraph holding just a link to a post
    is shown as that post's current card, so its link text (the title when
    it was linked) is seen only in search, RSS and previews, where it would
    outlive the linked post turning private. In a magazine text block such a
    paragraph is shown as written, so it is left alone.

    Args:
        content: Submitted Markdown body.
        content_html: Submitted HTML body.
        hosts: Host names that count as this site (:func:`site_hosts`).

    Returns:
        ``(content, content_html)`` with card-line link texts replaced.
    """
    return relabel_markdown_card_lines(content, hosts), relabel_card_paragraphs(content_html, hosts)


@router.post("/new", response_class=HTMLResponse)
def board_create(
    request: Request,
    content: str = Form(...),
    content_html: Optional[str] = Form(None),
    is_private: Optional[bool] = Form(False),
    show_title: Optional[bool] = Form(False),
    category_id: Optional[str] = Form(None),
    draft_id: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    editor_type: Optional[str] = Form("milkdown"),
    content_blocks: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Publish a new post.

    The title is extracted from the content according to the editor type. A
    stats row is created. Without a verified email (while verification is
    active) the post is saved private and the user is sent to the
    verification page. When a draft id is given, files uploaded to the
    draft are moved to the post and the draft is deleted; those the post
    does not use are then deleted (``prune_unused_uploads``).

    Args:
        request: The incoming request.
        content: Markdown (or text) content of the post.
        content_html: Rendered HTML from the editor.
        is_private: Make the post visible only to its author.
        show_title: Show the title on the post page.
        category_id: One of the user's categories; empty or ``"0"`` means the
            default category.
        draft_id: UUID of the autosave draft whose uploads belong to the post.
        tags: Comma-separated tag names.
        editor_type: ``"milkdown"`` (default) or ``"tiptap"``.
        content_blocks: TipTap/magazine block JSON.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the new post (or to email verification, see above).

    Raises:
        HTTPException: 401 if not logged in; 400 if ``draft_id`` is not a UUID,
            ``category_id`` is not an integer, the category is not the
            user's, or the tags break the tag limits; 413 if the layout would
            exceed the user's layout storage budget.
    """
    # draft_id·태그는 DB 기록 전에 검증 (잘못된 값이면 글 생성 전 400)
    draft_id = normalize_draft_id(draft_id)
    tag_names = parse_tag_field(tags)
    content, content_html, content_blocks = _without_card_snapshots(content, content_html, content_blocks)
    if (editor_type or "milkdown") != "tiptap":
        content, content_html = _relabel_card_lines(content, content_html, site_hosts(request))
    ensure_layout_budget(db, current_user.id, len(content_blocks or ""))

    normal = ensure_default_category(db, current_user)

    # 카테고리 선택 없으면 normal 에 저장
    try:
        category_id_int = int(category_id) if category_id not in (None, "", "0") else normal.id
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid category ID format")

    # 유효성 검사: 반드시 본인 소유 카테고리여야 함
    category = (
        db.query(models.BoardCategory)
        .filter(
            models.BoardCategory.id == category_id_int,
            models.BoardCategory.user_id == current_user.id,
        )
        .first()
    )
    if not category:
        raise HTTPException(400, "Invalid category")

    # 이메일 인증 전에는 공개 발행 대신 비공개로 저장한다 (인증 뒤 공개로 바꿀 수 있다)
    publish_held = not is_private and not is_verified(current_user)
    if publish_held:
        is_private = True

    # 에디터 타입별 제목 추출 (이중 언어는 한국어로)
    title = derive_title(editor_type, content_html, content)

    post = models.BoardPost(
        title=title,
        content=content,
        content_html=content_html,
        editor_type=editor_type or "milkdown",
        content_blocks=content_blocks,
        is_private=is_private,
        show_title=show_title,
        author=public_author_name(current_user),
        user_id=current_user.id,
        category_id=category_id_int,
    )
    db.add(post)
    db.commit()
    db.refresh(post)

    if tag_names:
        process_post_tags(db, post, tag_names)

    # Create initial statistics record
    stats = models.PostStats(post_id=post.id, views=0, likes=0)
    db.add(stats)
    db.commit()

    if draft_id:
        relocate_draft_images(post, draft_id, db)
        relocate_draft_files(post, draft_id, db)

        # Delete draft after successful post creation
        draft = db.query(models.Draft).filter(
            models.Draft.id == draft_id,
            models.Draft.user_id == current_user.id
        ).first()
        if draft:
            db.delete(draft)
            db.commit()

    # 초안에 올렸지만 본문에 쓰지 않은 파일 정리
    prune_unused_uploads(db, post)

    return _after_save_redirect(post.id, publish_held)


# ============================================================
# ★ 글 수정
# ============================================================
@router.get("/{post_id}/edit", response_class=HTMLResponse)
def board_edit(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Show the editor for one of the user's posts.

    Args:
        post_id: The post to edit.
        request: The incoming request.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        ``board_edit_tiptap.html`` for TipTap posts or ``board_edit.html``
        otherwise, with the sanitized block JSON and initial HTML (the
        editors load it with innerHTML), the user's categories, the post's
        tags, popular tags and the user's spell-check level, under the CSP
        that allows inline ``<style>`` (``csp.mark_editor_page``).

    Raises:
        HTTPException: 401 if not logged in, 404 if the post does not exist,
            403 if it belongs to another user.
    """
    normal = ensure_default_category(db, current_user)

    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")

    if post.user_id != current_user.id:
        raise HTTPException(403, "Not authorized")

    categories = (
        db.query(models.BoardCategory)
        .filter(models.BoardCategory.user_id == current_user.id)
        .order_by(models.BoardCategory.created_at.asc())
        .all()
    )

    template_name = "board_edit_tiptap.html" if post.editor_type == "tiptap" else "board_edit.html"
    mark_editor_page(request)   # 편집기의 <style> 허용 (app/services/csp.py)

    # XSS 방어: 에디터에 주입되는 content_blocks·HTML 도 정제 (에디터가 innerHTML 로 읽는다)
    post.content_blocks_safe = sanitize_content_blocks(post.content_blocks)
    initial_html = sanitize_html(post.content_html or post.content or "")

    popular_tags = (
        db.query(models.Tag)
        .filter(models.Tag.count > 0)
        .order_by(models.Tag.count.desc(), models.Tag.name.asc())
        .limit(12)
        .all()
    )

    return templates.TemplateResponse(
        request,
        template_name,
        {
            "request": request,
            "post": post,
            "categories": categories,
            "normal_category_id": normal.id,
            "current_user": current_user,
            "tags_value": ", ".join(t.name for t in post.tags),
            "popular_tags": popular_tags,
            "initial_html": initial_html,
            "spellcheck_level": effective_level(current_user),
        },
    )


@router.post("/{post_id}/edit", response_class=HTMLResponse)
def board_update(
    post_id: int,
    request: Request,
    content: str = Form(...),
    content_html: Optional[str] = Form(None),
    is_private: Optional[bool] = Form(False),
    show_title: Optional[bool] = Form(False),
    category_id: Optional[str] = Form(None),
    draft_id: Optional[str] = Form(None),
    editor_type: Optional[str] = Form(None),
    content_blocks: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Save changes to one of the user's posts.

    The title is re-extracted from the content. A category the user does not
    own falls back to the default category. Making a private post public
    needs a verified email (while verification is active); otherwise it
    stays private and the user is sent to the verification page. ``editor_type`` and
    ``content_blocks`` are only replaced when non-empty values are sent; tags
    are replaced when the field is sent (an empty value removes all tags),
    and the post's tags are recounted either way (its visibility may have
    changed). Files uploaded to ``draft_id`` are moved to the post, and the post's
    uploads that nothing saved uses any more are deleted
    (``prune_unused_uploads``).

    Args:
        post_id: The post to update.
        request: The incoming request.
        content: Markdown (or text) content.
        content_html: Rendered HTML from the editor.
        is_private: Make the post visible only to its author.
        show_title: Show the title on the post page.
        category_id: Category id; empty or ``"0"`` means the default category.
        draft_id: UUID of the editing session's upload draft.
        editor_type: ``"milkdown"`` or ``"tiptap"``; keeps the current type
            when omitted.
        content_blocks: TipTap/magazine block JSON.
        tags: Comma-separated tag names.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the post (or to email verification, see above).

    Raises:
        HTTPException: 401 if not logged in; 400 if ``draft_id`` is not a UUID,
            ``category_id`` is not an integer or the tags break the tag
            limits; 404 if the post does not exist; 403 if it belongs to
            another user; 413 if a new layout would exceed the user's layout
            storage budget.
    """
    draft_id = normalize_draft_id(draft_id)
    tag_names = parse_tag_field(tags) if tags is not None else None
    content, content_html, content_blocks = _without_card_snapshots(content, content_html, content_blocks)

    normal = ensure_default_category(db, current_user)

    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")

    if post.user_id != current_user.id:
        raise HTTPException(403, "Not authorized")

    if content_blocks:
        ensure_layout_budget(
            db, current_user.id, len(content_blocks) - len(post.content_blocks or "")
        )

    try:
        category_id_int = int(category_id) if category_id not in (None, "", "0") else normal.id
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid category ID format")

    # 선택 카테고리는 반드시 본인 소유여야 함 (아니면 기본 카테고리로)
    owned = db.query(models.BoardCategory).filter(
        models.BoardCategory.id == category_id_int,
        models.BoardCategory.user_id == current_user.id,
    ).first()
    if not owned:
        category_id_int = normal.id

    # 에디터 타입에 따라 제목 추출 분기
    effective_editor_type = editor_type or post.editor_type or "milkdown"
    if effective_editor_type != "tiptap":
        content, content_html = _relabel_card_lines(content, content_html, site_hosts(request))
    post.title = derive_title(effective_editor_type, content_html, content)

    post.content = content
    post.content_html = content_html
    # 비공개 → 공개 전환은 이메일 인증 뒤에만 (이미 공개된 글은 그대로)
    publish_held = not is_private and bool(post.is_private) and not is_verified(current_user)
    if publish_held:
        is_private = True
    post.is_private = is_private
    post.show_title = show_title
    post.category_id = category_id_int

    if editor_type:
        post.editor_type = editor_type
    if content_blocks:
        post.content_blocks = content_blocks

    db.commit()

    # 태그 갱신 (제출된 경우에만; 빈 문자열이면 전체 해제). 공개 여부가 바뀌었을 수 있으므로
    # 태그를 보내지 않았어도 이 글의 태그 수는 다시 센다
    if tag_names is not None:
        process_post_tags(db, post, tag_names)
    else:
        recount_tags(db, post.tags)
        db.commit()

    if draft_id:
        relocate_draft_files(post, draft_id, db)

    # 본문에서 뺐거나 편집 중 올리고 쓰지 않은 파일 정리
    prune_unused_uploads(db, post)

    return _after_save_redirect(post_id, publish_held)


# ============================================================
# ★ 게시글 삭제
# ============================================================
def _delete_post_references(db: Session, post_id: int) -> None:
    """Delete the rows that point to a post, without committing.

    That is its notifications, all of its comments (moderator-hidden ones
    too: a bulk delete is not a SELECT, so the hidden-content filter does
    not apply) and the reports against the post or those comments.

    Args:
        db: Database session; the caller commits.
        post_id: The post about to be deleted.
    """
    comment_ids = [
        cid for (cid,) in db.query(models.Comment.id)
        .execution_options(include_hidden=True)
        .filter(models.Comment.post_id == post_id)
        .all()
    ]
    db.query(models.Notification).filter(
        models.Notification.post_id == post_id
    ).delete(synchronize_session=False)
    db.query(models.Report).filter(
        or_(
            (models.Report.target_type == "post") & (models.Report.target_id == post_id),
            (models.Report.target_type == "comment") & models.Report.target_id.in_(comment_ids),
        )
    ).delete(synchronize_session=False)
    db.query(models.Comment).filter(
        models.Comment.post_id == post_id
    ).delete(synchronize_session=False)


@router.post("/{post_id}/delete")
def board_delete(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Delete one of the user's posts together with everything that points to it.

    Removes the post's upload records and its upload folder on disk, and its
    notifications, comments (hidden ones too) and reports. SQLite does not
    enforce the foreign keys' ON DELETE CASCADE here, and it may give the
    freed id to the next post, so a row left behind would point at someone
    else's post. The post's tags are recounted.

    Args:
        post_id: The post to delete.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to ``/board/``.

    Raises:
        HTTPException: 401 if not logged in, 404 if the post does not exist,
            403 if it belongs to another user.
    """
    import shutil

    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")

    if post.user_id != current_user.id:
        raise HTTPException(403, "Not authorized")

    # 첨부 파일 DB 레코드 삭제 (디스크는 폴더째 삭제)
    db.query(models.UploadedFile).filter(
        models.UploadedFile.post_id == post_id
    ).delete()

    # 업로드 폴더 전체 삭제
    UPLOAD_ROOT = Path(__file__).resolve().parent.parent.parent / "static" / "uploads"
    post_folder = UPLOAD_ROOT / str(post.user_id) / "posts" / str(post_id)
    if post_folder.exists():
        shutil.rmtree(post_folder, ignore_errors=True)

    _delete_post_references(db, post_id)
    tags = list(post.tags)
    db.delete(post)
    recount_tags(db, tags)   # 지운 글의 태그 수를 바로잡는다
    db.commit()

    return RedirectResponse("/board/", status_code=303)


# ============================================================
# ★ 게시글 목록
# ============================================================
@router.get("/", response_class=HTMLResponse)
def board_list(
    request: Request,
    category_id: Optional[str] = None,
    q: Optional[str] = None,
    scope: str = "all",
    sort: str = "recent",
    page: int = 1,
    size: int = 10,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Render the post list across all blogs.

    Args:
        request: The incoming request.
        category_id: Topic filter: id of any category of the topic. Posts
            filed under every category with that name are listed, whoever owns
            it (``app/services/category_topics.py``); ignored if not an integer.
        q: Search text matched against title, body, HTML body and author.
        scope: ``"all"`` or ``"saved"`` (only the user's bookmarks).
        sort: ``"recent"``, ``"popular"`` (views) or ``"discussed"`` (likes).
        page: Page number, clamped to the valid range.
        size: Posts per page, clamped to 1-50.
        db: Database session.
        current_user: The logged-in user, or None.

    Returns:
        The ``board_list_writer.html`` page, or a 303 redirect to the login
        page (with ``next``) when a guest asks for ``scope=saved``.
    """
    # 페이지네이션 파라미터 방어 (size=0 시 ZeroDivision 방지, 과대 size 제한)
    page = max(1, page)
    size = max(1, min(size, 50))

    categories = db.query(models.BoardCategory).all()

    selected_category_id: Optional[int] = None
    if category_id not in (None, ""):
        try:
            selected_category_id = int(category_id)
        except (TypeError, ValueError):
            selected_category_id = None

    # 카테고리는 사용자마다 따로 있으므로, 이 목록에서는 이름이 같은 것을 하나의 주제로 묶는다
    selected_category_ids: list[int] | None = None
    selected_topic_key: Optional[str] = None
    if selected_category_id is not None:
        selected_category_ids = topic_category_ids(categories, selected_category_id)
        selected_category = next((c for c in categories if c.id == selected_category_id), None)
        selected_topic_key = topic_key(selected_category.name) if selected_category else None

    public_counts = dict(
        db.query(models.BoardPost.category_id, func.count(models.BoardPost.id))
        .filter(models.BoardPost.is_private == False, models.BoardPost.category_id.isnot(None))  # noqa: E712
        .group_by(models.BoardPost.category_id)
        .all()
    )
    topics = group_topics(categories, public_counts, keep_key=selected_topic_key)

    scope_mode = (scope or "all").strip().lower()
    if scope_mode not in {"all", "saved"}:
        scope_mode = "all"

    if scope_mode == "saved" and not current_user:
        next_path = request.url.path
        if request.url.query:
            next_path = f"{next_path}?{request.url.query}"
        encoded_next = quote(next_path, safe="/")
        return RedirectResponse(f"/auth/login?next={encoded_next}", status_code=303)

    query = db.query(models.BoardPost).options(
        joinedload(models.BoardPost.category),
        joinedload(models.BoardPost.user),
        joinedload(models.BoardPost.stats)
    )

    if scope_mode == "saved" and current_user:
        query = query.join(
            models.PostBookmark,
            models.PostBookmark.post_id == models.BoardPost.id,
        ).filter(models.PostBookmark.user_id == current_user.id)

    if selected_category_ids:
        query = query.filter(models.BoardPost.category_id.in_(selected_category_ids))

    if q:
        query = query.filter(
            or_(
                models.BoardPost.title.ilike(f"%{q}%"),
                models.BoardPost.content.ilike(f"%{q}%"),
                models.BoardPost.content_html.ilike(f"%{q}%"),
                author_matches(q),
            )
        )

    # 로그인 안 했으면 Public만
    if not current_user:
        query = query.filter(models.BoardPost.is_private == False)
    else:
        query = query.filter(
            or_(
                models.BoardPost.is_private == False,
                models.BoardPost.user_id == current_user.id,
            )
        )

    # Pagination logic
    total_posts = query.count()
    total_pages = (total_posts + size - 1) // size if total_posts > 0 else 1
    page = max(1, min(page, total_pages))
    
    sort_mode = (sort or "recent").strip().lower()
    if sort_mode == "popular":
        query = query.outerjoin(models.PostStats, models.PostStats.post_id == models.BoardPost.id).order_by(
            func.coalesce(models.PostStats.views, 0).desc(),
            func.coalesce(models.PostStats.likes, 0).desc(),
            models.PostBookmark.created_at.desc() if scope_mode == "saved" else models.BoardPost.created_at.desc(),
            models.BoardPost.created_at.desc(),
        )
    elif sort_mode == "discussed":
        query = query.outerjoin(models.PostStats, models.PostStats.post_id == models.BoardPost.id).order_by(
            func.coalesce(models.PostStats.likes, 0).desc(),
            func.coalesce(models.PostStats.views, 0).desc(),
            models.PostBookmark.created_at.desc() if scope_mode == "saved" else models.BoardPost.created_at.desc(),
            models.BoardPost.created_at.desc(),
        )
    else:
        sort_mode = "recent"
        if scope_mode == "saved":
            query = query.order_by(models.PostBookmark.created_at.desc(), models.BoardPost.created_at.desc())
        else:
            query = query.order_by(models.BoardPost.created_at.desc())

    posts = query.offset((page - 1) * size).limit(size).all()

    # 카드 제목·미리보기(홈과 같은 규칙: 미리보기는 앞의 제목을 빼고, 제목 없는 글은 본문 첫머리로),
    # 읽기 시간(글 상세와 같은 계산), 글 유형 라벨과 썸네일(다른 목록의 카드와 같은 규칙)
    for post in posts:
        source = post.content_html or post.content or ""
        label = label_card(post.title, post.show_title, markdown_to_plain(source))
        post.display_title = label.title or UNTITLED_LABEL
        post.has_own_title = label.has_own_title
        post.preview = label.preview
        post.type_label = post_type_label(detect_post_type(source))
        post.thumbnail = extract_first_image(source)
        post.reading_minutes = estimate_reading_minutes(source)

    return templates.TemplateResponse(
        request,
        "board_list_writer.html",
        {
            "request": request,
            "posts": posts,
            "topics": topics,
            "selected_topic_key": selected_topic_key,
            "selected_category_id": selected_category_id,
            "selected_scope": scope_mode,
            "search_query": q,
            "selected_sort": sort_mode,
            "current_user": current_user,
            "current_page": page,
            "total_pages": total_pages,
            "size": size,
            "current_time": datetime.now(),
        },
    )


# ============================================================
# ★ 게시글 상세페이지 (맨 마지막!)
# ============================================================
@router.get("/{post_id}", response_class=HTMLResponse)
def board_detail(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Render a post page and count the view.

    Every request increments the post's view count. Admins can also open
    hidden posts. TipTap posts use the magazine template, others the writer
    template. The page gets sanitized content, comments, previous/next public
    posts of the same author, other posts by the author, related posts, the
    series link and SEO/Open Graph data (falling back to the generated
    ``og.png`` when the post has no image). The header's reading time counts
    the body text only; a bilingual post also gets its English title and
    English reading time for the language switch. Links to other posts become
    cards, and the posts that link here are listed (backlinks; left out of the
    related posts). The header hides its title from view when the author
    turned it off or a magazine's first page opens with the same title.

    Args:
        post_id: The post to show.
        request: The incoming request.
        db: Database session.
        current_user: The logged-in user, or None.

    Returns:
        ``board_detail_magazine.html`` or ``board_detail_writer.html``.

    Raises:
        HTTPException: 404 if the post does not exist (or is hidden, for
            non-admins); 403 if it is private and the viewer is not its author.
    """
    # 관리자는 숨김 글도 열람 가능 (모더레이션)
    post_q = db.query(models.BoardPost).filter_by(id=post_id)
    if current_user and current_user.is_admin:
        post_q = post_q.execution_options(include_hidden=True)
    post = post_q.first()
    if not post:
        raise HTTPException(404, "Post not found")

    if post.is_private and (not current_user or post.user_id != current_user.id):
        raise HTTPException(403, "Not authorized")

    # Increment view count
    stats = db.query(models.PostStats).filter_by(post_id=post_id).first()
    if not stats:
        stats = models.PostStats(post_id=post_id, views=0, likes=0)
        db.add(stats)

    stats.views += 1
    stats.last_viewed_at = datetime.utcnow()
    db.commit()

    # 이전/다음 글: 같은 블로그(작성자) 안에서만, 공개 글 기준
    prev_post = db.query(models.BoardPost).filter(
        models.BoardPost.id < post_id,
        models.BoardPost.user_id == post.user_id,
        models.BoardPost.is_private == False
    ).order_by(models.BoardPost.id.desc()).first()

    next_post = db.query(models.BoardPost).filter(
        models.BoardPost.id > post_id,
        models.BoardPost.user_id == post.user_id,
        models.BoardPost.is_private == False
    ).order_by(models.BoardPost.id.asc()).first()

    # editor_type에 따라 다른 상세 템플릿 사용
    template_name = "board_detail_magazine.html" if post.editor_type == "tiptap" else "board_detail_writer.html"

    # XSS 방어: 출력 직전 본문 정제 (저장값은 그대로, 렌더 시에만 정제)
    # 다른 글 카드: 링크만 있는 문단·매거진 카드 블록에 지금 시점의 카드를 넣는다
    html_safe = sanitize_html(post.content_html)
    blocks_raw = post.content_blocks
    hosts = site_hosts(request)
    card_ids = card_paragraph_ids(html_safe, hosts) + card_block_ids(blocks_raw)
    if card_ids:
        cards = render_post_cards(db, card_ids, current_user)
        html_safe = replace_card_paragraphs(html_safe, hosts, cards.__getitem__)
        blocks_raw = refresh_card_blocks(blocks_raw, cards.__getitem__)
    # 이미지 자리: 올린 이미지에 크기를 적어 두어 불러오기 전에도 칸이 잡히게 한다 (저장값은 그대로).
    # 이어서 화면 폭에 맞는 작은 판을 고를 수 있게 srcset 을 붙인다 (services/image_variants.py)
    post.content_html_safe = add_image_sources(add_image_sizes(html_safe))
    # 목차: Markdown 글만 서버가 미리 그린다 (매거진은 뷰어가 쪽 목록을 따로 만든다).
    # 목차에 실리는 제목에는 링크가 가리킬 id 를 붙인다
    toc = []
    if post.editor_type != "tiptap":
        post.content_html_safe, toc = table_of_contents(post.content_html_safe)
    # 참고문헌: 본문의 [@키] 를 인용 순서대로 번호 매기고 참고문헌 블록을 채운다 (정제 전에)
    post.content_blocks_safe = sanitize_content_blocks(number_citation_blocks(blocks_raw))
    # 매거진의 다른 글 카드: 대표 사진도 작은 판을 받게 한다 (정제가 srcset 을 지우므로 정제 뒤에)
    post.content_blocks_safe = add_card_block_sources(post.content_blocks_safe)
    # 뷰어가 그릴 수 없는 레이아웃(초기 TipTap 문서 등)이면 HTML 본문을 보여 준다
    layout = parse_content_blocks(post.content_blocks_safe)
    post.has_layout = has_layout(layout)
    # 머리말 제목: 작성자가 껐거나 매거진 첫 페이지가 같은 제목으로 시작하면 감춘다 (h1 은 남김)
    show_header_title = header_shows_title(post.title, post.show_title, layout if post.has_layout else None)

    # 읽기 시간: 본문 텍스트만, 이중 언어 글은 언어마다 따로 (머리말에서 언어 전환용)
    body = post.content_html or post.content or ""
    reading_minutes = estimate_reading_minutes(body)

    # 이중 언어 글이면 제목·읽기 시간의 영어 쪽
    title_en = reading_minutes_en = None
    if has_pairs(post.content_html) or has_pairs(post.content):
        title_en = derive_title(post.editor_type, post.content_html, post.content, "en")
        if title_en == post.title:
            title_en = None
        reading_minutes_en = estimate_reading_minutes(body, "en")

    # 공유/SEO 메타
    meta_description = markdown_to_plain(post.content_html or post.content or "", max_len=160)
    img_match = (
        re.search(r"!\[[^\]]*\]\(([^)\s]+)", post.content or "")
        or re.search(r'<img[^>]+src=["\']([^"\']+)', (post.content_html or post.content or ""), re.I)
    )
    og_image = img_match.group(1) if img_match else ""
    if og_image.startswith("/"):
        og_image = str(request.base_url).rstrip("/") + og_image
    # 본문에 대표 이미지가 없으면 제목·작성자로 브랜드 OG 카드를 동적 생성
    if not og_image:
        og_image = str(request.base_url).rstrip("/") + f"/board/{post.id}/og.png"

    # 댓글 목록 (작성 시간순)
    comments = (
        db.query(models.Comment)
        .filter(models.Comment.post_id == post_id)
        .options(joinedload(models.Comment.user))
        .order_by(models.Comment.created_at.asc())
        .all()
    )

    # 작성자 카드용: 같은 블로그의 다른 공개 글 (최신 3)
    author_other_posts = (
        db.query(models.BoardPost)
        .filter(
            models.BoardPost.user_id == post.user_id,
            models.BoardPost.id != post.id,
            models.BoardPost.is_private == False,  # noqa: E712
        )
        .order_by(models.BoardPost.created_at.desc())
        .limit(3)
        .all()
    )

    # 태그를 공유하는 다른 공개 글 (블로그 경계 없이) — 토픽 기반 탐색
    related_posts = get_related_posts(db, post, limit=4)

    # 이 글을 언급한 글 (카드·링크로 이 글을 연결한 글). 관련 글과 겹치면 관련 글에서 뺀다
    backlinks = linking_posts(db, post.id, current_user, hosts)
    backlink_ids = {p.id for p in backlinks}
    related_posts = [p for p in related_posts if p.id not in backlink_ids]

    # 시리즈(series:<이름> 태그) 감지
    series_label = series_slug = None
    for _t in (post.tags or []):
        if (_t.name or "").lower().startswith("series:"):
            series_label = _t.name.split(":", 1)[1].strip()
            series_slug = series_label.lower()
            break

    return templates.TemplateResponse(
        request,
        template_name,
        {
            "request": request,
            "post": post,
            "title_en": title_en,
            "image_sizes": block_image_sizes(post.content_blocks_safe),
            "image_sources": block_image_sources(post.content_blocks_safe),
            "toc": toc,
            "show_header_title": show_header_title,
            "reading_minutes": reading_minutes,
            "reading_minutes_en": reading_minutes_en,
            "current_user": current_user,
            "stats": stats,
            "prev_post": prev_post,
            "next_post": next_post,
            "comments": comments,
            "author_other_posts": author_other_posts,
            "related_posts": related_posts,
            "backlinks": backlinks,
            "series_label": series_label,
            "series_slug": series_slug,
            "meta_description": meta_description,
            "og_title": title_label(post.title),
            "og_image": og_image,
            "og_type": "article",
            "jsonld": [
                post_jsonld(request, post, meta_description, og_image),
                breadcrumb_jsonld(request, post),
            ],
            **post_meta(request, post),
        },
    )


# ============================================================
# ★ 글별 동적 OG 이미지 (제목·작성자 브랜드 카드)
#   본문에 대표 이미지가 없을 때 공유 썸네일로 사용.
#   디스크 캐시: 제목/작성자/수정시각이 바뀌면 자동 재생성.
# ============================================================
_OG_CACHE_DIR = Path("app/static/og_cache")


@router.get("/{post_id}/card", response_class=HTMLResponse)
def board_post_card(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    """Serve the card HTML of one post, for the editors' card previews.

    Korean only (the editors do not switch languages); a post the user may
    not open gets the unavailable card.

    Args:
        post_id: The linked post.
        db: Database session.
        current_user: The logged-in user, or None.

    Returns:
        The card fragment, not cached.
    """
    html = render_post_cards(db, [post_id], current_user, english=False)[post_id]
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@router.post("/references/preview", response_class=HTMLResponse)
def board_references_preview(
    text: str = Form("", max_length=REFERENCES_MAX_CHARS),
    current_user: models.User = Depends(get_current_user),
):
    """Render a reference block's source for the magazine editors' preview.

    The list is in source order and labelled by citation key (the post page
    numbers it by order of citation instead, see ``services/citations``).

    Args:
        text: The block's source: ``# heading``, ``key: reference`` lines and
            BibTeX entries.
        current_user: The logged-in user.

    Returns:
        The sanitized list fragment, not cached.

    Raises:
        HTTPException: 401 if not logged in; 422 when ``text`` is too long.
    """
    return HTMLResponse(sanitize_html(references_preview_html(text)), headers={"Cache-Control": "no-store"})


@router.get("/{post_id}/og.png")
def board_post_og(post_id: int, db: Session = Depends(get_db)):
    """Serve the generated Open Graph card (PNG) for a public post.

    The card shows the title, author and first non-series tag. It is cached on
    disk under a hash of those values and the update time, and older versions
    are removed.

    Args:
        post_id: The post.
        db: Database session.

    Returns:
        A ``image/png`` response cached publicly for one day.

    Raises:
        HTTPException: 404 if the post does not exist or is private or hidden;
            500 if rendering fails.
    """
    # 공개(숨김 아님) 글만 — 비공개/숨김은 미리보기 노출 금지
    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post or post.is_private:
        raise HTTPException(404, "Not found")

    author = getattr(post, "user", None)
    author_name = ""
    handle = ""
    if author:
        handle = (author.handle or "").strip()
        author_name = (author.display_name or handle or "").strip()

    # 토픽 칩: series: 접두어가 아닌 첫 태그, 없으면 '글'
    label = "글"
    for _t in (post.tags or []):
        nm = (_t.name or "").strip()
        if nm and not nm.lower().startswith("series:"):
            label = nm
            break

    # 캐시 키: 표시에 쓰는 값 + 수정시각 → 내용이 바뀌면 파일명이 바뀜
    import hashlib

    og_title = title_label(post.title)
    sig_src = f"{og_title}|{author_name}|{handle}|{label}|{getattr(post, 'updated_at', None)}"
    sig = hashlib.md5(sig_src.encode("utf-8")).hexdigest()[:10]
    cache_path = _OG_CACHE_DIR / f"post-{post_id}-{sig}.png"

    headers = {"Cache-Control": "public, max-age=86400"}
    try:
        if cache_path.exists():
            data = cache_path.read_bytes()
        else:
            from app.services.og_image import render_post_og

            data = render_post_og(og_title, author_name, handle=handle, tag=label)
            _OG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            # 오래된 버전 정리(같은 글의 이전 해시 파일 제거)
            for old in _OG_CACHE_DIR.glob(f"post-{post_id}-*.png"):
                if old != cache_path:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            cache_path.write_bytes(data)
    except Exception:  # noqa: BLE001 — 이미지 실패해도 사이트는 멀쩡해야 함
        logger.exception("OG 이미지 생성 실패 post_id=%s", post_id)
        raise HTTPException(500, "OG render failed")

    return Response(content=data, media_type="image/png", headers=headers)


@router.get("/{post_id}/cover.png")
def board_post_cover(post_id: int, db: Session = Depends(get_db)):
    """Serve the first page of a public magazine post's layout as a cover PNG.

    Cached on disk under a hash of the layout. A layout that cannot be drawn
    gets the "empty page" placeholder, cached the same way, so a broken
    layout is not redrawn on every request.

    Args:
        post_id: The post.
        db: Database session.

    Returns:
        A ``image/png`` response cached publicly for one day.

    Raises:
        HTTPException: 404 for a missing, private or hidden post, or one
            without a layout; 500 if even the placeholder cannot be stored.
    """
    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post or post.is_private:
        raise HTTPException(404, "Not found")
    if post.editor_type != "tiptap" or not post.content_blocks:
        raise HTTPException(404, "No layout")

    from app.services.og_image import layout_thumbnail_key

    sig = layout_thumbnail_key(post.content_blocks)
    cache_path = _OG_CACHE_DIR / f"cover-{post_id}-{sig}.png"
    headers = {"Cache-Control": "public, max-age=86400"}
    try:
        if cache_path.exists():
            data = cache_path.read_bytes()
        else:
            from app.services.og_image import render_layout_thumbnail

            try:
                data = render_layout_thumbnail(post.content_blocks, width=800)
            except Exception:  # noqa: BLE001 — 그리지 못한 레이아웃은 자리표시로 (이것도 캐시)
                logger.exception("커버 이미지 생성 실패 post_id=%s", post_id)
                data = render_layout_thumbnail(None, width=800)
            _OG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            for old in _OG_CACHE_DIR.glob(f"cover-{post_id}-*.png"):
                if old != cache_path:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            cache_path.write_bytes(data)
    except Exception:  # noqa: BLE001
        logger.exception("커버 이미지 생성 실패 post_id=%s", post_id)
        raise HTTPException(500, "cover render failed")
    return Response(content=data, media_type="image/png", headers=headers)


@router.get("/starter/{key}/thumb.png")
def board_starter_thumb(key: str):
    """시작 템플릿(정적 프리셋) 레이아웃 미리보기 — 공개, 1주일 캐시."""
    from app.services.starter_templates import get_starter_blocks

    blocks = get_starter_blocks(key)
    if not blocks:
        raise HTTPException(404, "Not found")

    from app.services.og_image import layout_thumbnail_key

    sig = layout_thumbnail_key(blocks)
    cache_path = _OG_CACHE_DIR / f"starter-{key}-{sig}.png"
    headers = {"Cache-Control": "public, max-age=604800"}
    try:
        if cache_path.exists():
            data = cache_path.read_bytes()
        else:
            from app.services.og_image import render_layout_thumbnail

            data = render_layout_thumbnail(blocks, width=600)
            _OG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            for old in _OG_CACHE_DIR.glob(f"starter-{key}-*.png"):
                if old != cache_path:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            cache_path.write_bytes(data)
    except Exception:  # noqa: BLE001
        logger.exception("스타터 썸네일 생성 실패 key=%s", key)
        raise HTTPException(500, "thumb render failed")
    return Response(content=data, media_type="image/png", headers=headers)


# ============================================================
# ★ 댓글 작성 / 삭제 (평문, 서버 렌더 폼)
# ============================================================
@router.post("/{post_id}/comment")
def board_comment_create(
    post_id: int,
    request: Request,
    body: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Add a plain-text comment to a post and notify the post's author.

    The body is trimmed and cut to 2,000 characters; an empty body adds
    nothing. Authors are not notified of their own comments.

    Args:
        post_id: The post to comment on.
        request: The incoming request.
        body: Comment text.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the post's comments.

    Raises:
        HTTPException: 401 if not logged in; 403 without a verified email
            (while verification is active); 429 if the user exceeds the
            comment rate limit; 404 if the post does not exist; 403 if it is
            private and the user is not its author.
    """
    require_verified(current_user, "댓글을 쓸")
    enforce(request, "comment", settings.COMMENT_RATE_LIMIT, settings.COMMENT_RATE_WINDOW,
            subject=str(current_user.id),
            message="댓글을 너무 자주 작성하고 있습니다. 잠시 후 다시 시도해주세요.")
    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    # 비공개 글은 작성자만 열람/댓글 가능
    if post.is_private and post.user_id != current_user.id:
        raise HTTPException(403, "비공개 게시글입니다.")

    text = (body or "").strip()[:2000]
    if text:
        comment = models.Comment(post_id=post.id, user_id=current_user.id, body=text)
        db.add(comment)
        db.flush()
        from app.services.notifications import notify
        notify(db, recipient_id=post.user_id, actor_id=current_user.id,
               type="comment", post_id=post.id, comment_id=comment.id)
        db.commit()
    return RedirectResponse(f"/board/{post_id}#comments", status_code=303)


@router.post("/{post_id}/comment/{comment_id}/delete")
def board_comment_delete(
    post_id: int,
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Delete a comment.

    Allowed for the comment's author, the post's author and admins.

    Args:
        post_id: The post the comment belongs to.
        comment_id: The comment to delete.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the post's comments.

    Raises:
        HTTPException: 401 if not logged in, 404 if the comment does not exist
            on that post, 403 if the user may not delete it.
    """
    comment = (
        db.query(models.Comment)
        .filter(models.Comment.id == comment_id, models.Comment.post_id == post_id)
        .first()
    )
    if not comment:
        raise HTTPException(404, "Comment not found")
    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    # 삭제 권한: 댓글 작성자 / 글 작성자 / 관리자
    if not (
        comment.user_id == current_user.id
        or (post and post.user_id == current_user.id)
        or current_user.is_admin
    ):
        raise HTTPException(403, "삭제 권한이 없습니다.")
    db.delete(comment)
    db.commit()
    return RedirectResponse(f"/board/{post_id}#comments", status_code=303)


# ============================================================
# ★ 매거진 레이아웃 템플릿 (저장 / 재사용)
# ============================================================
@router.post("/{post_id}/save-template")
def board_save_template(
    post_id: int,
    request: Request,
    name: str = Form(""),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Save the layout of one of the user's magazine posts as a reusable template.

    Args:
        post_id: The post whose ``content_blocks`` are saved.
        request: The incoming request.
        name: Template name, cut to 100 characters; defaults to the post title.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the post with ``?saved_template=1``.

    Raises:
        HTTPException: 401 if not logged in, 404 if the post does not exist,
            403 if it belongs to another user, 400 if it has no layout, 409
            if the user has the maximum number of templates, 413 or 429 from
            :func:`_guard_layout_copy`.
    """
    post = db.query(models.BoardPost).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    if post.user_id != current_user.id:
        raise HTTPException(403, "Not authorized")
    if not post.content_blocks:
        raise HTTPException(400, "저장할 레이아웃이 없습니다 (매거진 글만 가능).")
    ensure_template_slot(db, current_user.id)
    _guard_layout_copy(request, db, current_user, post.content_blocks)
    tpl = models.LayoutTemplate(
        user_id=current_user.id,
        name=(name or "").strip()[:100] or (post.title or "내 레이아웃")[:100],
        content_blocks=post.content_blocks,
    )
    db.add(tpl)
    db.commit()
    return RedirectResponse(f"/board/{post_id}?saved_template=1", status_code=303)


@router.post("/from-template/{template_id}")
def board_from_template(
    template_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Start a new magazine draft from one of the user's saved templates.

    Args:
        template_id: The saved layout template.
        request: The incoming request.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the new draft's editor.

    Raises:
        HTTPException: 401 if not logged in, 404 if the template is not the
            user's, 413 or 429 from :func:`_guard_layout_copy`.
    """
    tpl = db.query(models.LayoutTemplate).filter_by(id=template_id, user_id=current_user.id).first()
    if not tpl:
        raise HTTPException(404, "템플릿을 찾을 수 없습니다.")
    _guard_layout_copy(request, db, current_user, tpl.content_blocks)
    return _create_draft_from_blocks(db, current_user, tpl.content_blocks)


@router.post("/from-starter/{key}")
def board_from_starter(
    key: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Start a new magazine draft from a built-in starter layout.

    Args:
        key: Key of the starter layout.
        request: The incoming request.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect to the new draft's editor.

    Raises:
        HTTPException: 401 if not logged in, 404 if the key is unknown, 413 or
            429 from :func:`_guard_layout_copy`.
    """
    from app.services.starter_templates import get_starter_blocks
    blocks = get_starter_blocks(key)
    if not blocks:
        raise HTTPException(404, "시작 템플릿을 찾을 수 없습니다.")
    _guard_layout_copy(request, db, current_user, blocks)
    return _create_draft_from_blocks(db, current_user, blocks)


def _guard_layout_copy(request: Request, db: Session, user: models.User, content_blocks: str) -> None:
    """Check that the user may have the server store one more copy of a layout.

    Each copy is a small request that stores a whole layout, so copies are
    rate-limited per user (not per IP) and count against the user's layout
    storage budget.

    Args:
        request: The incoming request.
        db: Database session.
        user: The logged-in user.
        content_blocks: The layout JSON about to be copied.

    Raises:
        HTTPException: 429 when the user made too many copies recently, 413
            when the copy would exceed the layout storage budget.
    """
    enforce(request, "layout-copy", settings.LAYOUT_COPY_RATE_LIMIT, settings.LAYOUT_COPY_RATE_WINDOW,
            subject=str(user.id), message="레이아웃 복사가 너무 많습니다. 잠시 후 다시 시도해주세요.")
    ensure_layout_budget(db, user.id, len(content_blocks or ""))


def _create_draft_from_blocks(db, current_user, content_blocks):
    """Create a private, untitled magazine post from layout JSON.

    The post goes into the user's default category and stays private until
    the user publishes it.

    Args:
        db: Database session.
        current_user: The post's owner.
        content_blocks: Layout block JSON to start from.

    Returns:
        A 303 redirect to the new post's edit page.
    """
    normal = ensure_default_category(db, current_user)
    post = models.BoardPost(
        title="(제목 없는 매거진)",
        content="",
        content_html="",
        content_blocks=content_blocks,
        editor_type="tiptap",
        is_private=True,   # 초안: 발행 전까지 비공개
        show_title=True,
        user_id=current_user.id,
        author=public_author_name(current_user),
        category_id=normal.id,
    )
    db.add(post)
    db.commit()
    return RedirectResponse(f"/board/{post.id}/edit", status_code=303)


# ============================================================
# ★ 신고 (모더레이션 입력)
# ============================================================
def _create_report(db, request, current_user, target_type, target_id, reason):
    """Store a moderation report from the user.

    Args:
        db: Database session.
        request: The incoming request (for rate limiting).
        current_user: The reporting user.
        target_type: ``"post"`` or ``"comment"``.
        target_id: Id of the reported post or comment (not checked).
        reason: Free-text reason; trimmed and cut to 500 characters, empty
            stored as None.

    Raises:
        HTTPException: 403 without a verified email (while verification is
            active), 429 if the user filed more than 20 reports in an hour.
    """
    require_verified(current_user, "신고할")
    enforce(request, "report", 20, 3600, subject=str(current_user.id),
            message="신고가 너무 많습니다. 잠시 후 다시 시도해주세요.")
    db.add(models.Report(
        reporter_user_id=current_user.id,
        target_type=target_type,
        target_id=target_id,
        reason=(reason or "").strip()[:500] or None,
    ))
    db.commit()


@router.post("/{post_id}/report")
def board_report_post(
    post_id: int,
    request: Request,
    reason: str = Form(""),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Report a post to the moderators.

    Args:
        post_id: The reported post.
        request: The incoming request.
        reason: Optional reason.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect back to the post.

    Raises:
        HTTPException: 401 if not logged in, 429 if the report rate limit is
            exceeded.
    """
    _create_report(db, request, current_user, "post", post_id, reason)
    return RedirectResponse(f"/board/{post_id}", status_code=303)


@router.post("/{post_id}/comment/{comment_id}/report")
def board_report_comment(
    post_id: int,
    comment_id: int,
    request: Request,
    reason: str = Form(""),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Report a comment to the moderators.

    Args:
        post_id: The post the comment belongs to (for the redirect).
        comment_id: The reported comment.
        request: The incoming request.
        reason: Optional reason.
        db: Database session.
        current_user: The logged-in user.

    Returns:
        A 303 redirect back to the post's comments.

    Raises:
        HTTPException: 401 if not logged in, 429 if the report rate limit is
            exceeded.
    """
    _create_report(db, request, current_user, "comment", comment_id, reason)
    return RedirectResponse(f"/board/{post_id}#comments", status_code=303)
