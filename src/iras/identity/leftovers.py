"""Clean up what people she forgot before left behind (update 11).

Before update 10, the bin buttons on the Identity screen forgot a face or a voice, and the name when it was
the last one. Everything private she kept about that person stayed in the database, where nobody can reach it:
their memories, their facts, their calendars (the secret link too), their reminders, what those sent, and how
she talked to them. Update 10 forgets all of that for the next person. This module finds and removes what the
old bin buttons left behind.

A person she forgot is an id number that private things still carry and that is not on her list of people.
The list and the private things live in the same database, so a person who is on the list is never touched.

  memories           semantic memory, namespace  person:<id>
  facts              facts, keys  p:<id>:...
  how she talks      the setting  iras.personality.person.<id>
  calendars          calendars whose owner is <id>; the secret link goes with them
  reminders          every scheduled reminder marked [reminder:<id>]: the ones still waiting, the ones that
                     already went off, and the ones a calendar made
  phone messages     the phone messages those reminders sent (the person's id is in their payload)
  reminder notices   notices titled "Reminder for <name>" where nobody on her list has that name. A notice has
                     a title and a text and no id, so the name is the only way to tell. A name that someone
                     on her list has too is left alone: it could be theirs.

Never touched: shared things, people who are on the list, her own settings, chat messages (they are not saved
per person) and the audit log (it keeps an id number, never a name).

Two steps, so there is always a clear question first:

  preview()   counts only. It reads and never changes anything, and it never returns any text of anyone's.
              It also returns a `check`: a short fingerprint of WHICH forgotten people and WHICH notice titles
              the numbers are about.
  clean_up()  does it, but only when it is given that same `check` back. That proves that what is deleted is
              what was shown. If something changed in between (someone else was forgotten), it deletes
              nothing and says so. If a step fails, what it could not delete is still there, and pressing the
              button again finishes the job (every step can run twice).
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from iras.identity import scope
from iras.identity.forget import CALENDAR_JOB_NAME, PHONE_EVENT, Parts, _reminder_jobs, _words
from iras.v5 import reminders as reminder_marks

log = logging.getLogger(__name__)

NOTICE_START = "Reminder for "  # how the title of a person's reminder notice starts (see iras.v5.reminders.notice_title)


class Changed(Exception):
    """What is left behind is not what the question was about: someone else was forgotten in between."""

    def __init__(self) -> None:
        super().__init__("Something changed while you were deciding, so I deleted nothing. Look at the list again.")


class CleanupFailed(Exception):
    """Part of it could not be deleted. `left` names what is still there, in plain words."""

    def __init__(self, left: list[str]):
        self.left = list(left)
        super().__init__(
            "I cleaned most of it, but not " + _words(self.left) + ". It is still there. "
            "Press Clean up again to finish."
        )


# ---------- finding what is left ----------
def _blank() -> dict[str, Any]:
    return {
        "memories": 0, "facts": 0, "style": False, "calendars": 0,
        "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0, "phone_messages": 0,
    }


def _phone_events(parts: Parts) -> list[tuple[str, str]]:
    """(event id, person id) of every phone message that a person's reminder made. Reminders for everyone have no person."""
    rows = parts.db.execute("SELECT event_id, payload_json FROM v5_mobile_events WHERE kind=?", (PHONE_EVENT,), fetch="all") or []
    found: list[tuple[str, str]] = []
    for row in rows:
        row = dict(row)
        try:
            owner = json.loads(row.get("payload_json") or "{}").get("owner")
        except (ValueError, AttributeError):
            continue  # not a reminder message of ours
        if owner and isinstance(owner, str):
            found.append((str(row["event_id"]), owner))
    return found


def _by_owner(parts: Parts) -> dict[str, dict[str, Any]]:
    """Everything private that carries a person id, grouped by that id. People who are on her list are in here too."""
    groups: dict[str, dict[str, Any]] = {}

    def of(owner: str) -> dict[str, Any]:
        return groups.setdefault(owner, _blank())

    start = len(scope.NAMESPACE_PREFIX)  # a number, never text, so it is safe to write into the query
    rows = parts.semantic.db.execute(
        f"SELECT namespace, COUNT(*) AS n FROM v5_semantic_memory WHERE substr(namespace, 1, {start}) = ? GROUP BY namespace",
        (scope.NAMESPACE_PREFIX,), fetch="all",
    ) or []
    for row in rows:
        row = dict(row)
        owner = scope.namespace_owner(str(row["namespace"]))
        if owner:
            of(owner)["memories"] += int(row["n"])
    for key in parts.facts.keys_with_prefix(scope.FACT_PREFIX):
        owner, _plain = scope.split_key(str(key))
        if owner:
            of(owner)["facts"] += 1
    for key in parts.facts.keys_with_prefix(scope.PERSON_STYLE_PREFIX):
        owner = str(key)[len(scope.PERSON_STYLE_PREFIX):]
        if owner:
            of(owner)["style"] = True
    for owner, how_many in parts.agenda.owner_counts().items():
        if owner:
            of(owner)["calendars"] += how_many
    for job in parts.scheduler.list():
        parsed = reminder_marks.parse(job.get("prompt"))
        if parsed is None or not parsed[0]:
            continue  # not a reminder, or a reminder for everyone
        if str(job.get("name") or "").startswith(CALENDAR_JOB_NAME):
            of(parsed[0])["calendar_reminders"] += 1
        else:
            of(parsed[0])["reminders"] += 1
            if job.get("enabled"):
                of(parsed[0])["reminders_waiting"] += 1
    for _event_id, owner in _phone_events(parts):
        of(owner)["phone_messages"] += 1
    return groups


def _forgotten(parts: Parts) -> dict[str, dict[str, Any]]:
    """The groups whose id is not on her list of people, by id. Each one is asked about again, one by one."""
    on_the_list = {str(p["person_id"]) for p in parts.identity.people()}
    return {
        owner: group
        for owner, group in sorted(_by_owner(parts).items())
        if owner not in on_the_list and parts.identity.person(owner) is None
    }


def _old_notices(parts: Parts) -> dict[str, int]:
    """{title: how many} for the reminder notices whose name nobody on her list has. Counts only, never a text."""
    names = {str(p.get("name") or "").strip().lower() for p in parts.identity.people()}
    rows = parts.db.execute(
        f"SELECT title, COUNT(*) AS n FROM v5_notifications WHERE substr(title, 1, {len(NOTICE_START)}) = ? GROUP BY title",
        (NOTICE_START,), fetch="all",
    ) or []
    found: dict[str, int] = {}
    for row in rows:
        row = dict(row)
        title = str(row["title"])
        if title[len(NOTICE_START):].strip().lower() not in names:
            found[title] = int(row["n"])
    return found


def find(parts: Parts) -> dict[str, Any]:
    """What is left behind: {"people": {id: counts}, "notices": {title: how many}}. It changes nothing."""
    return {"people": _forgotten(parts), "notices": _old_notices(parts)}


def _check(found: dict[str, Any]) -> str:
    """WHO and WHICH notice titles, not how many. It changes when somebody else is forgotten in between, and it does
    not change when a calendar of someone already forgotten makes one more reminder meanwhile."""
    text = "\n".join(sorted(found["people"])) + "\x00" + "\n".join(sorted(found["notices"]))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------- the question ----------
def preview(parts: Parts) -> dict[str, Any]:
    """What cleaning up would delete. Only numbers. It changes nothing."""
    found = find(parts)
    groups = list(found["people"].values())
    return {
        "nothing": not found["people"] and not found["notices"],
        "people": len(groups),
        "memories": sum(g["memories"] for g in groups),
        "facts": sum(g["facts"] for g in groups),
        "styles": sum(1 for g in groups if g["style"]),
        "calendars": sum(g["calendars"] for g in groups),
        "reminders": sum(g["reminders"] for g in groups),
        "reminders_waiting": sum(g["reminders_waiting"] for g in groups),
        "calendar_reminders": sum(g["calendar_reminders"] for g in groups),
        "phone_messages": sum(g["phone_messages"] for g in groups),
        "notices": sum(found["notices"].values()),
        "check": _check(found),
    }


# ---------- the doing ----------
def clean_up(parts: Parts, check: str) -> dict[str, Any]:
    """Delete what the question was about. Raises Changed when `check` is not what is left now (nothing is deleted),
    and CleanupFailed when a step could not be done (the rest is deleted; press the button again to finish)."""
    found = find(parts)
    if not isinstance(check, str) or check != _check(found):
        raise Changed()
    gone: dict[str, int] = {
        "people": len(found["people"]), "memories": 0, "facts": 0, "styles": 0, "calendars": 0,
        "reminders": 0, "calendar_reminders": 0, "notices": 0, "phone_messages": 0,
    }
    left: list[str] = []

    def attempt(label: str, work) -> None:
        try:
            work()
        except Exception as exc:  # noqa: BLE001 - whatever went wrong, what is left stays and the button can be pressed again
            log.warning("could not clean up %s of a forgotten person (%s)", label, type(exc).__name__)  # never the text of anything
            if label not in left:
                left.append(label)

    def one(owner: str, group: dict[str, Any]) -> None:
        def calendars() -> None:
            out = parts.agenda.forget_owner(owner)  # first: from now on a sync cannot make a new reminder for it
            gone["calendars"] += out["calendars"]
            gone["calendar_reminders"] += out["reminders"]

        def reminders() -> None:
            mine, from_calendars = _reminder_jobs(parts, owner)
            for job in mine + from_calendars:
                parts.scheduler.delete(job["job_id"])
            gone["reminders"] += len(mine)
            gone["calendar_reminders"] += len(from_calendars)

        def phone_messages() -> None:
            for event_id, who in _phone_events(parts):
                if who == owner:
                    parts.db.execute("DELETE FROM v5_mobile_event_deliveries WHERE event_id=?", (event_id,))
                    parts.db.execute("DELETE FROM v5_mobile_events WHERE event_id=?", (event_id,))
                    gone["phone_messages"] += 1

        def memories() -> None:
            gone["memories"] += scope.forget_own_memories(parts.semantic, owner)

        def facts() -> None:
            gone["facts"] += scope.forget_own_facts(parts.facts, owner)

        def style() -> None:
            parts.personality.forget_person(owner)
            gone["styles"] += 1 if group["style"] else 0

        steps = [("reminders", reminders), ("phone messages", phone_messages), ("memories", memories),
                 ("facts", facts), ("how she talks to them", style)]
        if group["calendars"]:  # only when there is one: a calendar owner is always a well-formed id
            steps.insert(0, ("calendars", calendars))
        for label, work in steps:
            attempt(label, work)

    def notices() -> None:
        for title in found["notices"]:
            row = parts.db.execute("SELECT COUNT(*) AS n FROM v5_notifications WHERE title=?", (title,), fetch="one")
            gone["notices"] += int(dict(row).get("n", 0)) if row else 0
            parts.db.execute("DELETE FROM v5_notifications WHERE title=?", (title,))

    for owner, group in found["people"].items():
        one(owner, group)
    attempt("reminder notices", notices)
    if left:
        raise CleanupFailed(left)
    return {"cleaned": True, "deleted": gone}
