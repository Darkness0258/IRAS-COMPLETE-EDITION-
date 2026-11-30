"""Forget a person completely (update 10).

Until now, forgetting a person (the bin buttons on the Identity screen) deleted their face, their voice and
their name, and since update 9 how she talks to them. Everything private she kept about them stayed in the
database, where nobody could reach it any more. This module forgets all of it:

  face and voice numbers, and the name       the identity store
  memories only they can use                 semantic memory, namespace  person:<id>
  facts only they can use                    facts, keys  p:<id>:...
  how she talks to them                      the setting  iras.personality.person.<id>
  their calendars, the secret link too       calendars whose owner is <id>, and their reminder records
  their reminders                            every scheduled reminder marked [reminder:<id>]: the ones still waiting,
                                             the ones that already went off, the ones their calendars made, the
                                             notices those sent, and the phone messages they made

Never touched: shared memories, facts, calendars and reminders; other people; her own settings; chat messages
(they are not saved per person, so there is nothing to pick out); the audit log (it keeps an id number, never a name).

Two steps, so there is always a clear question first:

  preview()            counts only. It reads and never changes anything, and it never returns any text of theirs.
  forget_everything()  does it. The NAME GOES LAST. If a step fails, the person is still on the list, nothing is
                       out of reach, and pressing the button again finishes the job (every step can run twice).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from iras.identity import scope
from iras.v5 import reminders as reminder_marks

log = logging.getLogger(__name__)

CALENDAR_JOB_NAME = "Calendar: "  # how a job made by a calendar is named (see iras.agenda.service)
PHONE_EVENT = "reminder.due"      # the kind of phone message a reminder sends (see iras.v5.reminders)


@dataclass
class Parts:
    """Where each kind of thing is kept. The server fills this in; tests can fill it with small ones."""

    identity: Any     # IdentityStore: people, faceprints, voiceprints
    facts: Any        # the facts store (MemoryStore or PostgresMemoryStore)
    semantic: Any     # SemanticMemory: the Memory screen
    scheduler: Any    # PersistentScheduler: reminders are jobs in it
    agenda: Any       # AgendaService: calendars
    personality: Any  # AdaptivePersonality: how she talks to each person
    db: Any           # the database of the v5 layer: reminder notices and phone messages are rows in it


class ForgetFailed(Exception):
    """Part of it could not be forgotten. `left` names what is still there, in plain words."""

    def __init__(self, left: list[str]):
        self.left = list(left)
        super().__init__(
            "I forgot most of it, but not " + _words(self.left) + ". They are still on her list. "
            "Press Forget completely again to finish."
        )


def _words(items: list[str]) -> str:
    """["a"] -> "a", ["a", "b"] -> "a and b", ["a", "b", "c"] -> "a, b and c"."""
    if not items:
        return "everything"
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


# ---------- finding what belongs to one person ----------
def _reminder_jobs(parts: Parts, person_id: str) -> tuple[list[dict], list[dict]]:
    """(reminders the person made, reminders their calendars made). Every scheduled job that carries their
    marker counts, also one that already went off or was switched off: it still holds the text."""
    mine: list[dict] = []
    from_calendars: list[dict] = []
    for job in parts.scheduler.list():
        if reminder_marks.owned_by(job.get("prompt"), person_id):
            (from_calendars if str(job.get("name") or "").startswith(CALENDAR_JOB_NAME) else mine).append(job)
    return mine, from_calendars


def _notice_title(parts: Parts, person: dict) -> str | None:
    """The title that the notices of this person's reminders carry, or None when it could be somebody else's
    too (another person with the same name, or no real name). A notice has a title and a text, no person id."""
    name = str(person.get("name") or "")
    if not name.strip() or name.strip().lower() == "someone":
        return None
    for other in parts.identity.people():
        if other["person_id"] != person["person_id"] and str(other.get("name") or "").strip().lower() == name.strip().lower():
            return None
    return reminder_marks.notice_title(name)


def _count(parts: Parts, sql: str, params: tuple) -> int:
    row = parts.db.execute(sql, params, fetch="one")
    return int(dict(row).get("n", 0)) if row else 0


def _phone_event_ids(parts: Parts, person_id: str) -> list[str]:
    """The phone messages that one person's reminders made. They carry the person's id in their payload."""
    rows = parts.db.execute("SELECT event_id, payload_json FROM v5_mobile_events WHERE kind=?", (PHONE_EVENT,), fetch="all") or []
    found: list[str] = []
    for row in rows:
        try:
            if json.loads(dict(row).get("payload_json") or "{}").get("owner") == person_id:
                found.append(str(dict(row)["event_id"]))
        except (ValueError, AttributeError):
            continue  # not a reminder message of ours
    return found


# ---------- the question ----------
def preview(person_id: str, parts: Parts) -> dict[str, Any]:
    """What forgetting this person completely would delete. Only counts, and the name that is already on the
    list. Never a memory, a fact, an event title or a reminder text. It changes nothing."""
    person = parts.identity.person(person_id)
    if person is None:
        raise LookupError(person_id)
    row = next((p for p in parts.identity.people() if p["person_id"] == person_id), {})
    mine, from_calendars = _reminder_jobs(parts, person_id)
    return {
        "person_id": person_id,
        "name": person["name"],
        "faces": int(row.get("faces") or 0),
        "voices": int(row.get("voices") or 0),
        "memories": scope.count_own_memories(parts.semantic, person_id),
        "facts": scope.count_own_facts(parts.facts, person_id),
        "style": bool(parts.personality.person_view(person_id).get("own")),
        "calendars": int(parts.agenda.feed_count((person_id,))),
        "reminders": len(mine),
        "reminders_waiting": sum(1 for job in mine if job.get("enabled")),
        "calendar_reminders": len(from_calendars),
    }


# ---------- the doing ----------
def forget_everything(person_id: str, parts: Parts) -> dict[str, Any]:
    """Forget a person completely. Returns how much was deleted. Raises ForgetFailed when something could not
    be, and then the person is still on the list so the same call can be made again."""
    person = parts.identity.person(person_id)
    if person is None:
        raise LookupError(person_id)
    seen = preview(person_id, parts)  # faces and voices are counted before they go
    gone: dict[str, Any] = {
        "faces": 0, "voices": 0, "memories": 0, "facts": 0, "style": False,
        "calendars": 0, "reminders": 0, "calendar_reminders": 0, "notices": 0, "phone_messages": 0,
    }
    left: list[str] = []

    def calendars() -> None:
        out = parts.agenda.forget_owner(person_id)  # first: from now on a sync cannot make a new reminder for it
        gone["calendars"] = out["calendars"]
        gone["calendar_reminders"] += out["reminders"]

    def reminders() -> None:
        mine, from_calendars = _reminder_jobs(parts, person_id)
        for job in mine + from_calendars:
            parts.scheduler.delete(job["job_id"])
        gone["reminders"] = len(mine)
        gone["calendar_reminders"] += len(from_calendars)

    def notices() -> None:
        title = _notice_title(parts, person)
        if title is None:
            return  # it could be somebody else's notice, and a notice has no person id: it is left alone
        gone["notices"] = _count(parts, "SELECT COUNT(*) AS n FROM v5_notifications WHERE title=?", (title,))
        parts.db.execute("DELETE FROM v5_notifications WHERE title=?", (title,))

    def phone_messages() -> None:
        found = _phone_event_ids(parts, person_id)
        for event_id in found:
            parts.db.execute("DELETE FROM v5_mobile_event_deliveries WHERE event_id=?", (event_id,))
            parts.db.execute("DELETE FROM v5_mobile_events WHERE event_id=?", (event_id,))
        gone["phone_messages"] = len(found)

    def memories() -> None:
        gone["memories"] = scope.forget_own_memories(parts.semantic, person_id)

    def facts() -> None:
        gone["facts"] = scope.forget_own_facts(parts.facts, person_id)

    def style() -> None:
        gone["style"] = bool(parts.personality.forget_person(person_id))

    # every step is tried, even when an earlier one failed, so one problem leaves as little behind as possible
    for label, work in (
        ("calendars", calendars), ("reminders", reminders), ("reminder notices", notices), ("phone messages", phone_messages),
        ("memories", memories), ("facts", facts), ("how she talks to them", style),
    ):
        try:
            work()
        except Exception as exc:  # noqa: BLE001 - whatever went wrong, the person stays on the list and can be forgotten again
            log.warning("could not forget %s of a person (%s)", label, type(exc).__name__)  # never the text of anything
            left.append(label)
    if left:
        raise ForgetFailed(left)

    parts.identity.delete_person(person_id)  # last: the face, the voice and the name
    gone["faces"], gone["voices"] = seen["faces"], seen["voices"]
    return {"forgot": "everything", "person_id": person_id, "deleted": gone}
