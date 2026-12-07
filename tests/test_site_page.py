"""The front page (web/landing.html) and the SPA shell (EXA-170): the product name is "Examsmith"
("Exam papers" until 2026-11-26), never the repo name; the front page links nowhere into the
(private) repo, and the numbers it states are the engine's."""

import re
from pathlib import Path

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


def test_every_request_access_button_is_filled_in_by_the_server():
    # api/app/main.py landing_html replaces the placeholder; the page has one action.
    assert FRONT.count('href="__REQUEST_ACCESS_HREF__"') == 2
    assert FRONT.count(">Request access</a>") == 2


def test_the_coverage_the_front_page_states_is_the_engines():
    blueprints = len(list((ROOT / "engine/exam_engine/content/blueprints").glob("*.yaml")))
    topics = len(own_question.topics())
    found = re.search(r"(\d+) kinds of question across (\d+) P5 and P6 topics", FRONT)
    assert found, "the front page states the coverage"
    assert (int(found[1]), int(found[2])) == (blueprints, topics)
    listed = re.search(r'<ul class="topics">(.*?)</ul>', FRONT, re.S)
    assert listed and len(re.findall(r"<li>", listed[1])) == topics
