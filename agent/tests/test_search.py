"""Looking things up on the web during a class, with a pretend search service."""

from __future__ import annotations

from typing import Any

import pytest
from fakes import PretendRoom, PretendVoice
from test_teacher import SCRIPT, _Decisions, _Writer, run

from lecturer.models import search as searching
from lecturer.models.providers import ModelError
from lecturer.models.search import Found, Search, describe, shown
from lecturer.room.events import ClassEvents
from lecturer.script.lesson import Prep, parse_segment
from lecturer.speech.decider import VoiceDecider
from lecturer.teaching.teacher import Teacher


class _Search:
    """Finds what it is given, and records what it was asked."""

    def __init__(self, found: list[Found] | Exception) -> None:
        self.found = found
        self.asked: list[str] = []

    async def find(self, question: str) -> list[Found]:
        self.asked.append(question)
        if isinstance(self.found, Exception):
            raise self.found
        return self.found


def make(turns: list[list[str] | Exception], search: Any, searches: int | None = None) -> Any:
    events = ClassEvents(PretendRoom())  # type: ignore[arg-type]
    decider = VoiceDecider(PretendVoice(), events, gap_ms=0, pause_scale=0.1)  # type: ignore[arg-type]
    writer = _Writer(turns)
    teacher = Teacher(
        Prep(parse_segment(SCRIPT), SCRIPT, "", ""),
        decider,
        events,
        writer,  # type: ignore[arg-type]
        students=lambda: ["a", "b"],
        decisions=_Decisions(),
        time_scale=10,
        search=search,
        searches=searches,
    )
    return teacher, writer, decider


PAGE = Found("METR's update", "https://metr.example/update", "The horizon is about 40 hours.")


async def test_the_teacher_is_shown_what_was_found_and_may_open_it() -> None:
    service = _Search([PAGE])
    teacher, writer, decider = make(
        [
            [
                "at: 1",
                "say: Let me check that.",
                "look: METR time horizon latest",
                "say: Meanwhile.",
            ],
            ["say: METR's update says about forty hours.", "open: https://metr.example/update"],
            ["end:"],
        ],
        service,
    )
    await run(teacher, decider)
    assert service.asked == ["METR time horizon latest"]
    told = "\n".join(writer.shown)
    assert "https://metr.example/update" in told and "other people's text" in told
    # A page that was found may be opened, as one from the prep may: no refusal.
    assert "was not opened" not in told
    assert not [e for e in teacher.trace if e["kind"] == "bad line"]
    # The log says that a search was made, and never what was asked.
    assert "METR time horizon latest" not in str(teacher._events.said)


async def test_with_no_search_the_teacher_is_told_and_does_not_wait() -> None:
    teacher, writer, decider = make(
        [["at: 1", "say: Let me check.", "look: something recent"], ["end:"]], None
    )
    await run(teacher, decider)
    assert "Nothing can be looked up in this class" in "\n".join(writer.shown)


async def test_a_search_that_fails_is_said_to_have_failed() -> None:
    service = _Search(ModelError("the service answered 401"))
    teacher, writer, decider = make(
        [
            ["at: 1", "say: Let me check.", "look: a question"],
            ["say: I could not check."],
            ["end:"],
        ],
        service,
    )
    await run(teacher, decider)
    assert "failed (the service answered 401)" in "\n".join(writer.shown)


async def test_a_class_has_only_so_many_searches() -> None:
    service = _Search([PAGE])
    teacher, writer, decider = make(
        [["at: 1", "say: Checking.", "look: one", "look: two"], ["say: Go on."], ["end:"]],
        service,
        searches=1,
    )
    await run(teacher, decider)
    assert service.asked == ["one"]
    assert "all the searches it may" in "\n".join(writer.shown)


def test_what_is_found_is_cut_short_and_must_be_an_address() -> None:
    assert searching._found("T", "javascript:alert(1)", "x") is None
    assert searching._found("T", "", "x") is None
    found = searching._found("a\n title " * 40, "https://x.example/p", "word " * 500)
    assert found is not None
    assert "\n" not in found.title and len(found.title) <= 140
    assert len(found.text) <= searching.MOST_TEXT
    assert "nothing was found" in shown("q", [])
    assert "1. T | https://x.example | words" in shown(
        "q", [Found("T", "https://x.example", "words")]
    )


async def test_each_service_is_read_as_it_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = {
        "brave": {
            "web": {"results": [{"title": "B", "url": "https://b.example", "description": "bd"}]}
        },
        "exa": {"results": [{"title": "E", "url": "https://e.example", "text": "ed"}]},
        "kagi": {
            "data": [
                {"t": 0, "title": "K", "url": "https://k.example", "snippet": "kd"},
                {"t": 1, "list": ["a related search"]},
            ]
        },
        "searxng": {"results": [{"title": "S", "url": "https://s.example", "content": "sd"}]},
    }
    for service, answer in answers.items():

        async def fake(_response: Any, answer: Any = answer) -> Any:
            return answer

        monkeypatch.setattr(Search, "_json", staticmethod(fake))

        class _Response:
            async def __aenter__(self) -> Any:
                return self

            async def __aexit__(self, *_: Any) -> None:
                return None

        class _Http:
            def get(self, *_: Any, **__: Any) -> Any:
                return _Response()

            post = get

        rows = await getattr(Search(service, key="k", url="http://localhost:8080"), f"_{service}")(
            _Http(),
            "q",  # type: ignore[arg-type]
        )
        assert rows == [(service[0].upper(), f"https://{service[0]}.example", f"{service[0]}d")]


def test_search_is_off_unless_a_service_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CH_SEARCH", "CH_SEARCH_URL", "BRAVE_API_KEY", "EXA_API_KEY", "KAGI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert searching.search() is None and describe() == ("", "CH_SEARCH is not set")
    monkeypatch.setenv("CH_SEARCH", "brave")
    assert describe() == ("brave", "BRAVE_API_KEY is not set") and searching.search() is None
    monkeypatch.setenv("BRAVE_API_KEY", "k")
    assert describe() == ("brave", "") and searching.search() is not None
    monkeypatch.setenv("CH_SEARCH", "searxng")
    assert "CH_SEARCH_URL" in describe()[1]
    monkeypatch.setenv("CH_SEARCH_URL", "http://localhost:8080/")
    assert searching.search() is not None
    monkeypatch.setenv("CH_SEARCH", "google")
    assert "no search service called google" in describe()[1]


async def test_an_answer_of_the_wrong_shape_is_a_failed_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def wrong(self: Search, http: object, q: str) -> list[object]:
        return [row.get("title") for row in ["not a row"]]  # type: ignore[attr-defined]

    monkeypatch.setattr(Search, "_searxng", wrong)
    with pytest.raises(ModelError):
        await Search("searxng", url="http://localhost:1").find("anything")
