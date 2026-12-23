"""W1d — render one question to an embeddable HTML fragment, plus the shared assets.

The editor shows bank questions (MCQs, tables, grids, constructions…) by embedding the
engine's own print markup rather than a TypeScript re-implementation, so the on-screen block
and the PDF cannot drift. Stateless, like ``/generate`` and ``/edit``.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Literal

from exam_engine import canonical
from exam_engine.canonical import CanonicalValidationError
from exam_engine.diagram import render_svg
from exam_engine.render import fragment_css, fragment_js, render_question_fragment
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from .models import RenderDiagramRequest, RenderQuestionRequest
from .ops import strip_ui_hints

router = APIRouter(prefix="/render")

# The fragment script's SHA-256 is pinned in the CSP (csp.py), so a browser must never run a copy
# older than the server's policy: after a KaTeX upgrade a day-cached script would be blocked until
# it expired (EXA-189). "no-cache" keeps the copy but revalidates it on every use; an unchanged
# file is a 304 against its ETag. The stylesheet follows the same rule so the two never disagree.
_REVALIDATE = "no-cache"


def _etag(body: str) -> str:
    return '"' + hashlib.sha256(body.encode("utf-8")).hexdigest()[:32] + '"'


@lru_cache(maxsize=1)
def _katex_js() -> tuple[str, str]:
    body = fragment_js()
    return body, _etag(body)


@lru_cache(maxsize=1)
def _question_css() -> tuple[str, str]:
    body = fragment_css()
    return body, _etag(body)


def _matches(if_none_match: str, etag: str) -> bool:
    """RFC 9110 weak comparison: a proxy may have weakened the tag to W/"…"."""
    tags = {t.strip().removeprefix("W/") for t in if_none_match.split(",")}
    return "*" in tags or etag in tags


def _asset(request: Request, asset: tuple[str, str], media_type: str) -> Response:
    body, etag = asset
    headers = {"Cache-Control": _REVALIDATE, "ETag": etag}
    if _matches(request.headers.get("if-none-match", ""), etag):
        return Response(status_code=304, headers=headers)
    return Response(content=body, media_type=media_type, headers=headers)


@router.post("/question")
def render_question(req: RenderQuestionRequest) -> dict:
    try:
        question = canonical.load(strip_ui_hints(req.question))
    except CanonicalValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid question: {e}") from e
    mode: Literal["student", "key"] = req.mode
    return {
        "html": render_question_fragment(
            question,
            mode=mode,
            number=req.number,
            placement=req.placement,
            answer_area=req.answer_area,
        )
    }


@router.post("/diagram")
def render_diagram(req: RenderDiagramRequest) -> dict:
    """One diagram's inline SVG (the engine renderer). The web app draws every figure but a
    raster with it, so the editor shows what the PDF prints (EXA-151)."""
    try:
        spec = canonical.load_diagram(req.diagram)
    except CanonicalValidationError as e:
        raise HTTPException(status_code=422, detail=f"invalid diagram: {e}") from e
    return {"svg": render_svg(spec, option=req.option)}


@router.get("/question.css")
def question_css(request: Request) -> Response:
    return _asset(request, _question_css(), "text/css")


@router.get("/katex.js")
def katex_js(request: Request) -> Response:
    return _asset(request, _katex_js(), "text/javascript")
