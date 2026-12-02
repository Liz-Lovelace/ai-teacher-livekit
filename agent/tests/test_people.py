"""Someone in the class in two tabs (or windows) is one person: one vote, one hand,
one student."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fakes import PretendPerson, PretendRoom, PretendVoice
from livekit import rtc

from lecturer.room import people
from lecturer.room.events import ClassEvents
from lecturer.room.floor import Floor
from lecturer.room.people import KEEPER, person_of
from lecturer.room.polls import Polls
from lecturer.room.react import Reactions
from lecturer.speech.decider import VoiceDecider

# Ada in two tabs: her own identity, and a second tab that says it is hers.
ADA = PretendPerson("ada__x1", name="Ada")
ADA_TOO = PretendPerson("ada__x1__tq7k2", name="Ada", person="ada__x1")
BO = PretendPerson("bo__x2", name="Bo")


def call(caller: str, payload: str) -> SimpleNamespace:
    return SimpleNamespace(caller_identity=caller, payload=payload)


def test_a_second_tab_is_the_same_person() -> None:
    assert person_of(ADA) == person_of(ADA_TOO) == "ada__x1"
    assert person_of(BO) == "bo__x2"
    assert person_of(None, "someone") == "someone"


def test_who_is_here_as_tabs_and_as_people() -> None:
    hana = PretendPerson("hana__h1", role="helper", name="Hana")
    hana_too = PretendPerson("hana__h1__9zz", role="helper", name="Hana", person="hana__h1")
    other_lecturer = PretendPerson("agent-x", kind=rtc.ParticipantKind.PARTICIPANT_KIND_AGENT)
    room = PretendRoom(ADA, ADA_TOO, BO, hana, hana_too, other_lecturer, PretendPerson(KEEPER))
    # Tabs are connections: what a microphone's permission or a move to a group is for.
    assert [p.identity for p in people.student_tabs(room)] == [  # type: ignore[arg-type]
        "ada__x1",
        "ada__x1__tq7k2",
        "bo__x2",
    ]
    assert len(people.staff_tabs(room)) == 2 and len(people.tabs(room)) == 5  # type: ignore[arg-type]
    # People are who they belong to. A lecturer, and the hidden connection that keeps
    # a split class's room open, are nobody.
    assert people.students(room) == {"ada__x1", "bo__x2"}  # type: ignore[arg-type]
    assert people.staff(room) == {"hana__h1"}  # type: ignore[arg-type]
    assert people.people(room) == {"ada__x1", "bo__x2", "hana__h1"}  # type: ignore[arg-type]
    # A room with only a helper in it has someone in it, and no students.
    alone = PretendRoom(hana)
    assert people.people(alone) and not people.students(alone)  # type: ignore[arg-type]


async def test_done_is_a_persons_and_closing_one_tab_does_not_take_it_back() -> None:
    room = PretendRoom(ADA, ADA_TOO, BO)
    ended: list[bool] = []
    decider = SimpleNamespace(end_pause=lambda: ended.append(True))
    events = SimpleNamespace(note=lambda *_, **__: None)
    reactions = Reactions(room, events, decider)  # type: ignore[arg-type]

    class Pressed:
        """A reaction as it arrives: its text, in one piece."""

        def __init__(self, text: str) -> None:
            self.text = [text]

        def __aiter__(self) -> Pressed:
            return self

        async def __anext__(self) -> str:
            if not self.text:
                raise StopAsyncIteration
            return self.text.pop()

    await reactions._read(Pressed("done"), "ada__x1")  # type: ignore[arg-type]
    assert reactions._done == {"ada__x1"} and not ended
    # Ada closes the tab she pressed it in. She is still here, and still done.
    del room.remote_participants["ada__x1"]
    reactions._on_left(ADA)  # type: ignore[arg-type]
    assert reactions._done == {"ada__x1"}
    await reactions._read(Pressed("done"), "bo__x2")  # type: ignore[arg-type]
    assert ended == [True]  # every student has: the pause ends
    # When her last tab goes, so does her done.
    del room.remote_participants["ada__x1__tq7k2"]
    reactions._on_left(ADA_TOO)  # type: ignore[arg-type]
    assert reactions._done == {"bo__x2"}


async def test_one_vote_for_each_person() -> None:
    room = PretendRoom(ADA, ADA_TOO, BO)
    events = ClassEvents(room)  # type: ignore[arg-type]
    polls = Polls(room, events)  # type: ignore[arg-type]
    polls.register()
    await polls.open("Which?", ["this", "that"])
    vote = room.local_participant.rpc["ch.vote"]
    for who, option in (("ada__x1", 0), ("ada__x1__tq7k2", 1), ("bo__x2", 1)):
        assert await vote(call(who, json.dumps({"poll": polls._id, "option": option}))) == "ok"
    # Ada's second vote replaced her first: two people, two votes.
    assert sorted(polls._counts()) == [0, 2]


@pytest.mark.parametrize("option", ["-0.5", "0.9", "1.0", "true", "1e400", "NaN", '"1"', "null"])
async def test_a_vote_is_the_number_of_an_option(option: str) -> None:
    room = PretendRoom(ADA)
    polls = Polls(room, ClassEvents(room))  # type: ignore[arg-type]
    polls.register()
    await polls.open("Which?", ["this", "that"])
    vote = room.local_participant.rpc["ch.vote"]
    with pytest.raises(rtc.RpcError):
        await vote(call("ada__x1", f'{{"poll": "{polls._id}", "option": {option}}}'))
    assert polls._counts() == [0, 0]


async def test_one_hand_for_each_person() -> None:
    room = PretendRoom(ADA, ADA_TOO, BO)
    events = ClassEvents(room)  # type: ignore[arg-type]
    decider = VoiceDecider(PretendVoice(), events, gap_ms=0)  # type: ignore[arg-type]
    floor = Floor(room, events, decider)  # type: ignore[arg-type]
    floor._caller = lambda data: room.remote_participants.get(data.caller_identity)  # type: ignore[method-assign]
    assert await floor._on_hand(call("ada__x1", "up")) == "ok"
    assert await floor._on_hand(call("ada__x1__tq7k2", "up")) == "ok"
    assert len(events.floor.hands) == 1
    # Lowered from the other tab, it comes down.
    assert await floor._on_hand(call("ada__x1__tq7k2", "down")) == "ok"
    assert events.floor.hands == []


def test_classes_that_start_together_all_get_a_lecturer() -> None:
    """A class being started counts as one class, not as a full process: whichever of
    two classes is asked for first, the second is still taken."""
    from types import SimpleNamespace

    from lecturer.agent import MAX_CLASSES, LecturerServer

    def load(running: int, starting: int) -> float:
        worker = SimpleNamespace(active_jobs=[object()] * running, _reserved_slots=starting)
        return LecturerServer._get_effective_load(worker)  # type: ignore[arg-type]

    assert load(0, 0) == 0
    # The case that failed: nothing running yet, and one class being started.
    assert load(0, 1) < 0.99
    assert load(0, MAX_CLASSES - 1) < 0.99
    assert load(3, MAX_CLASSES - 4) < 0.99
    # And it is still full when it is full, however the classes are counted.
    assert load(0, MAX_CLASSES) >= 0.99
    assert load(MAX_CLASSES, 0) >= 0.99
    assert load(MAX_CLASSES - 1, 1) >= 0.99
    # LiveKit's worker still has the two things this relies on.
    from livekit.agents import AgentServer

    assert hasattr(AgentServer, "_get_effective_load")
    assert "_reserved_slots" in AgentServer._answer_availability.__code__.co_names
