"""Who is in the room: counted as tabs, or as people.

A tab is one connection to the room. LiveKit calls it a participant, and it has an
identity. A person is who a tab belongs to. Someone in the class in two tabs (or
windows) is two tabs and one person: the join server puts the same `ch.person` on
every tab of theirs, and the role it gave them (`ch.role`), in attributes that only
our server can set. With real accounts, a person would be the account.

Which to count depends on what is being done:

    tabs      what is done to a connection. A microphone's permission, an event sent
              to one browser, and a browser sent to a group's room are each a tab's:
              LiveKit knows nothing of people, and every tab of a student must be
              told where to go.
    people    what a human is or does. A vote, a raised hand and pressing done are a
              person's. So is being a student who is here, and being a helper who is
              supervising: one helper in two tabs is one helper.

Everything here says which it gives: the ones ending in `_tabs` give connections, the
others give people, as the text that `person_of` gives. The lecturer itself, the
lecturers of other rooms, and the hidden connection that keeps a split class's room
open (`KEEPER`, see `groups.py`) are neither.
"""

from __future__ import annotations

from livekit import rtc

ROLE_ATTR = "ch.role"
PERSON_ATTR = "ch.person"  # who this is: the same on every tab of one person
STAFF = ("helper", "guest")
KEEPER = "ch-keeper"  # the hidden connection that keeps the main room open


def person_of(participant: rtc.Participant | None, identity: str = "") -> str:
    """Who this tab belongs to. `identity` is the answer for a tab that has gone (its
    own identity is then the best that is known)."""
    if participant is None:
        return identity
    return participant.attributes.get(PERSON_ATTR, "") or participant.identity


def role_of(participant: rtc.Participant | None) -> str:
    """student, helper or guest. Read from the token-set attribute."""
    role = participant.attributes.get(ROLE_ATTR, "") if participant else ""
    return role if role in STAFF else "student"


# -- tabs: connections ------------------------------------------------------------------


def tabs(room: rtc.Room) -> list[rtc.RemoteParticipant]:
    """Every tab a human has open on this room, staff's included."""
    agent = rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
    here = room.remote_participants.values()
    return [p for p in here if p.kind != agent and p.identity != KEEPER]


def student_tabs(room: rtc.Room) -> list[rtc.RemoteParticipant]:
    return [p for p in tabs(room) if role_of(p) == "student"]


def staff_tabs(room: rtc.Room) -> list[rtc.RemoteParticipant]:
    return [p for p in tabs(room) if role_of(p) in STAFF]


# -- people -----------------------------------------------------------------------------


def people(room: rtc.Room) -> set[str]:
    """Everyone here, staff included: is there anybody to speak to at all?"""
    return {person_of(p) for p in tabs(room)}


def students(room: rtc.Room) -> set[str]:
    """The students here. A helper is not one."""
    return {person_of(p) for p in student_tabs(room)}


def staff(room: rtc.Room) -> set[str]:
    """The helpers and guests here."""
    return {person_of(p) for p in staff_tabs(room)}


def tabs_of(room: rtc.Room, who: str) -> list[rtc.RemoteParticipant]:
    """The tabs this person has open here."""
    return [p for p in tabs(room) if person_of(p) == who]
