"""An answer that cannot be read is said out loud (the page side, update 13).

The Identity screen asks two read-only questions before it deletes anything. The button "Forget completely" asks what
it would delete (GET /v1/identity/people/{id}/forget-preview). The card "Left behind by people she forgot before" asks
what is left behind (GET /v1/identity/leftovers). IRAS.api gives back null, and does not fail, when the server says OK
with a page that is not JSON (a wrong address, a sign-in page, a proxy that is waking the server up). Before update 13
the button then stayed on "Checking what she knows about ..." for good, and the card showed nothing and said nothing.
Now both say "The server answered, but not in a way I can read." and, where it is true, "Nothing was deleted.".

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a
pretend server (they press the real buttons), so a later change cannot quietly break what matters: no question is asked
and nothing that deletes is sent, the words reach the screen, the buttons come back, a second press works, a good answer
that comes later clears the words, and after a clean up the card never says that nothing was deleted (something was).
The real behaviour is also tried in a real browser by clients/web/command-center/qa/browser-test.cjs (the sections
"Identity screen: forget a person completely" and "Identity screen: what people she forgot before left behind").
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CC = ROOT / "clients" / "web" / "command-center"
PAGE = (ROOT / "clients" / "web" / "index.html").read_text(encoding="utf-8")
SCRIPT_FILE = CC / "src" / "js" / "75-identity.js"
SCRIPT = SCRIPT_FILE.read_text(encoding="utf-8")

SAID = "The server answered, but not in a way I can read."


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


HELPERS = code_only(SCRIPT[: SCRIPT.index("/* ---------- Face ID ---------- */")])
FORGET = code_only(SCRIPT[SCRIPT.index("/* ---------- forget a person completely ---------- */"): SCRIPT.index("/* ---------- how she talks to each person ---------- */")])
LEFT = code_only(SCRIPT[SCRIPT.index("/* ---------- what people she forgot before left behind ---------- */"): SCRIPT.index("IRAS.initIdentity")])
LOAD = LEFT[LEFT.index("async function loadLeft()"): LEFT.index("async function cleanUp()")]


# ---------- the source and the built page ----------
def test_one_sentence_and_one_check_are_written_once_at_the_top_and_are_in_the_built_page():
    assert HELPERS.count('const UNREADABLE = "' + SAID + '";') == 1
    assert HELPERS.count('const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);') == 1
    assert SCRIPT.count(SAID) == 1                                                  # written once: the button and the card both use it
    assert 'const UNREADABLE = "' + SAID + '";' in PAGE and "const readable = (a) =>" in PAGE   # the page was rebuilt
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                               # the key's name stays out of the web files


def test_the_button_checks_the_answer_before_it_asks_and_before_anything_is_sent_that_deletes():
    body = FORGET[FORGET.index("async function forgetCompletely"):]
    look = body[body.index('IRAS.api(base + "/forget-preview")'): body.index("window.confirm(")]
    assert "if (!readable(plan))" in look and "plan = null;" in look                # not an object: there is nothing to ask about
    assert 'ownMsg = UNREADABLE + " Nothing was deleted.";' in look                 # true: a press changes nothing before the question
    assert '$("#ownHint").textContent = ownMsg;' in look                            # the words reach the screen (and stay when the list is drawn again)
    assert "if (!plan || !window.confirm(forgetQuestion(who.name, plan)))" in body  # the line that stops everything did not change
    assert body.index("if (!readable(plan))") < body.index("window.confirm(") < body.index('"/forget-everything"')


def test_the_card_checks_the_answer_and_after_a_clean_up_it_never_says_that_nothing_was_deleted():
    assert 'left = await IRAS.api("/v1/identity/leftovers");' in LOAD
    assert 'if (readable(left)) $("#leftHint").textContent = leftMsg;' in LOAD
    assert 'UNREADABLE + " Nothing was deleted."' in LOAD                           # a plain look deletes nothing
    assert 'afterLook(leftMsg)' in LOAD                                             # after a clean up something WAS deleted: that comes first (update 14: "Look at the list" goes, there is no list)
    assert LOAD.count("left = null;") == 2                                          # an answer that cannot be read and a failing server both empty the card
    assert LOAD.index("drawLeft();") > LOAD.index("catch (e)")                      # and the card is drawn in every case


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const SCRIPT = fs.readFileSync(__FILE__, "utf8");
const CASES = __CASES__;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function run(cfg) {
  const els = {}, calls = [], dialogs = [], toasts = [], listeners = {};
  const mk = () => ({
    dataset: {}, textContent: "", innerHTML: "", value: "", disabled: false, hidden: false, className: "",
    style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    on: {}, addEventListener(type, fn) { this.on[type] = fn; }, setAttribute() {}, removeAttribute() {},
    querySelector: () => mk(), querySelectorAll: () => [], closest: () => null, scrollIntoView() {}, focus() {},
  });
  const $ = (sel) => els[sel] || (els[sel] = mk());
  let nextLeft = 0;
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const api = (path, opts) => {
    const method = (opts && opts.method) || "GET";
    calls.push(method + " " + path);
    if (path === "/v1/identity/status") return Promise.resolve({ available: true, models_ready: true, voice: { available: true, models_ready: true } });
    if (path === "/v1/identity/people") return Promise.resolve({ people: [{ person_id: "per_sara", name: "Sara", faces: 1, voices: 1 }] });
    if (path === "/v1/personality/people") return Promise.resolve({ people: [], shared: { words: [] } });
    if (path === "/v1/identity/leftovers") { const l = cfg.leftovers; return reply(l[Math.min(nextLeft++, l.length - 1)]); }
    if (path === "/v1/identity/leftovers/clean") return reply(cfg.clean);
    if (path === "/v1/identity/people/per_sara/forget-preview") return reply(cfg.preview);
    if (path === "/v1/identity/people/per_sara/forget-everything") return reply(cfg.forget);
    return Promise.reject(new Error("unexpected call " + method + " " + path));
  };
  const ctx = {
    $, esc: (s) => String(s), icon: () => "", clamp: (v, a, b) => Math.min(b, Math.max(a, v)),
    toast: (m) => toasts.push(String(m)),
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit() {} },
    IRAS: { api, people: { use() {} }, who: { current: () => null, clear() {} } },
    window: { confirm: (m) => { dialogs.push(String(m)); return cfg.yes !== false; } },
    document: {}, navigator: {}, console, setTimeout, clearTimeout, setInterval, clearInterval, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(SCRIPT, ctx, { filename: "75-identity.js" });
  ctx.IRAS.initIdentity();
  const snap = () => ({
    ownHint: $("#ownHint").textContent, leftHint: $("#leftHint").textContent, leftList: $("#leftList").innerHTML,
    leftCleanOff: $("#leftClean").disabled, leftLookOff: $("#leftLook").disabled, buttonsOff: /disabled/.test($("#ownList").innerHTML),
    dialogs: dialogs.slice(), calls: calls.slice(), toasts: toasts.slice(),
  });
  const press = {
    forget: () => $("#ownList").on.click({ target: { closest: (s) => (s === "[data-forget-all]" ? { dataset: { forgetAll: "per_sara" } } : null) } }),
    clean: () => $("#leftClean").on.click(),
    look: () => $("#leftLook").on.click(),
  };
  listeners.view({ view: "identity" });   // opening the screen, like the real page does
  await wait(40);
  const out = { opened: snap(), steps: [] };
  for (const step of cfg.steps || []) { press[step](); await wait(40); out.steps.push(snap()); }
  return out;
}

(async () => {
  const results = [];
  for (const cfg of CASES) results.push(await run(cfg));
  console.log(JSON.stringify(results));
})().catch((e) => { console.error((e && e.stack) || e); process.exit(1); });
"""

PREVIEW = {"faces": 1, "voices": 1, "memories": 2, "facts": 1, "style": False, "calendars": 0, "reminders": 0,
           "reminders_waiting": 0, "calendar_reminders": 0}
SOME_LEFT = {"people": 1, "memories": 2, "facts": 0, "calendars": 0, "reminders": 0, "styles": 0, "check": "c1"}
KINDS = (("null", None), ("a string", "ok"), ("a number", 7), ("true", True), ("a list", []))   # null is what IRAS.api gives for a page that is not JSON
FAILS = {"__error": "The server answered 503."}


def all_cases() -> dict:
    nobody_left = {"leftovers": [{"nothing": True}]}
    cases = {}
    for kind, value in KINDS:
        cases["button: " + kind] = dict(nobody_left, preview=value, steps=["forget", "forget"])
    cases["button: an object, answered No"] = dict(nobody_left, preview=PREVIEW, yes=False, steps=["forget"])
    cases["button: an object, answered Yes"] = dict(nobody_left, preview=PREVIEW, yes=True, forget={"deleted": {"memories": 2}}, steps=["forget"])
    cases["button: the server fails"] = dict(nobody_left, preview=FAILS, steps=["forget"])
    cases["card: cannot be read"] = {"leftovers": [value for _, value in KINDS], "steps": ["look"] * (len(KINDS) - 1)}
    cases["card: after a clean up the look again cannot be read"] = {"leftovers": [SOME_LEFT, None], "clean": {"deleted": {"memories": 2}}, "steps": ["clean"]}
    cases["card: an object"] = {"leftovers": [SOME_LEFT]}
    cases["card: the server fails"] = {"leftovers": [FAILS]}
    cases["card: cannot be read, then a good answer"] = {"leftovers": [None, SOME_LEFT], "steps": ["look"]}
    return cases


def run_node(cases: dict) -> dict:
    names = list(cases)
    js = HARNESS.replace("__FILE__", json.dumps(str(SCRIPT_FILE))).replace("__CASES__", json.dumps([cases[n] for n in names]))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)  # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr
    return dict(zip(names, json.loads(done.stdout)))


@pytest.fixture(scope="module")
def ran():
    if shutil.which("node") is None:
        pytest.skip("Node is not installed here; the real browser test covers the same behaviour")
    return run_node(all_cases())


def sent_that_changes(calls):
    return [c for c in calls if not c.startswith("GET ")]


# ---------- the button ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_press_on_an_answer_that_cannot_be_read_says_so_asks_nothing_deletes_nothing_and_can_be_pressed_again(ran, kind):
    first, second = ran["button: " + kind]["steps"]
    for snap in (first, second):
        assert snap["ownHint"] == SAID + " Nothing was deleted."
        assert snap["dialogs"] == []                                  # no question was asked
        assert sent_that_changes(snap["calls"]) == []                 # and nothing that deletes was sent
        assert snap["buttonsOff"] is False                            # the buttons are back at once
        assert not any("forget-everything" in c for c in snap["calls"])
    assert second["calls"].count("GET /v1/identity/people/per_sara/forget-preview") == 2   # the second press was not blocked: it asked again


def test_a_readable_answer_still_asks_the_question_with_the_numbers_and_a_no_sends_nothing(ran):
    step = ran["button: an object, answered No"]["steps"][0]
    assert len(step["dialogs"]) == 1 and step["dialogs"][0].startswith("Forget Sara completely?\n\nI will delete, for good:")
    assert "2 memories and 1 fact that only Sara can use" in step["dialogs"][0]
    assert sent_that_changes(step["calls"]) == []
    assert step["ownHint"] == "" and step["buttonsOff"] is False


def test_a_readable_answer_and_a_yes_still_forgets_as_before(ran):
    step = ran["button: an object, answered Yes"]["steps"][0]
    assert len(step["dialogs"]) == 1
    assert sent_that_changes(step["calls"]) == ["POST /v1/identity/people/per_sara/forget-everything"]
    assert step["ownHint"] == "Forgot Sara completely. Deleted 2 memories too."


def test_a_server_that_fails_is_told_as_before(ran):
    step = ran["button: the server fails"]["steps"][0]
    assert step["ownHint"] == "Could not check what she knows about Sara. Nothing was deleted. The server answered 503."
    assert step["dialogs"] == [] and sent_that_changes(step["calls"]) == [] and step["buttonsOff"] is False


# ---------- the card ----------
def test_the_card_says_so_when_an_answer_cannot_be_read_and_lists_nothing_and_clean_up_stays_off(ran):
    shots = ran["card: cannot be read"]
    assert len(shots["steps"]) == len(KINDS) - 1
    for snap in [shots["opened"]] + shots["steps"]:                   # the first look, and one more look for each other kind of answer
        assert snap["leftHint"] == SAID + " Nothing was deleted."
        assert snap["leftList"] == ""                                 # nothing is listed
        assert snap["leftCleanOff"] is True                           # so nothing can be sent without numbers on the screen
        assert snap["leftLookOff"] is False                           # and Look again works
        assert sent_that_changes(snap["calls"]) == [] and snap["dialogs"] == []


def test_after_a_clean_up_the_card_does_not_say_that_nothing_was_deleted(ran):
    step = ran["card: after a clean up the look again cannot be read"]["steps"][0]
    assert step["leftHint"] == "Cleaned up. Deleted 2 memories, and the rest that was left. I could not look again. " + SAID
    assert "Nothing was deleted" not in step["leftHint"]              # something WAS deleted a moment ago
    assert len(step["dialogs"]) == 1 and step["dialogs"][0].startswith("Clean up what people she forgot before left behind?")
    assert sent_that_changes(step["calls"]) == ["POST /v1/identity/leftovers/clean"]
    assert step["leftList"] == "" and step["leftCleanOff"] is True and step["leftLookOff"] is False
    assert any(t.startswith("Cleaned up.") for t in step["toasts"])


def test_a_good_answer_is_listed_as_before(ran):
    opened = ran["card: an object"]["opened"]
    assert "2 memories" in opened["leftList"] and opened["leftHint"] == "" and opened["leftCleanOff"] is False


def test_a_server_that_fails_is_told_as_before_on_the_card(ran):
    opened = ran["card: the server fails"]["opened"]
    assert opened["leftHint"] == "Could not look for what people she forgot before left behind. The server answered 503."
    assert opened["leftList"] == "" and opened["leftCleanOff"] is True


def test_the_next_good_answer_clears_the_words_and_lists_the_numbers(ran):
    shots = ran["card: cannot be read, then a good answer"]
    assert shots["opened"]["leftHint"] == SAID + " Nothing was deleted."
    step = shots["steps"][0]
    assert step["leftHint"] == "" and "2 memories" in step["leftList"] and step["leftCleanOff"] is False
