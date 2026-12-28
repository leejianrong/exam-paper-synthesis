"""EXA-226 (W1) — GET /worksheets/topics and POST /documents/worksheet."""

from __future__ import annotations

import io

import pytest
from app.docx_export import build_docx
from app.main import app
from app.ops import strip_document_hints
from docx import Document
from exam_engine.worksheet import generate_worksheet, worksheet_topics
from fastapi.testclient import TestClient
from images import png

client = TestClient(app)
ALICE = {"X-Dev-Owner": "alice"}
BOB = {"X-Dev-Owner": "bob"}


@pytest.fixture(autouse=True)
def _dev_env(monkeypatch):
    monkeypatch.setenv("EXAM_DEV_AUTH", "1")


def _make(headers=ALICE, **body):
    return client.post("/documents/worksheet", json=body, headers=headers)


def test_topics_are_listed_per_level():
    body = client.get("/worksheets/topics", params={"level": "P5"}).json()
    assert body == {"level": "P5", "topics": worksheet_topics("P5")}
    assert {"topic": "Ratio", "blueprints": 6} in body["topics"]
    assert client.get("/worksheets/topics", params={"level": "P4"}).status_code == 422
    assert client.get("/worksheets/topics").status_code == 422


def test_a_worksheet_is_generated_stored_and_stamped():
    resp = _make(level="P5", topic="Ratio", length="short", seed=7)
    assert resp.status_code == 201
    rec = resp.json()
    expected, report = generate_worksheet("P5", "Ratio", "short", 7)
    assert rec["report"] == report
    assert rec["title"] == "P5 Ratio practice"
    doc = strip_document_hints(rec["document"])
    assert doc["settings"] == expected["settings"]  # worked key, whatever the account's style
    blocks = doc["content"]["content"]
    assert len(blocks) == 8
    assert all(b["attrs"]["question"]["provenance"]["created_at"] for b in blocks)
    stored = client.get(f"/documents/{rec['id']}", headers=ALICE).json()
    assert stored["document"]["settings"]["worksheet"] == {"level": "P5", "topic": "Ratio"}
    assert client.get(f"/documents/{rec['id']}", headers=BOB).status_code == 404


def test_title_folder_seed_and_marks_placement():
    client.put("/settings", json={"marks_placement": "both"}, headers=ALICE)
    folder = client.post("/folders", json={"name": "Term 2"}, headers=ALICE).json()
    rec = _make(level="P6", topic="Speed", title="Speed drill", folder_id=folder["id"]).json()
    assert rec["title"] == "Speed drill" and rec["folder_id"] == folder["id"]
    assert rec["report"]["length"] == "standard" and 1 <= rec["report"]["seed"] < 2**31
    assert rec["document"]["settings"]["marks_placement"] == "both"
    assert _make(level="P6", topic="Speed", folder_id="nope").status_code == 404


def test_the_level_defaults_to_the_accounts_then_p6():
    assert _make(topic="Speed", length="short").json()["report"]["level"] == "P6"
    client.put("/settings", json={"default_level": "P5"}, headers=ALICE)
    assert _make(topic="Ratio", length="short").json()["report"]["level"] == "P5"
    assert _make(level="P6", topic="Ratio", length="short").json()["report"]["level"] == "P6"


def test_a_topic_out_of_new_questions_is_a_409(monkeypatch):
    from exam_engine import worksheet

    def boom(*_args):
        raise worksheet.NoNewQuestion("none left")

    monkeypatch.setattr(worksheet, "generate_worksheet", boom)
    resp = _make(level="P5", topic="Ratio")
    assert resp.status_code == 409 and "shorter sheet" in resp.json()["detail"]


def test_bad_requests(monkeypatch):
    assert _make(level="P5", topic="Speed").status_code == 404  # a P6 topic
    assert _make(level="P4", topic="Ratio").status_code == 422
    assert _make(level="P5", topic="Ratio", length="huge").status_code == 422
    monkeypatch.delenv("EXAM_DEV_AUTH")
    assert _make(level="P5", topic="Ratio").status_code == 401


def test_a_worksheet_swaps_and_regenerates_through_the_api():
    rec = _make(level="P5", topic="Fractions", length="short", seed=3).json()
    bid = rec["document"]["content"]["content"][0]["attrs"]["block_id"]
    swap = {"block_id": bid, "base_version": rec["version"]}
    refused = client.post(
        f"/documents/{rec['id']}/swap", json={**swap, "mode": "topic"}, headers=ALICE
    )
    assert refused.status_code == 422
    out = client.post(f"/documents/{rec['id']}/swap", json={**swap, "mode": "like"}, headers=ALICE)
    assert out.status_code == 200 and out.json()["report"]["topic"] == "Fractions"
    regen = client.post(
        f"/documents/{rec['id']}/regenerate",
        json={"base_version": out.json()["version"]},
        headers=ALICE,
    )
    assert regen.status_code == 200 and regen.json()["report"]["replaced"] == 8


def test_the_word_export_has_the_score_box_too():
    doc, report = generate_worksheet("P5", "Ratio", "short", 7)

    def text(mode: str) -> str:
        data = build_docx(
            doc["title"], doc, mode=mode, rasterise=lambda s: [png(20, 10) for _ in s]
        )
        return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)

    student = text("student")
    assert f"Score: ______ / {report['marks']}" in student
    assert "Class: ________" in student and "Date: ____________" in student
    assert "Score:" not in text("key") and "Class:" not in text("key")
