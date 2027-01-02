"""FastAPI application entry point.

Builds the ``app`` instance that the ASGI server runs: registers the startup/
shutdown lifespan, the CORS (only for ``CORS_ORIGINS``), session, body-size,
cross-site-write and security-header middleware, the ``/static`` mount, the
HTML/JSON error handlers for 401, 403,
404, 429 and 500, and every feature router (auth, blog, board, admin, upload,
api, spellcheck). The database schema is managed by Alembic, not created here.
"""
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import blog, board, admin, auth, upload, api, spellcheck, health, media
from .services import csp
from .services.csrf import is_cross_site
from .services.session_user import load_session_user
from .services.site_info import current_year
from .services.static_assets import asset_version
from .services.upload_static import UploadSafeStaticFiles

# DB 스키마는 Alembic이 단일 소스로 관리합니다 (create_all 제거: alembic 마이그레이션과의 충돌 방지).
#   신규 설치:  alembic upgrade head
#   기존 DB:    alembic stamp 0001 && alembic upgrade head


# ── 서버 시작/종료 수명주기 ────────────────────────────────
def _clean_stale_draft_uploads() -> None:
    """Delete uploads that never joined a post within ``UPLOAD_DRAFT_TTL_DAYS`` (at start-up).

    Failures are printed, never raised: the server starts either way.
    """
    try:
        from .database import SessionLocal
        from .routers.upload.router import delete_stale_draft_uploads

        db = SessionLocal()
        try:
            removed = delete_stale_draft_uploads(db, settings.UPLOAD_DRAFT_TTL_DAYS)
        finally:
            db.close()
        if removed:
            print(f"[Startup] 글에 붙지 않은 오래된 업로드 {removed}개 정리")
    except Exception as exc:  # noqa: BLE001 — 정리 실패로 서버가 멈추면 안 된다
        print(f"[Startup] 오래된 업로드 정리 실패: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    서버 시작 시:
      - 맞춤법 모델은 웹서버에 로드하지 않음
        → 모델은 Celery 워커 프로세스에서만 로드 (메모리 중복 방지)
        → 웹서버는 task를 Celery에 전달하고 결과만 받음
      - 동시 추론 제한용 asyncio.Semaphore 초기화
      - 글에 붙지 않은 채 UPLOAD_DRAFT_TTL_DAYS 가 지난 업로드 정리
    """
    # 동시 추론 세마포어 — api.py에서 req.app.state.spellcheck_semaphore 로 접근
    app.state.spellcheck_semaphore = asyncio.Semaphore(
        settings.SPELLCHECK_MAX_CONCURRENT
    )
    _clean_stale_draft_uploads()
    print(
        f"[Startup] 준비 완료 "
        f"(맞춤법은 Celery 워커 전담, "
        f"동시 태스크 최대 {settings.SPELLCHECK_MAX_CONCURRENT}개, "
        f"유저당 {settings.SPELLCHECK_RATE_LIMIT}회/{settings.SPELLCHECK_RATE_WINDOW}s)"
    )

    yield  # ← 이 지점부터 서버가 요청을 받기 시작

    print("[Shutdown] 서버 종료")


# ── 앱 인스턴스 ───────────────────────────────────────────
app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)
# base.html 푸터의 연도: 템플릿이 렌더링할 때마다 request.app.state.current_year()로 부른다
app.state.current_year = current_year

# Starlette SessionMiddleware 의 기본 쿠키 이름 (로그인 상태 판단: no-store)
SESSION_COOKIE = "session"

# CORS 는 설정한 출처에만 연다. 사이트 자신의 페이지는 같은 출처라 CORS 가 필요 없고,
# 모든 출처 + 쿠키 허용은 다른 사이트가 로그인한 방문자 이름으로 API 응답을 읽게 한다.
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# same_site="lax" helps prevent CSRF by preventing the browser from sending
# the session cookie along with cross-site POST requests.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    same_site="lax",
    https_only=settings.SESSION_COOKIE_SECURE,   # HTTPS 로 서비스할 때 켠다 (.env)
)


# ── Body 크기 제한 미들웨어 ───────────────────────────────
# add_middleware 보다 나중에 선언된 @app.middleware("http") 가
# 스택에서 가장 바깥에 쌓이므로 가장 먼저 실행됨.
# 즉, SessionMiddleware / CORSMiddleware 전에 크기 초과 요청을 차단.
@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """
    HTTP 요청 body 크기 제한.
    Content-Length 헤더 기준으로 BOARD_MAX_BODY_SIZE(기본 50MB) 초과 시
    413 반환. 글 저장 시 content_blocks JSON + content_html 합산 크기가
    이 한도 이하여야 함. 순수 텍스트 기준 수백만 자 수용 가능.
    """
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > settings.BOARD_MAX_BODY_SIZE:
        return JSONResponse(
            status_code=413,
            content={
                "detail": (
                    f"요청 크기가 너무 큽니다. "
                    f"최대 {settings.BOARD_MAX_BODY_SIZE // (1024 * 1024)}MB까지 허용됩니다."
                )
            },
        )
    return await call_next(request)


# ── 다른 사이트가 보낸 쓰기 요청 차단 (CSRF) ──────────────
@app.middleware("http")
async def reject_cross_site_writes(request: Request, call_next):
    """Refuse POST/PUT/PATCH/DELETE requests sent by another site's page.

    See ``app/services/csrf.py`` for the rule (the ``Origin``/``Referer`` host
    must be the site's own or a trusted one).

    Args:
        request: The incoming request.
        call_next: The next ASGI handler in the middleware chain.

    Returns:
        A 403 response for a cross-site write, else the downstream response.
    """
    if is_cross_site(request):
        return JSONResponse(status_code=403, content={"detail": "다른 사이트에서 보낸 요청은 처리하지 않습니다."})
    return await call_next(request)


# ── 보안 응답 헤더 ────────────────────────────────────────
# 마지막에 선언돼 스택 가장 바깥 → 에러/413 응답을 포함한 모든 응답에 적용.
# CSP 는 app/services/csp.py (업로드 파일은 자체 sandbox CSP 를 그대로 둔다).
@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Add baseline security headers to every response.

    Sets ``X-Content-Type-Options``, ``X-Frame-Options``, ``Referrer-Policy``
    and ``Permissions-Policy`` unless the handler already set them, the
    Content-Security-Policy (``app/services/csp.py``; the editor-page variant
    when the handler called ``csp.mark_editor_page``) unless the response has
    its own (uploads are sandboxed), ``Cache-Control: no-store`` on HTML sent
    with a session cookie (a signed-in page must not come back from the
    browser's cache or back/forward cache after logout), and
    ``Strict-Transport-Security`` only when the request arrived over HTTPS
    (directly or via a proxy's ``X-Forwarded-Proto``).

    Args:
        request: The incoming request.
        call_next: The next ASGI handler in the middleware chain.

    Returns:
        The downstream response with the headers added.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if settings.CSP_ENABLED and "content-security-policy" not in response.headers:
        response.headers[csp.header_name()] = csp.policy(editor=csp.is_editor_page(request))
    # 로그인한 사용자에게 보낸 페이지는 브라우저가 저장하지 않게 (로그아웃 뒤 '뒤로 가기'로 다시 보이지 않도록)
    if SESSION_COOKIE in request.cookies and response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-store"
    # HTTPS로 제공될 때만 HSTS (Nginx 등 프록시의 X-Forwarded-Proto 도 인정)
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if request.url.scheme == "https" or forwarded_proto == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# 업로드 폴더(static/uploads)의 파일은 샌드박스 CSP·nosniff, 미디어가 아니면 내려받기로 서빙
app.mount("/static", UploadSafeStaticFiles(directory="app/static"), name="static")

templates = Jinja2Templates(directory="app/templates")
templates.env.globals["asset_ver"] = asset_version


def _error_page(request: Request, template: str, status_code: int, **context):
    """Render an error template with the logged-in user, so the menu matches.

    Args:
        request: The request that failed.
        template: Error template name (``"404.html"`` and the like).
        status_code: HTTP status of the response.
        **context: Extra template variables.

    Returns:
        The template response with ``status_code``.
    """
    context.update(request=request, current_user=load_session_user(request))
    return templates.TemplateResponse(request, template, context, status_code=status_code)


@app.exception_handler(404)
async def not_found_exception_handler(request: Request, _exc):
    """Render the 404 page for any unmatched route or raised 404.

    Args:
        request: The request that produced the 404.
        _exc: The exception (unused).

    Returns:
        The ``404.html`` template response with status 404.
    """
    return _error_page(request, "404.html", 404)


@app.exception_handler(500)
async def internal_error_exception_handler(request: Request, _exc):
    """Render the 500 page when an HTTP 500 error is raised.

    Args:
        request: The request that failed.
        _exc: The exception (unused).

    Returns:
        The ``500.html`` template response with status 500.
    """
    return _error_page(request, "500.html", 500)


def _is_api_request(request: Request) -> bool:
    """API 경로 또는 XHR 요청이면 JSON으로 응답하도록 구분."""
    return (
        request.url.path.startswith("/api/")
        or request.headers.get("x-requested-with", "").lower() == "xmlhttprequest"
    )


@app.exception_handler(401)
async def unauthorized_exception_handler(request: Request, exc):
    """미인증(401): 페이지는 로그인으로 리다이렉트(원위치 next 보존), API는 JSON."""
    detail = getattr(exc, "detail", "로그인이 필요합니다.")
    if _is_api_request(request):
        return JSONResponse(status_code=401, content={"detail": detail})
    if request.method == "GET":
        next_path = request.url.path
        if request.url.query:
            next_path = f"{next_path}?{request.url.query}"
        return RedirectResponse(f"/auth/login?next={quote(next_path, safe='/?=&')}", status_code=303)
    return RedirectResponse("/auth/login", status_code=303)


@app.exception_handler(403)
async def forbidden_exception_handler(request: Request, exc):
    """권한 없음(403): 로그인했지만 접근 불가. 페이지는 안내 화면, API는 JSON."""
    detail = getattr(exc, "detail", "접근 권한이 없습니다.")
    if _is_api_request(request):
        return JSONResponse(status_code=403, content={"detail": detail})
    return _error_page(request, "403.html", 403)


@app.exception_handler(429)
async def too_many_requests_handler(request: Request, exc):
    """요청 과다(429): 페이지는 안내 화면, API는 JSON."""
    detail = getattr(exc, "detail", "요청이 너무 많습니다. 잠시 후 다시 시도해주세요.")
    if _is_api_request(request):
        return JSONResponse(status_code=429, content={"detail": detail})
    return _error_page(request, "429.html", 429, detail=detail)


app.include_router(auth.router)
app.include_router(blog.router)
app.include_router(board.router)
app.include_router(admin.router)
app.include_router(upload.router)
app.include_router(api.router)
app.include_router(spellcheck.router)
app.include_router(health.router)
app.include_router(media.router)
