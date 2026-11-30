"""Figures: graphs and tables, drawn exactly.

A picture from an image model cannot be trusted to show the right curve. A figure is
data: the lecturer works out what is to be drawn, here, and each browser draws it
(`web/lib/classroom/Figure.tsx`). So a graph is as exact as an equation, and someone
who joins late is sent it like any other line.

A graph:

    plot [id]: y = x^2, y = 2x + 1
    plot [id]: sin(x) | x 0 to 2pi | y -1.5 to 1.5
    plot [id]: x^2 | x -3 to 3 | points (1, 1) A, (2, 4) B

One or more expressions in x, with commas between them, then optional parts after
`|`: the range of x (-5 to 5 if it is not given), the range of y (worked out from the
curves if it is not given), and points to mark, each with an optional short label.

In an expression: numbers, x, + - * / ^, brackets, pi and e, and sin, cos, tan, sqrt,
abs, ln, log (base 10) and exp. Multiplying can be left out as it is in writing:
2x, 3(x + 1), 2pi, x(x - 1). Things written side by side stay together, so 1/2x is
one over 2x; for a half of x, write x/2 or (1/2)x. Nothing here is run as code: an expression is read by the
small reader below, and anything it does not know is refused.

A table:

    table [id]: x | 1 | 2 | 3 / x squared | 1 | 4 | 9

Rows have ` / ` between them (with the spaces, so that 1/2 can be a cell) and cells
`|`. The first row is the heading. A cell written between dollar signs ($x^2$) is
drawn as maths, and a | or a / inside maths does not end the cell. A price ($2) is
only text. Where a dollar sign could be taken for maths, it can be written as \\$.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

SAMPLES = 160  # steps along each curve
LOOKS = 8  # how many pieces the gap between two samples is first looked at in
HALVINGS = 48  # how closely a jump in one of them is then looked into
EXTRA_POINTS = 5  # how many of the points found on the way to a break are drawn
DETAILED_BREAKS = 20  # breaks in a curve drawn close up to; any more are only breaks
MAX_CURVES, MAX_POINTS = 6, 12
MAX_ROWS, MAX_COLUMNS, MAX_CELL = 12, 8, 80
FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sqrt": math.sqrt,
    "abs": abs,
    "ln": math.log,
    "log": math.log10,
    "exp": math.exp,
}
MINUS, DOT = "\u2212", "\u00b7"  # the minus sign and the dot that typesetting uses
CONSTANTS = {"pi": math.pi, "e": math.e}

# A number may be written as 2e-3: only with digits after the e, so 2e^x is still 2 e^x.
_TOKEN = re.compile(r"\s*(?:((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|([A-Za-z]+)|(.))")
Node = tuple[Any, ...]


class FigureError(ValueError):
    pass


def _tokens(text: str) -> list[tuple[str, str]]:
    """The pieces of an expression, as (kind, text): num, name or op."""
    out: list[tuple[str, str]] = []
    for number, name, other in _TOKEN.findall(
        text.replace(MINUS, "-").replace(DOT, "*").replace("**", "^")
    ):
        if number:
            out.append(("num", number))
        elif name:
            out.extend(_names(name.lower()))
        elif other.strip():
            if other not in "+-*/^()":
                raise FigureError(f"{other!r} cannot be used in an expression")
            out.append(("op", other))
    return out


def _names(word: str) -> list[tuple[str, str]]:
    """A run of letters as names: `sin`, `pi`, `x`, or several run together (`xsin`)."""
    known = sorted([*FUNCTIONS, *CONSTANTS, "x"], key=len, reverse=True)
    out: list[tuple[str, str]] = []
    while word:
        found = next((name for name in known if word.startswith(name)), None)
        if found is None:
            raise FigureError(f"{word!r} is not something that can be drawn: use x")
        out.append(("name", found))
        word = word[len(found) :]
    return out


class _Reader:
    """Reads an expression into a tree. Powers bind tightest, then a minus sign, then
    things written side by side (2x), then a written * or /, then adding."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._tokens = _tokens(text)
        self._at = 0
        if not self._tokens:
            raise FigureError("there is nothing to draw")
        if len(self._tokens) > 200 or len(text) > 240:
            raise FigureError("the expression is too long")
        depth = most = 0
        for token in self._tokens:
            depth += {("op", "("): 1, ("op", ")"): -1}.get(token, 0)
            most = max(most, depth)
        if most > 20 or sum(1 for t in self._tokens if t in (("op", "^"), ("op", "-"))) > 60:
            raise FigureError("the expression is nested too deeply")

    def read(self) -> Node:
        try:
            tree = self._sum()
        except RecursionError:
            raise FigureError("the expression is nested too deeply") from None
        if self._at < len(self._tokens):
            raise FigureError(f"could not read {self._text.strip()!r}")
        return tree

    def _peek(self) -> tuple[str, str]:
        return self._tokens[self._at] if self._at < len(self._tokens) else ("end", "")

    def _take(self) -> tuple[str, str]:
        token = self._peek()
        self._at += 1
        return token

    def _sum(self) -> Node:
        left = self._product()
        while self._peek() in (("op", "+"), ("op", "-")):
            left = (self._take()[1], left, self._product())
        return left

    def _product(self) -> Node:
        left = self._beside()
        while self._peek() in (("op", "*"), ("op", "/")):
            left = (self._take()[1], left, self._beside())
        return left

    def _beside(self) -> Node:
        """Things written side by side are multiplied, and held together more tightly
        than a written * or /: 1/2x is one over 2x, as it is read on a board."""
        left = self._signed()
        while True:
            kind, text = self._peek()
            if kind in ("num", "name") or (kind, text) == ("op", "("):
                left = ("*", left, self._power())  # 2x, 3(x + 1), x sin(x)
            else:
                return left

    def _signed(self) -> Node:
        if self._peek() == ("op", "-"):
            self._take()
            return ("neg", self._signed())
        if self._peek() == ("op", "+"):
            self._take()
            return self._signed()
        return self._power()

    def _power(self) -> Node:
        base = self._atom()
        if self._peek() == ("op", "^"):
            self._take()
            return ("^", base, self._signed())  # 2^-x, and 2^3^2 as 2^(3^2)
        return base

    def _atom(self) -> Node:
        kind, text = self._take()
        if kind == "num":
            return ("num", float(text))
        if kind == "name":
            if text == "x":
                return ("x",)
            if text in CONSTANTS:
                return ("num", CONSTANTS[text])
            if self._peek() != ("op", "("):
                raise FigureError(f"{text} needs brackets: {text}(x)")
            return ("call", text, self._atom())
        if (kind, text) == ("op", "("):
            inside = self._sum()
            if self._take() != ("op", ")"):
                raise FigureError("a bracket is not closed")
            return inside
        raise FigureError(f"could not read {self._text.strip()!r}")


def _value(tree: Node, x: float) -> float:
    """The expression's value at x. Raises (ValueError, ZeroDivisionError,
    OverflowError) where it has none."""
    kind = tree[0]
    if kind == "num":
        return float(tree[1])
    if kind == "x":
        return x
    if kind == "neg":
        return -_value(tree[1], x)
    if kind == "call":
        return float(FUNCTIONS[tree[1]](_value(tree[2], x)))
    a, b = _value(tree[1], x), _value(tree[2], x)
    if kind == "+":
        return a + b
    if kind == "-":
        return a - b
    if kind == "*":
        return a * b
    if kind == "/":
        return a / b
    result = a**b
    if isinstance(result, complex):  # a negative number to a fractional power
        raise ValueError("no real value")
    return float(result)


def read_expression(text: str) -> Callable[[float], float | None]:
    """An expression in x, as a function. It gives None where it has no value."""
    tree = _Reader(text).read()

    def f(x: float) -> float | None:
        try:
            y = _value(tree, x)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
        return y if math.isfinite(y) else None

    return f


def read_number(text: str) -> float:
    """A number that may be written as an expression with no x: `2pi`, `-1/2`."""
    tree = _Reader(text).read()
    try:
        value = _value(tree, math.nan)
    except (ValueError, ZeroDivisionError, OverflowError):
        raise FigureError(f"{text.strip()!r} is not a number") from None
    if not math.isfinite(value):
        raise FigureError(f"{text.strip()!r} is not a number")
    return value


def _range(text: str, what: str) -> tuple[float, float]:
    low, to, high = text.partition(" to ")
    if not to:
        raise FigureError(f"a range is written as `{what} -3 to 3`")
    a, b = read_number(low), read_number(high)
    if not a < b:
        raise FigureError(f"the range of {what} must go from a smaller number to a larger one")
    if b - a > 1e9 or max(abs(a), abs(b)) > 1e9:
        raise FigureError(f"the range of {what} is too large to draw")
    return a, b


def _round(value: float) -> float:
    """Short enough to send, and far finer than a screen can show, even for a
    graph a long way from zero."""
    return float(f"{value:.9g}")


def _up_to(
    f: Callable[[float], float | None],
    point: tuple[float, float],
    off: float,
    on_graph: Callable[[float], bool],
) -> list[tuple[float, float]]:
    """Points from one on the graph towards an x where the curve is off it, as far as
    the curve stays on the graph."""
    out = []
    for _ in range(EXTRA_POINTS):
        x = (point[0] + off) / 2
        y = f(x)
        if y is not None and on_graph(y):
            point = (x, y)
            out.append(point)
        else:
            off = x
    return out


def _look_between(
    f: Callable[[float], float | None],
    a: tuple[float, float],
    b: tuple[float, float],
    visible: float,
    on_graph: Callable[[float], bool],
) -> list[tuple[float, float] | None]:
    """What to draw between two samples next to each other: nothing (a plain line), or,
    if the curve breaks between them, points on each side with a None where it breaks.

    Two samples cannot tell a steep curve from an asymptote. So the gap is looked at
    in a few pieces, and the one with the largest jump is divided again and again,
    keeping the side with the larger jump. On a curve that is joined up, the jump
    shrinks to nothing. At a break, it does not.
    """
    # All the pieces first: where a curve goes up on both sides of an asymptote, the
    # larger jump of only two can be on the side away from it.
    inside = [a[0] + (b[0] - a[0]) * n / LOOKS for n in range(1, LOOKS)]
    seen = [a, *((x, y) for x in inside if (y := f(x)) is not None), b]
    off = [n for n, (_, y) in enumerate(seen) if not on_graph(y)]
    if off:
        # It leaves the graph between them: draw each side as far as it goes.
        before, after = seen[1 : off[0]], seen[off[-1] + 1 : -1]
        left_side = _up_to(f, seen[off[0] - 1], seen[off[0]][0], on_graph)
        right_side = _up_to(f, seen[off[-1] + 1], seen[off[-1]][0], on_graph)
        return [*before, *left_side, None, *right_side[::-1], *after]
    at = max(range(len(seen) - 1), key=lambda n: abs(seen[n + 1][1] - seen[n][1]))
    before, after = seen[1 : at + 1], seen[at + 1 : -1]
    a, b = seen[at], seen[at + 1]
    if abs(b[1] - a[1]) <= visible:
        return []
    for n in range(HALVINGS):
        # Not quite half way, where a curve is likeliest to have no value at one point.
        # If it has none here either, look a little further along.
        for part in (0.4871, 0.5239):
            x = a[0] + (b[0] - a[0]) * part
            y = f(x)
            if y is not None:
                break
        if y is None:
            break  # it has no value between them
        if not a[0] < x < b[0]:
            break  # as close as numbers go
        if not on_graph(y):
            # It leaves the graph between them: draw each side as far as it goes.
            before += _up_to(f, a, x, on_graph)
            after = _up_to(f, b, x, on_graph)[::-1] + after
            break
        left, right = abs(y - a[1]), abs(b[1] - y)
        if max(left, right) <= visible:
            return []
        if left > right:
            b = (x, y)
            if n < EXTRA_POINTS:
                after.insert(0, b)
        else:
            a = (x, y)
            if n < EXTRA_POINTS:
                before.append(a)
    return [*before, None, *after]


# A point's two numbers may have brackets of their own, as in (sqrt(2), 1).
_NUMBER = r"((?:[^,()]|\([^()]*\))+)"
_POINT = re.compile(rf"\({_NUMBER},{_NUMBER}\)([^,()]*)")
# What is left where a point should be, at the start or after a comma, once the points
# that could be read are taken out. (A bracket elsewhere is in a label: `A (the top)`.)
_NOT_A_POINT = re.compile(r"(?:^|[,;])\s*\(")


def _split_curves(text: str) -> list[str]:
    """Split at the commas that are not inside brackets."""
    pieces, depth, piece = [], 0, ""
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            pieces.append(piece)
            piece = ""
        else:
            piece += char
    return [p.strip() for p in [*pieces, piece] if p.strip()]


def parse_plot(text: str) -> dict[str, Any]:
    """What a `plot` line draws, as data for the browser:

    {"x": [low, high], "y": [low, high],
     "curves": [{"label": "y = x^2", "points": [[x, y] | None, ...]}],
     "points": [{"x": 1, "y": 1, "label": "A"}]}

    A None in a curve is a break in it: a place where it has no value, or runs off the
    graph (as 1/x does at 0).
    """
    sections = [s.strip() for s in text.split("|")]
    written = _split_curves(sections[0])
    if not written:
        raise FigureError("plot needs something to draw, such as `plot: y = x^2`")
    if len(written) > MAX_CURVES:
        raise FigureError(f"a graph can have {MAX_CURVES} curves at most")
    x_range, y_range = (-5.0, 5.0), None
    marked: list[dict[str, Any]] = []
    for section in sections[1:]:
        word, _, rest = section.partition(" ")
        word = word.lower()
        if word == "x":
            x_range = _range(rest, "x")
        elif word == "y":
            y_range = _range(rest, "y")
        elif word in ("point", "points"):
            found = _POINT.findall(rest)
            unread = _NOT_A_POINT.search(_POINT.sub(".", rest))
            if not found or unread or len(found) > MAX_POINTS:
                raise FigureError(
                    "points are written as `points (1, 2) A, (3, 4) B`, "
                    f"and there can be {MAX_POINTS} at most"
                )
            for x_text, y_text, label in found:
                marked.append(
                    {
                        "x": _round(read_number(x_text)),
                        "y": _round(read_number(y_text)),
                        "label": label.strip(" ;")[:24],
                    }
                )
        else:
            raise FigureError("after `|` a graph takes `x a to b`, `y a to b` or `points ...`")

    low, high = x_range
    curves: list[tuple[str, Callable[[float], float | None], list[float | None]]] = []
    for expression in written:
        if len(expression) > 120:
            raise FigureError("an expression is too long")
        # `y = x^2` and `f(x) = x^2` are drawn as x^2, and labelled as written.
        head, equals, body = expression.rpartition("=")
        if equals and not re.fullmatch(r"\s*(?:y|[a-zA-Z]\s*\(\s*x\s*\))\s*", head):
            # `x = 3` is a line straight up, which is not a value for each x.
            raise FigureError(f"{expression!r}: write it as `y = ...`, an expression in x")
        f = read_expression(body if equals else expression)
        ys = [f(low + (high - low) * i / SAMPLES) for i in range(SAMPLES + 1)]
        if all(y is None for y in ys):
            raise FigureError(f"{expression!r} has no value anywhere in that range of x")
        curves.append((expression, f, ys))
        del head

    if y_range is None:
        y_range = _fit([y for _, _, ys in curves for y in ys if y is not None], marked)
    bottom, top = y_range
    reach = top - bottom
    # As the browser will have them: rounding can leave a range with no size.
    for start, end in ((_round(low), _round(high)), (_round(bottom), _round(top))):
        if not (start < end and math.isfinite(end - start)):
            raise FigureError("the graph's range is too large, or too narrow, to draw")

    def on_graph(y: float) -> bool:
        return bottom - 3 * reach <= y <= top + 3 * reach

    drawn = []
    for label, f, ys in curves:
        points: list[list[float] | None] = []

        def add(point: tuple[float, float] | None, points: Any = points) -> bool:
            # Far off the graph is a break, so that an asymptote is not drawn as a
            # line from the top of the graph to the bottom.
            if point is None or not on_graph(point[1]):
                if points and points[-1] is not None:
                    points.append(None)
                return False
            points.append([_round(point[0]), _round(point[1])])
            return True

        breaks = 0
        last: tuple[float, float] | None = None  # the sample before, if it was drawn
        for i, y in enumerate(ys):
            here = None if y is None else (low + (high - low) * i / SAMPLES, y)
            # An asymptote can also fall between two samples that are both on the graph.
            if last and here and on_graph(here[1]):
                between = _look_between(f, last, here, reach / 100, on_graph)
                breaks += bool(between)
                for point in between if breaks <= DETAILED_BREAKS else between and [None]:
                    add(point)
            last = here if add(here) else None
        while points and points[-1] is None:
            points.pop()
        drawn.append({"label": label, "points": points})
    return {
        "x": [_round(low), _round(high)],
        "y": [_round(bottom), _round(top)],
        "curves": drawn,
        "points": marked,
    }


def _fit(values: list[float], marked: list[dict[str, Any]]) -> tuple[float, float]:
    """A range of y that shows the curves. A few wild values (near an asymptote) are
    left out of it, so that they do not flatten everything else."""
    ordered = sorted(values)
    cut = len(ordered) // 50  # the lowest and highest 2 percent
    kept = ordered[cut : len(ordered) - cut] if len(ordered) > 20 else ordered
    low, high = kept[0], kept[-1]
    if high - low > 1e-9 and (ordered[-1] - ordered[0]) < 4 * (high - low):
        low, high = ordered[0], ordered[-1]  # nothing wild: show all of it
    for point in marked:
        low, high = min(low, point["y"]), max(high, point["y"])
    if high - low < 1e-9:
        low, high = low - 1, high + 1
    pad = (high - low) * 0.08
    return low - pad, high + pad


# What matters in a table's text, the first that fits. Maths is taken whole, so that a
# | or a / inside it does not end the cell. Telling maths from prices goes by what is
# next to the dollar signs: in `$2 / book | $10` there is a space before the second and
# a digit after it, so it does not close anything.
_TABLE = re.compile(
    r"""
    \\\$                                              # \$ is a dollar sign
    | \$(?=\S) (?:\\.|[^$\\])+ (?<=\S)\$ (?!\w)       # $|x|$
    # $ |x| $, but not a $ on its own in a cell, which has a | or a / and a space by it
    | \$[ ]+(?!\s|[|/]\s) (?:\\.|[^$\\])+ (?<!\s)(?<!\s[|/])[ ]+\$ (?=\s*(?:\||/\s|$))
    | (?P<row>\s/\s)
    | (?P<cell>\|)
    """,
    re.VERBOSE,
)


def _split_table(text: str) -> list[list[str]]:
    rows, at = [[""]], 0
    for found in _TABLE.finditer(text):
        if found.lastgroup is None:
            continue  # maths, or a \$: part of the cell
        rows[-1][-1] += text[at : found.start()]
        at = found.end()
        if found.lastgroup == "row":
            rows.append([""])
        else:
            rows[-1].append("")
    rows[-1][-1] += text[at:]
    return [[_plain_dollars(cell.strip()) for cell in row] for row in rows]


def _plain_dollars(cell: str) -> str:
    """A cell of text with each \\$ as a dollar sign. Maths has its own use for \\$."""
    return cell if re.fullmatch(r"\$.+\$", cell) else cell.replace("\\$", "$")


def parse_table(text: str) -> dict[str, Any]:
    """What a `table` line draws: {"rows": [[cell, ...], ...]}, the first row its
    heading. Every row is made as long as the longest."""
    rows = [row for row in _split_table(text) if any(row)]
    if len(rows) < 2:
        raise FigureError("a table needs a heading row and one more, with / between rows")
    width = max(len(row) for row in rows)
    if len(rows) > MAX_ROWS or width > MAX_COLUMNS:
        raise FigureError(f"a table can have {MAX_ROWS} rows and {MAX_COLUMNS} columns at most")
    if width < 2:
        raise FigureError("a table needs two columns or more, with | between cells")
    if any(len(cell) > MAX_CELL for row in rows for cell in row):
        raise FigureError(f"a cell can have {MAX_CELL} characters at most")
    return {"rows": [row + [""] * (width - len(row)) for row in rows]}


_DIRECTIONS = ("LR", "RL", "TD", "TB", "BT")
_LINK = re.compile(r"<?(?:--+>|--+|==+>|-\.+->)")  # <--> is an arrow both ways
# A label: in quotes, in a box's brackets, or between bars on an arrow.
_LABEL = re.compile(r'"[^"]*"|\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|\|[^|]*\|')


def parse_flowchart(text: str) -> str:
    """What a `flowchart` line draws, as the text the browser lays out (Mermaid's
    flowchart language): `graph LR` and the statements, one to a line.

        flowchart [id]: Capacitor --> Switch --> Coil
        flowchart [id]: TD; A[Charge the capacitor] --> B{Slug at the centre?}; B -->|yes| C[Switch off]

    Statements have `;` between them. The first may be a direction: LR (left to right,
    the default), TD (top down), RL or BT. Each browser lays the boxes out, so nothing
    here can sit on top of anything else.
    """
    statements = [s.strip() for s in text.split(";") if s.strip()]
    direction = "LR"
    if statements and statements[0].upper() in _DIRECTIONS:
        direction = statements.pop(0).upper()
    if not statements or not any(_LINK.search(s) for s in statements):
        raise FigureError("a flowchart needs boxes joined by arrows, such as `A --> B --> C`")
    if len(statements) > 30 or len(text) > 1500:
        raise FigureError("a flowchart can have 30 statements at most")
    for statement in statements:
        # Only boxes and arrows: none of the language's other kinds of line, which
        # can style, link or click.
        first = statement.split()[0].lower().rstrip(":")
        if first in ("click", "style", "classdef", "class", "linkstyle", "subgraph", "end", "%%"):
            raise FigureError(f"a flowchart is boxes and arrows only, not `{first}`")
        if any(c in _LINK.sub(" ", statement) for c in "<`") or any(
            mark in statement for mark in ("@{", "%%", ":::", "&")
        ):
            # No HTML, no shapes that hold pictures (@{ img: ... }), no directives
            # (%%{init: ...}%%, which can set styles that fetch), no classes.
            raise FigureError("a flowchart's labels are plain words")
        if re.search(r"\b(?:https?|data|javascript)\s*:", statement, re.IGNORECASE):
            raise FigureError("a flowchart cannot hold an address")
        # Only a box's name: the word is fine inside a label ("The end of it").
        if re.search(r"(?:^|[\s>])end(?:$|[\s-])", _LABEL.sub(" ", statement)):
            raise FigureError("a box cannot be called `end`: call it something else")
    return "\n".join([f"graph {direction}", *statements])


def describe(kind: str, text: str) -> str:
    """A figure in words, for a model that is shown the board."""
    if kind == "plot":
        return f"a graph of {text}"
    return f"a table: {text}" if kind == "table" else f"a flowchart: {text}"
