"""Requests for access from the public front page (``web/landing.html``).

``POST /access-requests`` needs no sign-in and takes JSON (the page's script; 201, or 422 with a
sentence) or a urlencoded form (the no-script fallback; a 303 back to the front page's
``#request`` section with ``?requested=1``, ``?request_error=1`` or ``?request_error=rate``). It is
rate limited per client address. A filled-in ``website`` field (a honeypot no person sees)
answers as a success and stores nothing.

``GET /access-requests`` and ``DELETE /access-requests/{id}`` are for the site's owners only
(``EXAM_ADMIN_EMAILS``): signed out is a 401, anyone else a 404, so the list is not advertised.
"""

from __future__ import annotations

import json
from typing import Annotated
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from . import ratelimit
from .access_requests import (
    AccessRequestStore,
    InvalidRequest,
    clean,
    get_access_request_store,
    is_admin,
)
from .auth import current_email

router = APIRouter(prefix="/access-requests")

Store = Annotated[AccessRequestStore, Depends(get_access_request_store)]

PER_WINDOW = 5
WINDOW_S = 600
MAX_BODY = 4096
_FORM = "application/x-www-form-urlencoded"


def _back(query: str) -> RedirectResponse:
    return RedirectResponse(f"/?{query}#request", status_code=303)


async def _fields(request: Request, is_form: bool) -> dict:
    body = b""
    async for chunk in request.stream():  # stop reading at the limit: the route is public
        body += chunk
        if len(body) > MAX_BODY:
            raise InvalidRequest("That request is too long.")
    if is_form:
        return {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
    try:
        data = json.loads(body)
    except ValueError:
        raise InvalidRequest("Send the email address and role as JSON.") from None
    if not isinstance(data, dict):
        raise InvalidRequest("Send the email address and role as JSON.")
    return data


@router.post("", status_code=201, response_model=None)
async def request_access(request: Request, store: Store) -> Response | dict:
    is_form = request.headers.get("content-type", "").split(";")[0].strip().lower() == _FORM
    wait = ratelimit.limiter.hit(f"access:{ratelimit.client_ip(request)}", PER_WINDOW, WINDOW_S)
    if wait:
        if is_form:
            return _back("request_error=rate")
        return JSONResponse(
            {"detail": "Too many requests. Try again in a few minutes."},
            status_code=429,
            headers={"Retry-After": str(wait)},
        )
    try:
        fields = await _fields(request, is_form)
        # the honeypot: only a bot fills it in, and it is told it worked; nothing is kept
        if not fields.get("website"):
            store.record(*clean(fields.get("email"), fields.get("role")))
    except InvalidRequest as e:
        if is_form:
            return _back("request_error=1")
        return JSONResponse({"detail": str(e)}, status_code=422)
    return _back("requested=1") if is_form else {"status": "received"}


def _owner(email: Annotated[str | None, Depends(current_email)]) -> None:
    if not is_admin(email):
        raise HTTPException(status_code=404, detail="Not Found")


Owner = Annotated[None, Depends(_owner)]


@router.get("")
def list_requests(_: Owner, store: Store) -> list[dict]:
    return store.list()


@router.delete("/{request_id}", status_code=204)
def delete_request(request_id: str, _: Owner, store: Store) -> Response:
    if not store.delete(request_id):
        raise HTTPException(status_code=404, detail="request not found")
    return Response(status_code=204)
