"""Clean up what people she forgot before left behind (update 11).

Before update 10 the bin buttons forgot only a face, a voice and the name. Everything private she kept about that
person (memories, facts, calendars with their secret link, reminders, the notices and phone messages those sent, and how
she talked to them) stayed in the database where nobody can reach it. Update 10 forgets all of it for the NEXT person.
This update finds what the OLD bin buttons left behind, lists it with numbers, asks, and then deletes it.

These tests reuse the small test world of update 10 (the real stores on throwaway databases). A person who was
"forgotten the old way" is one whose row is gone from the list of people while everything else of theirs is still there.
The strongest checks: nobody who is on the list is ever touched (also not a person who has only a name), the question
changes nothing and tells no secret, and after the clean-up not one trace is left in any table.
"""
import json
import re
import sys
import types
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_forget_person_completely import (  # noqa: E402,F401  (the small world of update 10, and its fixtures)
    NOW, SOON, FakeDB, World, alice_and_bob, authorize, cloud, dump, keep_safe, nobody, public_dns, rows, world,
)

from iras.agenda import service as agenda_service  # noqa: E402
from iras.identity import forget, leftovers, routes as identity_routes, scope  # noqa: E402
from iras.identity.scope import PERSON_STYLE_PREFIX, Scope  # noqa: E402
from iras.memory.postgres_store import PostgresMemoryStore  # noqa: E402
from iras.memory.store import MemoryStore  # noqa: E402
from iras.v5 import reminders as rem  # noqa: E402

NOTHING = {
    "nothing": True, "people": 0, "memories": 0, "facts": 0, "styles": 0, "calendars": 0, "reminders": 0,
    "reminders_waiting": 0, "calendar_reminders": 0, "phone_messages": 0, "notices": 0,
}
ALICE_LEFT = {  # what Alice's things come to (the same numbers as in update 10's question, plus her one phone message)
    "nothing": False, "people": 1, "memories": 3, "facts": 2, "styles": 1, "calendars": 1, "reminders": 2,
    "reminders_waiting": 1, "calendar_reminders": 2, "phone_messages": 1, "notices": 1,
}


def forget_the_old_way(w, pid):
    """What the bin buttons did before update 10: the face, the voice and the name go. Nothing else does."""
    w.identity.delete_person(pid)


def numbers(seen):
    return {k: v for k, v in seen.items() if k != "check"}


# ---------- the question ----------
def test_nobody_forgotten_means_nothing_to_clean_and_nothing_is_touched(world):
    alice, bob = alice_and_bob(world)  # both are on the list, with everything
    before = dump(world)
    seen = leftovers.preview(world.parts)
    assert numbers(seen) == NOTHING
    assert dump(world) == before
    assert leftovers.clean_up(world.parts, seen["check"])["deleted"]["people"] == 0  # pressing it anyway deletes nothing
    assert dump(world) == before


def test_the_question_counts_what_a_forgotten_person_left_behind_and_changes_nothing(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    before = dump(world)
    seen = leftovers.preview(world.parts)
    assert numbers(seen) == ALICE_LEFT  # only Alice's: Bob is still on the list, so his are his
    assert re.fullmatch(r"[0-9a-f]{16}", seen["check"])
    assert dump(world) == before  # reading it changed nothing, not even the time a calendar was last read
    text = json.dumps(seen)
    for secret in ("ZZ-", "example.com", "Alice", alice):  # numbers only: not a word of what she knew, not even the name
        assert secret not in text, secret
    assert all(isinstance(v, (int, bool, str)) for v in seen.values())


def test_two_forgotten_people_add_up(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    forget_the_old_way(world, bob)
    seen = leftovers.preview(world.parts)
    assert (seen["people"], seen["memories"], seen["facts"], seen["styles"], seen["calendars"], seen["reminders"],
            seen["reminders_waiting"], seen["calendar_reminders"], seen["phone_messages"], seen["notices"]) == (2, 6, 4, 2, 2, 4, 2, 4, 2, 2)


def test_the_check_is_the_same_each_time_and_different_for_other_people(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    first = leftovers.preview(world.parts)["check"]
    assert leftovers.preview(world.parts)["check"] == first
    forget_the_old_way(world, bob)
    assert leftovers.preview(world.parts)["check"] != first


# ---------- who is on the list is never touched ----------
def test_a_person_with_only_a_name_is_still_on_the_list_and_is_never_cleaned_up(world):
    """The list is the table of people. A person with no face and no voice yet is on it all the same."""
    pid = world.identity.add_person("Nameonly")["person_id"]
    with scope.use(Scope("person", pid)):
        scope.remember_fact(world.facts, "likes", "ZZ-NAMEONLY-fact")
        scope.remember_memory(world.semantic, "ZZ-NAMEONLY-memory")
    world.scheduler.add(name="Reminder: ZZ-NAMEONLY-reminder", prompt=f"[reminder:{pid}] ZZ-NAMEONLY-reminder", next_run=SOON)
    seen = leftovers.preview(world.parts)
    assert numbers(seen) == NOTHING
    leftovers.clean_up(world.parts, seen["check"])
    text = dump(world)
    assert "ZZ-NAMEONLY-fact" in text and "ZZ-NAMEONLY-memory" in text and "ZZ-NAMEONLY-reminder" in text


def test_a_forgotten_id_that_starts_like_somebody_on_the_list_never_catches_that_person(world):
    anna = world.person("Anna", 4)
    for other in (anna + "x", anna[:-1]):  # one id that begins with hers, and one that she begins with
        world.facts.remember(scope.own_key(other, "k"), "ZZ-FORGOTTEN-fact")
        world.semantic.remember("ZZ-FORGOTTEN-memory", namespace=scope.own_namespace(other))
    world.facts.remember(scope.own_key(anna, "k"), "ZZ-ANNA-fact")
    world.semantic.remember("ZZ-ANNA-memory", namespace=scope.own_namespace(anna))
    seen = leftovers.preview(world.parts)
    assert (seen["people"], seen["facts"], seen["memories"]) == (2, 2, 2)
    leftovers.clean_up(world.parts, seen["check"])
    text = dump(world)
    assert "ZZ-ANNA-fact" in text and "ZZ-ANNA-memory" in text and "ZZ-FORGOTTEN" not in text


def test_when_the_list_of_people_cannot_be_read_nothing_is_deleted(world, monkeypatch):
    """If the list could not be read, everybody would look forgotten. So the clean-up stops before it deletes anything."""
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    seen = leftovers.preview(world.parts)
    before = dump(world)
    monkeypatch.setattr(world.identity, "people", lambda: (_ for _ in ()).throw(RuntimeError("database is down")))
    with pytest.raises(RuntimeError):
        leftovers.clean_up(world.parts, seen["check"])
    with pytest.raises(RuntimeError):
        leftovers.preview(world.parts)
    assert dump(world) == before


# ---------- the doing ----------
def test_cleaning_up_deletes_every_trace_of_them_and_nothing_else(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    safe = keep_safe(world, alice)  # everything that is not Alice's, before
    out = leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    assert out == {"cleaned": True, "deleted": {
        "people": 1, "memories": 3, "facts": 2, "styles": 1, "calendars": 1, "reminders": 2,
        "calendar_reminders": 2, "notices": 1, "phone_messages": 1,
    }}
    assert keep_safe(world, alice) == safe  # everything that is not Alice's, after: the same
    text = dump(world)
    assert alice not in text and "ZZ-ALICE" not in text and "zz-alice-link" not in text  # not one trace in any table
    for kept in ("ZZ-SHARED-fact", "ZZ-SHARED-memory", "ZZ-SHARED-setting", "ZZ-SHARED-calendar", "ZZ-SHARED reminder",
                 "ZZ-SHARED notice", "ZZ-SHARED phone", "ZZ-BOB-memory-1", "ZZ-BOB-fact-1", "ZZ-BOB-waiting", "zz-bob-link"):
        assert kept in text, kept
    assert world.facts.get_fact("iras.personality.adaptive.v1") is not None  # the shared style is still there
    assert numbers(leftovers.preview(world.parts)) == NOTHING  # and the question now says so


def test_the_secret_calendar_link_and_every_reminder_it_made_are_really_deleted(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    mine = {r["job_id"] for r in rows(world, "SELECT job_id FROM v5_scheduled_jobs WHERE prompt LIKE ?", (f"[reminder:{alice}]%",))}
    assert len(mine) == 4  # the one the calendar made, one waiting, one that went off, one old one
    leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    assert rows(world, "SELECT job_id FROM v5_scheduled_jobs WHERE prompt LIKE ?", (f"[reminder:{alice}]%",)) == []
    assert rows(world, "SELECT * FROM agenda_feeds WHERE owner=?", (alice,)) == []
    assert rows(world, "SELECT * FROM agenda_reminders WHERE job_id IN (%s)" % ",".join("?" * len(mine)), tuple(mine)) == []
    world.agenda.sync_all()  # the 15 minute sync cannot bring a reminder back
    assert alice not in dump(world)
    assert [f["owner"] for f in world.agenda.feeds()].count(bob) == 1  # Bob's calendar is still read


def test_how_she_talked_to_a_forgotten_person_is_found_and_forgotten(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    assert leftovers.preview(world.parts)["styles"] == 1
    leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    assert world.personality.person_view(alice)["own"] is False
    assert PERSON_STYLE_PREFIX + alice not in dump(world)
    assert world.facts.get_fact("iras.personality.adaptive.v1") is not None  # the shared style stays


def test_only_reminder_messages_of_a_forgotten_person_go_and_a_broken_one_is_skipped(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    world.phone.push_event("reminder.due", {"text": "ZZ-NOT-A-REMINDER-OWNER", "schedule_id": "x"})  # for everyone: no owner
    world.phone.push_event("approval.requested", {"owner": alice, "text": "ZZ-OTHER-KIND"})        # another kind of message
    world.db.execute("INSERT INTO v5_mobile_events VALUES(?,?,?,?,?,0)", ("ev_bad", None, "reminder.due", "not json at all", "2026-10-24T00:00:00+00:00"))
    world.db.execute("INSERT INTO v5_mobile_events VALUES(?,?,?,?,?,0)", ("ev_list", None, "reminder.due", "[1, 2]", "2026-10-24T00:00:00+00:00"))
    assert leftovers.preview(world.parts)["phone_messages"] == 1  # only the one reminder message of Alice's
    leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    text = dump(world)
    for kept in ("ZZ-NOT-A-REMINDER-OWNER", "ZZ-OTHER-KIND", "ev_bad", "ev_list", "ZZ-BOB-done"):
        assert kept in text, kept
    assert "ZZ-ALICE-done" not in text
    # the delivery records of the deleted messages are gone too: none points at a message that is not there
    assert rows(world, "SELECT d.event_id FROM v5_mobile_event_deliveries d LEFT JOIN v5_mobile_events e ON e.event_id=d.event_id WHERE e.event_id IS NULL") == []


# ---------- reminder notices ----------
def test_a_notice_stays_when_somebody_on_the_list_has_that_name(world):
    """A notice has a title and a text and no id. 'Reminder for Alice' could belong to the new Alice, so it stays."""
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    world.person("alice", 9)  # another person with the same name (capitals do not matter)
    seen = leftovers.preview(world.parts)
    assert (seen["people"], seen["notices"]) == (1, 0)
    leftovers.clean_up(world.parts, seen["check"])
    assert len(rows(world, "SELECT * FROM v5_notifications WHERE title=?", (rem.notice_title("Alice"),))) == 1
    assert "ZZ-ALICE-memory-1" not in dump(world)  # the rest of what she left behind did go


def test_notices_from_a_calendar_that_kept_firing_after_the_person_was_forgotten_are_found(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    late = world.scheduler.add(name="Calendar: ZZ-late", prompt=f"[reminder:{alice}] ZZ-ALICE-late event starts", next_run=NOW.isoformat())
    rem.deliver(late["prompt"], late, world.notices, world.phone, owner_name=lambda i: None)  # nobody to name: 'Reminder for someone'
    seen = leftovers.preview(world.parts)
    assert (seen["notices"], seen["phone_messages"]) == (2, 2)  # 'Reminder for Alice' and 'Reminder for someone'
    leftovers.clean_up(world.parts, seen["check"])
    assert rows(world, "SELECT * FROM v5_notifications WHERE title IN (?, ?)", (rem.notice_title("Alice"), rem.notice_title(""))) == []
    assert "ZZ-ALICE-late" not in dump(world)


def test_notices_for_everyone_and_for_people_on_the_list_are_not_found(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    titles = {r["title"] for r in rows(world, "SELECT title FROM v5_notifications")}
    assert "Reminder" in titles and rem.notice_title("Bob") in titles  # the one for everyone, and Bob's
    assert rem.notice_title("Alice") not in titles  # only the one of the person who is not on the list went


# ---------- "what you saw is what is deleted" ----------
def test_the_check_must_match_so_nothing_you_did_not_see_is_deleted(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    asked = leftovers.preview(world.parts)["check"]
    forget_the_old_way(world, bob)  # somebody else is forgotten while the question is on the screen
    before = dump(world)
    with pytest.raises(leftovers.Changed) as hurt:
        leftovers.clean_up(world.parts, asked)
    assert str(hurt.value) == "Something changed while you were deciding, so I deleted nothing. Look at the list again."
    for wrong in ("", "0123456789abcdef", None, 5):
        with pytest.raises(leftovers.Changed):
            leftovers.clean_up(world.parts, wrong)
    assert dump(world) == before  # nothing at all was deleted
    fresh = leftovers.preview(world.parts)
    assert fresh["people"] == 2
    leftovers.clean_up(world.parts, fresh["check"])
    assert numbers(leftovers.preview(world.parts)) == NOTHING


def test_one_more_reminder_for_somebody_already_shown_does_not_change_the_check(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    seen = leftovers.preview(world.parts)
    world.scheduler.add(name="Calendar: ZZ-late", prompt=f"[reminder:{alice}] ZZ-ALICE-late", next_run=SOON)  # a calendar sync made one more
    assert leftovers.preview(world.parts)["check"] == seen["check"] and leftovers.preview(world.parts)["calendar_reminders"] == 3
    leftovers.clean_up(world.parts, seen["check"])
    assert "ZZ-ALICE-late" not in dump(world)


# ---------- failing halfway ----------
def test_a_failed_step_leaves_only_that_part_and_pressing_again_finishes(world, monkeypatch):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    with monkeypatch.context() as broken:
        broken.setattr(world.scheduler, "delete", lambda job_id: (_ for _ in ()).throw(RuntimeError("database is down")))
        with pytest.raises(leftovers.CleanupFailed) as hurt:
            leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    assert hurt.value.left == ["calendars", "reminders"]
    assert str(hurt.value) == "I cleaned most of it, but not calendars and reminders. It is still there. Press Clean up again to finish."
    text = dump(world)
    assert "ZZ-ALICE-waiting" in text and "zz-alice-link" in text  # the two parts that failed are still there
    assert "ZZ-ALICE-memory-1" not in text and "ZZ-ALICE-fact-1" not in text  # and the rest went, so one problem leaves as little as possible
    again = leftovers.preview(world.parts)  # the same question, with what is left
    assert again["people"] == 1 and again["memories"] == 0 and again["reminders"] == 2
    leftovers.clean_up(world.parts, again["check"])
    assert alice not in dump(world) and "ZZ-ALICE" not in dump(world)


def test_a_failure_does_not_put_any_text_or_technical_word_in_the_message(world, monkeypatch):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    monkeypatch.setattr(leftovers.scope, "forget_own_memories", lambda memory, owner: (_ for _ in ()).throw(RuntimeError("ZZ-ALICE-memory-1 broke")))
    with pytest.raises(leftovers.CleanupFailed) as hurt:
        leftovers.clean_up(world.parts, leftovers.preview(world.parts)["check"])
    assert hurt.value.left == ["memories"]
    assert "ZZ-" not in str(hurt.value) and "RuntimeError" not in str(hurt.value)


# ---------- the smaller parts ----------
def test_the_facts_store_lists_keys_by_prefix_and_never_a_value(tmp_path):
    facts = MemoryStore(tmp_path / "f.db")
    for key in ("p:per_a:x", "p:per_a:y", "p:per_ab:x", "p:perXa:x", "iras.personality.person.per_a", "plain"):
        facts.remember(key, "ZZ-VALUE")
    assert sorted(facts.keys_with_prefix("p:per_a:")) == ["p:per_a:x", "p:per_a:y"]  # _ is not a wildcard, and per_ab is another person
    assert sorted(facts.keys_with_prefix("p:")) == sorted(["p:per_a:x", "p:per_a:y", "p:per_ab:x", "p:perXa:x"])
    assert facts.keys_with_prefix("iras.personality.person.") == ["iras.personality.person.per_a"]
    assert facts.keys_with_prefix("nothing:") == []
    assert "ZZ-VALUE" not in json.dumps(facts.keys_with_prefix("p:"))
    with pytest.raises(ValueError):  # an empty prefix would list everything
        facts.keys_with_prefix("")


def test_the_postgres_store_lists_keys_in_its_own_words():
    """No database here, so this checks the one question it would send. (The real run is on test day.)"""
    calls = []

    class Spy(PostgresMemoryStore):
        def __init__(self):
            import threading
            self._lock = threading.RLock()

        def _run(self, sql, params=None, *, fetch=None):
            calls.append((" ".join(sql.split()), params, fetch))
            return [{"key": "p:per_a:x"}, {"key": "p:per_a:y"}]

    store = Spy()
    assert store.keys_with_prefix("p:per_a:") == ["p:per_a:x", "p:per_a:y"]
    assert calls == [("SELECT key FROM facts WHERE substr(key, 1, %s::integer) = %s", (8, "p:per_a:"), "all")]
    assert "LIKE" not in calls[0][0].upper()  # a pattern would treat _ as a wildcard
    with pytest.raises(ValueError):
        store.keys_with_prefix("")


def test_the_calendar_service_counts_calendars_per_owner_without_opening_a_link(world, monkeypatch):
    alice, bob = alice_and_bob(world)

    def opened(*args, **kwargs):
        raise AssertionError("a calendar link was opened")

    monkeypatch.setattr(agenda_service, "_open", opened)
    world.agenda._fetch = opened
    assert world.agenda.owner_counts() == {"": 1, alice: 1, bob: 1}


def test_the_sql_never_uses_a_pattern_or_a_percent_sign():
    """The database layer swaps every ? for a %s on Postgres, and a stray % would break it. And a pattern would treat _ as a wildcard."""
    source = Path(leftovers.__file__).read_text()
    queries = re.findall(r'f?"(SELECT [^"]*|DELETE [^"]*)"', source)
    assert queries, "the queries were not found"
    for sql in queries:
        assert "%" not in sql and "LIKE" not in sql.upper(), sql


# ---------- the two routes ----------
def leftovers_client(world, ops="real"):
    class Ops:
        def leftovers_preview(self):
            return leftovers.preview(world.parts)

        def leftovers_clean(self, check):
            return leftovers.clean_up(world.parts, check)

    app = FastAPI()
    identity_routes.register_identity_routes(app, authorize, lambda: world.db, memory_ops=Ops() if ops == "real" else ops)
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer ok"})
    return client


def test_both_routes_need_the_token(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    client = leftovers_client(world)
    before = dump(world)
    nope = {"Authorization": "Bearer nope"}
    assert client.get("/v1/identity/leftovers", headers=nope).status_code == 401
    assert client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": "x"}, headers=nope).status_code == 401
    assert dump(world) == before


def test_the_question_route_gives_numbers_and_changes_nothing(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    before = dump(world)
    r = leftovers_client(world).get("/v1/identity/leftovers")
    assert r.status_code == 200 and numbers(r.json()) == ALICE_LEFT and re.fullmatch(r"[0-9a-f]{16}", r.json()["check"])
    assert dump(world) == before and "ZZ-" not in r.text


def test_the_clean_route_does_nothing_unless_it_is_told_so_plainly(world):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    client = leftovers_client(world)
    check = client.get("/v1/identity/leftovers").json()["check"]
    before = dump(world)
    for body in ({}, {"check": check}, {"confirm": False, "check": check}, {"confirm": "yes", "check": check}, {"confirm": 1, "check": check}):
        r = client.post("/v1/identity/leftovers/clean", json=body)
        assert r.status_code == 400 and r.json()["detail"] == "This cannot be undone. Send confirm: true to go ahead.", body
    for body in ({"confirm": True}, {"confirm": True, "check": ""}, {"confirm": True, "check": 7}):
        r = client.post("/v1/identity/leftovers/clean", json=body)
        assert r.status_code == 400 and r.json()["detail"] == "Look at the list first, then send back its check.", body
    assert dump(world) == before


def test_the_clean_route_deletes_after_a_yes_and_says_how_much(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    client = leftovers_client(world)
    check = client.get("/v1/identity/leftovers").json()["check"]
    r = client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": check})
    assert r.status_code == 200 and r.json()["cleaned"] is True
    assert r.json()["deleted"] == {"people": 1, "memories": 3, "facts": 2, "styles": 1, "calendars": 1, "reminders": 2,
                                   "calendar_reminders": 2, "notices": 1, "phone_messages": 1}
    assert "ZZ-ALICE" not in dump(world) and "ZZ-BOB-memory-1" in dump(world)
    assert numbers(client.get("/v1/identity/leftovers").json()) == NOTHING


def test_a_changed_list_answers_409_with_a_plain_message_and_deletes_nothing(world):
    alice, bob = alice_and_bob(world)
    forget_the_old_way(world, alice)
    client = leftovers_client(world)
    check = client.get("/v1/identity/leftovers").json()["check"]
    forget_the_old_way(world, bob)
    before = dump(world)
    r = client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": check})
    assert r.status_code == 409 and r.json()["detail"] == "Something changed while you were deciding, so I deleted nothing. Look at the list again."
    assert dump(world) == before


def test_a_failure_answers_500_with_what_is_left_in_plain_words(world, monkeypatch):
    alice, _ = alice_and_bob(world)
    forget_the_old_way(world, alice)
    client = leftovers_client(world)
    check = client.get("/v1/identity/leftovers").json()["check"]
    monkeypatch.setattr(world.scheduler, "delete", lambda job_id: (_ for _ in ()).throw(RuntimeError("database is down")))
    r = client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": check})
    assert r.status_code == 500 and r.json()["detail"].startswith("I cleaned most of it, but not calendars and reminders.")
    assert "RuntimeError" not in r.text and "database is down" not in r.text  # nothing technical reaches the screen


def test_a_server_that_cannot_do_it_says_so(world):
    for ops in (None, types.SimpleNamespace(forget_style=lambda person_id: None)):  # no memory part at all, or an older one
        client = leftovers_client(world, ops=ops)
        assert client.get("/v1/identity/leftovers").status_code == 503
        assert client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": "x"}).status_code == 503


def test_the_update_10_routes_are_still_there_beside_the_new_ones(world):
    alice, _ = alice_and_bob(world)
    paths = {(m, r.path) for r in leftovers_client(world).app.routes for m in getattr(r, "methods", ())}
    for route in (("GET", "/v1/identity/people/{person_id}/forget-preview"), ("POST", "/v1/identity/people/{person_id}/forget-everything"),
                  ("GET", "/v1/identity/leftovers"), ("POST", "/v1/identity/leftovers/clean")):
        assert route in paths, route


# ---------- the real cloud server ----------
def test_the_cloud_server_has_the_two_routes_and_the_hooks(cloud):
    paths = {(m, r.path) for r in cloud.app.routes for m in getattr(r, "methods", ())}
    assert ("GET", "/v1/identity/leftovers") in paths and ("POST", "/v1/identity/leftovers/clean") in paths
    ops = cloud._MemoryOps()
    assert callable(ops.leftovers_preview) and callable(ops.leftovers_clean)
    assert callable(ops.forget_preview) and callable(ops.forget_everything) and callable(ops.forget_style)  # update 10's hooks are still there
    parts = ops._forgetting()
    assert isinstance(parts, forget.Parts)  # the clean-up uses the very same parts as forgetting a person


def real_routes(cloud):
    """The real server's own hooks and token check, on a fresh copy of the routes. The real app keeps the first list of
    people it ever used for as long as it lives, so a test that used it after update 10's own end-to-end test would be
    talking to that test's database."""
    app = FastAPI()
    identity_routes.register_identity_routes(app, cloud._authorized, lambda: cloud.v5_runtime.db, memory_ops=cloud._MemoryOps())
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer tok-for-test"})
    return client


def test_the_real_server_cleans_up_what_the_old_bin_button_left_behind_end_to_end(cloud):
    client = real_routes(cloud)
    assert client.get("/v1/identity/leftovers", headers={"Authorization": "Bearer wrong"}).status_code == 401
    pid = client.post("/v1/identity/people", json={"name": "Zed"}).json()["person"]["person_id"]
    other = client.post("/v1/identity/people", json={"name": "Yan"}).json()["person"]["person_id"]
    memory, semantic, scheduler = cloud.runtime.memory, cloud.v5_runtime.semantic_memory, cloud.v5_runtime.scheduler
    memory.remember(scope.own_key(pid, "colour"), "ZZ-ZED-fact")
    memory.remember(scope.own_key(other, "colour"), "ZZ-YAN-fact")
    memory.remember("colour", "ZZ-SHARED-fact")
    semantic.remember("ZZ-ZED-memory", namespace=scope.own_namespace(pid))
    semantic.remember("ZZ-SHARED-memory", namespace="default")
    scheduler.add(name="Reminder: ZZ-ZED-reminder", prompt=f"[reminder:{pid}] ZZ-ZED-reminder", next_run=SOON)
    scheduler.add(name="Reminder: ZZ-YAN-reminder", prompt=f"[reminder:{other}] ZZ-YAN-reminder", next_run=SOON)

    assert numbers(client.get("/v1/identity/leftovers").json()) == NOTHING  # both are on the list: nothing is left behind

    assert client.delete(f"/v1/identity/people/{pid}").status_code == 200  # the OLD bin button: face, voice and name only
    seen = client.get("/v1/identity/leftovers").json()
    assert (seen["people"], seen["memories"], seen["facts"], seen["reminders"], seen["reminders_waiting"], seen["calendars"]) == (1, 1, 1, 1, 1, 0)
    assert client.post("/v1/identity/leftovers/clean", json={"confirm": True}).status_code == 400
    assert client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": "0000000000000000"}).status_code == 409
    done = client.post("/v1/identity/leftovers/clean", json={"confirm": True, "check": seen["check"]})
    assert done.status_code == 200 and done.json()["deleted"]["memories"] == 1 and done.json()["deleted"]["reminders"] == 1

    assert memory.get_fact("colour") == "ZZ-SHARED-fact" and memory.get_fact(scope.own_key(pid, "colour")) is None
    assert memory.get_fact(scope.own_key(other, "colour")) == "ZZ-YAN-fact"  # Yan's own fact is still his
    left = [m["text"] for m in semantic.recent(limit=20)]
    assert "ZZ-ZED-memory" not in left and "ZZ-SHARED-memory" in left
    assert [j["name"] for j in scheduler.list()] == ["Reminder: ZZ-YAN-reminder"]
    assert numbers(client.get("/v1/identity/leftovers").json()) == NOTHING
