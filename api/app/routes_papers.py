"""P8a — the paper templates (engine content), for the template buttons and the generate
dialog, and (EXA-226) the worksheet topics. Public: they are product content, not anyone's
data."""

from __future__ import annotations

from typing import Literal

from exam_engine import paper, worksheet
from fastapi import APIRouter

router = APIRouter()


@router.get("/papers")
def list_paper_templates() -> dict:
    return {
        "templates": [
            {
                "code": t["code"],
                "label": t["label"],
                "title": t["title"],
                "time_min": t["time_min"],
                "sections": [
                    {
                        "title": s["title"],
                        "mode": s["mode"],
                        "marks_target": s["marks_target"],
                        "questions": sum(x["count"] for x in s["slots"]),
                    }
                    for s in t["sections"]
                ],
            }
            for t in paper.paper_templates()
        ],
        "levels": list(paper.LEVELS),
    }


@router.get("/worksheets/topics")
def list_worksheet_topics(level: Literal["P5", "P6"]) -> dict:
    """The topics a worksheet of ``level`` can take, each with its number of blueprints."""
    return {"level": level, "topics": worksheet.worksheet_topics(level)}
