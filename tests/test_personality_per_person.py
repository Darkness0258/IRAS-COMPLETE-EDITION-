"""Her own way with each person (update 9).

What she learns about how someone likes her to talk (short answers, jokes, warmth, tone) used to be
one setting for the whole house: one person saying "keep it short" changed her for everyone.
Now it follows the same rule as the memories:

  nobody named   the shared style, learned and saved exactly as before
  a person       that person's own style. It starts from the shared one and only becomes their
                 own once something really changes. What she learns goes to that person only.
  a guest        the shared style, and she learns nothing from a guest

A person's style is a setting, not a fact: nobody sees it in a list of facts or in her prompt.
"""
import sqlite3
import types

import numpy as np
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from iras.core.agent import IRASAgent
from iras.identity import routes as identity_routes, scope, store as ids
from iras.identity.scope import PERSON_STYLE_PREFIX, Scope
from iras.memory.store import MemoryStore
from iras.personality.adaptive import AdaptivePersonality, PersonalityState, describe
from iras.personality.routes import register_personality_routes

ALICE, BOB = "per_alice", "per_bob"
A, B, GUEST, NOBODY = Scope("person", ALICE), Scope("person", BOB), Scope("guest"), Scope()
SHARED_KEY = "iras.personality.adaptive.v1"
SHORT, SERIOUS = "make it short and simple", "be serious, stop joking"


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


def unit(seed):
    v = np.random.default_rng(seed).normal(size=512).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture()
def facts(tmp_path):
    return MemoryStore(tmp_path / "facts.db")


@pytest.fixture()
def personality(facts):
    return AdaptivePersonality(facts)


@pytest.fixture(autouse=True)
def nobody():
    previous = scope.set_current(NOBODY)
    yield
    scope.set_current(previous)


def teach(p, text, times=3):
    for _ in range(times):
        p.observe_user(text)


def numbers(p, who):
    with scope.use(who):
        return p.state.to_dict()


DEFAULT = PersonalityState().to_dict()


# ---------- the learning itself ----------
def test_nobody_named_learns_into_the_shared_style_as_before(personality, facts):
    teach(personality, SHORT)
    assert personality.state.verbosity < DEFAULT["verbosity"]
    assert facts.get_fact(SHARED_KEY) is not None
    assert [r["key"] for r in facts.all_facts(50)] == [SHARED_KEY]  # nothing else was saved


def test_a_person_learns_their_own_style_and_nobody_elses_changes(personality, facts):
    with scope.use(A):
        teach(personality, SHORT)
        assert personality.state.verbosity < DEFAULT["verbosity"]
    assert numbers(personality, B) == DEFAULT
    assert numbers(personality, NOBODY) == DEFAULT
    assert facts.get_fact(SHARED_KEY) is None  # the shared style never changed, so it was never saved
    assert facts.get_fact(PERSON_STYLE_PREFIX + ALICE) is not None


def test_two_people_can_want_opposite_things(personality):
    with scope.use(A):
        teach(personality, SHORT, 4)
    with scope.use(B):
        teach(personality, SERIOUS, 4)
    a, b = numbers(personality, A), numbers(personality, B)
    assert a["verbosity"] < DEFAULT["verbosity"]  # Alice wanted it shorter
    assert a["verbosity"] < b["verbosity"]  # ... and shorter than Bob got it
    assert b["humor"] < DEFAULT["humor"] and b["humor"] < a["humor"]  # Bob wanted fewer jokes, and fewer than Alice got
    assert numbers(personality, NOBODY) == DEFAULT  # and the house style stayed as it was


def test_a_new_person_follows_the_shared_style_until_something_really_changes(personality, facts):
    teach(personality, SHORT)  # the household style was learned before anyone was taught
    shared = numbers(personality, NOBODY)
    assert shared["verbosity"] < DEFAULT["verbosity"]
    with scope.use(B):
        assert personality.state.to_dict() == shared  # starts from the shared style
        assert personality.adjust({}, "nothing to change")["changed"] is False
        assert facts.get_fact(PERSON_STYLE_PREFIX + BOB) is None  # no copy kept for nothing
        assert personality.adjust({"humor": 0.04}, "test")["changed"] is True
        own = personality.state.to_dict()
    assert facts.get_fact(PERSON_STYLE_PREFIX + BOB) is not None
    assert own["verbosity"] == shared["verbosity"] and own["humor"] == round(shared["humor"] + 0.04, 4)
    assert numbers(personality, NOBODY) == shared  # and the shared style did not move


def test_a_guest_teaches_her_nothing(personality, facts):
    with scope.use(GUEST):
        teach(personality, SHORT, 5)
        assert personality.adjust({"humor": 0.05}, "x") == {"changed": False, "reason": "she does not learn a style from a guest"}
        assert personality.reset() == DEFAULT  # not a way to wipe anything either
        assert personality.state.to_dict() == DEFAULT  # a guest gets the shared style
    assert facts.all_facts(50) == []


def test_a_guest_gets_the_shared_style_not_a_persons(personality):
    with scope.use(A):
        teach(personality, SHORT, 4)
    assert numbers(personality, GUEST) == DEFAULT


def test_the_style_is_remembered_after_a_restart(personality, facts):
    with scope.use(A):
        teach(personality, SHORT)
        learned = personality.state.to_dict()
    again = AdaptivePersonality(facts)  # a new process
    assert numbers(again, A) == learned
    assert numbers(again, B) == DEFAULT
    assert again.person_view(ALICE)["own"] is True and again.person_view(BOB)["own"] is False


def test_a_broken_saved_style_is_ignored_not_fatal(facts):
    facts.remember(PERSON_STYLE_PREFIX + ALICE, "{not json")
    p = AdaptivePersonality(facts)
    assert numbers(p, A) == DEFAULT
    assert p.person_view(ALICE)["own"] is False


def test_the_switch_that_turns_learning_off_still_works_for_people(facts):
    p = AdaptivePersonality(facts, enabled=False)
    with scope.use(A):
        teach(p, SHORT)
        assert p.adjust({"humor": 0.05}, "x")["changed"] is False
    assert facts.all_facts(50) == []


# ---------- start over, forget ----------
def test_start_over_for_one_person_leaves_everyone_else_and_the_chat_alone(personality, facts):
    with scope.use(A):
        teach(personality, SHORT, 4)
    with scope.use(B):
        teach(personality, SERIOUS, 4)
        bobs = personality.state.to_dict()
        personality.reset_person(ALICE)  # the People screen presses this while Bob may be mid-chat
        assert scope.current() == B  # it never touched who is talking
        assert personality.state.to_dict() == bobs
    assert numbers(personality, A) == DEFAULT
    again = AdaptivePersonality(facts)
    assert numbers(again, A) == DEFAULT and again.person_view(ALICE)["own"] is True
    assert numbers(again, B) == bobs


def test_start_over_inside_a_chat_scope_resets_that_person_only(personality):
    with scope.use(A):
        teach(personality, SHORT, 4)
    with scope.use(B):
        teach(personality, SHORT, 4)
    with scope.use(A):
        assert personality.reset() == DEFAULT
    assert numbers(personality, B)["verbosity"] < DEFAULT["verbosity"]


def test_resetting_the_shared_style_does_not_touch_a_persons(personality):
    with scope.use(A):
        teach(personality, SHORT, 4)
    teach(personality, SERIOUS, 4)
    assert personality.reset() == DEFAULT  # nobody named: the shared style
    assert numbers(personality, A)["verbosity"] < DEFAULT["verbosity"]


def test_forgetting_a_person_forgets_their_style(personality, facts):
    with scope.use(A):
        teach(personality, SHORT)
    assert personality.forget_person(ALICE) is True
    assert facts.get_fact(PERSON_STYLE_PREFIX + ALICE) is None
    assert personality.person_view(ALICE)["own"] is False
    assert numbers(personality, A) == DEFAULT
    assert personality.forget_person(ALICE) is False and personality.forget_person("") is False


# ---------- a setting, not a fact ----------
def test_a_persons_style_is_never_shown_as_a_fact_and_claim_and_share_leave_it_alone(personality, facts):
    facts.remember("household.wifi", "blue-door")
    with scope.use(A):
        teach(personality, SHORT)
        scope.remember_fact(facts, "food", "pasta")
    teach(personality, SERIOUS)  # the shared style, so the shared key exists too
    for who in (A, B, NOBODY, GUEST):
        assert not [r for r in scope.visible_facts(facts.all_facts(100), who) if r["key"].startswith("iras.personality.person.")]
        with scope.use(who):
            assert not [r for r in scope.search_facts(facts, "personality") if "person." in r["key"]]
    before = {r["key"]: r["value"] for r in facts.all_facts(100) if r["key"].startswith("iras.")}
    assert set(before) == {SHARED_KEY, PERSON_STYLE_PREFIX + ALICE}
    scope.claim_facts(facts, BOB)
    assert scope.share_facts(facts, ALICE) == 1  # only her plain fact moved, not her style
    after = {r["key"]: r["value"] for r in facts.all_facts(100) if r["key"].startswith("iras.")}
    assert after == before


# ---------- her prompt, and a real chat ----------
class Reply:
    text = "ok"
    tool_calls = []
    assistant_message = {"role": "assistant", "content": "ok"}


class Provider:
    model = last_model = "fake/model"

    def complete(self, messages, tools):
        return Reply()


class Quiet:
    def record(self, *a, **k):
        pass

    def schemas(self, names=None):
        return []

    def execute(self, name, args):
        raise AssertionError("no tool was expected")


def agent_with(facts, personality):
    return IRASAgent(Provider(), Quiet(), facts, Quiet(), smart_tools=True, context_fact_limit=10, context_message_limit=8, personality=personality)


def system_text(messages):
    return "\n".join(m["content"] for m in messages if m["role"] == "system")


def test_her_style_in_the_prompt_follows_whoever_is_talking(facts, personality):
    agent = agent_with(facts, personality)
    with scope.use(A):
        teach(personality, SHORT, 6)
        teach(personality, SERIOUS, 6)
    with scope.use(A):
        alice = agent._current_system_prompt()
        assert "iras.personality" not in system_text(agent._base_messages("hello"))
    with scope.use(B):
        bob = agent._current_system_prompt()
    with scope.use(NOBODY):
        nobody = agent._current_system_prompt()
    with scope.use(GUEST):
        guest = agent._current_system_prompt()
    assert alice != bob
    assert bob == nobody == guest


def test_a_chat_message_teaches_only_the_person_who_sent_it(facts, personality):
    agent = agent_with(facts, personality)
    for _ in range(3):
        with scope.use(A):
            agent.handle(SHORT)
    with scope.use(GUEST):
        agent.handle(SHORT)
        agent.handle(SERIOUS)
    assert numbers(personality, A)["verbosity"] < DEFAULT["verbosity"]
    assert numbers(personality, B) == DEFAULT and numbers(personality, NOBODY) == DEFAULT
    assert facts.get_fact(SHARED_KEY) is None  # the guest did not teach the shared style either


# ---------- the words ----------
def test_a_style_is_described_in_plain_words():
    words = {w["key"]: (w["label"], w["value"]) for w in describe(PersonalityState())}
    assert words == {"length": ("Answers", "Short"), "jokes": ("Jokes", "A little"), "warmth": ("Warmth", "Very warm"), "tone": ("Tone", "Casual")}
    s = PersonalityState(verbosity=0.04, humor=0.0, warmth=0.40, formality=0.50)
    assert [w["value"] for w in describe(s)] == ["Very short", "None", "Calm", "Formal"]
    s = PersonalityState(verbosity=0.40, humor=0.70, warmth=0.70, formality=0.30)
    assert [w["value"] for w in describe(s)] == ["Long", "A lot", "Warm", "Polite"]
    assert all(set(w) == {"key", "label", "value"} for w in describe(s))


# ---------- the routes ----------
def authorize(header):
    if header != "Bearer ok":
        raise HTTPException(status_code=401, detail="no")


def style_client(personality, db):
    app = FastAPI()
    register_personality_routes(app, authorize, lambda: personality, lambda: db)
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer ok"})
    return client


def test_the_screen_lists_each_persons_style_in_words_only(personality):
    db = FakeDB()
    store = ids.IdentityStore(db)
    alice = store.add_person("Alice")["person_id"]
    bob = store.add_person("Bob")["person_id"]
    client = style_client(personality, db)
    assert client.get("/v1/personality/people", headers={"Authorization": "Bearer no"}).status_code == 401

    first = client.get("/v1/personality/people").json()
    assert set(first) == {"shared", "people"}
    assert [(p["name"], p["own"]) for p in first["people"]] == [("Alice", False), ("Bob", False)]
    assert [w["value"] for w in first["shared"]["words"]] == ["Short", "A little", "Very warm", "Casual"]

    with scope.use(Scope("person", alice)):
        teach(personality, SHORT, 4)
    second = client.get("/v1/personality/people").json()
    by_name = {p["name"]: p for p in second["people"]}
    assert by_name["Alice"]["own"] is True and by_name["Alice"]["words"][0]["value"] == "Very short"
    assert by_name["Bob"]["own"] is False and by_name["Bob"]["words"][0]["value"] == "Short"
    assert second["shared"] == first["shared"]
    assert set(by_name["Alice"]) == {"person_id", "name", "own", "words"}
    assert "verbosity" not in str(second) and "0.0" not in str(second)  # words, never the numbers behind them
    assert bob in {p["person_id"] for p in second["people"]}


def test_the_start_over_button_works_for_one_known_person(personality):
    db = FakeDB()
    store = ids.IdentityStore(db)
    alice = store.add_person("Alice")["person_id"]
    bob = store.add_person("Bob")["person_id"]
    client = style_client(personality, db)
    with scope.use(Scope("person", alice)):
        teach(personality, SHORT, 4)
    with scope.use(Scope("person", bob)):
        teach(personality, SHORT, 4)
    assert client.post(f"/v1/personality/people/{alice}/reset", headers={"Authorization": "Bearer no"}).status_code == 401
    assert client.post("/v1/personality/people/per_nobody/reset").status_code == 404
    done = client.post(f"/v1/personality/people/{alice}/reset").json()
    assert done["name"] == "Alice" and done["own"] is True and done["words"][0]["value"] == "Short"
    with scope.use(Scope("person", bob)):
        assert personality.state.verbosity < DEFAULT["verbosity"]  # Bob kept his


def test_forgetting_a_person_in_the_identity_routes_forgets_their_style():
    forgotten = []

    class Ops:
        def forget_style(self, person_id):
            forgotten.append(person_id)

    db = FakeDB()
    app = FastAPI()
    identity_routes.register_identity_routes(app, authorize, lambda: db, memory_ops=Ops())
    client = TestClient(app)
    client.headers.update({"Authorization": "Bearer ok"})
    store = ids.IdentityStore(db)

    both = store.add_person("Both")["person_id"]  # a face and a voice
    store.add_face(both, unit(1))
    store.add_voice(both, unit(2))
    assert client.delete(f"/v1/identity/people/{both}/face").status_code == 200
    assert forgotten == []  # the voice is still known, so the person stays and so does their style
    assert client.delete(f"/v1/identity/people/{both}/voice").status_code == 200
    assert forgotten == [both]  # the last way to know them is gone, so they are gone

    other = store.add_person("Other")["person_id"]
    assert client.delete(f"/v1/identity/people/{other}").status_code == 200
    assert forgotten == [both, other]

    bare = FastAPI()  # a server without the memory part still forgets people
    identity_routes.register_identity_routes(bare, authorize, lambda: db)
    c2 = TestClient(bare)
    c2.headers.update({"Authorization": "Bearer ok"})
    third = store.add_person("Third")["person_id"]
    assert c2.delete(f"/v1/identity/people/{third}").status_code == 200


# ---------- the real server ----------
@pytest.fixture()
def cloud(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    try:
        from iras import cloud_api
    except ImportError as exc:
        pytest.skip(f"the cloud server cannot load in this environment ({exc})")
    return cloud_api


def test_the_cloud_server_has_the_routes_and_the_forget_hook(cloud, monkeypatch):
    paths = {(m, r.path) for r in cloud.app.routes for m in getattr(r, "methods", ())}
    assert ("GET", "/v1/personality/people") in paths
    assert ("POST", "/v1/personality/people/{person_id}/reset") in paths
    forgotten = []
    monkeypatch.setattr(cloud, "runtime", types.SimpleNamespace(personality=types.SimpleNamespace(forget_person=forgotten.append)))
    cloud._MemoryOps().forget_style("per_x")
    assert forgotten == ["per_x"]
