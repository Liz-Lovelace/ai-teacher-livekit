"""The lecturer and the browser apply the same events by the same rules, in two
languages (`room/board.py`, `stage.py`, `floor.py`, `polls.py` here, and
`web/lib/classroom/store.ts`). These recordings keep the two in step.

Each recording in `shared/` is the events a short test lesson sends, and the state
they leave here. This test checks that the lecturer still comes to that state; the
web app's `store.test.ts` checks that a browser given the same events comes to the
same state. If the rules change on purpose, record again:

    cd agent && CH_RECORD_STATE=1 uv run pytest -q tests/test_shared_state.py

and the web test then shows whether the browser follows.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from fakes import HELPER, PretendPerson, PretendRoom, PretendVoice

from lecturer.room import polls
from lecturer.room.events import ClassEvents
from lecturer.room.polls import Polls
from lecturer.script.lesson import parse_segment
from lecturer.speech.decider import VoiceDecider

ROOT = Path(__file__).resolve().parents[2]
LESSONS = ROOT / "dev" / "checks" / "lessons" / "test"
SHARED = Path(__file__).resolve().parent / "shared"
RECORDED = ("pages", "layout", "floor", "figures")  # test lessons with no shared screen or video
PARTS = ("board", "stage", "floor", "polls", "split", "asks", "group")

POLL = """---
id: polls
course: test
title: Polls
---
title: Polls
say: A question for you.
poll: Which is bigger? | One | Two | Three
pause: 1 Vote.
poll: close
say: Thank you.
"""


STAGE = """---
id: stage
course: test
title: Stage
---
title: Stage
say: First the board alone.
slides: test/stage
show: slides | board
say: Now the slides beside it.
slide: next
say: The next slide.
slide: new A slide made in class
say: A slide can be made as the class goes.
note p1 @slide: - a first point
note p2 @slide: - a second point
write w1 @slide: x^2 + 1
plot g1 @slide: x^2 | x -2 to 2
say: And added to.
erase: p2
mark: highlight p1
say: A point can be taken away.
slide: 1
note p3 @slide: added to a prepared slide
show: board
say: And the board again.
"""

STEPS = """---
id: steps
course: test
title: Steps
---
say: A slide that is not on the stage has not been seen.
slides: test/steps
say: Now it is.
show: slides | board
step: next
say: On, and on again.
step: next
say: Back, and shown again.
step: back
step: replay
say: Point at a part, mark it, and write beside it and on the slide.
point: slide.slug
mark: box slide.slug
note n @slug: It speeds up here
note m @slide: A note in the corner
say: A sound, and then quiet.
sound: test/test-quiet.wav
sound: off
point: off
say: The next slide has steps of its own.
slide: next
step: 3
say: And the first is where it was left.
slide: back
"""

# Who may speak, as the floor sends it (a script cannot raise a hand).
FLOOR = [
    {"type": "floor.mode", "mode": "hands", "prompt": ""},
    {"type": "floor.hand", "identity": "ada", "name": "Ada", "up": True},
    {"type": "floor.hand", "identity": "bo", "name": "Bo", "up": True},
    {"type": "floor.give", "identity": "ada", "name": "Ada"},
    {"type": "floor.take", "identity": "ada"},
    {"type": "floor.hand", "identity": "bo", "name": "Bo", "up": False},
    {"type": "floor.mode", "mode": "open", "prompt": "Tell me what you think"},
    {"type": "floor.pause", "on": True},
]


REST_SCRIPT = """---
id: rest
course: test
title: The rest
---
title: The rest
say: Some things are sent as the class goes, and no script sends them.
"""


def _line(line_id: str, kind: str, content: str, **more: Any) -> dict[str, Any]:
    """A line written on the board, as `board_events` sends it."""
    place = {"col": 0, "beside": "", "space": False}
    return {"type": "board.write", "id": line_id, "kind": kind, "content": content, **place, **more}


def _picture(on: str, line_id: str, alt: str, **more: Any) -> dict[str, Any]:
    """The place kept for a picture that is being made, on the board or on a slide."""
    kept = {"alt": alt, "pending": True, "reveal_ms": 400}
    if on == "board":
        return _line(line_id, "image", "", **kept, **more)
    return {"type": "slides.write", "id": line_id, "kind": "image", "content": "", **kept, **more}


_GROUPS = [
    {"id": "g1", "title": "Again", "about": "Explain pairing again", "room": "class-1-g1-0a1b"},
    {"id": "g2", "title": "On", "about": "Harder problems", "room": "class-1-g2-2c3d"},
]

# What no test lesson sends, because it comes from outside the script: a picture made
# as the class goes (which may be ready after its page or slide is gone, or never),
# marks on the board, a video, the lecturer's shared screen, a poll's count, a sentence
# cut off, and the class in groups. Each as the lecturer sends it.
REST = [
    {"type": "phase", "phase": "teaching"},
    _line("w1", "math", "x^2 + 1", reveal_ms=500),
    _picture("board", "ready", "a cell"),
    _picture("board", "waiting", "a wall"),
    {"type": "board.mark", "style": "highlight", "id": "w1"},
    {"type": "board.mark", "style": "box", "id": "w1", "part": "x^2"},
    {"type": "board.mark", "style": "underline", "id": "ready"},
    {"type": "board.mark", "style": "clear", "id": "ready"},
    # The page is wiped before its pictures are ready. One is filled where it now is;
    # the other is still being made when this ends.
    {"type": "board.clear"},
    {"type": "board.fill", "id": "ready", "content": "class-files/class-1/1-0a1b2c3d.png"},
    _picture("board", "never", "a map"),
    {"type": "board.fill", "id": "never", "content": "", "failed": True},
    _line("w2", "text", "a note", reveal_ms=500),
    {"type": "board.mark", "style": "dim", "id": "w2"},
    {"type": "board.mark", "style": "clear"},
    {"type": "slides.add", "slide": {"title": "Made in class"}},
    {"type": "stage.show", "rows": [[{"source": "slides"}, {"source": "video"}]]},
    _picture("slide", "leaf", "a leaf", area="slide"),
    _picture("slide", "root", "a root", area="slide"),
    _picture("slide", "stem", "a stem", area="slide"),
    # The lecturer has moved on to another slide when they come, or do not.
    {"type": "slides.add", "slide": {"title": "Another"}},
    {"type": "slides.fill", "id": "leaf", "content": "class-files/class-1/2-4e5f6a7b.png"},
    {"type": "slides.fill", "id": "root", "content": "", "failed": True},
    {"type": "video.load", "src": {"kind": "youtube", "id": "abcdefghijk", "form": ""}},
    {"type": "video.play", "position": 12.0, "quiet": True},
    {"type": "video.stop", "position": 30.5},
    {
        "type": "screen.state",
        "on": True,
        "tabs": [{"title": "A page", "url": "https://example.org/"}],
        "active": 0,
        "failed": False,
    },
    {"type": "poll.open", "id": "p1", "question": "Which?", "options": ["This", "That"]},
    {"type": "poll.results", "id": "p1", "counts": [2, 1]},
    {"type": "say", "id": "s1", "text": "Into groups, then."},
    {"type": "cut", "id": "s1", "heard_ms": 400},
    {"type": "split.open", "how": "random", "minutes": 5.0, "groups": _GROUPS, "to": {"ada": "g1"}},
    {"type": "split.assign", "identity": "bo", "group": "g2"},
    {"type": "split.ended", "group": "g1"},
    {"type": "split.close"},
    # One student taken aside. Only staff are sent these in full, so the recording is
    # what a helper's browser is sent.
    {
        "type": "split.ask",
        "id": "a1",
        "identity": "ada",
        "name": "Ada",
        "title": "A word",
        "why": "x",
    },
    {
        "type": "split.ask",
        "id": "a2",
        "identity": "bo",
        "name": "Bo",
        "title": "A word",
        "why": "y",
    },
    {"type": "split.asked", "id": "a1", "ok": True},
    {
        "type": "split.open",
        "how": "one",
        "minutes": 4.0,
        "groups": _GROUPS[:1],
        "to": {"ada": "g1"},
    },
    {"type": "split.assign", "identity": "ada__2", "group": "g1"},
    {"type": "split.ended", "group": "g1"},
    # (A room is a class or a group of one, never both. The rules do not mind.)
    {"type": "split.back", "room": "class-0"},
]
REST_GROUP = {"title": "Again", "main": "class-0", "back": False}


async def run(
    script: str, more: list[dict[str, Any]] | None = None, group: dict[str, Any] | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Teach a script with a pretend voice, then send `more`: the state before (what a
    browser joining at the start is sent), the events sent, and the state after.

    A helper is in the room, and nobody else: what only staff may see is sent to staff
    alone, so with no helper it would not be sent, or recorded, at all."""
    room = PretendRoom(PretendPerson("hana", HELPER))
    events = ClassEvents(room)  # type: ignore[arg-type]
    events.group = dict(group) if group else None
    # As it is now: a snapshot is written out at once when it is sent (`_on_sync`),
    # and some of what it holds is the live state itself, which goes on changing.
    before = copy.deepcopy(events.snapshot())
    decider = VoiceDecider(PretendVoice(0.05), events, gap_ms=0, pause_scale=0.01)  # type: ignore[arg-type]
    decider.polls = Polls(room, events)  # type: ignore[arg-type]
    voice = asyncio.create_task(decider.run())
    decider.enqueue_segment(parse_segment(script))
    await asyncio.wait_for(decider.wait_until_idle(), 20)
    for ev in more or []:
        await events.emit(dict(ev))
    voice.cancel()
    snapshot = events.snapshot()
    sent = [{k: v for k, v in ev.items() if k != "t"} for ev in room.local_participant.events()]
    return (
        {part: before[part] for part in PARTS},
        sent,
        {part: snapshot[part] for part in PARTS},
    )


def lessons() -> dict[str, tuple[str, list[dict[str, Any]]]]:
    found = {name: ((LESSONS / f"{name}.seg").read_text(encoding="utf-8"), []) for name in RECORDED}
    return {
        **found,
        "polls": (POLL, []),
        "stage": (STAGE, FLOOR),
        "steps": (STEPS, []),
        "rest": (REST_SCRIPT, REST),
    }


@pytest.mark.parametrize("name", [*RECORDED, "polls", "stage", "steps", "rest"])
async def test_the_lecturer_comes_to_the_recorded_state(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CH_LESSONS_DIR", str(LESSONS.parent))
    # Poll ids are random in a class; here they are the same every time.
    numbers = iter(range(1, 1000))
    monkeypatch.setattr(polls.uuid, "uuid4", lambda: uuid.UUID(int=next(numbers)))
    script, more = lessons()[name]
    start, sent, state = await run(script, more, REST_GROUP if name == "rest" else None)
    path = SHARED / f"{name}.json"
    if os.environ.get("CH_RECORD_STATE"):
        SHARED.mkdir(exist_ok=True)
        record = {"start": start, "events": sent, "state": state}
        path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    recorded = json.loads(path.read_text(encoding="utf-8"))
    assert start == recorded["start"]
    assert [e["type"] for e in sent] == [e["type"] for e in recorded["events"]]
    assert state == recorded["state"]


def test_every_event_that_changes_what_is_kept_is_in_a_recording() -> None:
    """An event the browser must apply as the lecturer does is one the recordings
    send. This is the list of them, from the browser's own (`ClassEvent` in
    web/lib/classroom/types.ts): a new event has to be added to a recording, or said
    here to change nothing that both sides keep."""
    types_ts = (ROOT / "web" / "lib" / "classroom" / "types.ts").read_text(encoding="utf-8")
    events_ts = types_ts.split("export type ClassEvent =")[1].split("export type Snapshot")[0]
    known = set(re.findall(r"type: '([a-z.]+)'", events_ts))
    # Not kept by both sides: only a place in the numbering.
    known -= {"noop"}
    recorded: set[str] = set()
    for path in SHARED.glob("*.json"):
        recorded |= {e["type"] for e in json.loads(path.read_text(encoding="utf-8"))["events"]}
    assert known - recorded == set()
