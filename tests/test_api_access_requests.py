"""Requests for access from the front page: the store contract (SQLite and, when configured,
Postgres), the public form endpoint (JSON and the no-script form) and the owner-only list."""

from __future__ import annotations

import pytest
from app.access_requests import InvalidRequest, SqliteAccessRequestStore, clean
from app.accounts import Profile, get_account_store
from app.auth import SESSION_COOKIE
from app.main import app
from fastapi.testclient import TestClient

ADMIN = "owner@example.com"


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, tmp_path):
    if request.param == "sqlite":
        return SqliteAccessRequestStore(tmp_path / "docs.sqlite3")
    from app.pgstores import PgAccessRequestStore

    return PgAccessRequestStore(request.getfixturevalue("pg_db"))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("EXAM_DEV_AUTH", raising=False)
    monkeypatch.setenv("EXAM_ADMIN_EMAILS", f" {ADMIN.upper()} , second@example.com")


def anon() -> TestClient:
    return TestClient(app, follow_redirects=False)


def signed_in(email: str, verified: bool = True) -> TestClient:
    accounts = get_account_store()
    user = accounts.login(Profile("google", f"g-{email}", email, verified, "Someone"))
    return TestClient(app, cookies={SESSION_COOKIE: accounts.create_session(user["id"])})


def ask(client: TestClient, **body) -> int:
    return client.post("/access-requests", json=body).status_code


# --- the store contract ------------------------------------------------------------------


def test_one_row_per_address_counting_repeats(store):
    store.record("ann@example.com", "teacher")
    store.record("ben@example.com", "parent")
    store.record("ann@example.com", "tutor")
    rows = store.list()
    assert [r["email"] for r in rows] == ["ann@example.com", "ben@example.com"]  # newest first
    ann = rows[0]
    assert (ann["role"], ann["count"]) == ("tutor", 2)
    assert ann["last_requested_at"] > ann["first_requested_at"]
    assert set(ann) == {
        "id",
        "email",
        "role",
        "first_requested_at",
        "last_requested_at",
        "count",
    }


def test_delete_removes_one_row(store):
    store.record("ann@example.com", "teacher")
    store.record("ben@example.com", "other")
    ann = next(r for r in store.list() if r["email"] == "ann@example.com")
    assert store.delete(ann["id"]) is True
    assert store.delete(ann["id"]) is False
    assert [r["email"] for r in store.list()] == ["ben@example.com"]


# --- validation --------------------------------------------------------------------------


def test_clean_trims_and_lowercases():
    assert clean("  Ann.Lim@Example.COM ", "teacher") == ("ann.lim@example.com", "teacher")


@pytest.mark.parametrize(
    "email,role",
    [
        ("", "teacher"),
        ("ann", "teacher"),
        ("ann@example", "teacher"),
        ("ann @example.com", "teacher"),
        ("a@@example.com", "teacher"),
        ("a" * 243 + "@example.com", "teacher"),  # 255 characters
        (None, "teacher"),
        ("ann@example.com", "principal"),
        ("ann@example.com", None),
    ],
)
def test_clean_refuses_bad_fields(email, role):
    with pytest.raises(InvalidRequest):
        clean(email, role)


# --- POST /access-requests (JSON) --------------------------------------------------------


def test_a_request_is_received_and_stored_lowercased():
    resp = anon().post("/access-requests", json={"email": " Ann@Example.com ", "role": "teacher"})
    assert resp.status_code == 201 and resp.json() == {"status": "received"}
    rows = signed_in(ADMIN).get("/access-requests").json()
    assert [(r["email"], r["role"], r["count"]) for r in rows] == [
        ("ann@example.com", "teacher", 1)
    ]


def test_invalid_fields_are_a_422_with_a_sentence():
    c = anon()
    for body in (
        {"email": "nope", "role": "teacher"},
        {"email": "ann@example.com", "role": "boss"},
        {"role": "teacher"},
    ):
        resp = c.post("/access-requests", json=body)
        assert resp.status_code == 422
        assert isinstance(resp.json()["detail"], str) and resp.json()["detail"].endswith(".")
    resp = c.post("/access-requests", content=b"not json", headers={"content-type": "text/plain"})
    assert resp.status_code == 422
    resp = c.post("/access-requests", json={"email": "a@example.com", "role": "x" * 5000})
    assert resp.status_code == 422 and resp.json()["detail"] == "That request is too long."


def test_the_honeypot_answers_success_and_stores_nothing():
    body = {"email": "bot@example.com", "role": "other", "website": "http://spam.example"}
    assert ask(anon(), **body) == 201
    assert signed_in(ADMIN).get("/access-requests").json() == []


def test_a_repeat_updates_the_row():
    c = anon()
    assert ask(c, email="ann@example.com", role="teacher") == 201
    assert ask(c, email="ANN@example.com", role="parent", website="") == 201
    rows = signed_in(ADMIN).get("/access-requests").json()
    assert len(rows) == 1 and (rows[0]["role"], rows[0]["count"]) == ("parent", 2)


def test_requests_are_rate_limited_per_address():
    c = anon()
    for i in range(5):
        assert ask(c, email=f"p{i}@example.com", role="parent") == 201
    resp = c.post("/access-requests", json={"email": "p9@example.com", "role": "parent"})
    assert resp.status_code == 429 and int(resp.headers["Retry-After"]) > 0
    assert isinstance(resp.json()["detail"], str)
    form = c.post("/access-requests", data={"email": "p9@example.com", "role": "parent"})
    assert (form.status_code, form.headers["location"]) == (303, "/?request_error=rate#request")


def test_the_rate_limit_uses_the_configured_client_address_header(monkeypatch):
    monkeypatch.setenv("EXAM_CLIENT_IP_HEADER", "CF-Connecting-IP")
    c = anon()
    for i in range(5):
        headers = {"CF-Connecting-IP": "198.51.100.7"}
        body = {"email": f"p{i}@example.com", "role": "parent"}
        assert c.post("/access-requests", json=body, headers=headers).status_code == 201
    body = {"email": "q@example.com", "role": "parent"}
    blocked = c.post("/access-requests", json=body, headers={"CF-Connecting-IP": "198.51.100.7"})
    assert blocked.status_code == 429
    other = c.post("/access-requests", json=body, headers={"CF-Connecting-IP": "198.51.100.8"})
    assert other.status_code == 201


# --- POST /access-requests (the no-script form) ------------------------------------------


def test_the_form_redirects_back_to_the_front_page():
    c = anon()
    ok = c.post("/access-requests", data={"email": "ann@example.com", "role": "tutor"})
    assert (ok.status_code, ok.headers["location"]) == (303, "/?requested=1#request")
    bad = c.post("/access-requests", data={"email": "ann", "role": "tutor"})
    assert (bad.status_code, bad.headers["location"]) == (303, "/?request_error=1#request")
    trap = c.post(
        "/access-requests", data={"email": "bot@example.com", "role": "tutor", "website": "x"}
    )
    assert (trap.status_code, trap.headers["location"]) == (303, "/?requested=1#request")
    rows = signed_in(ADMIN).get("/access-requests").json()
    assert [(r["email"], r["role"]) for r in rows] == [("ann@example.com", "tutor")]


# --- the owner's list --------------------------------------------------------------------


def test_signed_out_is_401_and_a_non_owner_is_404():
    assert anon().get("/access-requests").status_code == 401
    assert anon().delete("/access-requests/x").status_code == 401
    teacher = signed_in("teacher@example.com")
    assert teacher.get("/access-requests").status_code == 404
    assert teacher.delete("/access-requests/x").status_code == 404
    # an owner's address that its provider never verified is not an owner
    assert signed_in(ADMIN, verified=False).get("/access-requests").status_code == 404


def test_nobody_is_an_owner_when_the_list_is_empty(monkeypatch):
    monkeypatch.setenv("EXAM_ADMIN_EMAILS", " ")
    assert signed_in(ADMIN).get("/access-requests").status_code == 404


def test_the_owner_lists_newest_first_and_deletes():
    c = anon()
    ask(c, email="ann@example.com", role="teacher")
    ask(c, email="ben@example.com", role="parent")
    owner = signed_in("Second@Example.com")
    rows = owner.get("/access-requests").json()
    assert [r["email"] for r in rows] == ["ben@example.com", "ann@example.com"]
    assert owner.delete(f"/access-requests/{rows[0]['id']}").status_code == 204
    assert owner.delete(f"/access-requests/{rows[0]['id']}").status_code == 404
    assert [r["email"] for r in owner.get("/access-requests").json()] == ["ann@example.com"]


def test_auth_me_says_whether_the_account_is_an_owner(monkeypatch):
    assert signed_in(ADMIN).get("/auth/me").json()["is_owner"] is True
    assert signed_in("teacher@example.com").get("/auth/me").json()["is_owner"] is False
    monkeypatch.setenv("EXAM_DEV_AUTH", "1")
    dev = TestClient(app)
    assert dev.get("/auth/me").json()["is_owner"] is False
    assert dev.get("/auth/me", headers={"X-Dev-Owner": ADMIN}).json()["is_owner"] is True
    assert dev.get("/access-requests", headers={"X-Dev-Owner": ADMIN}).status_code == 200
    assert dev.get("/access-requests").status_code == 404
