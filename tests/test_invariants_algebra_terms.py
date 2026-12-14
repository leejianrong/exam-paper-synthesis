"""Independent correctness authority for the algebra blueprints answered in terms of a letter
(EXA-197): ``algebra_in_terms``, ``algebra_simplify``, ``algebra_terms_story`` and
``algebra_terms_figure``.

Every check reads the numbers back out of the *printed question text* and replays the story
directly, for several values of the letter: one person's amount from the other's, the bill
item by item, the consecutive numbers listed and added, the box filled and emptied, the ages
moved on, the sides of the figure added (or multiplied). The answer is read as the key prints
it (``expression.to_latex``) and evaluated by this module's own LaTeX evaluator; two linear
expressions that agree at several values are the same expression. Nothing comes from
``solve()``, the solver's params or its helpers.

Multiple choice is checked the same way: exactly one option agrees with the story at every
value, and it is the one marked correct.

Two input sources: Hypothesis property tests draw params straight from each blueprint's
parameter space (not the solver's sampler) and build the object via
:func:`strategies.build_object`; a seed sweep runs the real pipeline (``generate``).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from fractions import Fraction

import pytest
from exam_engine import generate, mcq
from exam_engine.blueprints.registry import get_solver
from exam_engine.expression import to_latex
from exam_engine.mcq import answer_text, to_mcq
from hypothesis import assume, given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object
from test_invariants_algebra import evaluate

SWEEP = range(1, 301)
VALUES = (3, 7, 12, 25, 40)  # values of the letter the story is replayed at
LETTERS = ["n", "x", "y", "k", "m", "p"]
NAMES = ["Ali", "Ben", "Chloe", "Devi", "Ethan", "Faridah", "Gopal", "Hui Ling"]
THINGS = ["stickers", "marbles", "stamps", "beads", "cards"]
Story = Callable[[int], Fraction | int]


# ------------------------------------------------------------------ reading the print

_UNIT = re.compile(r"\\ \\text\{(cm|m)\}(\^\{2\})?$")


def read_printed(latex: str) -> tuple[str, str]:
    """A printed answer as ``(the expression, its unit)``: ``\\$(7p + 15)`` is ``("(7p + 15)",
    "$")``, ``\\left(4n + 10\\right)\\ \\text{cm}`` is ``("(4n + 10)", "cm")``."""
    unit = ""
    if latex.startswith(r"\$"):
        latex, unit = latex[2:], "$"
    m = _UNIT.search(latex)
    if m:
        unit = m[1] + ("^2" if m[2] else "")
        latex = latex[: m.start()]
    return latex.replace(r"\left(", "(").replace(r"\right)", ")"), unit


def letter_of(latex: str) -> str:
    letters = set(re.findall(r"[a-z]", latex))
    assert len(letters) == 1, latex
    return letters.pop()


def agrees(latex: str, letter: str, story: Story) -> bool:
    """The printed expression is worth what the story gives at every value of the letter."""
    return all(evaluate(latex, letter, v) == story(v) for v in VALUES)


def is_simplified(latex: str, letter: str) -> bool:
    """One term in the letter, then at most one number: ``7k - 6``, ``4n``, ``k + 15``."""
    body = latex.strip("()").replace(" ", "")
    return bool(re.fullmatch(rf"\d*{letter}([+-]\d+)?", body))


def check_answer(obj: dict, unit: str, story: Story, letter: str) -> None:
    answer = single_part_answer(obj)
    assert answer["type"] == "expression"
    printed, printed_unit = read_printed(to_latex(answer))
    assert printed_unit == unit, (printed, printed_unit, unit)
    assert letter_of(printed) == letter
    assert is_simplified(printed, letter), printed
    assert agrees(printed, letter, story), (obj["question"]["parts"][0]["text"], printed)
    # every expression the worked steps print after an equals sign is the same expression
    for step in obj["question"]["parts"][0]["solution_steps"]:
        for piece in re.findall(r"\\\((.+?)\\\)", step["text"]):
            sides = [s for s in piece.split("=") if letter in s and "times" not in s]
            if len(sides) >= 2:
                vals = {
                    tuple(evaluate(read_printed(s)[0], letter, v) for v in VALUES) for s in sides
                }
                assert len(vals) == 1, step["text"]


def check_mcq(obj: dict, seed: int, letter: str, story: Story) -> None:
    """Exactly one option agrees with the story, and it is marked correct."""
    answer = to_mcq(obj, seed)["question"]["parts"][0]["answer"]
    right = []
    for o in answer["options"]:
        m = re.fullmatch(r"\\\((.+)\\\)", o["text"])
        assert m, o["text"]
        printed, _ = read_printed(m[1])
        assert letter_of(printed) == letter, o["text"]
        if agrees(printed, letter, story):
            right.append(o["label"])
    assert right == [answer["correct"]], (obj["question"]["parts"][0]["text"], answer)


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


# ------------------------------------------------------------------ algebra_in_terms

_IN_TERMS = re.compile(
    r"(?P<a>.+?) (?:has \$?|is )\\\((?P<x>[a-z])\\\)(?: (?P<thing>\w+)| years old)?\. "
    r"(?P<b>.+?) (?:has |is )"
    r"(?:\$?(?P<d>\d+) (?:more|fewer|years older|years younger|less)|(?P<t>\d+ times|twice))"
    r".* (?P=a)\. How (?:many (?P=thing) does (?P=b) have\?|old is (?P=b)\?|much money does "
    r"(?P=b) have\?) Give your answer in terms of \\\((?P=x)\\\)\."
)


def in_terms_story(obj: dict) -> tuple[str, str, Story]:
    text = _text(obj)
    m = _IN_TERMS.fullmatch(text)
    assert m, text
    assert m["a"] != m["b"]
    unit = "$" if " has $" in text else ""
    if m["t"]:
        times = 2 if m["t"] == "twice" else int(m["t"].split()[0])
        assert times >= 2
        return m["x"], unit, lambda n: times * n
    d = int(m["d"])
    if re.search(r"more|older", text.split(". ")[1]):
        return m["x"], unit, lambda n: n + d
    return m["x"], unit, lambda n: n - d


def check_in_terms(obj: dict, seed: int = 1) -> None:
    letter, unit, story = in_terms_story(obj)
    check_answer(obj, unit, story, letter)
    check_mcq(obj, seed, letter, story)


# ------------------------------------------------------------------ algebra_simplify

_SIMPLIFY = re.compile(r"Simplify \\\((.+)\\\)\.")


def simplify_story(obj: dict) -> tuple[str, Story]:
    m = _SIMPLIFY.fullmatch(_text(obj))
    assert m, _text(obj)
    expr = m[1]
    letter = letter_of(expr)
    assert len(re.findall(rf"\d*{letter}", expr)) == 2  # two terms in the letter
    assert len(re.findall(rf"(?<![\d{letter}])\d+(?!\d|{letter})", expr)) == 2  # two numbers
    assert "-" in expr  # something to subtract
    return letter, lambda n: evaluate(expr, letter, n)


def check_simplify(obj: dict, seed: int = 1) -> None:
    letter, story = simplify_story(obj)
    check_answer(obj, "", story, letter)
    check_mcq(obj, seed, letter, story)


# ------------------------------------------------------------------ algebra_terms_story

_PRICES = re.compile(
    r"A (?P<one>\S+) costs \$\\\((?P<x>[a-z])\\\)\. A (?P<two>\S+) costs "
    r"(?:\$(?P<more>\d+) more than|\$(?P<less>\d+) less than|(?P<times>\d+) times as much as)"
    r" a (?P=one)\. Find the total cost of (?P<k1>\d+) \S+ and (?P<k2>\d+) \S+ in terms of "
    r"\\\((?P=x)\\\)\."
)
_CONSECUTIVE = re.compile(
    r"The (?P<end>smallest|largest) of (?P<count>\d+) consecutive (?P<word>whole|even) numbers "
    r"is \\\((?P<x>[a-z])\\\)\. Find the sum of the (?P=count) numbers in terms of \\\((?P=x)\\\)\."
)
_BOX = re.compile(
    r"There are \\\((?P<a>\d+)(?P<x>[a-z])\\\) (?P<thing>\w+) in a box\. "
    r"\\\((?P<b>\d*)(?P=x)\\\) (?P=thing) are taken out and then "
    r"(?:(?P<in>\d+) more (?P=thing) are put in|another (?P<out>\d+) (?P=thing) are taken out)\. "
    r"How many (?P=thing) are there in the box now\? Give your answer in terms of \\\((?P=x)\\\)\."
)
_AGE = re.compile(
    r"A boy is \\\((?P<x>[a-z])\\\) years old\. His father is (?P<m>\d+) times as old as he is\. "
    r"(?:How old will his father be in (?P<later>\d+) years' time\?|What will be the sum of "
    r"their ages in (?P<sum>\d+) years' time\?|How old was his father (?P<ago>\d+) years ago\?)"
    r" Give your answer in terms of \\\((?P=x)\\\)\."
)


def terms_story(obj: dict) -> tuple[str, str, Story]:
    text = _text(obj)
    if m := _PRICES.fullmatch(text):
        k1, k2 = int(m["k1"]), int(m["k2"])
        assert k1 != k2

        def bill(p: int) -> int:
            if m["more"]:
                second = p + int(m["more"])
            elif m["less"]:
                second = p - int(m["less"])
            else:
                second = p * int(m["times"])
            return sum([p] * k1) + sum([second] * k2)

        return m["x"], "$", bill
    if m := _CONSECUTIVE.fullmatch(text):
        count, gap = int(m["count"]), 1 if m["word"] == "whole" else 2
        direction = 1 if m["end"] == "smallest" else -1
        assert 3 <= count <= 5

        def total(n: int) -> int:
            numbers = [n]
            while len(numbers) < count:
                numbers.append(numbers[-1] + direction * gap)
            return sum(numbers)

        return m["x"], "", total
    if m := _BOX.fullmatch(text):
        a, b = int(m["a"]), int(m["b"] or 1)
        assert a > b

        def box(k: int) -> int:
            inside = a * k
            inside -= b * k
            return inside + int(m["in"]) if m["in"] else inside - int(m["out"])

        return m["x"], "", box
    m = _AGE.fullmatch(text)
    assert m, text
    times = int(m["m"])
    assert times >= 3

    def age(n: int) -> int:
        boy, father = n, times * n
        if m["later"]:
            return father + int(m["later"])
        if m["sum"]:
            return (boy + int(m["sum"])) + (father + int(m["sum"]))
        return father - int(m["ago"])

    return m["x"], "", age


def check_story(obj: dict, seed: int = 1) -> None:
    letter, unit, story = terms_story(obj)
    check_answer(obj, unit, story, letter)
    check_mcq(obj, seed, letter, story)


# ------------------------------------------------------------------ algebra_terms_figure

_RECT = re.compile(
    r"The figure shows a rectangle ABCD\. Its length is \\\((?P<long>.+?)\\\) cm and its "
    r"breadth is (?:\\\((?P<lb>.+?)\\\)|(?P<nb>\d+)) cm\. Find the (?P<what>perimeter|area) of "
    r"the rectangle in terms of \\\((?P<x>[a-z])\\\)\."
)
_TRIANGLE = re.compile(
    r"ABC is an isosceles triangle\. AB = AC = \\\((?P<long>.+?)\\\) cm and BC = "
    r"\\\((?P<base>.+?)\\\) cm\. Find the perimeter of triangle ABC in terms of "
    r"\\\((?P<x>[a-z])\\\)\."
)


def figure_story(obj: dict) -> tuple[str, str, Story]:
    text = _text(obj)
    diagram = obj["question"]["parts"][0]["diagram"]
    labels = {frozenset((s["from"], s["to"])): s.get("label") for s in diagram["segments"]}
    if m := _TRIANGLE.fullmatch(text):
        x, long, base = m["x"], m["long"], m["base"]
        # the figure shows the sides the stem gives, the equal sides ticked
        assert labels[frozenset("AB")] == labels[frozenset("AC")] == f"{long} cm"
        assert labels[frozenset("BC")] == f"{base} cm"
        equal = [s for s in diagram["segments"] if s["from"] == "A" and s["to"] in "BC"]
        assert len(equal) == 2 and all(s.get("ticks") for s in equal)

        def perimeter(v: int) -> Fraction:
            sides = [evaluate(long, x, v), evaluate(long, x, v), evaluate(base, x, v)]
            return sum(sides, Fraction(0))

        return x, "cm", perimeter
    m = _RECT.fullmatch(text)
    assert m, text
    x, long = m["x"], m["long"]
    breadth = m["lb"] or m["nb"]
    assert labels[frozenset("AB")] == f"{long} cm" and labels[frozenset("BC")] == f"{breadth} cm"
    assert any(a.get("right") for a in diagram["angles"])
    if m["what"] == "perimeter":

        def around(v: int) -> Fraction:
            length, wide = evaluate(long, x, v), evaluate(breadth, x, v)
            return length + wide + length + wide

        return x, "cm", around
    return x, "cm^2", lambda v: evaluate(long, x, v) * evaluate(breadth, x, v)


def check_figure(obj: dict, seed: int = 1) -> None:
    letter, unit, story = figure_story(obj)
    check_answer(obj, unit, story, letter)
    check_mcq(obj, seed, letter, story)


# ------------------------------------------------------------------ guessing the option


def _option_parts(text: str) -> tuple[Fraction, Fraction]:
    """An option read back as (letter part, number) by evaluating it at two values."""
    m = re.fullmatch(r"\\\((.+)\\\)", text)
    assert m, text
    printed, _ = read_printed(m[1])
    letter = letter_of(printed)
    at0, at1 = evaluate(printed, letter, 0), evaluate(printed, letter, 1)
    return at1 - at0, at0


def shared_parts_guess(parts: list[tuple[Fraction, Fraction]]) -> list[int]:
    """The trick a pupil uses without the maths: pick the option sharing the most parts (its
    letter part or its number) with the others. The indices it would pick between."""
    score = [
        sum((p[0] == q[0]) + (p[1] == q[1]) for j, q in enumerate(parts) if j != i)
        for i, p in enumerate(parts)
    ]
    return [i for i, v in enumerate(score) if v == max(score)]


def _sign(number: Fraction) -> int:
    return (number > 0) - (number < 0)


FORMS = {  # what makes two questions of a blueprint the same kind of question
    "algebra_in_terms": lambda p: p["relation"],
    "algebra_simplify": lambda p: p["order"],
    "algebra_terms_story": lambda p: (p["form"], p["kind"]),
    "algebra_terms_figure": lambda p: p["shape"],
}
SEEDS = range(1, 1001)


def _low_chance(values: list[Fraction], answer: Fraction) -> float:
    """How likely the answer's part is the smaller of the grid's two, from the sides
    ``mcq.letter_grid_sides`` offers: 1/2 when a wrong part can lie either side, 1 when it can only
    lie above (a letter part of 1), 0 when only below."""
    below, above = any(v < answer for v in values), any(v > answer for v in values)
    return 0.5 if below and above else float(above)


def _stem_numbers(text: str) -> set[Fraction]:
    return {Fraction(int(v)) for v in re.findall(r"\d+", text)}


def _kept_chance(printed: Callable, mine: Fraction, values: list[Fraction]) -> float:
    """For "keep the options whose part is in the question, then take the smallest other part":
    how much of the other part's chance the rule keeps, over the sides the seed may choose (the
    grid's first wrong part on each). Both the answer's part and the wrong one in the question,
    or neither: all four options stay, a tie of two (1/2). Only the answer's: its two options
    stay (1). Only the wrong one's: the answer goes (0)."""
    firsts = [
        next(v for v in values if (v < mine) == below)
        for below in (True, False)
        if any((v < mine) == below for v in values)
    ]
    both = {(True, True): 0.5, (False, False): 0.5, (True, False): 1.0, (False, True): 0.0}
    return sum(both[(printed(mine), printed(v))] for v in firsts) / len(firsts)


def _within(rule: str, hits: float, chances: list[float]) -> None:
    """``hits`` of a rule over a form's questions is at most its chance + 3 standard deviations
    (+ 0.02 for the rare question whose side the seed could not use, see ``_letter_options``)."""
    expected = sum(chances)
    sd = math.sqrt(sum(c * (1 - c) for c in chances))
    assert hits <= expected + 3 * sd + 0.02 * len(chances), (rule, hits, expected, sd)


@pytest.mark.parametrize("code", sorted(FORMS))
def test_the_options_do_not_give_the_answer_away(code):
    """Over 1000 seeds, a pupil who never does the maths does no better than chance.

    * Picking the option sharing the most parts with the others scores at most 35% (chance 25%).
    * The answer is never the only option with its sign (a minus, a plus, or no number).
    * Within each form, each corner rule ("the smallest letter part and the largest number") and
      each single rule ("the smallest letter part") scores at most its chance + 3 standard
      deviations. A question's chance comes from the sides the grid allows (``_low_chance``): an
      impossible corner counts 0, a forced one 1. Forced sides are real: a letter part of 1 has
      nothing whole and positive below it, and the solvers' wrong numbers for ``dn`` all add one.
    * "Keep the options whose number is in the question (or is no number), then take the
      smallest letter part" scores at most its chance + 3 standard deviations, and so does the
      other way round, "keep the options whose letter part is in the question (or is 1), then take
      the smallest number" (``5x - 6`` beside ``x - 6``, from "His father is 5 times as old").
      The chance (``_kept_chance``) follows the grid's wrong part on each side the seed may
      choose: when the answer's part is in the question and the wrong one is not (``8k - 56``
      beside ``8k - 28``), the rule keeps the answer and halves the field, so it wins that side
      at the other part's chance; when both are in it, at half that. "The sum of 4 consecutive
      numbers" has ``4x`` and no other letter part in the question, so there the letter rule
      scores the number's chance, about 50%: knowing it is 4x is the skill being tested.
    * algebra_in_terms is a named floor for both "in the question" rules, and is not bounded:
      its question prints only the one number ``d``, and the answer is built from it (``n + d``,
      ``n - d``, ``dn``), so "pick what the question says" is the skill being tested. Measured:
      more/fewer about 75%, times about 70%.
    * The option wrong in both parts has an honest reason: one the solver names for that very
      expression, or two reasons of which at most one is the solver's (two of its slips may
      describe one step two ways, and together contradict each other).
    """
    guessed = 0.0
    by_form: dict = {}
    for seed in SEEDS:
        obj = generate(code, seed)
        form = by_form.setdefault(FORMS[code](obj["parameters"]), {})
        m = to_mcq(obj, seed)["question"]["parts"][0]
        answer = m["answer"]
        texts = [o["text"] for o in answer["options"]]
        parts = [_option_parts(t) for t in texts]
        right = [o["label"] for o in answer["options"]].index(answer["correct"])
        picks = shared_parts_guess(parts)
        guessed += (right in picks) / len(picks)
        signs = [_sign(p[1]) for p in parts]
        assert signs.count(signs[right]) >= 2, (code, seed, texts)

        a, b = parts[right]
        letters, numbers = mcq.letter_grid_sides(obj)
        low_a = _low_chance([v for v, *_ in letters], a)
        low_b = _low_chance([v for v, *_ in numbers], b)
        for lo_a in (True, False):
            for lo_b in (True, False):
                pick_a = (min if lo_a else max)(p[0] for p in parts)
                pick_b = (min if lo_b else max)(p[1] for p in parts)
                chance = (low_a if lo_a else 1 - low_a) * (low_b if lo_b else 1 - low_b)
                rule = form.setdefault(("corner", lo_a, lo_b), [0.0, []])
                rule[0] += (a, b) == (pick_a, pick_b)
                rule[1].append(chance)
        for name, mine, values, low in (
            ("letter", a, [p[0] for p in parts], low_a),
            ("number", b, [p[1] for p in parts], low_b),
        ):
            for lowest in (True, False):
                rule = form.setdefault((name, lowest), [0.0, []])
                rule[0] += mine == (min if lowest else max)(values)
                rule[1].append(low if lowest else 1 - low)

        stem = _stem_numbers(obj["question"]["parts"][0]["text"])
        in_question = (  # (side, is a part in the question, the answer's part, the grid's parts)
            (1, lambda v, stem=stem: v == 0 or abs(v) in stem, b, numbers, low_a),
            (0, lambda v, stem=stem: v == 1 or v in stem, a, letters, low_b),
        )
        for side, printed, mine, sides, other_low in in_question:
            if code == "algebra_in_terms":
                break  # the named floor, see the docstring
            keep = [i for i, p in enumerate(parts) if printed(p[side])] or [0, 1, 2, 3]
            smallest = min(parts[i][1 - side] for i in keep)
            chosen = [i for i in keep if parts[i][1 - side] == smallest]
            rule = form.setdefault(("in the question", side), [0.0, []])
            rule[0] += (right in chosen) / len(chosen)
            rule[1].append(other_low * _kept_chance(printed, mine, [v for v, *_ in sides]))

        # the option wrong in both parts, and its reason
        reasons = dict(
            re.findall(r"\((\d)\) ([^;]+?)(?:;|\.$)", m["marking_scheme"][0]["description"])
        )
        named = {answer_text(e): why for e, why in mcq.expression_wrong_answers(obj)}
        corner = next(i for i, p in enumerate(parts) if p[0] != a and p[1] != b)
        letter_only = next(i for i, p in enumerate(parts) if p[0] != a and p[1] == b)
        number_only = next(i for i, p in enumerate(parts) if p[0] == a and p[1] != b)
        why = reasons[answer["options"][corner]["label"]]
        halves = (
            reasons[answer["options"][letter_only]["label"]],
            reasons[answer["options"][number_only]["label"]],
        )
        # the corner is the letter part of one side option with the number of the other
        assert parts[corner] == (parts[letter_only][0], parts[number_only][1]), (code, seed)
        hooked = set(named.values())
        for side, half in ((letter_only, halves[0]), (number_only, halves[1])):
            # a side option's reason is the solver's reason for that very expression, or generic
            assert half not in hooked or named.get(texts[side]) == half, (code, seed, half)
        if named.get(texts[corner]) != why:
            assert why == f"{halves[0]}, and {halves[1]}", (code, seed, why, halves)
            # two of the solver's own slips are joined only when it vouches that each names only
            # its own part's change (mcq_slips_per_part)
            per_part = getattr(get_solver(code), "mcq_slips_per_part", False)
            assert per_part or not (halves[0] in hooked and halves[1] in hooked), (code, seed)

    assert guessed / len(SEEDS) <= 0.35, (code, guessed / len(SEEDS))
    for form, rules in by_form.items():
        for rule, (hits, chances) in rules.items():
            _within(f"{code} {form} {rule}", hits, chances)


@pytest.mark.parametrize("code", sorted(FORMS))
def test_each_slip_always_changes_the_same_parts(code):
    """A solver declaring ``mcq_slips_per_part`` lets the grid join two of its one-part slips
    ("did not multiply 2n by 2, and left out the 18"), so each slip must change the same parts
    for every question: always the letter part only, always the number only, or always both. A
    reason that changes one part on some numbers and both on others ("found the perimeter" of a
    square-ish rectangle) would be joined with another slip and describe the wrong option."""
    if not getattr(get_solver(code), "mcq_slips_per_part", False):
        pytest.skip("the solver does not declare mcq_slips_per_part")
    kinds: dict[str, set[str]] = {}
    for seed in range(1, 601):
        obj = generate(code, seed)
        answer = mcq.letter_parts(obj["question"]["parts"][0]["answer"])
        assert answer is not None
        letter, a, b = answer
        for e, why in mcq.expression_wrong_answers(obj):
            parts = mcq.letter_parts(e)
            assert parts is not None, (code, seed, why)
            changed = ("letter" if parts[1] != a else "") + ("number" if parts[2] != b else "")
            shape = re.sub(rf"(?<![A-Za-z]){letter}(?![A-Za-z])", "?", re.sub(r"\d+", "#", why))
            kinds.setdefault(shape, set()).add(changed)
    mixed = {shape: sorted(k) for shape, k in kinds.items() if len(k) > 1}
    assert not mixed, (code, mixed)


# ------------------------------------------------------------------ the reader itself


def test_the_reader_and_the_story_checks_themselves():
    assert read_printed(r"\$(7p + 15)") == ("(7p + 15)", "$")
    assert read_printed(r"\left(4n + 10\right)\ \text{cm}") == ("(4n + 10)", "cm")
    assert read_printed(r"15x\ \text{cm}^{2}") == ("15x", "cm^2")
    assert is_simplified("(7p + 15)", "p") and is_simplified("4n", "n")
    assert not is_simplified("2y + 3 + y", "y")
    assert agrees("n + 5", "n", lambda n: n + 5) and not agrees("5n", "n", lambda n: n + 5)


# ------------------------------------------------------------------ Hypothesis


@st.composite
def in_terms_params(draw) -> dict:
    relation = draw(st.sampled_from(["more", "fewer", "times"]))
    return {
        "names": draw(st.lists(st.sampled_from(NAMES), min_size=2, max_size=2, unique=True)),
        "context": draw(st.sampled_from(["things", "age", "money"])),
        "thing": draw(st.sampled_from(THINGS)),
        "relation": relation,
        "letter": draw(st.sampled_from(LETTERS)),
        "d": draw(st.integers(2, 9 if relation == "times" else 20)),
    }


@st.composite
def simplify_params(draw) -> dict:
    order = draw(st.sampled_from(["LNLN", "LNNL", "NLNL", "NLLN", "LLNN"]))
    values = []
    for i, kind in enumerate(order):
        mag = draw(st.integers(1, 9 if kind == "L" else 20))
        values.append(mag if i == 0 or draw(st.booleans()) else -mag)
    letter_part = sum(v for v, k in zip(values, order, strict=True) if k == "L")
    number = sum(v for v, k in zip(values, order, strict=True) if k == "N")
    assume(letter_part >= 1 and number != 0 and any(v < 0 for v in values))
    return {"letter": draw(st.sampled_from(LETTERS)), "order": order, "values": values}


@st.composite
def story_params(draw) -> dict:
    form = draw(st.sampled_from(["prices", "consecutive", "box", "age"]))
    kinds = {
        "prices": ["more", "less", "times"],
        "consecutive": ["smallest", "largest"],
        "box": ["in", "out"],
        "age": ["father_later", "sum_later", "father_ago"],
    }[form]
    kind = draw(st.sampled_from(kinds))
    if form == "prices":
        a, b = draw(st.integers(2, 6)), draw(st.integers(2, 6))
        assume(a != b)
        c = draw(st.integers(3, 5)) if kind == "times" else draw(st.integers(1, 9))
    elif form == "consecutive":
        a, b, c = draw(st.integers(3, 5)), draw(st.sampled_from([1, 2])), 0
    elif form == "box":
        a = draw(st.integers(3, 9))
        b, c = draw(st.integers(1, a - 1)), draw(st.integers(2, 30))
    else:
        a, b, c = draw(st.integers(3, 6)), draw(st.integers(2, 15)), 0
    return {
        "form": form,
        "kind": kind,
        "letter": draw(st.sampled_from(LETTERS)),
        "items": draw(st.sampled_from(["pen_file", "pencil_ruler", "cup_plate"])),
        "thing": draw(st.sampled_from(THINGS)),
        "a": a,
        "b": b,
        "c": c,
    }


@st.composite
def figure_params(draw) -> dict:
    shape = draw(st.sampled_from(["rect_perimeter", "rect_area", "triangle_perimeter"]))
    if shape == "rect_perimeter":
        a, b, c = draw(st.integers(1, 4)), draw(st.integers(1, 12)), 1
    elif shape == "rect_area":
        a, b, c = draw(st.integers(1, 4)), draw(st.integers(1, 12)), draw(st.integers(2, 9))
    else:
        a, b, c = draw(st.integers(1, 3)), draw(st.integers(1, 9)), draw(st.integers(1, 4))
    return {"shape": shape, "letter": draw(st.sampled_from(LETTERS)), "a": a, "b": b, "c": c}


@given(params=in_terms_params())
def test_in_terms_answer_is_the_other_persons_amount(params):
    check_in_terms(build_object("algebra_in_terms", params))


@given(params=simplify_params())
def test_simplify_answer_is_worth_the_printed_expression(params):
    check_simplify(build_object("algebra_simplify", params))


@given(params=story_params())
def test_story_answer_replays_the_story(params):
    check_story(build_object("algebra_terms_story", params))


@given(params=figure_params())
def test_figure_answer_adds_or_multiplies_the_printed_sides(params):
    check_figure(build_object("algebra_terms_figure", params))


# ------------------------------------------------------------------ seed sweep


@pytest.mark.parametrize(
    ("code", "check", "variant", "variants"),
    [
        ("algebra_in_terms", check_in_terms, lambda p: (p["context"], p["relation"]), 9),
        ("algebra_simplify", check_simplify, lambda p: p["order"], 5),
        ("algebra_terms_story", check_story, lambda p: (p["form"], p["kind"]), 10),
        ("algebra_terms_figure", check_figure, lambda p: p["shape"], 3),
    ],
)
def test_seed_sweep_through_the_real_sampler(code, check, variant, variants):
    seen = set()
    for seed in SWEEP:
        obj = generate(code, seed)
        check(obj, seed)
        seen.add(variant(obj["parameters"]))
    assert len(seen) == variants, seen  # the sweep reaches every variant
