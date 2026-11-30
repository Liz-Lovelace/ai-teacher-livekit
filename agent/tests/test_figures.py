"""Figures (graphs, tables, flowcharts), the pointer, diagrams drawn by a model, and
lessons that are their notes alone."""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
from typing import Any

import pytest

from lecturer.models import drawing
from lecturer.models.drawing import DrawingModel, problems, safe_svg
from lecturer.models.providers import ModelError, Reply
from lecturer.room.board import Board, board_events
from lecturer.script import figures
from lecturer.script.figures import FigureError, parse_flowchart, parse_plot, parse_table
from lecturer.script.lesson import is_lesson, load_prep, load_segment
from lecturer.script.steps import StepError, parse_steps

# -- expressions ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "at", "value"),
    [
        ("x^2", 3, 9),
        ("x**2", 3, 9),
        ("-x^2", 3, -9),  # the minus is outside the square, as it is written
        ("2x + 1", 3, 7),
        ("2x(x - 1)", 3, 12),
        ("2^-x", 2, 0.25),
        ("2^3^2", 0, 512),
        ("3 - x", 1, 2),
        ("x - -2", 1, 3),
        ("1/2x", 4, 0.125),  # side by side stays together: one over 2x
        ("(1/2)x", 4, 2),
        ("x/2", 4, 2),
        ("6/2(1 + 2)", 0, 1),
        ("sin(pi/2)", 0, 1),
        ("2pi", 0, 2 * math.pi),
        ("e^x", 1, math.e),
        ("sqrt(x) + abs(-3)", 4, 5),
        ("ln(e) + log(100)", 0, 3),
        ("x sin(x)", 0, 0),
        ("1e3x", 2, 2000),  # a thousand x, not 1 times e times 3 times x
        ("2e-3", 0, 0.002),
        ("2e^x", 0, 2),  # but this is 2 times e to the x
        ("(x + 1)(x - 1)", 3, 8),
    ],
)
def test_an_expression_is_read_as_it_is_written(text: str, at: float, value: float) -> None:
    assert figures.read_expression(text)(at) == pytest.approx(value)


@pytest.mark.parametrize(
    "text",
    ["", "y", "sin x", "(x", "x)", "2 +", "x;1", "__import__('os')", "x.real", "a=1", "x!"],
)
def test_what_is_not_an_expression_is_refused(text: str) -> None:
    with pytest.raises(FigureError):
        figures.read_expression(text)


def test_an_expression_has_no_value_where_it_has_none() -> None:
    assert figures.read_expression("1/x")(0) is None
    assert figures.read_expression("sqrt(x)")(-1) is None
    assert figures.read_expression("ln(x)")(0) is None
    assert figures.read_expression("(-8)^(1/3)")(0) is None  # not a real number here
    assert figures.read_expression("10^x")(1000) is None  # too large to be a number


# -- graphs -----------------------------------------------------------------------------


def test_a_graph_is_worked_out_here() -> None:
    plot = parse_plot("y = x^2, y = 2x + 1 | x -3 to 3 | points (1, 1) A, (2, 4)")
    assert plot["x"] == [-3, 3]
    assert [c["label"] for c in plot["curves"]] == ["y = x^2", "y = 2x + 1"]
    first = plot["curves"][0]["points"]
    assert first[0] == [-3, 9] and first[-1] == [3, 9]
    assert plot["points"] == [{"x": 1, "y": 1, "label": "A"}, {"x": 2, "y": 4, "label": ""}]
    low, high = plot["y"]
    assert low < -5 and high > 9  # both curves fit, with a little room


def test_a_graph_breaks_where_the_curve_runs_away() -> None:
    plot = parse_plot("1/x")
    points = plot["curves"][0]["points"]
    assert None in points  # the pen is lifted at 0, not drawn from bottom to top
    assert points[0] is not None and points[-1] is not None
    low, high = plot["y"]
    assert -20 < low < 0 < high < 20  # the wild values near 0 do not flatten the rest


def test_a_graphs_ranges_can_be_given() -> None:
    plot = parse_plot("sin(x) | x 0 to 2pi | y -2 to 2")
    assert plot["x"] == [0, pytest.approx(2 * math.pi, abs=1e-3)]
    assert plot["y"] == [-2, 2]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "x | x 3 to -3",
        "x | z 1 to 2",
        "x | x 1",
        "sqrt(x) | x -5 to -1",  # no value anywhere
        "x | points none",
        "x,x,x,x,x,x,x",
        "x | x 0 to 10^12",  # too wide to draw
        "x = 3",  # a line straight up is not a value for each x
        "x | x " + "(" * 199 + " to 3",  # nested without end: refused, not a crash
        "-" * 150 + "x",
    ],
)
def test_a_graph_that_cannot_be_drawn_is_refused(text: str) -> None:
    with pytest.raises(FigureError):
        parse_plot(text)


def test_a_graph_far_from_zero_keeps_its_shape() -> None:
    plot = parse_plot("y = x + 100000 | x 0 to 1")
    ys = [p[1] for p in plot["curves"][0]["points"]]
    assert len(set(ys)) == len(ys)  # a line, not a staircase
    assert parse_plot("x | x 1000000 to 1000001")["x"] == [1000000, 1000001]
    assert parse_plot("f(x) = x^2")["curves"][0]["label"] == "f(x) = x^2"


def test_a_flat_line_still_has_a_range() -> None:
    low, high = parse_plot("3")["y"]
    assert low < 3 < high


def joined(text: str) -> list[tuple[list[float], list[float]]]:
    """The neighbouring points that a graph's first curve draws a line between."""
    points = parse_plot(text)["curves"][0]["points"]
    return [(a, b) for a, b in itertools.pairwise(points) if a and b]


@pytest.mark.parametrize(
    ("text", "poles"),
    [
        ("tan(x)", [-1.5 * math.pi, -0.5 * math.pi, 0.5 * math.pi, 1.5 * math.pi]),
        ("tan(x) | y -100 to 100", [-0.5 * math.pi, 0.5 * math.pi]),
        ("1/(x - 0.03)", [0.03]),
        ("1/(x - 0.03) | y -1000 to 1000", [0.03]),  # both samples are well inside it
        ("1/(x - 0.5147)^2 | y -1000 to 1000", [0.5147]),  # the larger jump is away from it
        ("1/(x - 0.05)^2 | y 0 to 5000", [0.05]),  # up on both sides: no change of sign
        ("1/(x - 0.03) | y -20 to 20", [0.03]),  # it leaves the graph part way there
        ("abs(x - 0.03)/(x - 0.03)", [0.03]),  # a step
    ],
)
def test_no_line_is_drawn_across_a_break_between_samples(text: str, poles: list[float]) -> None:
    lines = joined(text)
    for pole in poles:
        assert not [(a, b) for a, b in lines if a[0] < pole < b[0]], pole
        # And the curve is still drawn close up to it, on both sides.
        assert any(pole - 0.07 < b[0] < pole for _, b in lines), pole
        assert any(pole < a[0] < pole + 0.07 for a, _ in lines), pole


@pytest.mark.parametrize(
    "text",
    [
        "(x - 0.03)/sqrt((x - 0.03)^2 + 0.0000001)",  # steep, but it is joined up
        "sin(100x)",
        "1000x | y -5000 to 5000",
        "e^x",
        "abs(x - 0.03)",
        "1/((x - 0.03)^2 + 0.01) | y 0 to 110",  # a narrow peak
    ],
)
def test_a_steep_curve_is_not_broken(text: str) -> None:
    assert None not in parse_plot(text)["curves"][0]["points"]


def test_a_curve_with_many_breaks_is_still_small_to_send() -> None:
    plot = parse_plot(",".join(["tan(50x)"] * 6))
    assert len(json.dumps(plot)) < 100_000
    for curve in plot["curves"]:
        xs = [p[0] for p in curve["points"] if p]
        assert xs == sorted(xs)


@pytest.mark.parametrize(
    "text",
    [
        "1.5*10^308*sin(x)",
        "x | points (0, 10^308) A, (1, -10^308) B",
        "x | y 999999999.1 to 999999999.2",  # rounds to no height
        "x | x 999999999.1 to 999999999.2",  # and to no width
    ],
)
def test_a_graph_whose_ranges_cannot_be_sent_is_refused(text: str) -> None:
    with pytest.raises(FigureError):
        parse_plot(text)


@pytest.mark.parametrize(
    "points",
    [
        "(1, 2) A, (3 4) B, (5, 6) C",  # no comma
        "(3 4) A, (5, 6) B",
        "(1, 2) A, (3, 4, 5) B",
        "(1, 2) A, (3, 4",
        "(1, 2), ()",
    ],
)
def test_a_point_that_cannot_be_read_is_not_left_out_quietly(points: str) -> None:
    with pytest.raises(FigureError, match="points"):
        parse_plot(f"x | points {points}")


@pytest.mark.parametrize(
    ("points", "read"),
    [
        ("(1, 2) A, (3, 4)", [(1, 2, "A"), (3, 4, "")]),
        ("(1, 2) A (3, 4) B", [(1, 2, "A"), (3, 4, "B")]),  # no comma between them
        ("(1, 2); (3, 4) B", [(1, 2, ""), (3, 4, "B")]),
        ("(1, 2) A (the top), (3, 4) B", [(1, 2, "A"), (3, 4, "B")]),
        ("(sqrt(4), 2(1 + 1)) A, (3, 4)", [(2, 4, "A"), (3, 4, "")]),
    ],
)
def test_points_are_read(points: str, read: list[tuple[float, float, str]]) -> None:
    marked = parse_plot(f"x | points {points}")["points"]
    assert [(p["x"], p["y"], p["label"]) for p in marked] == read


# -- tables and flowcharts --------------------------------------------------------------


def test_a_table_is_rows_of_cells() -> None:
    table = parse_table("x | 1 | 2 / half | 1/2 | 1 / short")
    assert table == {"rows": [["x", "1", "2"], ["half", "1/2", "1"], ["short", "", ""]]}
    for bad in ("only one row | 2", "a / b", " | / | "):
        with pytest.raises(FigureError):
            parse_table(bad)


@pytest.mark.parametrize(
    ("text", "rows"),
    [
        (
            "item | price / pen | $2 / book | 10",
            [["item", "price"], ["pen", "$2"], ["book", "10"]],
        ),
        (
            "item | price / pen | $2 / book | $10",
            [["item", "price"], ["pen", "$2"], ["book", "$10"]],
        ),
        ("item|was|now / pen|$2|$1.50", [["item", "was", "now"], ["pen", "$2", "$1.50"]]),
        ("a | $ / b | $", [["a", "$"], ["b", "$"]]),  # a unit on its own
        # Prices beside maths, either way round.
        ("price | f / $2 | $x / y$", [["price", "f"], ["$2", "$x / y$"]]),
        ("f | price / $|x|$ | $2", [["f", "price"], ["$|x|$", "$2"]]),
        ("a|b / $2|$x$", [["a", "b"], ["$2", "$x$"]]),
        # Maths keeps its own bars and slashes.
        ("f | g / $|x|$ | $a / b$", [["f", "g"], ["$|x|$", "$a / b$"]]),
        ("f | g / $1 / 2$ | $ |x| + 1 $", [["f", "g"], ["$1 / 2$", "$ |x| + 1 $"]]),
        ("f | g / $ a / b $ | 1", [["f", "g"], ["$ a / b $", "1"]]),
        ("a | b / speed $v = d / t$ here | 1", [["a", "b"], ["speed $v = d / t$ here", "1"]]),
        # A dollar can always be written as \$, and in maths that is left to the maths.
        (r"a | b / \$5 | US\$ / c | d", [["a", "b"], ["$5", "US$"], ["c", "d"]]),
        (r"a | b / $\$5 / x$ | 1", [["a", "b"], [r"$\$5 / x$", "1"]]),
        (r"a | b / c\|d", [["a", "b"], ["c\\", "d"]]),  # only a dollar is written so
    ],
)
def test_prices_and_maths_in_a_table(text: str, rows: list[list[str]]) -> None:
    assert parse_table(text)["rows"] == rows


def test_a_flowchart_is_boxes_and_arrows_only() -> None:
    assert parse_flowchart("A --> B --> C") == "graph LR\nA --> B --> C"
    assert parse_flowchart("TD; A[Charge] --> B{Ready?}; B -->|yes| C").startswith("graph TD\n")
    for bad in (
        "no arrows here",
        "A --> B; click A call f()",
        "A --> B; style A fill:#f00",
        "A[<img src=x>] --> B",
        "A --> B; subgraph S",
        'A --> B; B@{ img: "https://x.example/p.png", label: "x" }',  # would fetch
        "A --> B; %%{init: {'themeCSS': 'svg{background:url(https://x.example)}'}}%%",
        "A --> B:::big",
        "A[see https://x.example] --> B",
        "Capacitor --> end",  # a word the chart language keeps for itself
    ):
        with pytest.raises(FigureError):
            parse_flowchart(bad)


# -- steps and the board ----------------------------------------------------------------

SCRIPT = """title: T
plot g: y = x^2
table t: a | b / 1 | 2
flowchart f: A --> B
draw d: a coil cut through, with a slug to its left
point: g
point: t
erase: t
point: off
"""


def test_figures_are_steps_like_any_other() -> None:
    steps = parse_steps(SCRIPT)
    assert [s.verb for s in steps] == [
        "title", "plot", "table", "flowchart", "draw", "point", "point", "erase", "point",
    ]  # fmt: skip
    assert steps[1].figure and steps[1].figure["curves"]
    assert steps[3].figure == {"chart": "graph LR\nA --> B"}
    for bad in ("plot: sin x", "table: one row", "point: nothing", "point g: g"):
        with pytest.raises(StepError):
            parse_steps(f"title: T\nnote g: a line\n{bad}\n")
    # The live writer's bad line is skipped, not fatal.
    assert parse_steps("title: T\nplot: sin x\nnote: still here\n", strict=False)[-1].verb == "note"


def test_the_board_keeps_figures_and_the_pointer() -> None:
    board = Board()
    seen: list[str] = []
    for step in parse_steps(SCRIPT):
        for ev in board_events(step, None, "test"):
            board.apply(ev)
        seen.append(board.pointer)
    assert seen == ["", "", "", "", "", "g", "t", "", ""]  # erasing the line takes it away
    kinds = {ln.id: ln.kind for ln in board.lines}
    assert kinds == {"_title": "title", "g": "plot", "f": "flowchart", "d": "image"}
    graph = next(ln for ln in board.lines if ln.id == "g")
    assert graph.describe() == "a graph of y = x^2"
    # Someone who joins late is sent the same board.
    again = Board.from_snapshot(board.snapshot())
    assert again.snapshot() == board.snapshot()
    assert next(ln for ln in again.lines if ln.id == "g").figure == graph.figure


def test_the_pointer_is_for_the_page_showing() -> None:
    board = Board()
    script = "title: One\nnote a: first\npoint: a\ntitle: Two\nnote b: second\npage: One\n"
    pointers = []
    for step in parse_steps(script):
        for ev in board_events(step, None, "test"):
            board.apply(ev)
        pointers.append(board.pointer)
    assert pointers == ["", "", "a", "", "", ""]
    board.apply({"type": "board.point", "id": "nothing-here"})
    assert board.pointer == ""
    board.apply({"type": "board.point", "id": "a", "part": "x"})
    assert board.pointer == "a.x"


# -- diagrams drawn by a model ----------------------------------------------------------

GOOD = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360">'
    '<rect width="640" height="360" fill="#f7f5ef"/>'
    '<line x1="40" y1="180" x2="600" y2="180" stroke="#2b2b2b" stroke-width="3"/>'
    '<text x="320" y="60" font-size="16" text-anchor="middle">a label</text></svg>'
)


def test_only_plain_shapes_are_kept() -> None:
    nasty = GOOD.replace(
        "</svg>",
        '<script>alert(1)</script><a href="http://x.example"><rect width="9" height="9"/></a>'
        '<image href="http://x.example/a.png"/><foreignObject><p>hi</p></foreignObject>'
        '<rect width="5" height="5" onclick="x()" style="fill:url(http://x.example)" '
        'fill="url(http://x.example)" stroke="url(#arrow)" marker-end="url(#arrow)"/>'
        '<use href="#a"/><animate attributeName="x"/></svg>',
    )
    safe = safe_svg("Here it is:\n```svg\n" + nasty + "\n```\nI hope that helps.").decode()
    for gone in ("script", "<a ", "href", "image", "foreignObject", "onclick", "style", "http://x",
                 "use", "animate"):  # fmt: skip
        assert gone not in safe.replace("http://www.w3.org/2000/svg", ""), gone
    assert 'marker-end="url(#arrow)"' in safe  # a marker of its own is allowed
    assert 'stroke="url(' not in safe
    assert "a label" in safe


@pytest.mark.parametrize(
    "text",
    [
        "I cannot draw that.",
        "<svg><rect/>",  # not closed
        '<svg xmlns="http://www.w3.org/2000/svg"></svg>',  # nothing in it
        '<svg xmlns="http://www.w3.org/2000/svg"><!ENTITY a "b"><rect/><rect/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg">' + "<rect/>" * 500 + "</svg>",
        '<svg xmlns="http://www.w3.org/2000/svg">' + "<rect/>" * 3 + " " * 70_000 + "</svg>",
    ],
)
def test_what_is_not_a_diagram_is_refused(text: str) -> None:
    with pytest.raises(ModelError):
        safe_svg(text)


def test_the_check_finds_labels_in_the_wrong_place() -> None:
    assert problems(safe_svg(GOOD)) == []
    bad = GOOD.replace(
        "</svg>",
        '<text x="600" y="100" font-size="16">this one runs off the edge</text>'
        '<text x="300" y="62" font-size="16">a label on it</text>'
        '<g transform="rotate(90)"><text x="9000" y="0">turned: not checked</text></g></svg>',
    )
    found = problems(safe_svg(bad))
    assert len(found) == 2
    assert "runs off the edge" in found[0] and "this one" in found[0]
    assert "on top of each other" in found[1]


class Drawer:
    """A pretend chat model that answers with what it is given, in turn."""

    name = "pretend:drawer"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.asked: list[list[dict[str, Any]]] = []

    async def complete(self, system: str, messages: Any, **_: Any) -> Reply:
        self.asked.append([dict(m) for m in messages])
        if not self.replies:
            raise ModelError("nothing left to say")
        return Reply(self.replies.pop(0))


OVERLAP = GOOD.replace("</svg>", '<text x="320" y="62" text-anchor="middle">on top</text></svg>')


async def test_the_model_is_told_what_the_check_found_and_corrects_it() -> None:
    model = Drawer(OVERLAP, GOOD)
    data, ending = await DrawingModel(model, look=False).make("a line with a label")  # type: ignore[arg-type]
    assert ending == "svg" and data == safe_svg(GOOD)
    told = model.asked[1][-1]["content"]
    assert "on top of each other" in told


async def test_a_good_diagram_is_not_drawn_twice_without_a_way_to_look() -> None:
    model = Drawer(GOOD, "should not be asked")
    await DrawingModel(model, look=False).make("a line")  # type: ignore[arg-type]
    assert len(model.asked) == 1


async def test_the_model_is_shown_its_diagram_and_may_keep_it() -> None:
    if drawing.render(safe_svg(GOOD)) is None:
        pytest.skip("no renderer here (uv sync --extra draw)")
    model = Drawer(GOOD, "OK")
    data, _ = await DrawingModel(model, look=True).make("a line")  # type: ignore[arg-type]
    assert data == safe_svg(GOOD)
    shown = model.asked[1][-1]["content"]
    assert shown[0]["type"] == "image_url" and shown[0]["image_url"]["url"].startswith(
        "data:image/png"
    )
    assert "how your diagram looks" in shown[1]["text"]


async def test_a_first_answer_that_is_not_a_diagram_gets_another_try() -> None:
    model = Drawer("Sorry, here you go", GOOD)
    data, _ = await DrawingModel(model, look=False).make("a line")  # type: ignore[arg-type]
    assert data == safe_svg(GOOD)
    with pytest.raises(ModelError):
        await DrawingModel(Drawer("no", "still no", "no"), look=False).make("a line")  # type: ignore[arg-type]


async def test_content_in_other_words_is_still_content() -> None:
    if drawing.render(safe_svg(GOOD)) is None:
        pytest.skip("no renderer here (uv sync --extra draw)")
    for reply in ("OK, it looks right.", "ok", "**OK**"):
        model = Drawer(GOOD, reply, "should not be asked")
        data, _ = await DrawingModel(model, look=True).make("a line")  # type: ignore[arg-type]
        assert data == safe_svg(GOOD) and len(model.asked) == 2


def test_a_label_placed_by_percent_is_not_called_off_the_edge() -> None:
    centred = GOOD.replace(
        "</svg>", '<text x="50%" y="30" text-anchor="middle">a centred title</text></svg>'
    )
    assert problems(safe_svg(centred)) == []


async def test_a_bad_correction_does_not_lose_a_good_diagram() -> None:
    model = Drawer(OVERLAP, "<svg>broken", "nor this")
    data, _ = await DrawingModel(model, look=False).make("a line")  # type: ignore[arg-type]
    assert data == safe_svg(OVERLAP)


# -- a lesson that is its notes alone ---------------------------------------------------

NOTES = """---
id: coil
course: physics
title: How a coil pulls
minutes: 12
part: 1 | The pull | must | 5
part: 2 | The centre | must | 7
---
# How a coil pulls: teaching notes

Teach it from here. The picture is `coil.svg`.
"""


def test_notes_with_a_header_are_a_lesson(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CH_LESSONS_DIR", str(tmp_path))
    (tmp_path / "physics").mkdir()
    (tmp_path / "physics" / "coil.notes.md").write_text(NOTES, encoding="utf-8")
    (tmp_path / "physics" / "plain.notes.md").write_text("# Notes for a script\n", encoding="utf-8")
    assert is_lesson("physics/coil") and not is_lesson("physics/plain")
    # A mark an editor put first in the file does not hide the header, and a header
    # that is never closed is not one (the web app has the same two rules).
    (tmp_path / "physics" / "marked.notes.md").write_text("\ufeff" + NOTES, encoding="utf-8")
    (tmp_path / "physics" / "open.notes.md").write_text("---\ntitle: T\n", encoding="utf-8")
    assert is_lesson("physics/marked") and load_segment("physics/marked").title
    assert not is_lesson("physics/open")
    assert not is_lesson("physics/nothing")

    segment = load_segment("physics/coil")
    assert (segment.title, segment.minutes, segment.steps) == ("How a coil pulls", 12, [])
    assert [(p.id, p.title, p.minutes) for p in segment.parts] == [
        ("1", "The pull", 5),
        ("2", "The centre", 7),
    ]
    prep = load_prep("physics/coil")
    assert prep.script == ""
    assert prep.notes.startswith("# How a coil pulls")  # the header is not shown twice
    assert "part: 1" not in prep.notes

    # With no part lines, the whole lesson is one part.
    bare = NOTES.replace("part: 1 | The pull | must | 5\npart: 2 | The centre | must | 7\n", "")
    (tmp_path / "physics" / "bare.notes.md").write_text(bare, encoding="utf-8")
    assert [(p.id, p.minutes) for p in load_segment("physics/bare").parts] == [("all", 12)]


def test_a_script_beside_the_notes_is_still_the_lesson(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CH_LESSONS_DIR", str(tmp_path))
    (tmp_path / "physics").mkdir()
    (tmp_path / "physics" / "coil.notes.md").write_text(NOTES, encoding="utf-8")
    (tmp_path / "physics" / "coil.seg").write_text(
        "---\nid: coil\ncourse: physics\ntitle: From the script\n---\nsay: Hello.\n",
        encoding="utf-8",
    )
    assert load_segment("physics/coil").title == "From the script"
    # Notes beside a script are shown whole: what they begin with is theirs.
    assert load_prep("physics/coil").notes.startswith("---")


def test_the_check_reads_a_lesson_of_notes_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lecturer.check import check

    monkeypatch.setenv("CH_LESSONS_DIR", str(tmp_path))
    (tmp_path / "physics").mkdir()
    (tmp_path / "physics" / "coil.notes.md").write_text(NOTES, encoding="utf-8")
    found = check("physics/coil")
    assert ("problem", "the picture physics/coil.svg is not there") in found
    (tmp_path / "physics" / "coil.svg").write_text("<svg/>", encoding="utf-8")
    found = check("physics/coil")
    assert not [text for kind, text in found if kind == "problem"]
    assert any("taught live only" in text for _, text in found)
    assert check("physics/nothing")[0][0] == "problem"


def test_an_id_in_square_brackets_is_read() -> None:
    """The format is described with `write [id]: ...`, and a live writer wrote exactly
    that, brackets and all. Every such line was dropped, so a class had an empty board."""
    steps = parse_steps(
        "title: T\nwrite [one]: x^2\nnote [two]: plain\nimage [coil]: coil.svg\n"
        "plot [g]: x^2\nmark: box one\npoint: g\nwrite three @work: y\nwrite: no id\n"
    )
    assert [(s.verb, s.id) for s in steps[1:5]] == [
        ("write", "one"),
        ("note", "two"),
        ("image", "coil"),
        ("plot", "g"),
    ]
    assert steps[7].area == "work" and steps[8].id.startswith("_")


# -- slides the lecturer adds to ------------------------------------------------------------


def test_a_slide_can_be_made_and_added_to() -> None:
    from lecturer.room.stage import Stage, stage_events

    script = (
        "slide: new What a coilgun is\n"
        "note p1 @slide: - a coil of wire\n"
        "note p2 @slide: - a short, large current\n"
        "write e @slide: E = \\tfrac{1}{2} C V^2\n"
        "plot g @slide: x^2 | x 0 to 3\n"
        "mark: box p1\n"
        "erase: p2\n"
        "slide: new A second one\n"
        "slide: back\n"
    )
    steps = parse_steps(script)
    assert [s.verb for s in steps] == [
        "newslide", "note", "note", "write", "plot", "mark", "erase", "newslide", "slide",
    ]  # fmt: skip
    assert all(s.on == "slide" for s in steps[1:7])
    stage = Stage()
    for step in steps:
        for ev in stage_events(step, stage, None, "test"):
            stage.apply(ev)
    assert stage.deck is not None and stage.deck["id"] == "live"
    assert [s["title"] for s in stage.deck["slides"]] == ["What a coilgun is", "A second one"]
    assert stage.slide == 1
    assert [(ln["id"], ln["area"], ln["kind"]) for ln in stage.ink[1]] == [
        ("p1", "slide", "text"),
        ("e", "slide", "math"),
        ("g", "slide", "plot"),
    ]
    assert stage.ink[1][0]["marks"] == {"": "box"} and stage.ink[1][2]["figure"]["curves"]
    # Someone who joins late is sent the same slides.
    assert Stage.from_snapshot(stage.snapshot()).snapshot() == stage.snapshot()
    # An id that was erased can no longer be marked, and a slide needs a title.
    for bad in ("erase: p2", "slide: new", "slide: new " + "x" * 200):
        with pytest.raises(StepError):
            parse_steps(script + bad + "\n")


def test_adding_a_slide_does_not_change_the_deck_other_classes_load() -> None:
    from lecturer.room.stage import Stage

    prepared = {"id": "d", "title": "", "slides": [{"title": "One", "items": [], "areas": {}}]}
    first, second = Stage(), Stage()
    for stage in (first, second):
        stage.apply({"type": "slides.load", "deck": prepared})
    first.apply({"type": "slides.add", "slide": {"title": "Made in the first class"}})
    assert len(prepared["slides"]) == 1 and second.slide_count() == 1
    assert first.slide_count() == 2 and first.slide == 2


def test_a_copy_of_the_stage_does_not_write_on_the_stage() -> None:
    """The steps of the next sentence are worked out on a copy of the stage, before the
    sentence is said. The copy shared its lists with the stage, so what was written on
    a slide was on the real one early: someone who joined in that moment was sent it
    before the class had seen it, and then saw it twice."""
    from lecturer.room.stage import Stage

    stage = Stage()
    stage.apply({"type": "slides.add", "slide": {"title": "T"}})
    stage.apply(
        {"type": "slides.write", "id": "a", "kind": "text", "content": "x", "area": "slide"}
    )
    before = stage.snapshot()
    ahead = Stage.from_snapshot(stage.snapshot())
    ahead.apply(
        {"type": "slides.write", "id": "b", "kind": "text", "content": "y", "area": "slide"}
    )
    ahead.apply({"type": "slides.mark", "style": "box", "id": "a"})
    ahead.apply({"type": "slides.mark", "style": "box", "name": "work"})
    ahead.apply({"type": "slides.erase", "id": "a"})
    assert stage.snapshot() == before
    assert [ln["id"] for ln in stage.ink[1]] == ["a"] and stage.ink[1][0]["marks"] == {}


def test_the_word_end_is_fine_in_a_label_and_an_arrow_may_go_both_ways() -> None:
    assert "B[The end of it]" in parse_flowchart("A[Start] --> B[The end of it]")
    assert "|end|" in parse_flowchart("A -->|end| B")
    assert parse_flowchart("A <--> B") == "graph LR\nA <--> B"
    for bad in ("A --> end", "end --> A", "A --> end[Stop]", "A[<b>x</b>] --> B"):
        with pytest.raises(FigureError):
            parse_flowchart(bad)


def test_a_bar_or_a_slash_inside_maths_does_not_split_a_table() -> None:
    assert parse_table("x | $|x|$ / $a / b$ | 1")["rows"] == [["x", "$|x|$"], ["$a / b$", "1"]]
