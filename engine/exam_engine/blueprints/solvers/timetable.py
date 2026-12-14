"""Solver for ``bus_timetable`` (EXA-196): a 1-mark Booklet A question on a bus timetable.

The question prints a table (``question.table``, the ``table()`` hook of EXA-148): four stops
down the side, four buses across, the time each bus leaves each stop on the 12-hour clock
(``9.40 a.m.``, ``12 noon``). It asks one of two things:

* ``duration`` — "Aisha took the bus that was at Cedar Park at 9.40 a.m. How long did the bus
  take to reach Harbour View?" (minutes, or hours and minutes);
* ``latest``   — "Ben must reach Harbour View by 10.30 a.m. What is the latest time he can
  leave Cedar Park by bus?"

The options are times or durations printed as a pupil writes them, so the blueprint asks
multiple choice itself (multiple-choice slots only). On no difficulty ladder.

Times are whole minutes after midnight. A later bus never overtakes an earlier one, so "the
latest bus that arrives in time" is well defined. The person's ``name`` is cosmetic (W1a): it
appears only in the YAML template.
"""

from __future__ import annotations

import random

from ..registry import register
from .measurement import clock
from .rate import NAME_POOL

LABELS = ("1", "2", "3", "4")
STOP_POOL = [
    "Cedar Park",
    "Harbour View",
    "Maple Lane",
    "Orchid Gardens",
    "Pine Grove",
    "Riverside",
    "Sunrise Terminal",
    "Willow Road",
    "Bamboo Court",
    "Lakeside Way",
]
BUSES = ("1st bus", "2nd bus", "3rd bus", "4th bus")
_FIRST, _LAST = 6 * 60, 20 * 60  # the first bus leaves from 6 a.m.; the last stop by 8 p.m.


def _tidy(text: str) -> str:
    """A time that ends a sentence keeps one full stop: ``by 5.30 p.m.``, never ``p.m..``."""
    return text.replace(".m..", ".m.")


def duration_text(minutes: int) -> str:
    """``45`` -> ``45 min``; ``75`` -> ``1 h 15 min``; ``60`` -> ``1 h``."""
    h, m = divmod(minutes, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)


class BusTimetableSolver:
    """``stops`` — the four stop names, top to bottom; ``times`` — ``times[s][b]``, the minute
    bus ``b`` leaves stop ``s``; ``ask`` — ``duration`` or ``latest``; ``bus`` — the bus asked
    about (``duration``) or the one that answers (``latest``); ``frm`` / ``to`` — the stops;
    ``deadline`` — ``latest`` only, the time to arrive by (``0`` for ``duration``); ``below`` —
    how many wrong options are earlier (shorter) than the answer when the slips allow, so the
    answer's place among the options, listed in time order, varies."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        # drawn once, before the retries, so a retry can't trade one question type (or stop
        # pair, or bus) for another that suits ``below`` better: every place is as likely
        # within each type
        below = rng.randint(0, 3)
        ask = rng.choice(["duration", "latest"])
        frm = rng.choice([0, 0, 1])
        to = rng.randint(frm + 2, 3) if frm < 2 else 3
        # for "latest", the last bus being in time is the easy case, and the first bus leaves
        # no earlier bus to tempt: keep each about 1 in 7
        bus = rng.choices(range(4), weights=[1] * 4 if ask == "duration" else [0.4, 1, 1, 0.4])[0]
        while True:
            stops = rng.sample(STOP_POOL, 4)
            first = 5 * rng.randint(_FIRST // 5, (_LAST - 200) // 5)
            departures = [first]
            for _ in range(3):
                departures.append(departures[-1] + 5 * rng.randint(4, 9))  # 20 to 45 min apart
            legs = [rng.randint(6, 22) for _ in range(3)]
            times = []
            for s in range(4):
                row = []
                for b in range(4):
                    extra = 0 if s == 0 else sum(legs[:s]) + (rng.choice([0, 0, 2, 4]) if b else 0)
                    row.append(departures[b] + extra)
                times.append(row)
            for s in range(1, 4):  # later stops are reached later, by every bus
                for b in range(4):
                    times[s][b] = max(times[s][b], times[s - 1][b] + 3)
            deadline = 0
            if ask == "latest":
                lo = times[to][bus]
                hi = times[to][bus + 1] if bus < 3 else lo + 31
                inside = [m for m in range(lo + 1, hi) if m % 5 == 0]
                if not inside:
                    continue
                deadline = rng.choice(inside)
            params = {
                "name": rng.choice(NAME_POOL),
                "stops": stops,
                "times": times,
                "ask": ask,
                "bus": bus,
                "frm": frm,
                "to": to,
                "deadline": deadline,
                "below": below,
            }
            # timetables whose slips put the answer where ``below`` asks, so its place is even
            if self._ok(params):
                choices = self._choices(params)
                if sum(v < choices[0][0] for v, _ in choices[1:]) == params["below"]:
                    return params

    @staticmethod
    def _ok(params: dict) -> bool:
        t, frm, to, bus = params["times"], params["frm"], params["to"], params["bus"]
        shape = len(t) == 4 and all(len(r) == 4 for r in t)
        if not shape:
            return False
        ordered = all(t[s][b] < t[s + 1][b] for s in range(3) for b in range(4)) and all(
            t[s][b] < t[s][b + 1]
            for s in range(4)
            for b in range(3)  # no bus overtakes
        )
        ok = (
            ordered
            and len(set(params["stops"])) == 4
            and t[0][0] >= _FIRST
            and t[3][3] <= _LAST
            and 0 <= frm < to <= 3
            and 0 <= bus <= 3
        )
        if params["ask"] == "latest":
            d = params["deadline"]
            later = t[to][bus + 1] if bus < 3 else _LAST + 60
            ok = ok and t[to][bus] < d < later and d <= _LAST
        return ok and len(BusTimetableSolver._choices(params)) == 4

    def table(self, params: dict, solution: dict) -> dict:
        return {
            "caption": "Bus timetable",
            "headers": ["Bus stop", *BUSES],
            "rows": [
                [stop, *(clock(m) for m in row)]
                for stop, row in zip(params["stops"], params["times"], strict=True)
            ],
        }

    @staticmethod
    def _choices(params: dict) -> list[tuple[int, str]]:
        """The answer (minutes) first, then wrong ones with their reasons, best first,
        distinct."""
        t, frm, to, bus = params["times"], params["frm"], params["to"], params["bus"]
        if params["ask"] == "duration":
            ans = t[to][bus] - t[frm][bus]
            (h1, m1), (h2, m2) = divmod(t[frm][bus], 60), divmod(t[to][bus], 60)
            out = [
                ((h2 * 100 + m2) - (h1 * 100 + m1), "took the times apart as if 1 h were 100 min"),
                *(
                    (t[to][b] - t[frm][b], f"read the {BUSES[b]}'s times")
                    for b in range(4)
                    if b != bus
                ),
                *(
                    (t[s][bus] - t[frm][bus], f"read the time at {params['stops'][s]}")
                    for s in (to - 1, to + 1)
                    if frm < s <= 3
                ),
                *(
                    (t[to][bus] - t[s][bus], f"started from {params['stops'][s]}")
                    for s in (frm - 1, frm + 1)
                    if 0 <= s < to
                ),
                (ans + 10, "a near miss"),
                (ans - 10, "a near miss"),
            ]
        else:
            ans = t[frm][bus]
            out = [
                (t[to][bus], f"gave the time the bus reaches {params['stops'][to]}"),
            ]
            if bus < 3:
                late = f"took the next bus, which reaches {params['stops'][to]} too late"
                out.insert(0, (t[frm][bus + 1], late))
            out += [(t[frm][b], "took an earlier bus, not the latest") for b in range(bus)][::-1]
            out += [
                (params["deadline"] - (t[to][bus] - t[frm][bus]), "worked back from the deadline"),
                (t[frm][bus + 2] if bus + 2 < 4 else -1, "took a bus that arrives too late"),
            ]
            # real table times outside the starting stop's row, so "the earliest time in that
            # row" is no shortcut when no earlier bus is an option
            if frm:
                out += [
                    (t[frm - 1][b], f"read the time at {params['stops'][frm - 1]}")
                    for b in range(bus, -1, -1)
                ]
            out += [
                (t[to][b], f"gave the time an earlier bus reaches {params['stops'][to]}")
                for b in range(bus - 1, -1, -1)
            ]
            out += [(ans + k, "a near miss") for k in (-5, 5, -10, 10, -15)]
        kept = [(ans, "")]
        for v, why in out:
            if v > 0 and all(v != k for k, _ in kept):
                kept.append((v, why))
        # ``below`` of the three wrong options are earlier (shorter) than the answer when the
        # slips allow, so the answer's place among the options in time order varies
        # (real slips first; a near miss only where the slips run out on that side)
        ranked = sorted(kept[1:], key=lambda c: c[1] == "a near miss")
        lower = [c for c in ranked if c[0] < ans]
        upper = [c for c in ranked if c[0] > ans]
        n = min(params["below"], len(lower))
        picked = lower[:n] + upper[: 3 - n]
        picked += [c for c in kept[1:] if c not in picked][: 3 - len(picked)]
        return [kept[0], *picked]

    def solve(self, params: dict) -> dict:
        t, frm, to, bus, ask = (params[k] for k in ("times", "frm", "to", "bus", "ask"))
        stops = params["stops"]
        choices = self._choices(params)
        show = duration_text if ask == "duration" else clock
        values = sorted(v for v, _ in choices)
        answer = choices[0][0]
        options = [{"label": lab, "text": show(v)} for lab, v in zip(LABELS, values, strict=True)]
        correct = LABELS[values.index(answer)]
        others = "; ".join(
            f"({LABELS[values.index(v)]}) {why}"
            for v, why in sorted(choices[1:], key=lambda c: values.index(c[0]))
        )
        if ask == "duration":
            start, end = t[frm][bus], t[to][bus]
            hour = start - start % 60 + 60
            if end > hour:
                step = (
                    f"From {clock(start)} to {clock(hour)} is {hour - start} min. From "
                    f"{clock(hour)} to {clock(end)} is {end - hour} min. "
                    f"{hour - start} min + {end - hour} min = {duration_text(end - start)}."
                )
            else:
                step = f"From {clock(start)} to {clock(end)} is {duration_text(end - start)}."
            question = (
                f"took the bus that was at {stops[frm]} at {clock(start)}. How long did the bus "
                f"take to reach {stops[to]}?"
            )
            step1 = f"The {BUSES[bus]} leaves {stops[frm]} at {clock(start)} and reaches "
            step1 += f"{stops[to]} at {clock(end)}."
        else:
            d = params["deadline"]
            question = (
                f"must reach {stops[to]} by {clock(d)}. What is the latest time to catch a bus "
                f"at {stops[frm]}?"
            )
            step1 = (
                f"The {BUSES[bus]} reaches {stops[to]} at {clock(t[to][bus])}, before {clock(d)}."
            )
            if bus < 3:
                step1 += f" The {BUSES[bus + 1]} reaches it at {clock(t[to][bus + 1])}, too late."
            else:
                step1 += " It is the last bus."
            step = f"So the latest bus is the {BUSES[bus]}, which leaves {stops[frm]} at "
            step += f"{clock(t[frm][bus])}."
        return {
            "answer": {"type": "choice", "options": options, "correct": correct},
            "intermediates": {
                "question": _tidy(question),
                "step1": _tidy(step1),
                "step2": _tidy(f"{step} This is option ({correct})."),
                "step3": f"The others: {others}.",
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        t, frm, to = params["times"], params["frm"], params["to"]
        answer = solution["answer"]
        texts = [o["text"] for o in answer["options"]]
        right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
        if params["ask"] == "duration":
            want = duration_text(t[to][params["bus"]] - t[frm][params["bus"]])
        else:  # the last bus, in table order, that reaches the stop by the deadline
            fits = [b for b in range(4) if t[to][b] <= params["deadline"]]
            want = clock(t[frm][fits[-1]]) if fits else ""
        checks = {
            "params_in_range": self._ok(params),
            "four_different_options": len(set(texts)) == 4,
            "answer_verified": right == want,
        }
        return {"ok": all(checks.values()), "checks": checks}


register("bus_timetable", BusTimetableSolver())
