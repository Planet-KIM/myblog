"""Built-in starter layouts for the magazine editor, as content_blocks (v3) JSON.

The single-page presets follow common magazine conventions (cover, contents,
feature opener, two and three column grids, photo essay, full bleed,
interview, mosaic gallery). The paper-analysis preset is a whole three-page
post skeleton: summary and problem, method, results and takeaways.

- Titles are ``heading`` blocks, body copy is ``text`` blocks and photo slots
  are ``image`` blocks with an empty ``src`` (an upload drop zone in the
  editor, a placeholder in thumbnails).
- Coordinates are on a page 1000 units wide with a 70-unit outer margin. Pages
  are 1400 high unless a preset needs a longer, scrolling page.
"""
from __future__ import annotations

import json

CW, CH = 1000, 1400
M = 70                      # 바깥 여백
CONT = CW - M * 2           # 본문 폭 860
FRAME = "#c7b8a3"           # 사진 기본 테두리(웜 그레이지)
GAP = 40                    # 2단 사이 간격
COL = (CONT - GAP) // 2     # 2단 한 칸 폭 410
COL2_X = M + COL + GAP      # 오른쪽 단 x 520
SKY = "#2a82c4"             # 보조 강조색


def _h(x, y, w, h, html):
    """Build a heading block at (x, y) with size w x h and the given inner HTML.

    Args:
        x: Left edge on the 1000x1400 page canvas.
        y: Top edge on the page canvas.
        w: Block width.
        h: Block height.
        html: Heading markup shown in the block.

    Returns:
        A ``heading`` block dict in content_blocks format.
    """
    return {"type": "heading", "x": x, "y": y, "w": w, "h": h, "content": html}


def _t(x, y, w, h, html):
    """Build a rich-text block at (x, y) with size w x h and the given inner HTML.

    Args:
        x: Left edge on the 1000x1400 page canvas.
        y: Top edge on the page canvas.
        w: Block width.
        h: Block height.
        html: Body markup shown in the block.

    Returns:
        A ``text`` block dict in content_blocks format.
    """
    return {"type": "text", "x": x, "y": y, "w": w, "h": h, "content": html}


def _img(x, y, w, h, frame=True):
    """이미지 자리. frame=True면 템플릿에 기본 테두리를 미리 넣어 둔다
    (풀블리드 사진처럼 가장자리까지 꽉 채우는 경우만 frame=False)."""
    b = {"type": "image", "x": x, "y": y, "w": w, "h": h, "src": ""}
    if frame:
        b.update({"showBorder": True, "borderColor": FRAME, "borderWidth": 1, "borderRadius": 0})
    return b


def _div(x, y, w):
    """Build an 18-unit-high text block holding a 3px terracotta rule, used as a divider.

    Args:
        x: Left edge on the page canvas.
        y: Top edge on the page canvas.
        w: Rule width.

    Returns:
        A ``text`` block dict.
    """
    return {"type": "text", "x": x, "y": y, "w": w, "h": 18,
            "content": "<div style='height:3px;background-color:#b4542f;width:100%'></div>"}


def _kicker(x, y, w, text):
    """Build a kicker: a short, spaced-out, upper-case terracotta label above a headline.

    Args:
        x: Left edge on the page canvas.
        y: Top edge on the page canvas.
        w: Block width.
        text: Label text, inserted as-is into the HTML.

    Returns:
        A 40-unit-high ``text`` block dict.
    """
    return _t(x, y, w, 40, f"<p style='letter-spacing:4px;text-transform:uppercase;color:#b4542f;font-size:16px'>{text}</p>")


def _cap(x, y, w, text="사진 캡션"):
    """Build a small muted photo caption block.

    Args:
        x: Left edge on the page canvas.
        y: Top edge on the page canvas.
        w: Block width.
        text: Caption text, inserted as-is into the HTML (default: a Korean
            "photo caption" placeholder).

    Returns:
        A 36-unit-high ``text`` block dict.
    """
    return _t(x, y, w, 36, f"<p style='font-size:15px;color:#8a7c6d'>{text}</p>")


# ── 레이아웃들 ────────────────────────────────────────────

def _blank():
    """Return an empty page."""
    return _page([])


def _cover():
    """Return a cover page: full-width top photo, masthead, big title, subtitle and issue line."""
    return _page([
        _img(0, 0, CW, 840, frame=False),
        _h(M, 60, CONT, 60, "<h1 style='text-align:center;letter-spacing:10px;font-size:30px;color:#fff'>MAGAZINE</h1>"),
        _h(M, 900, CONT, 240, "<h1 style='font-size:84px;font-weight:800;line-height:1.05'>표지 제목을<br>입력하세요</h1>"),
        _t(M, 1165, CONT, 50, "<p style='font-size:24px;color:#4c4239'>부제 또는 한 줄 소개</p>"),
        _t(M, 1255, CONT, 40, "<p style='font-size:18px;color:#8a7c6d'>Issue 01 · by 작성자</p>"),
    ])


def _contents():
    """Return a table-of-contents page: five numbered entries plus a highlight photo and caption."""
    return _page([
        _h(M, 90, 520, 90, "<h1 style='font-size:60px;font-weight:800'>Contents</h1>"),
        _div(M, 205, 520),
        _t(M, 250, 520, 64, "<p style='font-size:22px'><b style='color:#b4542f'>01</b>&nbsp;&nbsp;첫 번째 글 제목</p>"),
        _t(M, 334, 520, 64, "<p style='font-size:22px'><b style='color:#b4542f'>02</b>&nbsp;&nbsp;두 번째 글 제목</p>"),
        _t(M, 418, 520, 64, "<p style='font-size:22px'><b style='color:#b4542f'>03</b>&nbsp;&nbsp;세 번째 글 제목</p>"),
        _t(M, 502, 520, 64, "<p style='font-size:22px'><b style='color:#b4542f'>04</b>&nbsp;&nbsp;네 번째 글 제목</p>"),
        _t(M, 586, 520, 64, "<p style='font-size:22px'><b style='color:#b4542f'>05</b>&nbsp;&nbsp;다섯 번째 글 제목</p>"),
        _img(640, 250, 290, 470),
        _cap(640, 730, 290, "이번 호 하이라이트"),
    ])


def _feature():
    """Return a feature opener: kicker, large headline, standfirst, byline and a big photo."""
    return _page([
        _kicker(M, 90, CONT, "FEATURE"),
        _h(M, 140, CONT, 230, "<h1 style='font-size:72px;font-weight:800;line-height:1.08'>큰 헤드라인을<br>여기에</h1>"),
        _t(M, 390, CONT, 110, "<p style='font-size:26px;color:#4c4239;line-height:1.5'>스탠드퍼스트 — 기사의 핵심을 한두 문장으로 요약하세요.</p>"),
        _t(M, 510, 400, 40, "<p style='font-size:16px;color:#8a7c6d'>글 · 작성자</p>"),
        _img(M, 570, CONT, 760),
    ])


def _two_col():
    """Return a two-column article page with headline, lead, divider, pull quote and closing text."""
    return _page([
        _h(M, 90, CONT, 130, "<h1 style='font-size:58px;font-weight:800'>기사 제목</h1>"),
        _t(M, 235, CONT, 80, "<p style='font-size:22px;color:#4c4239'>리드 문장 — 기사의 방향을 한 문장으로.</p>"),
        _div(M, 335, CONT),
        _t(M, 380, 410, 500, "<p style='font-size:18px;line-height:1.8'>왼쪽 단 본문을 입력하세요.</p>"),
        _t(520, 380, 410, 500, "<p style='font-size:18px;line-height:1.8'>오른쪽 단 본문을 입력하세요.</p>"),
        _t(M, 910, CONT, 170, "<blockquote style='border-left:4px solid #b4542f;padding-left:18px;margin:0;font-size:30px;font-style:italic;color:#4c4239'><p style='margin:0'>인상적인 한 문장을 인용구로.</p></blockquote>"),  # 에디터는 인용문 안을 문단으로 감싸므로 처음부터 margin 0 문단으로 둔다
        _t(M, 1110, CONT, 210, "<p style='font-size:18px;line-height:1.8'>마무리 본문.</p>"),
    ])


def _three_col():
    """Return a classic three-column article page with headline, lead and divider."""
    gap = 30
    w = (CONT - gap * 2) // 3  # 266
    x1, x2, x3 = M, M + w + gap, M + (w + gap) * 2
    return _page([
        _h(M, 90, CONT, 120, "<h1 style='font-size:52px;font-weight:800'>기사 제목</h1>"),
        _t(M, 215, CONT, 60, "<p style='font-size:20px;color:#4c4239'>리드 문장.</p>"),
        _div(M, 290, CONT),
        _t(x1, 330, w, 990, "<p style='font-size:17px;line-height:1.8'>첫째 단 본문.</p>"),
        _t(x2, 330, w, 990, "<p style='font-size:17px;line-height:1.8'>둘째 단 본문.</p>"),
        _t(x3, 330, w, 990, "<p style='font-size:17px;line-height:1.8'>셋째 단 본문.</p>"),
    ])


def _photo():
    """Return a photo-essay page: one large photo and two half-width photos, each row captioned."""
    return _page([
        _h(M, 90, CONT, 90, "<h1 style='font-size:50px;font-weight:800'>포토 에세이</h1>"),
        _img(M, 215, CONT, 520),
        _cap(M, 750, CONT),
        _img(M, 820, 415, 400),
        _img(515, 820, 415, 400),
        _cap(M, 1240, CONT),
    ])


def _full_bleed():
    """Return a page filled edge to edge by one unframed photo, with a white title and caption on top."""
    return _page([
        _img(0, 0, CW, CH, frame=False),
        _h(70, 1040, 760, 200, "<h1 style='font-size:76px;font-weight:800;line-height:1.08;color:#fff'>사진 위에<br>제목</h1>"),
        _t(70, 1285, CONT, 40, "<p style='font-size:16px;color:#fff'>캡션 또는 사진 크레딧</p>"),
    ])


def _interview():
    """Return an interview page: kicker, title, portrait, introduction and two Q&A pairs."""
    return _page([
        _kicker(M, 90, CONT, "INTERVIEW"),
        _h(M, 140, CONT, 120, "<h1 style='font-size:56px;font-weight:800'>인터뷰 제목</h1>"),
        _img(M, 300, 360, 360),
        _t(470, 300, 460, 360, "<p style='font-size:22px;line-height:1.6;color:#4c4239'>인터뷰 대상 소개 문단을 입력하세요.</p>"),
        _t(M, 710, CONT, 70, "<p style='font-size:21px'><b style='color:#b4542f'>Q.</b> 질문을 입력하세요?</p>"),
        _t(M, 790, CONT, 150, "<p style='font-size:18px;line-height:1.8'>답변 내용.</p>"),
        _t(M, 960, CONT, 70, "<p style='font-size:21px'><b style='color:#b4542f'>Q.</b> 다음 질문은?</p>"),
        _t(M, 1040, CONT, 280, "<p style='font-size:18px;line-height:1.8'>답변 내용.</p>"),
    ])


def _gallery():
    """Return a mosaic gallery page of six framed photos with a caption."""
    return _page([
        _h(M, 90, CONT, 80, "<h1 style='font-size:48px;font-weight:800'>갤러리</h1>"),
        _img(70, 200, 560, 360),
        _img(650, 200, 280, 360),
        _img(70, 580, 280, 280),
        _img(363, 580, 267, 280),
        _img(650, 580, 280, 280),
        _img(70, 880, 860, 360),
        _cap(70, 1255, CONT, "캡션 — 사진 설명"),
    ])


# ── 논문 분석 (여러 쪽) ─────────────────────────────────────

def _hairline(x, y, w):
    """Build an 18-unit-high text block holding a 1px warm-grey rule between sections.

    Args:
        x: Left edge on the page canvas.
        y: Top edge on the page canvas.
        w: Rule width.

    Returns:
        A ``text`` block dict.
    """
    return _t(x, y, w, 18, f"<div style='height:1px;background-color:{FRAME};width:100%'></div>")


def _section(y, kicker, title, lines=2):
    """Build a section opening: an upper-case kicker and a large h2 under it.

    Args:
        y: Top edge of the kicker on the page canvas.
        kicker: Short English label above the headline.
        title: Headline markup (may contain ``<br>``).
        lines: Lines the headline takes (1 or 2); sets the block height.

    Returns:
        A tuple of (the two block dicts, y just below the headline).
    """
    height = 84 if lines == 1 else 135
    blocks = [
        _kicker(M, y, CONT, kicker),
        _h(M, y + 56, CONT, height, f"<h2 style='font-size:50px;font-weight:800;line-height:1.18'>{title}</h2>"),
    ]
    return blocks, y + 56 + height


def _lead(y, h, text):
    """Build a full-width muted lead paragraph.

    Args:
        y: Top edge on the page canvas.
        h: Block height.
        text: Paragraph text, inserted as-is into the HTML.

    Returns:
        A ``text`` block dict.
    """
    return _t(M, y, CONT, h, f"<p style='font-size:22px;line-height:1.6;color:#8a7c6d'>{text}</p>")


def _column(x, y, h, title, body, color=""):
    """Build one of two body columns: a bold sub-heading and the text under it.

    Args:
        x: Left edge on the page canvas (``M`` or ``COL2_X``).
        y: Top edge on the page canvas.
        h: Block height.
        title: Sub-heading text.
        body: Body markup placed after the sub-heading (paragraphs or a list).
        color: Optional CSS colour for the sub-heading.

    Returns:
        A ``text`` block dict ``COL`` wide.
    """
    tint = f";color:{color}" if color else ""
    return _t(x, y, COL, h, f"<p style='font-size:20px;font-weight:700;margin-top:0{tint}'>{title}</p>{body}")


def _para(text):
    """Return body-copy paragraph markup for :func:`_column`."""
    return f"<p style='font-size:18px;line-height:1.7'>{text}</p>"


def _bullets(items):
    """Return a bulleted list in body-copy size for :func:`_column`.

    Args:
        items: The list entries, inserted as-is into the HTML.

    Returns:
        ``<ul>`` markup.
    """
    rows = "".join(
        f"<li style='margin-bottom:6px'><p style='font-size:18px;line-height:1.7;margin:0'>{item}</p></li>"
        for item in items
    )
    return f"<ul style='padding-left:22px;margin:8px 0 0'>{rows}</ul>"


def _box(y, h, label, body):
    """Build a full-width bordered note box with a small terracotta label.

    Args:
        y: Top edge on the page canvas.
        h: Block height.
        label: Label shown at the top of the box.
        body: Markup of the box's text (lines separated by ``<br>``).

    Returns:
        A bordered ``text`` block dict.
    """
    block = _t(M, y, CONT, h, (
        "<div style='padding:18px 24px'>"
        f"<p style='font-size:14px;font-weight:700;letter-spacing:3px;color:#b4542f'>{label}</p>"
        f"<p style='font-size:17px;line-height:1.75;margin-top:6px'>{body}</p></div>"
    ))
    block.update({"showBorder": True, "borderColor": FRAME, "borderWidth": 1, "borderRadius": 0})
    return block


def _figure(y, h, caption):
    """Build a framed figure slot with its caption.

    Args:
        y: Top edge of the figure on the page canvas.
        h: Figure height.
        caption: Caption text.

    Returns:
        A tuple of (the image and caption block dicts, y just below the caption).
    """
    caption_block = _t(M, y + h + 8, CONT, 40, f"<p style='font-size:14px;line-height:1.6;color:#8a7c6d'>{caption}</p>")
    return [_img(M, y, CONT, h), caption_block], y + h + 48


def _folio(y, number, total):
    """Build the small running footer of a page ("글 제목 · 01 / 03").

    Args:
        y: Top edge on the page canvas.
        number: This page's number, from 1.
        total: Number of pages in the layout.

    Returns:
        A 40-unit-high ``text`` block dict.
    """
    return _t(M, y, CONT, 40, f"<p style='font-size:13px;color:#8a7c6d;letter-spacing:1px'>글 제목 · {number:02d} / {total:02d}</p>")


def _paper_opening():
    """Return page 1 of the paper analysis: cover figure, title, citation, summary, problem, fact box."""
    section, y = _section(1368, "Why this paper", "이 논문이 푼 문제를<br>한 줄로")
    return _page([
        _img(0, 0, CW, 820, frame=False),
        _h(M, 868, CONT, 160, "<h1 style='font-size:58px;font-weight:800;line-height:1.15'>분석 글 제목을<br>입력하세요</h1>"),
        _t(M, 1044, CONT, 90, (
            "<p style='font-size:21px;line-height:1.6;margin:0.4em 0 0'>저자 외, 「논문 제목」</p>"
            "<p style='font-size:21px;line-height:1.6;margin:0 0 0.4em;color:#8a7c6d'>학회 또는 저널, 발표 연도</p>"
        )),
        _div(M, 1156, 120),
        _t(M, 1192, CONT, 70, (
            "<p style='font-size:16px;line-height:1.65;color:#8a7c6d;margin:0.4em 0 0'>논문 분석 · 이 글을 읽는 관점 한 줄</p>"
            "<p style='font-size:16px;line-height:1.65;color:#8a7c6d;margin:0 0 0.4em'>표지 그림: 무엇을 그린 그림인지</p>"
        )),
        _hairline(M, 1300, CONT),
        *section,
        _lead(y + 18, 110, "한 줄 요약 — 이 논문이 무엇을 어떻게 풀었는지 한두 문장으로 적으세요."),
        _hairline(M, y + 148, CONT),
        _column(M, y + 192, 300, "배경", _para("당시 쓰이던 방법과 그 한계를 적으세요.")),
        _column(COL2_X, y + 192, 300, "문제 정의", _para("입력과 출력, 무엇으로 평가하는지를 적으세요.")),
        _box(y + 522, 210, "논문 한눈에", (
            "<strong>저자</strong> &nbsp;이름 · 이름 · 이름<br>"
            "<strong>발표</strong> &nbsp;학회 또는 저널, 연도<br>"
            "<strong>핵심</strong> &nbsp;방법을 한 구절로<br>"
            "<strong>결과</strong> &nbsp;대표 수치 하나"
        )),
        _folio(y + 762, 1, 3),
    ], ch=y + 842)


def _paper_method():
    """Return page 2 of the paper analysis: method with a figure, components, a note box and design details."""
    method, y = _section(80, "Method", "핵심 아이디어를<br>한 문장으로")
    figure, after_figure = _figure(y + 128, 430, "그림 1 · 무엇을 보여 주는 그림인지, 출처는 어디인지.")
    details, y2 = _section(after_figure + 620, "Details", "다시 읽으면 보이는 설계", lines=1)
    return _page([
        *method,
        _lead(y + 18, 90, "방법의 큰 그림을 두세 문장으로 적으세요."),
        *figure,
        _column(M, after_figure + 22, 300, "구성 요소 1", _para("무엇을 하는 부분인지, 왜 필요한지 적으세요.")),
        _column(COL2_X, after_figure + 22, 300, "구성 요소 2", _para("무엇을 하는 부분인지, 왜 필요한지 적으세요.")),
        _box(after_figure + 352, 170, "짚어 둘 점", "헷갈리기 쉬운 부분이나 논문이 따로 설명하지 않는 전제를 적으세요."),
        _hairline(M, after_figure + 572, CONT),
        *details,
        _column(M, y2 + 32, 300, "왜 이렇게 설계했나", _para("저자가 든 이유와 내가 이해한 이유를 적으세요.")),
        _column(COL2_X, y2 + 32, 300, "직접 계산해 보기", _para("파라미터 수나 출력 크기처럼 손으로 확인할 수 있는 값을 적으세요.")),
        _folio(y2 + 372, 2, 3),
    ], ch=y2 + 452)


def _paper_results():
    """Return page 3 of the paper analysis: results with a figure, takeaways, limits, a closing quote and references."""
    results, y = _section(80, "Results", "가장 중요한 결과를<br>숫자로")
    figure, after_figure = _figure(y + 20, 430, "그림 2 · 어떤 실험의 결과인지, 논문의 몇 번 그림·표인지.")
    takeaways, y2 = _section(after_figure + 400, "Takeaways", "한계와 내 생각", lines=1)
    return _page([
        *results,
        *figure,
        _column(M, after_figure + 22, 280, "실험 설정", _para("데이터, 비교 대상, 평가 지표를 적으세요.")),
        _column(COL2_X, after_figure + 22, 280, "결과", _para("수치와 그 의미를 적으세요.")),
        _hairline(M, after_figure + 332, CONT),
        *takeaways,
        _column(M, y2 + 32, 300, "가져갈 것", _bullets(["지금도 그대로 쓸 만한 점", "다른 문제에 옮겨 쓸 수 있는 점"]), color="#b4542f"),
        _column(COL2_X, y2 + 32, 300, "한계와 그 뒤", _bullets(["논문이 다루지 못한 것", "이후 연구가 바꾼 것"]), color=SKY),
        _t(M, y2 + 368, CONT, 150, (
            "<blockquote style='border-left:4px solid #b4542f;padding-left:22px;margin:0;font-size:25px;line-height:1.55;font-style:italic'>"
            "<p style='margin:0'>이 논문에서 내가 가져가는 한 문장.</p></blockquote>"
        )),
        _t(M, y2 + 554, CONT, 150, (
            "<p style='font-size:15px;font-weight:700'>참고 문헌</p>"
            "<p style='font-size:13px;line-height:1.6;color:#8a7c6d'>저자. 논문 제목. 학회 또는 저널, 연도.<br>저자. 관련 논문이나 코드 저장소.</p>"
        )),
        _folio(y2 + 734, 3, 3),
    ], ch=y2 + 814)


def _paper():
    """Return the three pages of the paper-analysis skeleton, in reading order."""
    return [_paper_opening(), _paper_method(), _paper_results()]


def _page(blocks, ch=CH):
    """Wrap ``blocks`` in a page dict on a canvas 1000 units wide.

    Args:
        blocks: The page's block dicts.
        ch: Page height (default: the standard 1400; longer for scrolling pages).

    Returns:
        ``{"cw": 1000, "ch": ch, "blocks": blocks}``.
    """
    return {"cw": CW, "ch": ch, "blocks": blocks}


_PRESETS = [
    {"key": "blank", "name": "빈 레이아웃", "description": "백지에서 자유롭게", "icon": "bi-file-earmark", "build": _blank},
    {"key": "cover", "name": "표지", "description": "큰 사진 + 마스트헤드 + 제목", "icon": "bi-file-earmark-richtext", "build": _cover},
    {"key": "contents", "name": "목차", "description": "Contents + 글 목록 + 하이라이트", "icon": "bi-list-ol", "build": _contents},
    {"key": "feature", "name": "피처 오프너", "description": "헤드라인 + 리드 + 큰 사진", "icon": "bi-newspaper", "build": _feature},
    {"key": "two-col", "name": "2단 기사", "description": "2단 본문 + 인용구", "icon": "bi-layout-split", "build": _two_col},
    {"key": "three-col", "name": "3단 기사", "description": "클래식 3단 편집", "icon": "bi-layout-three-columns", "build": _three_col},
    {"key": "photo", "name": "포토 에세이", "description": "큰 사진 + 2장 + 캡션", "icon": "bi-images", "build": _photo},
    {"key": "full-bleed", "name": "풀블리드 사진", "description": "페이지 꽉 찬 사진 + 제목", "icon": "bi-image", "build": _full_bleed},
    {"key": "interview", "name": "인터뷰 Q&A", "description": "인물 사진 + 질문/답변", "icon": "bi-chat-quote", "build": _interview},
    {"key": "gallery", "name": "그리드 갤러리", "description": "모자이크 사진 그리드", "icon": "bi-grid-3x3-gap", "build": _gallery},
    {"key": "paper", "name": "논문 분석", "description": "요약·문제 → 방법 → 결과·한계·참고 문헌", "icon": "bi-journal-text", "build": _paper},
]


def _pages(preset):
    """Build a preset's pages.

    Args:
        preset: An entry of ``_PRESETS``; its ``build`` returns one page dict
            or a list of them.

    Returns:
        The preset's page dicts, in order.
    """
    built = preset["build"]()
    return built if isinstance(built, list) else [built]


def list_starters():
    """List the built-in starter layouts for the template picker.

    Returns:
        One dict per preset, in display order, with ``key``, ``name``,
        ``description``, ``icon`` (a Bootstrap Icons class) and ``pages``
        (how many pages the layout has).
    """
    return [
        {"key": p["key"], "name": p["name"], "description": p["description"], "icon": p["icon"], "pages": len(_pages(p))}
        for p in _PRESETS
    ]


def get_starter_blocks(key: str):
    """Build the content_blocks JSON for the starter layout ``key``.

    Args:
        key: A preset key from :func:`list_starters`, e.g. ``"cover"``.

    Returns:
        A v3 content_blocks JSON string with the layout's pages (non-ASCII
        kept as-is), or ``None`` if ``key`` is unknown.
    """
    for p in _PRESETS:
        if p["key"] == key:
            return json.dumps({"v": 3, "pages": _pages(p)}, ensure_ascii=False)
    return None
