"""Lesson segments: what lesson prep hands to the lecturer.

A segment file is a short header and then a full speakable script as steps (see
`steps.py`). The script is the safe default: if nothing else is ready, it is read
as written.

    ---
    id: my-lesson
    course: my-course
    title: My lesson
    cover: must
    minutes: 6
    ---
    title: The chain rule
    say: ...

A lesson that wants students to have the calculator says so in its header, with
`calculator: on`. Without that line the class page does not offer one.

A longer lesson is divided into parts, so that the live lecturer knows where it is,
what is still to come, and what may be cut:

    part: 6b | Both directions | must | 3

A part line gives the part's id, its title, `must` or `optional`, and about how many
minutes its script takes. The steps after it, up to the next part line, are that part.

Beside the script there may be teaching notes (`<name>.notes.md`): what a teacher
knows besides the script. `load_prep` gathers all of it for the live lecturer.

A lesson can be its notes alone, with no script: it is then taught live or not at
all. The notes begin with the same header, and the parts are lines of the header:

    ---
    id: coilgun
    course: physics
    title: How a coilgun works
    minutes: 20
    part: 1 | The pull | must | 4
    part: 2 | The centre problem | must | 5
    ---
    # How a coilgun works: teaching notes
    ...

With no part lines, the whole lesson is one part.

Nothing here names a lesson. A lesson is found by its name, `<course>/<lesson>`, in
the lessons folders: `lessons/` at the top of the repo, or the folders listed in
CH_LESSONS_DIR (several are separated by `:`, or `;` on Windows, and the first that
has the file wins).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .steps import Step, StepParser

DEFAULT_LESSONS_DIR = Path(__file__).resolve().parents[4] / "lessons"


def lesson_dirs() -> list[Path]:
    """The folders lessons are looked for in, in order."""
    listed = [d for d in os.environ.get("CH_LESSONS_DIR", "").split(os.pathsep) if d]
    return [Path(d).resolve() for d in listed] or [DEFAULT_LESSONS_DIR]


# Lesson files are read as utf-8-sig: utf-8, without the mark that some editors
# (Notepad is one) put first in a file.
def lesson_file(name: str) -> Path:
    """Where `<course>/<file>` is. If no folder has it, where it was looked for first."""
    dirs = lesson_dirs()
    return next((d / name for d in dirs if (d / name).is_file()), dirs[0] / name)


MOST_MINUTES = 600  # as for a class in the schedule (web/lib/schedule.ts)


@dataclass
class Part:
    id: str
    title: str
    cover: str  # "must" or "optional"
    minutes: float
    lines: list[str] = field(default_factory=list)  # its script, as written


@dataclass
class Segment:
    id: str
    course: str
    title: str
    cover: str  # "must" or "optional"
    minutes: float
    source: str
    steps: list[Step]
    parts: list[Part] = field(default_factory=list)  # empty if the script has no part lines
    slides: str = ""  # the deck its header names, as <course>/<deck>
    calculator: bool = False  # students are offered the calculator (`calculator: on`)


@dataclass
class Prep:
    """Everything lesson prep hands the live lecturer."""

    segment: Segment
    script: str  # the script as written, part lines and comments included
    notes: str  # the teaching notes, or "" if there are none
    deck: str  # the slide deck as written, or ""
    deck_name: str = ""  # what loads it, as <course>/<deck>


def _minutes(text: str) -> float:
    """A length of time in minutes. Raises ValueError for anything else, such as nan,
    inf or a negative number, all of which Python reads as numbers."""
    minutes = float(text)
    if not 0 <= minutes <= MOST_MINUTES:  # nan is not between any two numbers
        raise ValueError("not a length of time")
    return minutes


def _parse_part(rest: str, line_no: int) -> Part:
    fields = [f.strip() for f in rest.split("|")]
    if len(fields) != 4 or not all(fields):
        raise ValueError(f"line {line_no}: a part is `part: id | title | must|optional | minutes`")
    part_id, title, cover, minutes = fields
    if cover not in ("must", "optional"):
        raise ValueError(f"line {line_no}: a part is must or optional")
    try:
        length = _minutes(minutes)
        if length == 0:
            raise ValueError("a part takes some time")
    except ValueError:
        raise ValueError(
            f"line {line_no}: a part's minutes must be a number above 0, and {MOST_MINUTES} at most"
        ) from None
    return Part(part_id, title, cover, length)


def parse_segment(text: str) -> Segment:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("a segment starts with a --- header")
    try:
        end = next(i for i, ln in enumerate(lines[1:], 1) if ln.strip() == "---")
    except StopIteration:
        raise ValueError("the segment header is not closed with ---") from None
    head: dict[str, str] = {}
    for ln in lines[1:end]:
        if ln.strip():
            key, _, value = ln.partition(":")
            head[key.strip()] = value.strip()
    for key in ("id", "course", "title"):
        if not head.get(key):
            raise ValueError(f"the segment header needs {key}")
    cover = head.get("cover", "must")
    if cover not in ("must", "optional"):
        raise ValueError("cover is must or optional")
    calculator = head.get("calculator", "off")
    if calculator not in ("on", "off"):
        raise ValueError("calculator is on or off")
    slides = head.get("slides", "")
    if slides and not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", slides):
        raise ValueError("the header's slides must be a deck, as <course>/<deck>")
    try:
        minutes = _minutes(head.get("minutes") or "0")  # 0 or blank: it does not say
    except ValueError:
        raise ValueError(
            f"the header's minutes must be a number from 0 to {MOST_MINUTES}"
        ) from None
    # Fed a line at a time, with the header counted, so that error messages give the
    # file's own line numbers and one parser sees the whole script.
    parser = StepParser()
    for _ in range(end + 1):
        parser.feed("")
    steps: list[Step] = []
    parts: list[Part] = []
    for number, line in enumerate(lines[end + 1 :], end + 2):
        if line.strip().startswith("part:"):
            part = _parse_part(line.strip()[5:], number)
            if any(p.id == part.id for p in parts):
                raise ValueError(f"line {number}: there are two parts called {part.id!r}")
            parts.append(part)
            parser.feed("")
            continue
        if step := parser.feed(line):
            steps.append(step)
        if parts and line.strip() and not line.strip().startswith("#"):
            parts[-1].lines.append(line.strip())
    return Segment(
        id=head["id"],
        course=head["course"],
        title=head["title"],
        cover=cover,
        minutes=minutes,
        source=head.get("source", ""),
        steps=steps,
        parts=parts,
        slides=slides,
        calculator=calculator == "on",
    )


def split_notes(text: str) -> tuple[str, str]:
    """Notes as (header, the notes themselves). The header is "" if they have none."""
    text = text.removeprefix("\ufeff")  # a mark some editors put first in a file
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text
    end = next((i for i, ln in enumerate(lines[1:], 1) if ln.strip() == "---"), None)
    if end is None:
        return "", text
    return "\n".join(lines[: end + 1]), "\n".join(lines[end + 1 :]).lstrip("\n")


def segment_from_notes(text: str) -> Segment:
    """The lesson that notes with a header describe: its parts, and no steps."""
    header, _ = split_notes(text)
    if not header:
        raise ValueError("notes taught without a script start with a --- header")
    lines = header.splitlines()[1:-1]
    # The header is read as a script's is, with its part lines as the body.
    plain = [ln for ln in lines if not ln.strip().startswith("part:")]
    parts = [ln for ln in lines if ln.strip().startswith("part:")]
    segment = parse_segment("\n".join(["---", *plain, "---", *parts]))
    if not segment.parts:
        segment.parts = [Part("all", segment.title, "must", segment.minutes or 20)]
    return segment


def is_lesson(name: str) -> bool:
    """True if there is a lesson of this name: a script, or notes with a header."""
    if lesson_file(f"{name}.seg").is_file():
        return True
    notes = lesson_file(f"{name}.notes.md")
    if not notes.is_file():
        return False
    # A header that is opened and closed, as the web app looks for (web/lib/lessons.ts).
    return bool(split_notes(notes.read_text(encoding="utf-8-sig"))[0])


def load_segment(name: str) -> Segment:
    """Load the lesson `<course>/<lesson>`: its script `<name>.seg`, or, if it has
    none, what its notes' header says."""
    script = lesson_file(f"{name}.seg")
    notes = lesson_file(f"{name}.notes.md")
    if not script.is_file() and notes.is_file():
        return segment_from_notes(notes.read_text(encoding="utf-8-sig"))
    return parse_segment(script.read_text(encoding="utf-8-sig"))


def _notes_shown(notes: Path, scripted: bool) -> str:
    """The notes as the live teacher is shown them. The header of notes taught without
    a script is not shown twice. Notes beside a script are shown whole."""
    if not notes.exists():
        return ""
    text = notes.read_text(encoding="utf-8-sig")
    return text if scripted else split_notes(text)[1]


def load_prep(name: str) -> Prep:
    """Load a lesson's script, its notes and its deck, for the live lecturer."""
    script_file = lesson_file(f"{name}.seg")
    script = script_file.read_text(encoding="utf-8-sig") if script_file.is_file() else ""
    segment = load_segment(name)
    notes = lesson_file(f"{name}.notes.md")
    # The deck is whichever one the script loads first, or the one the header names
    # (`slides: <course>/<deck>`), which is how a lesson with no script has one.
    deck = next((s.text for s in segment.steps if s.verb == "slides"), "") or segment.slides
    deck_file = lesson_file(f"{deck}.deck") if deck else None
    return Prep(
        segment=segment,
        script=script,
        notes=_notes_shown(notes, script_file.is_file()),
        deck=deck_file.read_text(encoding="utf-8-sig") if deck_file and deck_file.exists() else "",
        deck_name=deck,
    )
