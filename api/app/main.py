"""A9 — FastAPI app entry point."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config
from .csp import EXEMPT_PATHS, content_security_policy
from .routes_access_requests import router as access_requests_router
from .routes_account import router as account_router
from .routes_assets import router as assets_router
from .routes_auth import router as auth_router
from .routes_bank import router as bank_router
from .routes_convert import router as convert_router
from .routes_documents import router as documents_router
from .routes_edit import router as edit_router
from .routes_export import router as export_router
from .routes_folders import router as folders_router
from .routes_generate import router
from .routes_legal import router as legal_router
from .routes_papers import router as papers_router
from .routes_render import router as render_router
from .routes_settings import router as settings_router


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    config.check_production()  # refuse to boot on an unsafe production configuration
    yield


app = FastAPI(
    title="Examsmith API",
    version="0.1.0",
    lifespan=_lifespan,
    # The interactive docs are for development; production does not advertise its surface.
    docs_url=None if config.is_production() else "/docs",
    redoc_url=None,
    openapi_url=None if config.is_production() else "/openapi.json",
)


# The SPA is a different origin (Vite on :5173 in dev), so CORS must name it and allow the
# session cookie. Origins: EXAM_CORS_ORIGINS (comma-separated), defaulting to EXAM_WEB_URL.
def _cors_origins() -> list[str]:
    raw = os.environ.get("EXAM_CORS_ORIGINS") or os.environ.get(
        "EXAM_WEB_URL", "http://localhost:5173"
    )
    # An origin has no path: EXAM_WEB_URL is https://HOST/app in production.
    origins = []
    for o in (o.strip() for o in raw.split(",")):
        if o:
            parts = urlsplit(o)
            origins.append(f"{parts.scheme}://{parts.netloc}" if parts.netloc else o.rstrip("/"))
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    # The editor's print preview is a same-origin iframe; nothing else may frame the app.
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    if request.url.path not in EXEMPT_PATHS:
        response.headers.setdefault("Content-Security-Policy", content_security_policy())
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if os.environ.get("EXAM_PUBLIC_URL", "").startswith("https://"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


app.include_router(router)
app.include_router(auth_router)
app.include_router(account_router)
app.include_router(edit_router)
app.include_router(export_router)
app.include_router(documents_router)
app.include_router(folders_router)
app.include_router(bank_router)
app.include_router(assets_router)
app.include_router(settings_router)
app.include_router(convert_router)
app.include_router(papers_router)
app.include_router(render_router)
app.include_router(legal_router)
app.include_router(access_requests_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict:
    """Readiness: the database answers (liveness is ``/health``, which never touches it)."""
    from . import pgstores

    if url := pgstores.database_url():
        try:
            with pgstores.get_database(url).connection() as conn:
                conn.execute("SELECT 1")
        except Exception:
            raise HTTPException(status_code=503, detail="database unavailable") from None
    return {"status": "ready"}


def mount_web(target: FastAPI, dist: Path | None = None) -> bool:
    """Serve the built web app from the API (one origin in production: first-party cookies,
    no CORS). Mounted last so every API route wins. Returns whether a build was found.

    With the front page in the build (``landing.html``), ``/`` is the front page and the app
    is at ``/app/`` (production sets ``EXAM_WEB_URL`` to ``https://HOST/app``); its bundle stays
    under ``/static``. Without it, ``/`` is the app, as before."""
    directory = dist or (
        Path(os.environ["EXAM_WEB_DIST"]) if os.environ.get("EXAM_WEB_DIST") else None
    )
    if directory is None or not (directory / "index.html").is_file():
        return False
    landing = directory / "landing.html"
    if landing.is_file():
        front = landing_html(landing.read_text(encoding="utf-8"))
        app_page = (directory / "index.html").read_text(encoding="utf-8")

        def front_page() -> HTMLResponse:
            return HTMLResponse(front)

        def app_shell() -> HTMLResponse:
            return HTMLResponse(app_page, headers={"Cache-Control": "no-cache"})

        def to_app() -> RedirectResponse:
            return RedirectResponse("/app/", status_code=308)

        def to_front() -> RedirectResponse:
            return RedirectResponse("/", status_code=308)

        target.add_api_route("/", front_page, methods=["GET", "HEAD"], include_in_schema=False)
        target.add_api_route("/app/", app_shell, methods=["GET", "HEAD"], include_in_schema=False)
        target.add_api_route("/app", to_app, methods=["GET", "HEAD"], include_in_schema=False)
        for path in ("/landing.html", "/index.html"):
            target.add_api_route(path, to_front, methods=["GET", "HEAD"], include_in_schema=False)
    target.mount("/", StaticFiles(directory=directory, html=True), name="web")
    return True


def landing_html(page: str) -> str:
    """The built front page with its Request access link filled in: an email to
    ``EXAM_CONTACT_EMAIL``, or the sign-in page while no address is configured."""
    email = os.environ.get("EXAM_CONTACT_EMAIL", "").strip()
    if email:
        query = urlencode(
            {"subject": "Examsmith access", "body": "School:\nLevels I teach:\n"},
            quote_via=quote,
        )
        href = f"mailto:{quote(email, safe='@')}?{query}"
    else:
        href = "/app/"
    return page.replace("__REQUEST_ACCESS_HREF__", escape(href, quote=True))


mount_web(app)
