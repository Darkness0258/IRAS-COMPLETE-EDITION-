"""Forget a person completely (update 10).

Forgetting a person used to delete their face, voice and name (and, since update 9, their talking style). Everything
private she kept about them stayed in the database where nobody could reach it. Now there is a way to forget all of it:

  their memories and facts, their calendars (the secret link too), their reminders (waiting, already gone off, made by
  their calendars, and the notices and phone messages those sent), how she talks to them, and then the person.

These tests use the real stores on small throwaway databases. The strongest one dumps EVERY table of both databases after
the person is forgotten and looks for any trace of them. The others check what must NOT go (shared things and other
people), that the name goes last so a failure can be retried, the two routes, and the real cloud server.
"""
import json
import socket
import sqlite3
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_agenda as base  # noqa: E402  (a small sample calendar)

from iras.agenda.service import AgendaError, AgendaService, SYNC_PROMPT  # noqa: E402
from iras.identity import forget, routes as identity_routes, scope, store as ids  # noqa: E402
from iras.identity.scope import PERSON_STYLE_PREFIX, Scope  # noqa: E402
from iras.memory.postgres_store import PostgresMemoryStore  # noqa: E402
from iras.memory.store import MemoryStore  # noqa: E402
from iras.personality.adaptive import AdaptivePersonality  # noqa: E402
from iras.v5 import reminders as rem  # noqa: E402
from iras.v5.mobile import MobileCompanionHub  # noqa: E402
from iras.v5.notifications import NotificationCenter  # noqa: E402
from iras.v5.scheduler import PersistentScheduler  # noqa: E402
from iras.v5.semantic_memory import SemanticMemory  # noqa: E402

NOW = datetime(2026, 10, 24, 10, 10, tzinfo=timezone.utc)
SOON = (NOW + timedelta(hours=5)).isoformat()
A_URL, B_URL, SHARED_URL = "https://example.com/zz-alice-link/basic.ics", "https://example.com/zz-bob-link/basic.ics", "https://example.com/shared-link/basic.ics"
SHORT = "make it short and simple"


class FakeDB:
    """Same call style as the project's SQLiteDB: execute(sql, params, fetch=None|"one"|"all")."""

    def __init__(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

    def execute(self, sql, params=(), fetch=None):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        if fetch == "one":
            row = cur.fetchone()
            return dict(row) if row else None
        if fetch == "all":
            return [dict(r) for r in cur.fetchall()]
        return None


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    """No real network lookups: every address is a public one."""
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])


@pytest.fixture(autouse=True)
def nobody():
    previous = scope.set_current(Scope())
    yield
    scope.set_current(previous)


def unit(seed, size=512):
    v = np.random.default_rng(seed).normal(size=size).astype(np.float32)
    return v / np.linalg.norm(v)


class World:
    """One small IRAS: every store that holds something about a person."""

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.db = FakeDB()
        self.facts = MemoryStore(tmp_path / "facts.db")
        self.identity = ids.IdentityStore(self.db)
        self.semantic = SemanticMemory(self.db)
        self.scheduler = PersistentScheduler(self.db)
        self.agenda = AgendaService(self.db, self.scheduler, fetch=lambda url: base.feed(), now=lambda: NOW)
        self.personality = AdaptivePersonality(self.facts)
        self.notices = NotificationCenter(self.db)
        self.phone = MobileCompanionHub(self.db)
        self.parts = forget.Parts(identity=self.identity, facts=self.facts, semantic=self.semantic, scheduler=self.scheduler,
                                  agenda=self.agenda, personality=self.personality, db=self.db)

    def person(self, name, seed):
        pid = self.identity.add_person(name)["person_id"]
        for n in range(2):
            self.identity.add_face(pid, unit(seed * 10 + n))
        self.identity.add_voice(pid, unit(seed * 10 + 5, 256))
        return pid

    def own_things(self, pid, tag):
        """Everything private for one person, each with a text that says whose it is."""
        with scope.use(Scope("person", pid)):
            scope.remember_fact(self.facts, "likes", f"ZZ-{tag}-fact-1")
            scope.remember_fact(self.facts, "pet", f"ZZ-{tag}-fact-2")
            for n in (1, 2, 3):
                scope.remember_memory(self.semantic, f"ZZ-{tag}-memory-{n}")
            for _ in range(3):
                self.personality.observe_user(SHORT)  # a style of their own
        self.agenda.add_feed({"A": A_URL, "B": B_URL}[tag[0]], name=f"ZZ-{tag}-calendar", owner=pid)  # makes one reminder
        waiting = self.scheduler.add(name=f"Reminder: ZZ-{tag}-waiting", prompt=f"[reminder:{pid}] ZZ-{tag}-waiting", next_run=SOON)
        done = self.scheduler.add(name=f"Reminder: ZZ-{tag}-done", prompt=f"[reminder:{pid}] ZZ-{tag}-done", next_run=NOW.isoformat())
        name = (self.identity.person(pid) or {}).get("name")
        rem.deliver(done["prompt"], done, self.notices, self.phone, owner_name=lambda i: name)  # a notice and a phone message
        self.scheduler.finish(done["job_id"], result="Reminder delivered.")
        old = self.scheduler.add(name=f"Calendar: ZZ-{tag}-old event", prompt=f"[reminder:{pid}] ZZ-{tag}-old event starts", next_run=NOW.isoformat())
        self.scheduler.finish(old["job_id"], result="Reminder delivered.")  # an old one a calendar made, that nothing tidied
        return waiting

    def shared_things(self):
        scope.remember_fact(self.facts, "colour", "ZZ-SHARED-fact")
        scope.remember_memory(self.semantic, "ZZ-SHARED-memory")
        self.facts.remember("iras.some.setting", "ZZ-SHARED-setting")
        for _ in range(3):
            self.personality.observe_user(SHORT)  # the shared style
        self.agenda.add_feed(SHARED_URL, name="ZZ-SHARED-calendar", owner="")
        job = self.scheduler.add(name="Reminder: ZZ-SHARED", prompt="[reminder] ZZ-SHARED reminder", next_run=SOON)
        self.notices.notify("Reminder", "ZZ-SHARED notice")
        self.phone.push_event("reminder.due", {"text": "ZZ-SHARED phone", "schedule_id": job["job_id"]})


@pytest.fixture()
def world(tmp_path):
    return World(tmp_path)


def rows(w, sql, params=()):
    return w.db.execute(sql, params, fetch="all")


def dump(w):
    """Every row of every table of both databases, as text. For a search that must find nothing."""
    text = []
    facts_file = sqlite3.connect(w.tmp / "facts.db")
    try:
        for conn in (w.db.conn, facts_file):
            conn.row_factory = sqlite3.Row
            for t in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                for r in conn.execute(f'SELECT * FROM "{t["name"]}"').fetchall():
                    text.append(json.dumps(dict(r), default=str))
    finally:
        facts_file.close()  # Windows keeps a file locked while a connection to it is open
    return "\n".join(text)


def keep_safe(w, pid):
    """Everything that is NOT this person's, in a form that can be compared before and after."""
    mine = f"[reminder:{pid}]"
    return {
        "facts": sorted((r["key"], r["value"]) for r in w.facts.all_facts(500) if not r["key"].startswith(f"p:{pid}:") and r["key"] != PERSON_STYLE_PREFIX + pid),
        "memories": sorted((r["namespace"], r["text"]) for r in rows(w, "SELECT namespace, text FROM v5_semantic_memory") if r["namespace"] != f"person:{pid}"),
        "calendars": sorted((r["name"], r["owner"]) for r in rows(w, "SELECT name, owner FROM agenda_feeds") if r["owner"] != pid),
        "jobs": sorted((r["name"], r["prompt"], r["enabled"]) for r in rows(w, "SELECT name, prompt, enabled FROM v5_scheduled_jobs") if not r["prompt"].startswith(mine)),
        "notices": sorted((r["title"], r["body"]) for r in rows(w, "SELECT title, body FROM v5_notifications") if r["title"] != rem.notice_title("Alice")),
        "phone": sorted(r["payload_json"] for r in rows(w, "SELECT payload_json FROM v5_mobile_events") if f'"owner": "{pid}"' not in r["payload_json"]),
        "people": sorted((p["name"], p["faces"], p["voices"]) for p in w.identity.people() if p["person_id"] != pid),
    }


def alice_and_bob(w):
    alice, bob = w.person("Alice", 1), w.person("Bob", 2)
    w.shared_things()
    w.own_things(alice, "ALICE")
    w.own_things(bob, "BOB")
    return alice, bob


# ---------- the question: what would go ----------
def test_the_question_counts_everything_and_changes_nothing(world):
    alice, bob = alice_and_bob(world)
    before = dump(world)
    seen = forget.preview(alice, world.parts)
    assert seen == {
        "person_id": alice, "name": "Alice", "faces": 2, "voices": 1, "memories": 3, "facts": 2, "style": True,
        "calendars": 1, "reminders": 2, "reminders_waiting": 1, "calendar_reminders": 2,  # the calendar made one; one old one is left over
    }
    assert dump(world) == before  # reading it changed nothing, not even a last_sync
    # only numbers and the name that is already on the list: not one word of what she knows about them
    assert "ZZ-" not in json.dumps(seen) and "example.com" not in json.dumps(seen)
    assert all(isinstance(v, (int, bool, str)) for v in seen.values())


def test_a_person_with_nothing_private_has_a_question_of_zeros(world):
    pid = world.person("Quiet", 3)
    seen = forget.preview(pid, world.parts)
    assert {k: v for k, v in seen.items() if k not in ("person_id", "name")} == {
        "faces": 2, "voices": 1, "memories": 0, "facts": 0, "style": False, "calendars": 0, "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0,
    }


def test_an_unknown_person_has_no_question(world):
    with pytest.raises(LookupError):
        forget.preview("per_nobody", world.parts)
    with pytest.raises(LookupError):
        forget.forget_everything("per_nobody", world.parts)


# ---------- the doing ----------
def test_forgetting_a_person_leaves_no_trace_of_them_anywhere(world):
    alice, bob = alice_and_bob(world)
    assert "ZZ-ALICE" in dump(world) and alice in dump(world)  # the search can find them while they are there
    safe = keep_safe(world, alice)

    done = forget.forget_everything(alice, world.parts)
    assert done["forgot"] == "everything" and done["person_id"] == alice
    assert done["deleted"] == {
        "faces": 2, "voices": 1, "memories": 3, "facts": 2, "style": True, "calendars": 1,
        "reminders": 2, "calendar_reminders": 2, "notices": 1, "phone_messages": 1,
    }

    text = dump(world)
    for trace in ("ZZ-ALICE", alice, "zz-alice-link", "Alice"):
        assert trace not in text, trace  # not the secret texts, not the id, not the calendar link, not the name
    assert world.identity.person(alice) is None
    assert world.identity.samples() and all(pid != alice for pid, _ in world.identity.samples())
    assert world.identity.voice_samples() and all(pid != alice for pid, _ in world.identity.voice_samples())
    assert keep_safe(world, alice) == safe  # and nothing that is not theirs changed: not one row


def test_shared_things_and_other_people_are_never_touched(world):
    alice, bob = alice_and_bob(world)
    forget.forget_everything(alice, world.parts)
    assert forget.preview(bob, world.parts) == {  # Bob has everything he had
        "person_id": bob, "name": "Bob", "faces": 2, "voices": 1, "memories": 3, "facts": 2, "style": True,
        "calendars": 1, "reminders": 2, "reminders_waiting": 1, "calendar_reminders": 2,
    }
    text = dump(world)
    for kept in ("ZZ-SHARED-fact", "ZZ-SHARED-memory", "ZZ-SHARED-setting", "ZZ-SHARED-calendar", "ZZ-SHARED reminder", "ZZ-SHARED notice", "ZZ-SHARED phone", "ZZ-BOB-memory-1", "zz-bob-link"):
        assert kept in text, kept
    assert world.facts.get_fact("iras.personality.adaptive.v1") is not None  # the shared style is still there


def test_the_secret_calendar_link_and_every_reminder_it_made_are_really_deleted_not_just_switched_off(world):
    alice, bob = alice_and_bob(world)
    ids_before = {r["job_id"] for r in rows(world, "SELECT job_id FROM v5_scheduled_jobs WHERE prompt LIKE ?", (f"[reminder:{alice}]%",))}
    assert len(ids_before) == 4  # the one the calendar made, one waiting, one that went off, one old one
    mine = next(f["feed_id"] for f in world.agenda.feeds() if f["owner"] == alice)
    theirs = next(f["feed_id"] for f in world.agenda.feeds() if f["owner"] == bob)
    world.agenda.events(days=7)  # reads every calendar, so each is kept in memory for a short while
    assert {mine, theirs} <= set(world.agenda._cache)
    forget.forget_everything(alice, world.parts)
    assert rows(world, "SELECT job_id FROM v5_scheduled_jobs WHERE prompt LIKE ?", (f"[reminder:{alice}]%",)) == []
    assert rows(world, "SELECT * FROM agenda_feeds WHERE owner=?", (alice,)) == []
    assert rows(world, "SELECT * FROM agenda_reminders WHERE job_id IN (%s)" % ",".join("?" * len(ids_before)), tuple(ids_before)) == []
    assert mine not in world.agenda._cache and theirs in world.agenda._cache  # nothing of theirs is kept in memory either, and nothing of anyone else's is dropped


def test_the_calendar_cannot_bring_their_reminders_back(world):
    alice, bob = alice_and_bob(world)
    forget.forget_everything(alice, world.parts)
    world.agenda.sync_all()  # the 15 minute sync
    assert rows(world, "SELECT * FROM v5_scheduled_jobs WHERE prompt LIKE ?", (f"[reminder:{alice}]%",)) == []
    assert alice not in dump(world)


def test_the_calendar_sync_keeps_running_while_other_calendars_exist_and_stops_with_the_last(world):
    alice, bob = alice_and_bob(world)  # also a shared calendar and Bob's
    sync = lambda: [j for j in world.scheduler.list(enabled_only=True) if j["prompt"] == SYNC_PROMPT]  # noqa: E731
    assert len(sync()) == 1
    forget.forget_everything(alice, world.parts)
    assert len(sync()) == 1  # others still have calendars
    forget.forget_everything(bob, world.parts)
    assert len(sync()) == 1  # the shared calendar is still there
    world.agenda.remove_feed(next(f["feed_id"] for f in world.agenda.feeds() if f["owner"] == ""))
    assert sync() == []


def test_the_shared_calendars_are_never_forgotten_this_way(world):
    world.shared_things()
    with pytest.raises(AgendaError):
        world.agenda.forget_owner("")
    assert [f["name"] for f in world.agenda.feeds()] == ["ZZ-SHARED-calendar"]


def test_nothing_is_left_half_done_a_failure_keeps_the_person_and_pressing_again_finishes(world, monkeypatch):
    alice, bob = alice_and_bob(world)
    real_delete = world.scheduler.delete
    monkeypatch.setattr(world.scheduler, "delete", lambda job_id: (_ for _ in ()).throw(RuntimeError("database is down")))
    with pytest.raises(forget.ForgetFailed) as hurt:
        forget.forget_everything(alice, world.parts)
    assert hurt.value.left == ["calendars", "reminders"]
    assert str(hurt.value) == ("I forgot most of it, but not calendars and reminders. They are still on her list. "
                               "Press Forget completely again to finish.")
    assert world.identity.person(alice) is not None  # still on the list, with their face, so it can be tried again
    assert forget.preview(alice, world.parts)["faces"] == 2
    assert forget.preview(alice, world.parts)["memories"] == 0  # the steps that could run did run
    assert forget.preview(alice, world.parts)["calendars"] == 1  # and the one that could not is still there to retry

    monkeypatch.setattr(world.scheduler, "delete", real_delete)  # the problem is gone
    forget.forget_everything(alice, world.parts)
    for trace in ("ZZ-ALICE", alice, "zz-alice-link", "Alice"):
        assert trace not in dump(world), trace
    with pytest.raises(LookupError):
        forget.forget_everything(alice, world.parts)  # a third press finds nobody
    assert forget.preview(bob, world.parts)["memories"] == 3


def test_a_name_only_person_with_no_face_or_voice_can_be_forgotten_too(world):
    pid = world.identity.add_person("Ghost")["person_id"]  # a name left over from a teaching that failed
    assert world.identity.people()[0]["faces"] == 0
    assert forget.forget_everything(pid, world.parts)["deleted"]["faces"] == 0
    assert world.identity.people() == []


def test_notices_of_a_name_that_two_people_share_are_left_alone(world):
    first = world.person("Sam", 4)
    second = world.person("sam", 5)  # the same name, to her eyes: a notice has a title and a text, no person id
    world.own_things(first, "ALICE")
    world.notices.notify(rem.notice_title("Sam"), "ZZ-SAM-notice")
    done = forget.forget_everything(first, world.parts)
    assert done["deleted"]["notices"] == 0
    assert "ZZ-SAM-notice" in dump(world)  # it could be either person's, so it stays
    assert world.identity.person(second) is not None


def test_a_person_called_someone_cannot_wipe_the_notices_of_reminders_with_no_name(world):
    pid = world.person("Someone", 6)
    world.notices.notify(rem.notice_title(""), "ZZ-NAMELESS-notice")  # what a reminder for an unknown person says
    assert forget.forget_everything(pid, world.parts)["deleted"]["notices"] == 0
    assert "ZZ-NAMELESS-notice" in dump(world)


def test_only_phone_messages_that_carry_their_id_go(world):
    alice, bob = alice_and_bob(world)
    world.phone.push_event("reminder.due", {"text": "ZZ-NOT-A-REMINDER-OWNER", "schedule_id": "x"})  # for everyone: no owner
    world.phone.push_event("approval.requested", {"owner": alice, "text": "ZZ-OTHER-KIND"})        # another kind of message
    forget.forget_everything(alice, world.parts)
    text = dump(world)
    assert "ZZ-NOT-A-REMINDER-OWNER" in text and "ZZ-OTHER-KIND" in text and "ZZ-BOB-done" in text
    assert "ZZ-ALICE-done" not in text
    # the delivery records of the deleted messages are gone too: none points at a message that is not there
    assert rows(world, "SELECT d.event_id FROM v5_mobile_event_deliveries d LEFT JOIN v5_mobile_events e ON e.event_id=d.event_id WHERE e.event_id IS NULL") == []


def test_a_broken_phone_message_is_skipped_not_fatal(world):
    alice, _ = alice_and_bob(world)
    world.db.execute("INSERT INTO v5_mobile_events VALUES(?,?,?,?,?,0)", ("ev_bad", None, "reminder.due", "not json at all", "2026-10-24T00:00:00+00:00"))
    world.db.execute("INSERT INTO v5_mobile_events VALUES(?,?,?,?,?,0)", ("ev_list", None, "reminder.due", "[1, 2]", "2026-10-24T00:00:00+00:00"))
    forget.forget_everything(alice, world.parts)
    assert {r["event_id"] for r in rows(world, "SELECT event_id FROM v5_mobile_events WHERE event_id IN ('ev_bad','ev_list')")} == {"ev_bad", "ev_list"}


# ---------- the smaller parts ----------
def test_facts_are_found_by_prefix_not_by_a_pattern(tmp_path):
    facts = MemoryStore(tmp_path / "f.db")
    for key in ("p:per_a:x", "p:per_a:y", "p:per_ab:x", "p:perXa:x", "p:per_a", "iras.personality.person.per_a", "plain"):
        facts.remember(key, "v")
    assert facts.count_facts_with_prefix("p:per_a:") == 2  # _ is not a wildcard, and per_ab is another person
    assert facts.forget_facts_with_prefix("p:per_a:") == 2
    assert sorted(r["key"] for r in facts.all_facts(50)) == sorted(["iras.personality.person.per_a", "p:per_a", "p:per_ab:x", "p:perXa:x", "plain"])
    assert facts.forget_facts_with_prefix("p:per_a:") == 0  # nothing left: not an error
    with pytest.raises(ValueError):  # an empty prefix would delete everything
        facts.forget_facts_with_prefix("")
    with pytest.raises(ValueError):
        facts.count_facts_with_prefix("")


def test_one_persons_facts_never_catch_another_whose_id_starts_the_same(tmp_path):
    facts = MemoryStore(tmp_path / "f.db")
    facts.remember(scope.own_key("per_a", "x"), "ZZ-A")
    facts.remember(scope.own_key("per_ab", "x"), "ZZ-AB")  # another person: per_a is only the start of per_ab
    assert scope.count_own_facts(facts, "per_a") == 1 and scope.forget_own_facts(facts, "per_a") == 1
    assert facts.get_fact(scope.own_key("per_ab", "x")) == "ZZ-AB"


def test_more_than_five_hundred_facts_all_go(tmp_path):
    facts = MemoryStore(tmp_path / "f.db")
    for n in range(620):
        facts.remember(scope.own_key("per_big", f"k{n}"), "v")
    facts.remember("keep", "v")
    assert scope.count_own_facts(facts, "per_big") == 620
    assert scope.forget_own_facts(facts, "per_big") == 620  # the old claim and share code reads only 500 at a time; this does not
    assert [r["key"] for r in facts.all_facts(500)] == ["keep"]


def test_forgetting_own_facts_and_memories_needs_a_person(tmp_path):
    facts = MemoryStore(tmp_path / "f.db")
    facts.remember("keep", "v")
    assert scope.forget_own_facts(facts, "") == 0 and scope.count_own_facts(facts, "") == 0
    assert scope.forget_own_memories(types.SimpleNamespace(db=FakeDB()), "") == 0
    assert [r["key"] for r in facts.all_facts(10)] == ["keep"]


def test_the_postgres_store_asks_for_the_same_thing_in_its_own_words():
    """No database here, so this checks the two questions it would send. (The real run is on test day.)"""
    calls = []

    class Spy(PostgresMemoryStore):
        def __init__(self):
            import threading
            self._lock = threading.RLock()

        def _run(self, sql, params=None, *, fetch=None):
            calls.append((" ".join(sql.split()), params, fetch))
            return {"n": 3} if fetch == "one" else None

    store = Spy()
    assert store.count_facts_with_prefix("p:per_a:") == 3
    assert store.forget_facts_with_prefix("p:per_a:") == 3
    assert calls == [
        ("SELECT COUNT(*) AS n FROM facts WHERE substr(key, 1, %s::integer) = %s", (8, "p:per_a:"), "one"),
        ("SELECT COUNT(*) AS n FROM facts WHERE substr(key, 1, %s::integer) = %s", (8, "p:per_a:"), "one"),
        ("DELETE FROM facts WHERE substr(key, 1, %s::integer) = %s", (8, "p:per_a:"), None),
    ]
    assert all("LIKE" not in sql.upper() for sql, _, _ in calls)  # a pattern would treat _ as a wildcard
    for bad in (lambda: store.count_facts_with_prefix(""), lambda: store.forget_facts_with_prefix("")):
        with pytest.raises(ValueError):
            bad()


def test_a_reminder_belongs_to_one_person_only_if_its_marker_says_so():
    assert rem.owned_by("[reminder:per_a] x", "per_a")
    assert rem.owned_by("[Reminder:per_a]   x", "per_a")
    assert not rem.owned_by("[reminder:per_ab] x", "per_a")   # another person
    assert not rem.owned_by("[reminder] x", "per_a")          # for everyone
    assert not rem.owned_by("[reminder] x", "")               # no person: nothing belongs to nobody
    assert not rem.owned_by("hello", "per_a") and not rem.owned_by(None, "per_a")
    assert rem.notice_title("Sara") == "Reminder for Sara" and rem.notice_title("") == "Reminder for someone" and rem.notice_title(None) == "Reminder for someone"


def test_the_notice_title_is_the_one_the_reminder_really_uses(world):
    """If the title ever changes, forgetting would quietly stop finding the notices. So deliver() and forgetting share one function."""
    pid = world.person("Sara", 7)
    job = world.scheduler.add(name="Reminder: x", prompt=f"[reminder:{pid}] x", next_run=NOW.isoformat())
    rem.deliver(job["prompt"], job, world.notices, None, owner_name=lambda i: "Sara")
    assert [n["title"] for n in world.notices.list()] == [rem.notice_title("Sara")]
    assert forget.forget_everything(pid, world.parts)["deleted"]["notices"] == 1


# ---------- the two routes ----------
def authorize(header):
    if header != "Bearer ok":
        raise HTTPException(status_code=401, detail="no")


def client_for(world, ops="real"):
    class Ops:
        def forget_style(self, person_id):
            world.personality.forget_person(person_id)

        def forget_preview(self, person_id):
            return forget.preview(person_id, world.parts)

        def forget_everything(self, person_id):
            return forget.forget_everything(person_id, world.parts)

    app = FastAPI()
    identity_routes.register_identity_routes(app, authorize, lambda: world.db, memory_ops=Ops() if ops == "real" else ops)
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer ok"})
    return client


def test_the_question_route_needs_the_token_knows_the_person_and_changes_nothing(world):
    alice, _ = alice_and_bob(world)
    client = client_for(world)
    url = f"/v1/identity/people/{alice}/forget-preview"
    assert client.get(url, headers={"Authorization": "Bearer no"}).status_code == 401
    assert client.get("/v1/identity/people/per_nobody/forget-preview").status_code == 404
    before = dump(world)
    got = client.get(url)
    assert got.status_code == 200 and got.json()["memories"] == 3 and got.json()["reminders_waiting"] == 1
    assert dump(world) == before


def test_the_forget_route_does_nothing_unless_it_is_told_plainly_to_go_ahead(world):
    alice, _ = alice_and_bob(world)
    client = client_for(world)
    url = f"/v1/identity/people/{alice}/forget-everything"
    before = dump(world)
    assert client.post(url, json={"confirm": True}, headers={"Authorization": "Bearer no"}).status_code == 401
    for body in ({}, {"confirm": False}, {"confirm": "true"}, {"confirm": 1}, {"yes": True}):
        r = client.post(url, json=body)
        assert r.status_code == 400 and "cannot be undone" in r.json()["detail"], body
    assert client.post(url).status_code == 422  # no body at all
    assert dump(world) == before  # not one of those did anything
    assert client.post("/v1/identity/people/per_nobody/forget-everything", json={"confirm": True}).status_code == 404

    done = client.post(url, json={"confirm": True})
    assert done.status_code == 200 and done.json()["forgot"] == "everything" and done.json()["deleted"]["memories"] == 3
    assert alice not in dump(world)
    assert client.post(url, json={"confirm": True}).status_code == 404  # a second press: nobody is there


def test_a_failure_comes_back_as_plain_words_and_the_person_stays(world, monkeypatch):
    alice, _ = alice_and_bob(world)
    client = client_for(world)
    monkeypatch.setattr(world.scheduler, "delete", lambda job_id: (_ for _ in ()).throw(RuntimeError("x")))
    r = client.post(f"/v1/identity/people/{alice}/forget-everything", json={"confirm": True})
    assert r.status_code == 500 and r.json()["detail"].startswith("I forgot most of it, but not calendars and reminders.")
    assert "RuntimeError" not in r.text  # nothing technical reaches the screen
    assert client.get("/v1/identity/people").json()["people"][0]["name"] == "Alice"


def test_a_server_that_cannot_do_it_says_so_and_the_old_routes_still_work(world):
    alice, _ = alice_and_bob(world)
    for ops in (None, types.SimpleNamespace(forget_style=lambda person_id: None)):  # no memory part at all, or an older one
        client = client_for(world, ops=ops)
        assert client.get(f"/v1/identity/people/{alice}/forget-preview").status_code == 503
        assert client.post(f"/v1/identity/people/{alice}/forget-everything", json={"confirm": True}).status_code == 503
    assert world.identity.person(alice) is not None


def test_the_old_bin_buttons_still_forget_only_the_face_voice_and_name(world):
    """The bin next to a face or a voice must never quietly delete memories: that is what Forget completely is for."""
    alice, _ = alice_and_bob(world)
    client = client_for(world)
    assert client.delete(f"/v1/identity/people/{alice}").status_code == 200
    assert world.identity.person(alice) is None and world.personality.person_view(alice)["own"] is False  # the style goes, as since update 9
    text = dump(world)
    assert "ZZ-ALICE-memory-1" in text and "ZZ-ALICE-fact-1" in text and "ZZ-ALICE-waiting" in text and "zz-alice-link" in text  # but not these


# ---------- the real cloud server ----------
@pytest.fixture()
def cloud(tmp_path, monkeypatch):
    """The real server's routes and wiring, on throwaway stores. The server may have been loaded earlier by another
    test with a relative or a real data folder, so its two runtimes are swapped for small ones: this test never
    reads or writes a real data folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    try:
        from iras import cloud_api
    except ImportError as exc:
        pytest.skip(f"the cloud server cannot load in this environment ({exc})")
    db = FakeDB()
    facts = MemoryStore(tmp_path / "facts.db")
    monkeypatch.setattr(cloud_api, "v5_runtime", types.SimpleNamespace(  # the real runtime always has all of these (and so all their tables)
        db=db, semantic_memory=SemanticMemory(db), scheduler=PersistentScheduler(db), notifications=NotificationCenter(db), mobile=MobileCompanionHub(db)))
    monkeypatch.setattr(cloud_api, "runtime", types.SimpleNamespace(memory=facts, personality=AdaptivePersonality(facts)))
    try:
        monkeypatch.setattr(cloud_api.settings, "api_token", "tok-for-test")
    except Exception:  # a frozen settings object
        monkeypatch.setattr(cloud_api, "settings", types.SimpleNamespace(api_token="tok-for-test"))
    return cloud_api


def test_the_cloud_server_has_the_two_routes_and_the_hooks(cloud):
    paths = {(m, r.path) for r in cloud.app.routes for m in getattr(r, "methods", ())}
    assert ("GET", "/v1/identity/people/{person_id}/forget-preview") in paths
    assert ("POST", "/v1/identity/people/{person_id}/forget-everything") in paths
    ops = cloud._MemoryOps()
    assert callable(ops.forget_preview) and callable(ops.forget_everything) and callable(ops.forget_style)  # the old hook is still there
    parts = ops._forgetting()
    assert isinstance(parts, forget.Parts) and isinstance(parts.agenda, AgendaService) and isinstance(parts.identity, ids.IdentityStore)
    assert parts.facts is cloud.runtime.memory and parts.db is cloud.v5_runtime.db and parts.personality is cloud.runtime.personality
    assert parts.semantic is cloud.v5_runtime.semantic_memory and parts.scheduler is cloud.v5_runtime.scheduler


def test_the_real_server_forgets_a_person_completely_end_to_end(cloud):
    client = TestClient(cloud.app)
    client.headers.update({"Authorization": "Bearer tok-for-test"})
    assert client.get("/v1/identity/people", headers={"Authorization": "Bearer wrong"}).status_code == 401
    pid = client.post("/v1/identity/people", json={"name": "Zed"}).json()["person"]["person_id"]
    other = client.post("/v1/identity/people", json={"name": "Yan"}).json()["person"]["person_id"]
    cloud.runtime.memory.remember(scope.own_key(pid, "colour"), "ZZ-ZED-fact")
    cloud.runtime.memory.remember(scope.own_key(other, "colour"), "ZZ-YAN-fact")
    cloud.runtime.memory.remember("colour", "ZZ-SHARED-fact")
    cloud.v5_runtime.semantic_memory.remember("ZZ-ZED-memory", namespace=scope.own_namespace(pid))
    cloud.v5_runtime.semantic_memory.remember("ZZ-SHARED-memory", namespace="default")
    cloud.v5_runtime.scheduler.add(name="Reminder: ZZ-ZED-reminder", prompt=f"[reminder:{pid}] ZZ-ZED-reminder", next_run=SOON)
    cloud.v5_runtime.scheduler.add(name="Reminder: ZZ-YAN-reminder", prompt=f"[reminder:{other}] ZZ-YAN-reminder", next_run=SOON)

    seen = client.get(f"/v1/identity/people/{pid}/forget-preview").json()
    assert (seen["name"], seen["memories"], seen["facts"], seen["reminders"], seen["reminders_waiting"], seen["calendars"]) == ("Zed", 1, 1, 1, 1, 0)

    assert client.post(f"/v1/identity/people/{pid}/forget-everything", json={"confirm": False}).status_code == 400
    done = client.post(f"/v1/identity/people/{pid}/forget-everything", json={"confirm": True})
    assert done.status_code == 200 and done.json()["deleted"]["memories"] == 1 and done.json()["deleted"]["reminders"] == 1

    assert [p["name"] for p in client.get("/v1/identity/people").json()["people"]] == ["Yan"]
    assert cloud.runtime.memory.get_fact("colour") == "ZZ-SHARED-fact" and cloud.runtime.memory.get_fact(scope.own_key(pid, "colour")) is None
    assert cloud.runtime.memory.get_fact(scope.own_key(other, "colour")) == "ZZ-YAN-fact"  # Yan's own fact is still hers
    left = [m["text"] for m in cloud.v5_runtime.semantic_memory.recent(limit=20)]
    assert "ZZ-ZED-memory" not in left and "ZZ-SHARED-memory" in left
    assert [j["name"] for j in cloud.v5_runtime.scheduler.list()] == ["Reminder: ZZ-YAN-reminder"]
    assert client.get(f"/v1/identity/people/{pid}/forget-preview").status_code == 404  # gone
