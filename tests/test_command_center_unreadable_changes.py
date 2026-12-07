"""A change that cannot be confirmed is said out loud (the page side, update 15).

Update 14 did this for the steps that DELETE. Two more places on the Identity screen change something without deleting it, and
they had the same problem. IRAS.api gives back null, and does not fail, when the server says OK with a page that is not JSON (a
wrong address, a sign-in page, a proxy that is waking the server up).

  D. "Start over" (How she talks to each person) did not look at the answer. A page gave "She is back to how she starts out with
     Sara." and nobody could tell if it was true. Now it says "I cannot tell if she started over with Sara. Look at the list."
     The card is read again, and its list shows the truth (a person with a style of their own has the badge and the button).
  E. "Make the old memories mine" and "Share all of their memories" read the numbers out of the answer. A page gave zero and
     the screen said "There was nothing shared to give to Sara." (or "Sara had no memories of their own to share."), which can
     be false after a move that did happen. Now it says "I cannot tell if the memories were moved. Look at the Memory screen."
     That screen says whose each memory is.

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
LOOK = " Look at the list."
STARTED_UNSURE = "I cannot tell if she started over with Sara."
MOVE_UNSURE = "I cannot tell if the memories were moved. Look at the Memory screen."
COMPUTER = "Cannot read properties of null"


def code_only(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


MOVE = code_only(SCRIPT[SCRIPT.index("async function moveMemories"): SCRIPT.index("/* ---------- forget a person completely ---------- */")])
START = code_only(SCRIPT[SCRIPT.index("async function startOver"): SCRIPT.index("async function refresh()")])


# ---------- the source and the built page ----------
def test_the_two_new_sentences_are_written_once_and_are_in_the_built_page():
    assert SCRIPT.count('const CANNOT_MOVE = "' + MOVE_UNSURE + '";') == 1
    assert SCRIPT.count('const cannotStartOver = (name) => "I cannot tell if she started over with " + name + ".";') == 1
    assert 'const CANNOT_MOVE = "' + MOVE_UNSURE + '";' in PAGE and "const cannotStartOver = (name) =>" in PAGE   # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                           # the update 13 sentence is still written once
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files


def test_both_steps_check_the_answer_before_they_say_it_worked():
    assert "if (!readable(r))" in START and "styleMsg = cannotStartOver(who.name) + LOOK;" in START
    assert START.index("if (!readable(r))") < START.index('"She is back to how she starts out with "')
    assert "if (!readable(r))" in MOVE and "ownMsg = CANNOT_MOVE;" in MOVE
    assert MOVE.index("if (!readable(r))") < MOVE.index("Number(r.memories)") < MOVE.index('"There was nothing shared to give to "')
    assert "Number(r && r.memories)" not in MOVE                              # a missing answer is no longer read as zero


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const SCRIPT = fs.readFileSync(__FILE__, "utf8");
const CASES = __CASES__;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function run(cfg) {
  const els = {}, calls = [], dialogs = [], toasts = [], icons = [], listeners = {};
  const mk = () => ({
    dataset: {}, textContent: "", innerHTML: "", value: "", disabled: false, hidden: false, className: "",
    style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    on: {}, addEventListener(type, fn) { this.on[type] = fn; }, setAttribute() {}, removeAttribute() {},
    querySelector: () => mk(), querySelectorAll: () => [], closest: () => null, scrollIntoView() {}, focus() {},
  });
  const $ = (sel) => els[sel] || (els[sel] = mk());
  const counters = {};
  const next = (key, list) => { const n = counters[key] || 0; counters[key] = n + 1; return list[Math.min(n, list.length - 1)]; };
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const GOOD = {
    status: { available: true, models_ready: true, voice: { available: true, models_ready: true } },
    people: { people: [{ person_id: "per_sara", name: "Sara", faces: 1, voices: 1 }] },
    styles: { people: [{ person_id: "per_sara", name: "Sara", own: true, words: [{ label: "Answers", value: "Very short" }] }], shared: { words: [{ label: "Answers", value: "Short" }] } },
    leftovers: { nothing: true },
  };
  const get = (key) => reply(next(key, cfg[key] || [GOOD[key]]));
  const api = (path, opts) => {
    const method = (opts && opts.method) || "GET";
    calls.push(method + " " + path);
    if (path === "/v1/identity/status") return get("status");
    if (path === "/v1/identity/people") return get("people");
    if (path === "/v1/personality/people") return get("styles");
    if (path === "/v1/identity/leftovers") return get("leftovers");
    if (path === "/v1/personality/people/per_sara/reset") return reply(cfg.reset);
    if (path === "/v1/identity/people/per_sara/claim-memory") return reply(cfg.claim);
    if (path === "/v1/identity/people/per_sara/share-memory") return reply(cfg.share);
    return Promise.reject(new Error("unexpected call " + method + " " + path));
  };
  const ctx = {
    $, esc: (s) => String(s), icon: () => "", clamp: (v, a, b) => Math.min(b, Math.max(a, v)),
    toast: (m, o) => { toasts.push(String(m)); icons.push(o && o.icon); },
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit() {} },
    IRAS: { api, people: { use() {} }, who: { current: () => null, clear() {} } },
    window: { confirm: (m) => { dialogs.push(String(m)); return cfg.yes !== false; } },
    document: {}, navigator: {}, console, setTimeout, clearTimeout, setInterval, clearInterval, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(SCRIPT, ctx, { filename: "75-identity.js" });
  ctx.IRAS.initIdentity();
  const snap = () => ({
    ownHint: $("#ownHint").textContent, styleHint: $("#styleHint").textContent, styleList: $("#styleList").innerHTML,
    ownList: $("#ownList").innerHTML, ownButtonsOff: /disabled/.test($("#ownList").innerHTML), styleButtonsOff: /disabled/.test($("#styleList").innerHTML),
    dialogs: dialogs.slice(), calls: calls.slice(), toasts: toasts.slice(), icons: icons.slice(),
  });
  const press = {
    startover: () => $("#styleList").on.click({ target: { closest: (s) => (s === "[data-style-reset]" ? { dataset: { styleReset: "per_sara" } } : null) } }),
    claim: () => $("#ownList").on.click({ target: { closest: (s) => (s === "[data-claim]" ? { dataset: { claim: "per_sara" } } : null) } }),
    share: () => $("#ownList").on.click({ target: { closest: (s) => (s === "[data-share]" ? { dataset: { share: "per_sara" } } : null) } }),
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

KINDS = (("null", None), ("a string", "ok"), ("a number", 7), ("true", True), ("a list", []))   # null is what IRAS.api gives for a page that is not JSON
FAILS = {"__error": "The server answered 503."}
OWN = {"people": [{"person_id": "per_sara", "name": "Sara", "own": True, "words": [{"label": "Answers", "value": "Very short"}]}], "shared": {"words": []}}
SHARED = {"people": [{"person_id": "per_sara", "name": "Sara", "own": False, "words": [{"label": "Answers", "value": "Short"}]}], "shared": {"words": []}}


def all_cases() -> dict:
    cases = {}
    for kind, value in KINDS:
        cases["start over: " + kind] = {"reset": value, "steps": ["startover"]}
        for action in ("claim", "share"):
            cases[action + ": " + kind] = {action: value, "steps": [action]}
    cases["start over: cannot look again either"] = {"styles": [OWN, None], "reset": None, "steps": ["startover"]}
    cases["start over: read"] = {"styles": [OWN, SHARED], "reset": {"person_id": "per_sara", "name": "Sara"}, "steps": ["startover"]}
    cases["start over: the server fails"] = {"reset": FAILS, "steps": ["startover"]}
    cases["start over: answered No"] = {"yes": False, "reset": {"person_id": "per_sara"}, "steps": ["startover"]}
    cases["claim: read"] = {"claim": {"person_id": "per_sara", "facts": 1, "memories": 2}, "steps": ["claim"]}
    cases["share: read"] = {"share": {"person_id": "per_sara", "facts": 1, "memories": 2}, "steps": ["share"]}
    cases["claim: read, nothing to give"] = {"claim": {"person_id": "per_sara", "facts": 0, "memories": 0}, "steps": ["claim"]}
    cases["share: read, nothing to share"] = {"share": {"person_id": "per_sara", "facts": 0, "memories": 0}, "steps": ["share"]}
    cases["claim: the server fails"] = {"claim": FAILS, "steps": ["claim"]}
    cases["share: answered No"] = {"yes": False, "share": {"person_id": "per_sara", "facts": 1, "memories": 2}, "steps": ["share"]}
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


def posts(calls):
    return [c for c in calls if c.startswith("POST")]


# ---------- D: Start over ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_start_over_that_cannot_be_read_does_not_say_she_is_back_and_the_list_is_read_again(ran, kind):
    step = ran["start over: " + kind]["steps"][0]
    assert len(step["dialogs"]) == 1 and step["dialogs"][0].startswith("Start over for Sara?")
    assert posts(step["calls"]) == ["POST /v1/personality/people/per_sara/reset"]       # sent once, after the Yes
    assert step["styleHint"] == STARTED_UNSURE + LOOK                                  # the list was read again, so the sentence stays as it is
    assert "back to how she starts out" not in step["styleHint"] and not any("back to how she starts out" in t for t in step["toasts"])
    assert step["toasts"][-1] == STARTED_UNSURE + LOOK and step["icons"][-1] != "check"  # a green check would say it worked
    assert step["calls"].count("GET /v1/personality/people") == 2                       # the card looked again: its list shows the truth
    assert "Sara" in step["styleList"] and "data-style-reset" in step["styleList"] and step["styleButtonsOff"] is False   # and she can be tried again


def test_when_the_card_cannot_look_again_either_it_says_both_and_not_look_at_the_list(ran):
    step = ran["start over: cannot look again either"]["steps"][0]
    assert step["styleHint"] == STARTED_UNSURE + " I could not look again. " + SAID
    assert LOOK not in step["styleHint"] and COMPUTER not in step["styleHint"]
    assert step["styleList"] == ""


def test_a_readable_start_over_still_says_she_is_back_as_before(ran):
    step = ran["start over: read"]["steps"][0]
    assert step["styleHint"] == "She is back to how she starts out with Sara."
    assert step["toasts"][-1] == "She is back to how she starts out with Sara." and step["icons"][-1] == "check"
    assert "Uses the shared style" in step["styleList"] and "data-style-reset" not in step["styleList"]   # the card looked again: she has no style of her own now


def test_a_failing_server_is_told_as_before_on_start_over(ran):
    step = ran["start over: the server fails"]["steps"][0]
    assert step["styleHint"] == "Could not start over. The server answered 503."


def test_answering_no_sends_nothing(ran):
    step = ran["start over: answered No"]["steps"][0]
    assert len(step["dialogs"]) == 1 and posts(step["calls"]) == []


# ---------- E: the two memory buttons ----------
@pytest.mark.parametrize("action", ["claim", "share"])
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_memory_move_that_cannot_be_read_says_nobody_can_tell_and_not_that_nothing_was_shared(ran, action, kind):
    step = ran[action + ": " + kind]["steps"][0]
    assert len(step["dialogs"]) == 1
    assert posts(step["calls"]) == ["POST /v1/identity/people/per_sara/" + action + "-memory"]   # sent once, after the Yes
    assert step["ownHint"] == MOVE_UNSURE
    assert step["toasts"] == [MOVE_UNSURE] and step["icons"] == ["cloud-off"]                  # not a green check
    said = step["ownHint"] + " ".join(step["toasts"])
    for words in ("now has", "are shared again", "nothing shared", "no memories of their own", "to give to"):
        assert words not in said
    assert step["ownButtonsOff"] is False                                                      # the buttons are back at once


def test_the_move_sentences_say_where_to_look():
    assert MOVE_UNSURE.endswith("Look at the Memory screen.")


def test_readable_moves_still_say_what_moved_as_before(ran):
    assert ran["claim: read"]["steps"][0]["ownHint"] == "Sara now has 2 memories and 1 fact of their own."
    assert ran["share: read"]["steps"][0]["ownHint"] == "2 memories and 1 fact of Sara are shared again."
    assert ran["claim: read"]["steps"][0]["icons"] == ["check"]


def test_a_readable_answer_with_nothing_in_it_still_says_there_was_nothing_as_before(ran):
    assert ran["claim: read, nothing to give"]["steps"][0]["ownHint"] == "There was nothing shared to give to Sara."
    assert ran["share: read, nothing to share"]["steps"][0]["ownHint"] == "Sara had no memories of their own to share."


def test_a_failing_server_is_told_as_before_on_the_move(ran):
    assert ran["claim: the server fails"]["steps"][0]["ownHint"] == "Could not move the memories. The server answered 503."


def test_answering_no_moves_nothing(ran):
    step = ran["share: answered No"]["steps"][0]
    assert len(step["dialogs"]) == 1 and posts(step["calls"]) == []
