"""Independent correctness authority for the EXA-228 (W3b) Volume blueprints.

Each check works from the **printed question text** and the **drawn solid** (read off the
rendered SVG), never from the solver's params or formulas:

* ``volume_cuboid_edge`` — every number from 1 to 200 is tried as the "?" edge; exactly one
  makes the three edges' product the stated volume, and it is the answer. The solid's printed
  labels are the two stated edges and one "?", and the "?" edge **measured off the drawing**
  (the front face is drawn true to scale, depth at half length on the 45° receding edge) is
  the answer too.
* ``volume_liquid`` — the water is counted in 1 cm layers of the base (1 cm³ = 1 mℓ), or the
  tank's capacity in litres is taken first and then the fraction of it; the drawn water
  level, measured against the drawn tank, is the stated height.
* ``volume_pour`` — the same water fills the tank's base to the answer: every whole height
  of the tank is tried, and exactly one holds the water poured in (all of container A's, or
  the litres added to what was there). The "After" / "Tank B" water level is printed "?" and,
  measured off the drawing, is the answer.

A sentence the parser does not recognise fails the test, so new wording cannot slip past.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from fractions import Fraction

import pytest
from exam_engine import canonical, generate
from exam_engine.diagram import render_svg

SEEDS = range(1, 301)
NS = "{http://www.w3.org/2000/svg}"
DEPTH = 0.5 * math.cos(math.pi / 4)  # the oblique projection: depth at half length, 45°


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _answer(obj: dict) -> Fraction:
    return Fraction(str(obj["question"]["parts"][0]["answer"]["value"]))


def _pts(el) -> list[tuple[float, float]]:
    return [tuple(map(float, p.split(","))) for p in el.get("points").split()]


def _drawn(spec: dict) -> dict:
    """Measure the rendered solid: the front face's width and height, the receding depth, the
    water level (if any), and the printed labels by where they sit."""
    root = ET.fromstring(render_svg(spec))
    faces = [e for e in root.iter(f"{NS}polygon") if e.get("stroke-width") == "1.4"]
    front, side = _pts(faces[0]), _pts(faces[1])
    xs, ys = [p[0] for p in front], [p[1] for p in front]
    bottom = max(ys)
    out = {
        "length": max(xs) - min(xs),
        "height": bottom - min(ys),
        "depth": max(p[0] for p in side) - max(xs),
        "water": None,
    }
    tops = [e for e in root.iter(f"{NS}polygon") if e.get("stroke-width") == "0.8"]
    if tops:
        out["water"] = bottom - _pts(tops[0])[0][1]
    texts = list(root.iter(f"{NS}text"))
    loose = [t.text for t in texts if t.get("text-anchor") is None]
    out["labels"] = {
        "length": next(t.text for t in texts if t.get("text-anchor") == "middle"),
        "height": next(t.text for t in texts if t.get("text-anchor") == "end"),
        "width": loose[0],
        "fill": loose[1] if len(loose) > 1 else None,
    }
    return out


def _cm(label: str) -> int:
    m = re.fullmatch(r"(\d+) cm", label)
    assert m, label
    return int(m[1])


# --------------------------------------------------------------------------- missing edge

EDGE_Q = re.compile(
    r"A cuboid has a volume of (\d+) cm³\. Its (length|width|height) is (\d+) cm and its "
    r"(length|width|height) is (\d+) cm\. Find its (length|width|height)\."
)


@pytest.mark.parametrize("seed", SEEDS)
def test_cuboid_edge_is_the_only_edge_that_makes_the_volume(seed):
    obj = generate("volume_cuboid_edge", seed)
    canonical.load(obj)
    m = EDGE_Q.fullmatch(_text(obj))
    assert m, _text(obj)
    vol, (k1, a), (k2, b), asked = int(m[1]), (m[2], int(m[3])), (m[4], int(m[5])), m[6]
    assert len({k1, k2, asked}) == 3
    fits = [n for n in range(1, 201) if a * b * n == vol]
    assert fits == [_answer(obj)], (fits, _text(obj))
    assert obj["question"]["parts"][0]["answer"]["unit"] == "cm"

    d = _drawn(obj["question"]["parts"][0]["diagram"])
    labels = d["labels"]
    assert labels[asked] == "?" and _cm(labels[k1]) == a and _cm(labels[k2]) == b
    # measured: the drawing's scale from a stated edge, then the "?" edge in cm
    drawn = {"length": d["length"], "height": d["height"], "width": d["depth"] / DEPTH}
    scale = drawn[k1] / a
    assert math.isclose(drawn[k2] / scale, b, abs_tol=0.05)
    assert math.isclose(drawn[asked] / scale, _answer(obj), abs_tol=0.05)


# --------------------------------------------------------------------------- litres

LIQUID_Q = re.compile(
    r"A rectangular tank measures (\d+) cm by (\d+) cm by (\d+) cm\. "
    r"(?:It contains water to a height of (\d+) cm|It is \\\(\\frac\{(\d+)\}\{(\d+)\}\\\) "
    r"filled with water)\. How many litres of water are there in the tank\? "
    r"\(1 ℓ = 1000 cm³\)"
)


@pytest.mark.parametrize("seed", SEEDS)
def test_litres_counted_layer_by_layer_or_as_a_fraction_of_the_capacity(seed):
    obj = generate("volume_liquid", seed)
    canonical.load(obj)
    m = LIQUID_Q.fullmatch(_text(obj))
    assert m, _text(obj)
    l, w, h = int(m[1]), int(m[2]), int(m[3])  # noqa: E741
    spec = obj["question"]["parts"][0]["diagram"]
    d = _drawn(spec)
    assert [_cm(d["labels"][k]) for k in ("length", "width", "height")] == [l, w, h]
    assert obj["question"]["parts"][0]["answer"]["unit"] == "l"
    if m[4]:
        depth = int(m[4])
        assert depth < h
        ml = sum(l * w for _layer in range(depth))  # one 1 cm layer of the base at a time
        assert _answer(obj) == Fraction(ml, 1000)
        # the drawn water stands at the stated height, labelled with it
        assert math.isclose(d["water"] / d["height"], depth / h, abs_tol=0.002)
        assert _cm(d["labels"]["fill"]) == depth
    else:
        part = Fraction(int(m[5]), int(m[6]))
        assert 0 < part < 1
        assert _answer(obj) == Fraction(l * w * h, 1000) * part  # the capacity, then the part
        assert d["water"] is None  # the fraction is the text's: no level to read
    assert (_answer(obj) * 10).denominator == 1  # whole litres or one decimal place


# --------------------------------------------------------------------------- new water level

POUR_Q = re.compile(
    r"Container A is a cuboid (\d+) cm long, (\d+) cm wide and (\d+) cm high\. It is "
    r"completely filled with water\. All the water is then poured into an empty rectangular "
    r"tank B which is (\d+) cm long, (\d+) cm wide and (\d+) cm high\. What is the height of "
    r"the water in Tank B\?"
)
ADD_Q = re.compile(
    r"A rectangular tank measures (\d+) cm by (\d+) cm by (\d+) cm\. It contains water to a "
    r"height of (\d+) cm\. (\d+) ℓ of water is poured into the tank\. What is the new height of "
    r"the water in the tank\? \(1 ℓ = 1000 cm³\)"
)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_same_water_stands_at_the_answer_in_the_tank(seed):
    obj = generate("volume_pour", seed)
    canonical.load(obj)
    text = _text(obj)
    panels = obj["question"]["parts"][0]["diagram"]["panels"]
    pour, add = POUR_Q.fullmatch(text), ADD_Q.fullmatch(text)
    assert pour or add, text
    if pour:
        a, b, c, tl, tw, th = (int(x) for x in pour.groups())
        water = a * b * c  # cm³ in the full container A

        def holds(x: int) -> bool:
            return tl * tw * x == water

        first = _drawn(panels[0]["figure"])
        assert [_cm(first["labels"][k]) for k in ("length", "width", "height")] == [a, b, c]
        assert panels[0]["title"] == "Container A (full of water)"
        assert panels[0]["figure"]["kind"] == "cuboid"  # full: no water line to label twice
    else:
        tl, tw, th, before, litres = (int(x) for x in add.groups())

        def holds(x: int) -> bool:
            return tl * tw * (x - before) == 1000 * litres

        first = _drawn(panels[0]["figure"])
        assert math.isclose(first["water"] / first["height"], before / th, abs_tol=0.002)
    fits = [x for x in range(1, th + 1) if holds(x)]
    assert fits == [_answer(obj)], (fits, text)
    assert _answer(obj) < th  # it does not overflow
    last = _drawn(panels[-1]["figure"])
    assert [_cm(last["labels"][k]) for k in ("length", "width", "height")] == [tl, tw, th]
    assert last["labels"]["fill"] == "?"
    assert math.isclose(last["water"] / last["height"], _answer(obj) / th, abs_tol=0.002)
