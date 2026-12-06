"""A delete answer that cannot be read is said out loud, and so is a whole screen (the page side, update 14).

Update 13 made the two read-only questions of the Identity screen say "The server answered, but not in a way I can read."
IRAS.api gives back null, and does not fail, when the server says OK with a page that is not JSON (a wrong address, a
sign-in page, a proxy that is waking the server up). Three places were left:

  C. The step that DELETES (Forget completely after Yes, and Clean up after Yes) got such a page and said "Forgot Sara
     completely." or "Cleaned up." Nobody could tell if it was true. Now it says "I cannot tell if anything was deleted.
     Look at the list." and the list is read again, because the list shows the truth.
  A. If the whole server answers such a page when the Identity screen opens, every hint showed the computer's message
     "Cannot read properties of null (reading 'people')". Now it says the update 13 sentence.
  B. The same for the card "How she talks to each person".

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a pretend
server (they press the real buttons). The real browser test (qa/browser-test.cjs) tries the same in a real browser.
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
TELL = "I cannot tell if anything was deleted."
LOOK = " Look at the list."
COMPUTER = "Cannot read properties of null"


def code_only(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


FORGET = code_only(SCRIPT[SCRIPT.index("/* ---------- forget a person completely ---------- */"): SCRIPT.index("/* ---------- how she talks to each person ---------- */")])
STYLE = code_only(SCRIPT[SCRIPT.index("async function loadStyle()"): SCRIPT.index("async function startOver")])
REFRESH = code_only(SCRIPT[SCRIPT.index("async function refresh()"): SCRIPT.index("function lastOne")])
CLEAN = code_only(SCRIPT[SCRIPT.index("async function cleanUp()"): SCRIPT.index("IRAS.initIdentity")])


# ---------- the source and the built page ----------
def test_the_new_sentence_is_written_once_and_is_in_the_built_page():
    assert SCRIPT.count('const CANNOT_TELL = "' + TELL + '";') == 1
    assert SCRIPT.count('const LOOK = "' + LOOK + '";') == 1
    assert 'const CANNOT_TELL = "' + TELL + '";' in PAGE                      # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                           # the update 13 sentence is still written once
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files


def test_both_delete_steps_check_the_answer_before_they_say_it_worked():
    for body, word in ((FORGET, '"Forgot "'), (CLEAN, '"Cleaned up."')):
        assert "if (!readable(r))" in body
        assert body.index("if (!readable(r))") < body.index(word)           # the check comes before the words of success
    assert "ownMsg = CANNOT_TELL + LOOK;" in FORGET
    assert "leftMsg = CANNOT_TELL + LOOK;" in CLEAN
    assert FORGET.count("ok = true;") == 1 and FORGET.index("ok = true;") > FORGET.index("} else {")   # "she is gone" is only believed for an answer that was read


def test_the_whole_screen_and_the_style_card_check_their_answers():
    assert "if (!readable(s) || !readable(p)) throw UNREAD;" in REFRESH
    assert REFRESH.index("throw UNREAD;") < REFRESH.index("p.people")        # before anything is read from them
    assert "if (!readable(r))" in STYLE and "styles = null;" in STYLE
    assert STYLE.index("if (!readable(r))") < STYLE.index("styles.people")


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
  const counters = {}; let cleared = 0;
  const next = (key, list) => { const n = counters[key] || 0; counters[key] = n + 1; return list[Math.min(n, list.length - 1)]; };
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const GOOD = { status: { available: true, models_ready: true, voice: { available: true, models_ready: true } }, people: { people: [{ person_id: "per_sara", name: "Sara", faces: 1, voices: 1 }] }, styles: { people: [], shared: { words: [] } }, leftovers: { nothing: true } };
  const get = (key) => reply(next(key, cfg[key] || [GOOD[key]]));
  const api = (path, opts) => {
    const method = (opts && opts.method) || "GET";
    calls.push(method + " " + path);
    if (path === "/v1/identity/status") return get("status");
    if (path === "/v1/identity/people") return get("people");
    if (path === "/v1/personality/people") return get("styles");
    if (path === "/v1/identity/leftovers") return get("leftovers");
    if (path === "/v1/identity/leftovers/clean") return reply(cfg.clean);
    if (path === "/v1/identity/people/per_sara/forget-preview") return reply(cfg.preview);
    if (path === "/v1/identity/people/per_sara/forget-everything") return reply(cfg.forget);
    return Promise.reject(new Error("unexpected call " + method + " " + path));
  };
  const ctx = {
    $, esc: (s) => String(s), icon: () => "", clamp: (v, a, b) => Math.min(b, Math.max(a, v)),
    toast: (m) => toasts.push(String(m)),
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit() {} },
    IRAS: { api, people: { use() {} }, who: { current: () => ({ kind: "person", person_id: "per_sara" }), clear() { cleared++; } } },
    window: { confirm: (m) => { dialogs.push(String(m)); return cfg.yes !== false; } },
    document: {}, navigator: {}, console, setTimeout, clearTimeout, setInterval, clearInterval, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(SCRIPT, ctx, { filename: "75-identity.js" });
  ctx.IRAS.initIdentity();
  const snap = () => ({
    ownHint: $("#ownHint").textContent, faceHint: $("#faceHint").textContent, voiceHint: $("#voiceHint").textContent,
    styleHint: $("#styleHint").textContent, styleList: $("#styleList").innerHTML, leftHint: $("#leftHint").textContent,
    leftList: $("#leftList").innerHTML, ownList: $("#ownList").innerHTML, leftCleanOff: $("#leftClean").disabled,
    leftLookOff: $("#leftLook").disabled, buttonsOff: /disabled/.test($("#ownList").innerHTML),
    dialogs: dialogs.slice(), calls: calls.slice(), toasts: toasts.slice(), cleared,
  });
  const press = {
    forget: () => $("#ownList").on.click({ target: { closest: (s) => (s === "[data-forget-all]" ? { dataset: { forgetAll: "per_sara" } } : null) } }),
    clean: () => $("#leftClean").on.click(),
    look: () => $("#leftLook").on.click(),
    reopen: () => listeners.view({ view: "identity" }),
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

GOOD_STATUS = {"available": True, "models_ready": True, "voice": {"available": True, "models_ready": True}}
GOOD_PEOPLE = {"people": [{"person_id": "per_sara", "name": "Sara", "faces": 1, "voices": 1}]}
PREVIEW = {"faces": 1, "voices": 1, "memories": 2, "facts": 1, "style": False, "calendars": 0, "reminders": 0,
           "reminders_waiting": 0, "calendar_reminders": 0}
SOME_LEFT = {"people": 1, "memories": 2, "facts": 0, "calendars": 0, "reminders": 0, "styles": 0, "check": "c1"}
NOTHING_LEFT = {"nothing": True}
KINDS = (("null", None), ("a string", "ok"), ("a number", 7), ("true", True), ("a list", []))   # null is what IRAS.api gives for a page that is not JSON
FAILS = {"__error": "The server answered 503."}


def all_cases() -> dict:
    cases = {}
    for kind, value in KINDS:
        # C, the button: the question was answered Yes, the delete step got an answer that cannot be read; then the list says she is gone
        cases["button: " + kind] = {"preview": PREVIEW, "forget": value, "steps": ["forget"],
                                    "people": [{"people": [{"person_id": "per_sara", "name": "Sara", "faces": 1, "voices": 1}]}, {"people": []}]}
        # C, the card: the clean up got an answer that cannot be read; the look again works
        cases["card: " + kind] = {"leftovers": [SOME_LEFT, NOTHING_LEFT], "clean": value, "steps": ["clean"]}
        # A, the whole screen: every answer is not JSON
        cases["screen: " + kind] = {"status": [value], "people": [value], "styles": [value], "leftovers": [value]}
    cases["button: unreadable, and the list cannot be read again"] = {"preview": PREVIEW, "forget": None, "steps": ["forget"],
                                                                       "status": [GOOD_STATUS, None], "people": [GOOD_PEOPLE, None]}
    cases["button: read"] = {"preview": PREVIEW, "forget": {"deleted": {"memories": 2}}, "steps": ["forget"], "people": [GOOD_PEOPLE, {"people": []}]}
    cases["button: the server fails"] = {"preview": PREVIEW, "forget": FAILS, "steps": ["forget"]}
    cases["card: unreadable, then looked at again and cannot be read"] = {"leftovers": [SOME_LEFT, None], "clean": None, "steps": ["clean"]}
    cases["card: read"] = {"leftovers": [SOME_LEFT, NOTHING_LEFT], "clean": {"deleted": {"memories": 2}}, "steps": ["clean"]}
    cases["card: the server fails"] = {"leftovers": [SOME_LEFT, NOTHING_LEFT], "clean": FAILS, "steps": ["clean"]}
    for kind, value in KINDS:
        cases["style: " + kind] = {"styles": [value]}
    cases["screen: only the style answer cannot be read"] = {"styles": [None]}
    cases["screen: only the style answer cannot be read, then a good one"] = {"styles": [None, {"people": [{"person_id": "per_sara", "name": "Sara", "own": False, "words": []}], "shared": {"words": []}}], "steps": ["reopen"]}
    cases["screen: cannot be read, then a good answer"] = {"status": [None, GOOD_STATUS], "people": [None, GOOD_PEOPLE], "steps": ["reopen"]}
    cases["screen: the server fails"] = {"status": [FAILS], "people": [FAILS], "styles": [FAILS], "leftovers": [FAILS]}
    return cases


def run_node(cases: dict) -> dict:
    names = list(cases)
    js = HARNESS.replace("__FILE__", json.dumps(str(SCRIPT_FILE))).replace("__CASES__", json.dumps([cases[n] for n in names]))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return dict(zip(names, json.loads(done.stdout)))


@pytest.fixture(scope="module")
def ran():
    if shutil.which("node") is None:
        pytest.skip("Node is not installed here; the real browser test covers the same behaviour")
    return run_node(all_cases())


def deletes(calls):
    return [c for c in calls if c.startswith("POST") and ("forget-everything" in c or "leftovers/clean" in c)]


# ---------- C: the button ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_delete_step_that_cannot_be_read_does_not_say_forgot_and_sends_the_person_to_the_list(ran, kind):
    step = ran["button: " + kind]["steps"][0]
    assert len(step["dialogs"]) == 1                                         # the question was asked and answered Yes
    assert deletes(step["calls"]) == ["POST /v1/identity/people/per_sara/forget-everything"]   # and the delete was sent once
    assert "Forgot" not in step["ownHint"] and "Forgot" not in " ".join(step["toasts"])
    assert any(t == TELL + LOOK for t in step["toasts"])                     # the toast says it plainly
    assert step["buttonsOff"] is False                                       # the buttons are back at once
    assert step["calls"].count("GET /v1/identity/people") == 2               # the list was read again: it shows the truth


def test_after_it_the_screen_shows_the_list_and_keeps_the_words(ran):
    # the list (read again) says she is gone: "She does not know anyone yet" is what the list says, and it is true
    step = ran["button: null"]["steps"][0]
    assert step["ownList"] == ""
    assert step["ownHint"] == "She does not know anyone yet. Teach her a face or a voice above."


def test_when_the_list_is_still_there_the_words_stay_with_it(ran):
    shots = ran["button: unreadable, and the list cannot be read again"]["steps"][0]
    assert shots["ownHint"] == TELL + " I could not look again. " + SAID       # no "Look at the list": there is no list
    assert LOOK not in shots["ownHint"]
    assert COMPUTER not in shots["ownHint"]


def test_a_readable_answer_still_says_forgot_as_before(ran):
    step = ran["button: read"]["steps"][0]
    assert any(t == "Forgot Sara completely. Deleted 2 memories too." for t in step["toasts"])
    assert not any(TELL in t for t in step["toasts"])


def test_a_server_that_fails_is_told_as_before(ran):
    step = ran["button: the server fails"]["steps"][0]
    assert any(t == "Could not forget Sara completely. The server answered 503." for t in step["toasts"])


# ---------- C: the card ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_clean_up_that_cannot_be_read_does_not_say_cleaned_up_and_the_list_is_read_again(ran, kind):
    step = ran["card: " + kind]["steps"][0]
    assert len(step["dialogs"]) == 1 and deletes(step["calls"]) == ["POST /v1/identity/leftovers/clean"]
    assert step["leftHint"] == TELL + LOOK                                   # the list WAS read again, so the sentence stays as it is
    assert "Cleaned up" not in step["leftHint"] and "Cleaned up" not in " ".join(step["toasts"])
    assert any(t == TELL + LOOK for t in step["toasts"])
    assert step["calls"].count("GET /v1/identity/leftovers") == 2
    assert step["leftLookOff"] is False


def test_when_the_card_cannot_look_again_either_it_says_both_and_not_look_at_the_list(ran):
    step = ran["card: unreadable, then looked at again and cannot be read"]["steps"][0]
    assert step["leftHint"] == TELL + " I could not look again. " + SAID
    assert "Nothing was deleted" not in step["leftHint"]                     # it cannot be said, and it may be false
    assert step["leftList"] == "" and step["leftCleanOff"] is True and step["leftLookOff"] is False


def test_a_readable_clean_up_still_says_cleaned_up_as_before(ran):
    step = ran["card: read"]["steps"][0]
    assert step["leftHint"] == "Cleaned up. Deleted 2 memories, and the rest that was left."


def test_a_failing_clean_up_is_told_as_before(ran):
    step = ran["card: the server fails"]["steps"][0]
    assert step["leftHint"] == "The server answered 503."


# ---------- A: the whole screen ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_screen_whose_answers_cannot_be_read_says_so_everywhere_and_never_the_computers_message(ran, kind):
    snap = ran["screen: " + kind]["opened"]
    assert snap["faceHint"] == SAID and snap["voiceHint"] == SAID and snap["ownHint"] == SAID and snap["styleHint"] == SAID
    assert snap["leftHint"] == SAID + " Nothing was deleted."               # a look deletes nothing (update 13)
    for text in (snap["faceHint"], snap["voiceHint"], snap["ownHint"], snap["styleHint"], snap["leftHint"]):
        assert COMPUTER not in text and "reading 'people'" not in text
    assert snap["ownList"] == "" and snap["styleList"] == "" and snap["leftList"] == ""
    assert snap["leftCleanOff"] is True and snap["leftLookOff"] is False
    assert deletes(snap["calls"]) == []


def test_a_good_answer_that_comes_later_clears_the_words(ran):
    snap = ran["screen: cannot be read, then a good answer"]["steps"][0]
    assert snap["faceHint"] == "" and "Sara" in snap["ownList"]


def test_a_server_that_fails_is_told_as_before_on_the_screen(ran):
    snap = ran["screen: the server fails"]["opened"]
    assert snap["faceHint"] == "The server answered 503." and snap["ownHint"] == "The server answered 503." and snap["styleHint"] == "The server answered 503."
    assert snap["leftHint"] == "The server answered 503." or snap["leftHint"].startswith("Could not look for what people she forgot before left behind.")


# ---------- B: how she talks ----------
def test_the_style_card_says_so_when_only_its_answer_cannot_be_read(ran):
    snap = ran["screen: only the style answer cannot be read"]["opened"]
    assert snap["styleHint"] == SAID and snap["styleList"] == ""
    assert COMPUTER not in snap["styleHint"] and "Could not load how she talks" not in snap["styleHint"]
    assert "Sara" in snap["ownList"] and snap["faceHint"] == ""             # the rest of the screen is fine


def test_the_style_card_comes_back_with_the_next_good_answer(ran):
    snap = ran["screen: only the style answer cannot be read, then a good one"]
    assert snap["opened"]["styleHint"] == SAID
    after = snap["steps"][0]
    assert after["styleHint"] == "" and "Everyone else" in after["styleList"] and "Sara" in after["styleList"]


@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_the_style_card_says_so_for_every_kind_of_answer_that_cannot_be_read(ran, kind):
    snap = ran["style: " + kind]["opened"]
    assert snap["styleHint"] == SAID and snap["styleList"] == ""
    assert "Sara" in snap["ownList"] and snap["faceHint"] == ""             # the rest of the screen is fine


# ---------- the person is only taken off "who is here" when it is known that they are gone ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_when_nobody_can_tell_the_person_stays_who_is_here(ran, kind):
    assert ran["button: " + kind]["steps"][0]["cleared"] == 0


def test_when_it_is_known_the_person_is_no_longer_who_is_here(ran):
    assert ran["button: read"]["steps"][0]["cleared"] == 1
