"""Diagrams drawn during a class (`draw` in a script, or by the live teacher).

An image model paints a picture and cannot be trusted with a diagram: its labels are
misspelt and its arrows point nowhere. A diagram is better written than painted. The
drawing model is an ordinary chat model, asked for the diagram as SVG.

A person who draws a diagram looks at it and moves the label that landed on a line.
The model is given the same chance:

1. It writes the diagram.
2. A check finds what can be found by sums: labels that run off the edge, and labels
   that sit on top of each other (`problems`).
3. If the diagram can be rendered here (the `draw` extra, which brings `resvg-py`),
   the model is shown the picture itself, with what the check found, and corrects it.
   Without a renderer it is told what the check found, in words.
4. Up to ROUNDS corrections, within the time allowed. The last good diagram is used.

What it writes is never trusted: it is read as XML, and only plain shapes and text are
kept (the list is below). Scripts, links, styles that fetch anything, pictures from
elsewhere and anything not on the list are dropped, and the result is saved as a file
and shown as a picture, which a browser draws without running anything in it.

It has the same shape as the image model (`make` gives a file's bytes and its ending),
so `room/pictures.py` uses either the same way.

    CH_DRAWING=anthropic:<model>    the model that draws
    CH_DRAWING_STYLE=...            put before every description
    CH_DRAWING_LOOK=0               do not show the model its own diagram (it is
                                    shown by default, when a renderer is installed)
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import time
from typing import Any
from xml.etree import ElementTree

from .providers import AnthropicModel, Model, ModelError

logger = logging.getLogger("lecturer.drawing")

SVG = "http://www.w3.org/2000/svg"
WIDTH, HEIGHT = 640, 360
MOST_BYTES = 60_000
MOST_ELEMENTS = 400
ROUNDS = 2  # corrections after the first try

# What a diagram may be made of. Nothing here can fetch, link or run anything.
ELEMENTS = {
    "svg", "g", "title", "desc", "defs", "marker", "path", "line", "polyline", "polygon",
    "rect", "circle", "ellipse", "text", "tspan",
}  # fmt: skip
ATTRIBUTES = {
    "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx",
    "ry", "d", "points", "transform", "fill", "stroke", "stroke-width", "stroke-dasharray",
    "stroke-linecap", "stroke-linejoin", "fill-opacity", "stroke-opacity", "opacity",
    "font-size", "font-family", "font-weight", "font-style", "text-anchor",
    "dominant-baseline", "dx", "dy", "id", "markerWidth", "markerHeight", "refX", "refY",
    "orient", "markerUnits", "marker-start", "marker-mid", "marker-end",
}  # fmt: skip
# A marker is named as url(#its-id). Any other url(...) could fetch something.
_OWN_MARKER = re.compile(r"^url\(#[A-Za-z][\w-]*\)$")
_PLAIN = re.compile(r"^[\w\s.,:;#%()+\-/'\"]*$")

SYSTEM = f"""You draw diagrams for a teacher, as SVG. You are given a description of one
diagram, for a class that is being taught right now. It goes on a board beside the
teacher's writing, about {WIDTH} pixels wide.

Work the way a careful person does. First decide what the few things in the diagram
are and where each goes, so that related things are near each other and nothing
crosses that need not. Give every label a clear space of its own before you place it:
work out how wide it is (about 0.55 of its font size for each character) and make
sure that box touches no line, no shape's edge and no other label. Then write it.

After you answer you will be shown how your diagram looks, and you can correct it.

Reply with the SVG and nothing else: no explanation, no code fence.

- Start with <svg xmlns="{SVG}" viewBox="0 0 {WIDTH} {HEIGHT}">. Another height is
  fine if the diagram is a different shape.
- Use only these elements: path, line, polyline, polygon, rect, circle, ellipse, text,
  tspan, g, and marker inside defs (for arrowheads). No images, links, styles, scripts,
  filters, gradients or animation: anything else is removed.
- The first thing drawn is a rect that fills the diagram with a light colour
  (#f7f5ef), so that it reads on a dark page as well as a light one.
- Keep everything inside the viewBox with a margin of 20.
- Labels: font-family sans-serif, font-size 15 to 18, dark (#2b2b2b), few words each.
  Use text-anchor so that a label grows away from what it names. Spell every label
  correctly, and label only what the description asks for.
- Lines 2 to 4 wide. A few plain colours: blue #2f5fd0, red #c0392b, green #1e7a3c,
  orange #d9792b, grey #6b7280.
- Draw what is described, accurately and simply. A clear diagram with six shapes is
  better than a pretty one with sixty.
"""

LOOK = (
    "This is how your diagram looks, drawn. Look at it carefully, as the class will see "
    "it. Is everything the description asked for there, and right? Does any label sit on "
    "a line, on a shape's edge or on another label? Does anything run off the edge? Does "
    "every arrow start and end where it should?{found}\n\n"
    "If it is right as it is, reply with the one word OK. Otherwise reply with the whole "
    "corrected SVG and nothing else."
)
TOLD = (
    "A check of your diagram found:\n{found}\n\n"
    "Reply with the whole corrected SVG and nothing else."
)


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


def safe_svg(text: str) -> bytes:
    """The diagram with only what is allowed left in it. Raises ModelError if it is
    not a diagram at all."""
    start, end = text.find("<svg"), text.rfind("</svg>")
    if start < 0 or end < 0:
        raise ModelError("the drawing model did not answer with an SVG")
    text = text[start : end + len("</svg>")]
    if len(text.encode()) > MOST_BYTES:
        raise ModelError("the diagram is too large")
    if "<!" in text.replace("<!--", ""):
        # A DOCTYPE or an entity: no diagram needs one, and they are how XML is made
        # to fetch files or to grow without end.
        raise ModelError("the diagram has a declaration in it")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as e:
        raise ModelError(f"the diagram is not well formed: {e}") from None
    if _local(root.tag) != "svg":
        raise ModelError("the drawing model did not answer with an SVG")

    kept = 0

    def clean(old: ElementTree.Element) -> ElementTree.Element | None:
        nonlocal kept
        name = _local(old.tag)
        if name not in ELEMENTS or old.tag not in (name, f"{{{SVG}}}{name}"):
            return None
        kept += 1
        if kept > MOST_ELEMENTS:
            raise ModelError("the diagram has too many shapes")
        new = ElementTree.Element(f"{{{SVG}}}{name}")
        for key, value in old.attrib.items():
            if key not in ATTRIBUTES or len(value) > 4000:
                continue
            if "url(" in value.replace(" ", "").lower():
                if not (key.startswith("marker-") and _OWN_MARKER.match(value.strip())):
                    continue
            elif key not in ("d", "points", "transform") and not _PLAIN.match(value):
                continue
            new.set(key, value)
        if name in ("text", "tspan", "title", "desc"):
            new.text, new.tail = old.text, old.tail
        for child in old:
            if (made := clean(child)) is not None:
                new.append(made)
        return new

    svg = clean(root)
    assert svg is not None
    if kept < 2:
        raise ModelError("the diagram is empty")
    if _view_box(svg) is None:
        svg.set("viewBox", f"0 0 {WIDTH} {HEIGHT}")
    svg.attrib.pop("width", None)
    svg.attrib.pop("height", None)
    ElementTree.register_namespace("", SVG)
    return ElementTree.tostring(svg, encoding="utf-8", xml_declaration=False)


def _view_box(svg: ElementTree.Element) -> tuple[float, float, float, float] | None:
    try:
        x, y, w, h = (float(n) for n in re.split(r"[\s,]+", (svg.get("viewBox") or "").strip()))
    except ValueError:
        return None
    return (x, y, w, h) if 0 < w <= 4000 and 0 < h <= 4000 else None


def _number(text: str | None, default: float) -> float:
    try:
        return float((text or "").strip().removesuffix("px"))
    except ValueError:
        return default


def problems(svg: bytes) -> list[str]:
    """What can be found wrong with a diagram by sums alone: labels that run off the
    edge, and labels that sit on top of each other. Rough (a label's width is a guess
    from its length), so it says only what is clearly wrong. Labels inside something
    that is turned or moved (`transform`) are not checked."""
    root = ElementTree.fromstring(svg)
    box = _view_box(root) or (0.0, 0.0, float(WIDTH), float(HEIGHT))
    labels: list[tuple[str, float, float, float, float]] = []  # text, left, top, right, bottom

    def walk(el: ElementTree.Element, size: float, anchor: str) -> None:
        if el.get("transform"):
            return
        size = _number(el.get("font-size"), size)
        anchor = el.get("text-anchor") or anchor
        if _local(el.tag) == "text":
            words = " ".join("".join(el.itertext()).split())
            placed = "%" not in f"{el.get('x')}{el.get('y')}"  # 50% is not a number
            if words and placed and el.get("x") is not None and not any(c.get("x") for c in el):
                x, y = _number(el.get("x"), 0), _number(el.get("y"), 0)
                wide = 0.56 * size * len(words)
                left = x - {"middle": wide / 2, "end": wide}.get(anchor, 0.0)
                labels.append((words, left, y - 0.8 * size, left + wide, y + 0.25 * size))
            return
        for child in el:
            walk(child, size, anchor)

    walk(root, 16.0, "start")
    found: list[str] = []
    for words, left, top, right, bottom in labels:
        if (
            left < box[0] - 2
            or right > box[0] + box[2] + 2
            or top < box[1] - 2
            or bottom > box[1] + box[3] + 2
        ):
            found.append(f"The label {words!r} runs off the edge of the diagram.")
    for i, (a, al, at, ar, ab) in enumerate(labels):
        for b, bl, bt, br, bb in labels[i + 1 :]:
            across, down = min(ar, br) - max(al, bl), min(ab, bb) - max(at, bt)
            if across <= 0 or down <= 0:
                continue
            smaller = min((ar - al) * (ab - at), (br - bl) * (bb - bt))
            if across * down > 0.2 * smaller:
                found.append(f"The labels {a!r} and {b!r} are on top of each other.")
    return list(dict.fromkeys(found))[:8]


def render(svg: bytes) -> bytes | None:
    """The diagram as a PNG, or None if there is nothing here to draw it with."""
    try:
        import resvg_py  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        png = resvg_py.svg_to_bytes(svg_string=svg.decode(), width=WIDTH * 2)
    except Exception as e:  # whatever the renderer makes of a diagram it cannot draw
        logger.warning("a diagram could not be rendered to look at: %s", e)
        return None
    return bytes(png)


class DrawingModel:
    """A chat model that draws diagrams as SVG, and is shown what it drew."""

    def __init__(self, model: Model, *, style: str = "", look: bool | None = None) -> None:
        self._model = model
        self._style = style
        if look is None:
            look = os.environ.get("CH_DRAWING_LOOK", "1").strip().lower() not in ("0", "off", "no")
        self._look = look
        self.name = model.name
        self.rounds = 0  # corrections made, over the class: for the log

    def _picture(self, png: bytes) -> dict[str, Any]:
        """A picture in a message, as this model's service takes it."""
        data = base64.b64encode(png).decode()
        if isinstance(self._model, AnthropicModel):
            return {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": data},
            }
        return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}

    async def make(self, description: str, *, timeout: float = 90.0) -> tuple[bytes, str]:
        """A diagram for the description: the file's bytes, and its ending."""
        deadline = time.monotonic() + timeout
        asked = f"{self._style}\n\n{description}".strip()
        messages: list[dict[str, Any]] = [{"role": "user", "content": asked}]
        best: bytes | None = None
        why = "no diagram in time"

        for round_no in range(ROUNDS + 1):
            left = deadline - time.monotonic()
            # A correction is only begun with time to finish it: a good first diagram
            # in time is worth more than a better one that is late.
            if left < (5 if round_no == 0 else 20):
                break
            try:
                reply = await asyncio.wait_for(
                    self._model.complete(SYSTEM, messages, max_tokens=6000, cache=True), left
                )
            except TimeoutError:
                break
            except ModelError as e:
                why = str(e)
                break
            text = reply.text.strip()
            if not text:
                break  # nothing came back: what there is so far is used
            if round_no and "<svg" not in text and re.match(r"\W*ok\b", text, re.IGNORECASE):
                break  # it looked, and is content with the last one
            messages.append({"role": "assistant", "content": text})
            try:
                svg = safe_svg(text)
            except ModelError as e:
                why = str(e)
                messages.append({"role": "user", "content": TOLD.format(found=f"- {e}")})
                continue
            best = svg
            if round_no:
                self.rounds += 1
            found = problems(svg)
            picture = render(svg) if self._look else None
            if picture is not None:
                listed = "".join(f"\n- {p}" for p in found)
                say = LOOK.format(found=f"\n\nA check also found:{listed}" if found else "")
                content: Any = [self._picture(picture), {"type": "text", "text": say}]
            elif found:
                content = TOLD.format(found="\n".join(f"- {p}" for p in found))
            else:
                break  # nothing found, and no way to look
            messages.append({"role": "user", "content": content})

        if best is None:
            raise ModelError(why)
        return best, "svg"
