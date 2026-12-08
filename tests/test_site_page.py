"""The front page (web/landing.html) and the SPA shell (EXA-170): the product name is "Examsmith"
("Exam papers" until 2026-11-26), never the repo name; the front page links nowhere into the
(private) repo, and the numbers it states are the engine's."""

import re
from pathlib import Path

from app.main import REQUEST_STATUS_MARKER, landing_html
from exam_engine import own_question

ROOT = Path(__file__).resolve().parent.parent
FRONT = (ROOT / "web" / "landing.html").read_text(encoding="utf-8")
SPA = (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def test_the_product_name_is_examsmith_not_the_repo_name():
    for page in (FRONT, SPA):
        assert "Exam Paper Synthesis" not in page
        assert re.search(r"<title>Examsmith\b", page)


def test_the_front_page_does_not_link_to_the_repo():
    assert "github.com/leejianrong" not in FRONT


def test_the_one_action_is_the_request_access_form():
    # Two copies of the same form (hero and the final section), posting to the API; the
    # server fills the final form's status after a no-JavaScript post (api/app/main.py).
    assert FRONT.count('<form class="request" action="/access-requests" method="post"') == 2
    assert FRONT.count(">Request an invite</button>") == 2
    assert FRONT.count(REQUEST_STATUS_MARKER) == 1
    received = landing_html(FRONT, "received")
    assert REQUEST_STATUS_MARKER not in received and 'data-outcome="received">Thanks.' in received
    assert "mailto:" not in FRONT


def test_the_coverage_the_front_page_states_is_the_engines():
    blueprints = len(list((ROOT / "engine/exam_engine/content/blueprints").glob("*.yaml")))
    topics = len(own_question.topics())
    found = re.search(r"(\d+) kinds of question across (\d+) P5 and P6 topics", FRONT)
    assert found, "the front page states the coverage"
    assert (int(found[1]), int(found[2])) == (blueprints, topics)
    listed = re.search(r'<ul class="topics">(.*?)</ul>', FRONT, re.S)
    assert listed and len(re.findall(r"<li>", listed[1])) == topics
