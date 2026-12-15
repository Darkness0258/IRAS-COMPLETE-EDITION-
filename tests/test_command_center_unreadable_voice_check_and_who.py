"""The voice check while she listens, and the "Who are you?" window: two places that said something false for a web page (update 21).

Updates 18 to 20 made every line of Check everything say what is true when the server answers "OK" but sends a web page (IRAS.api gives
back null for that) or a JSON list. Two other places read their answer without looking at it, and said something that nobody said:

  H. The voice check that runs while you talk (39-autoid.js). A page was read as "too little speech", so Activity got the line
     "Checked who is speaking: Too little speech to tell." And because "too little speech" makes her ask once more at the end of the talk,
     she asked a server that had just sent a page a second time, and wrote the same false line again. For a JSON list, or {}, the same.
  N. The "Who are you?" window (76-who.js). A page, a JSON list (even a list that held people) or {} was read as "nobody": the window
     said "She does not know anyone yet. Teach her a face or a voice on the Identity screen." That sends the person to teach a face or a
     voice, when the truth is that nobody could read the list.

Now both say that they cannot tell, in words, and the voice check does not make one up:
  H. Activity gets one Problem line, "Could not check who is speaking: I cannot tell whose voice it was. The server answered, but not in a
     way I can read." Nothing changes (nobody is picked, nobody is dropped), nothing is remembered as "found", she does not ask again at the
     end of the talk, and she waits 2 minutes like after any other server problem (Settings says why).
  N. The window says "I cannot tell who she knows. The server answered, but not in a way I can read. Try again." and shows no names.

What was true before is still said: an answer that can be read says what it said before (a match, "nobody I know", "not sure", "too little
speech" with the seconds, an older server that has no verdict word), an empty list of people is still "She does not know anyone yet",
and an error status or a server that cannot be reached is said as before. Nothing new is asked and nothing is sent: no server change.

An answer that is an object but has none of the fields the server always sends (for example {}) counts as unreadable here too. The real
server never sends it. (Check everything still reads it as "nothing", see the notes of update 21.)

These tests read the sources and the built page, and they run the REAL scripts under Node with a pretend microphone, a pretend page and a
pretend server. The real browser test (qa/browser-test.cjs, the section "Voice check and Who is here: two places that said something false
for pages that are not JSON") tries the same in a real Chrome.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CC = ROOT / "clients" / "web" / "command-center"
JS = CC / "src" / "js"
PAGE = (ROOT / "clients" / "web" / "index.html").read_text(encoding="utf-8")
AUTO_FILE = JS / "39-autoid.js"
WHO_FILE = JS / "76-who.js"
AUTO = AUTO_FILE.read_text(encoding="utf-8")
WHO = WHO_FILE.read_text(encoding="utf-8")

SAID = "The server answered, but not in a way I can read."
CANNOT_TELL = "I cannot tell whose voice it was. " + SAID
CANNOT_LIST = "I cannot tell who she knows. " + SAID + " Try again."
NOBODY = "She does not know anyone yet. Teach her a face or a voice on the Identity screen."
FAILED = ("failed", "Could not check who is speaking")
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON", "Unexpected token")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


AUTO_CODE = code_only(AUTO)
WHO_CODE = code_only(WHO)


def between(code: str, first: str, last: str) -> str:
    return code[code.index(first): code.index(last)]


ASK = between(AUTO_CODE, "function ask(my)", "function verdictOf")
OPEN = between(WHO_CODE, "async function open()", "function close()")


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    cannot_tell = 'const CANNOT_TELL = "I cannot tell whose voice it was. " + UNREADABLE;'
    cannot_list = 'const CANNOT_LIST = "I cannot tell who she knows. " + UNREADABLE + " Try again.";'
    assert AUTO.count(cannot_tell) == 1 and WHO.count(cannot_list) == 1
    assert cannot_tell in PAGE and cannot_list in PAGE                         # the page was rebuilt
    assert AUTO.count(SAID) == 1 and WHO.count(SAID) == 1                      # the shared sentence is written once in each file (comments too)
    assert AUTO.count("I cannot tell whose voice it was") == 1 and WHO.count("I cannot tell who she knows") == 1   # and the new ones are built from it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                          # the key's name stays out of the web files
    for new in (CANNOT_TELL, CANNOT_LIST):
        assert not re.search(r"https?:|www\.|@", new), new                     # a sentence holds no address, no secret


def test_each_place_looks_at_its_answer_before_it_reads_anything_from_it():
    # H. the voice check: the answer is looked at inside the same try as the question, so the catch says it, before anything is read from it
    assert 'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);' in AUTO_CODE
    assert 'const understood = (a) => readable(a) && ("verdict" in a || "heard" in a || "match" in a);' in AUTO_CODE
    assert "if (!understood(answer)) throw new Error(CANNOT_TELL);" in ASK
    assert ASK.index("IRAS.api(") < ASK.index("if (!understood(answer))") < ASK.index("catch (err) { problem(err); return; }") < ASK.index("outcome(answer")
    # N. the Who window: the answer is looked at before .people is read, and a page does not become an empty list
    assert 'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);' in WHO_CODE
    assert "if (!readable(r) || !Array.isArray(r.people)) { people = []; drawList(CANNOT_LIST); return; }" in OPEN
    assert OPEN.index("IRAS.api(") < OPEN.index("if (!readable(r)") < OPEN.index("people = r.people;") < OPEN.index(NOBODY[:24])
    assert "(r && r.people) || []" not in WHO_CODE                              # the old way: a page became "nobody"
    assert "typeof r !==" not in WHO_CODE and "typeof answer !==" not in AUTO_CODE   # a list is an object in JavaScript: the helper is the rule


def test_nothing_new_is_asked_nothing_is_sent_and_nothing_is_stored():
    assert set(re.findall(r'"(/v1/[^"]*)"', AUTO_CODE)) == {"/v1/identity/voice/verify"}
    assert set(re.findall(r'"(/v1/[^"]*)"', WHO_CODE)) == {"/v1/identity/people"}
    for code in (AUTO_CODE, WHO_CODE):
        assert code.count("IRAS.api(") == 1 and "fetch(" not in code            # the same one question as before update 21
        for word in ("DELETE", "PUT", "PATCH", "localStorage", "indexedDB", "document.cookie", "iras-api-token", "OPENROUTER"):
            assert word not in code, word
    assert "method:" not in WHO_CODE and AUTO_CODE.count("method:") == 1        # the voice check still sends its one small recording, nothing else
    assert WHO_CODE.count("sessionStorage") == 3                                 # the same three lines as before: who is here, for this window only
    assert "sessionStorage" not in AUTO_CODE


def test_what_was_true_before_is_still_said_by_the_source():
    assert WHO.count(NOBODY) == 1 and WHO.count("I could not load the people she knows. ") == 1       # an empty list and an error: as before
    assert "problem(err)" in ASK and "audit.add({ kind: \"tool\", status: \"failed\", title: \"Could not check who is speaking\"" in AUTO_CODE
    assert 'unheard: "Too little speech to tell"' in AUTO_CODE                                      # said when the server said it
    assert 'r && r.match ? "match" : r && r.heard ? "unsure" : "unheard"' in AUTO_CODE              # an older server has no verdict word
    assert "IRAS.autoid = {\n    begin, end, listenFailed, enabled, available, hint," in AUTO_CODE
    assert "IRAS.who = { current, set, guest, clear, open, forChat };" in WHO_CODE


def test_the_real_browser_test_and_the_test_day_list_know_about_it():
    qa = (CC / "qa" / "browser-test.cjs").read_text(encoding="utf-8")
    assert "Voice check and Who is here: two places that said something false for pages that are not JSON" in qa
    day = (ROOT / "TEST-DAY.md").read_text(encoding="utf-8")
    assert "I cannot tell whose voice it was." in day and "I cannot tell who she knows." in day


# ---------- the real scripts, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const WHICH = __WHICH__, SCENARIOS = __SCENARIOS__;
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
// null is what IRAS.api gives back for "OK, but a page that is not JSON"; {"__error": "..."} is a call that fails
const fails = (a) => !!a && typeof a === "object" && !Array.isArray(a) && a.__error !== undefined;

async function voiceCheck(cfg) {
  const items = [], calls = [], toasts = [], whoSets = [];
  let node = null;
  class Audio {
    constructor() { this.sampleRate = 16000; this.state = "running"; this.destination = {}; }
    resume() {}
    close() { return Promise.resolve(); }
    createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
    createScriptProcessor() { node = { connect() {}, disconnect() {}, onaudioprocess: null }; return node; }
    createGain() { return { gain: { value: 1 }, connect() {}, disconnect() {} }; }
  }
  class Reader { readAsDataURL() { this.result = "data:audio/wav;base64,AAAA"; setTimeout(() => this.onload(), 0); } }
  const answers = cfg.answers || [cfg.answer];
  const api = (path, opts) => {
    calls.push({ path, method: opts && opts.method });
    const a = answers[Math.min(calls.length - 1, answers.length - 1)];
    return fails(a) ? Promise.reject(new Error(a.__error)) : Promise.resolve(a);
  };
  const ctx = vm.createContext({
    setTimeout, clearTimeout, console, Blob, performance, FileReader: Reader,
    window: { AudioContext: Audio, addEventListener() {} },
    navigator: { userAgent: "node-test", maxTouchPoints: 0, mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {} }] }) } },
    settings: { autoWho: true, source: "live" }, S: { mic: "off" },
    bus: { on() {}, emit() {} }, audit: { add: (x) => items.push(x) }, toast: (m) => toasts.push(m),
    IRAS: { api, live: { ok: true }, people: { withVoice: () => 1, voices: () => 1, load() {} },
            who: { current: () => cfg.here || null, set: (...a) => whoSets.push(a), clear: () => whoSets.push(["clear"]) } },
  });
  vm.runInContext(CODE, ctx);
  ctx.IRAS.autoid.begin();
  await tick(5);                                                      // the microphone opens
  const block = new Float32Array(4096).fill(0.1);                      // a loud block: a quarter of a second of "voice"
  for (let i = 0; i < (cfg.talk === "short" ? 9 : 14); i++) node.onaudioprocess({ inputBuffer: { getChannelData: () => block } });
  // 14 blocks are 3.6 seconds: she asks while you are still talking. 9 blocks are 2.3 seconds: she asks when you stop.
  for (let i = 0; i < 200 && ctx.IRAS.autoid.state().asking; i++) await tick(5);
  const waiting = ctx.IRAS.autoid.end(true);
  if (waiting) await waiting;
  for (let i = 0; i < 200 && ctx.IRAS.autoid.state().asking; i++) await tick(5);
  const st = ctx.IRAS.autoid.state();
  return { items: items.map((i) => ({ status: i.status, title: i.title, detail: i.detail })), asked: calls.length, paths: calls.map((c) => c.path),
           whoSets, toasts, last: st.last, available: st.available, hint: ctx.IRAS.autoid.hint() };
}

async function whoWindow(cfg) {
  const els = {}, mk = () => ({ innerHTML: "", textContent: "", classList: { toggle() {} }, setAttribute() {}, addEventListener() {}, dataset: {} });
  const $ = (s) => els[s] || (els[s] = mk());
  const answers = cfg.answers || [cfg.answer], asked = [];
  const api = (path) => { asked.push(path); const a = answers[Math.min(asked.length - 1, answers.length - 1)]; return fails(a) ? Promise.reject(new Error(a.__error)) : Promise.resolve(a); };
  const ctx = vm.createContext({ console, $, $$: () => [], esc: (s) => String(s), icon: () => "", clamp: (v, lo, hi) => Math.min(hi, Math.max(lo, v)),
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} }, document: { addEventListener() {} }, setInterval() {}, toast() {},
    bus: { emit() {} }, IRAS: { api, openDialog() {}, closeDialog() {}, go() {} } });
  vm.runInContext(CODE, ctx);
  for (let i = 0; i < answers.length; i++) await ctx.IRAS.who.open();   // each open asks again
  return { note: els["#whoNote"].textContent, buttons: (els["#whoPeople"].innerHTML.match(/<li>/g) || []).length,
           labels: (els["#whoPeople"].innerHTML.match(/I am [^<]*/g) || []), asked };
}

(async () => {
  const out = [];
  for (const cfg of SCENARIOS) out.push(await (WHICH === "voice" ? voiceCheck : whoWindow)(cfg));
  console.log(JSON.stringify(out));
})();
"""


def run_node(which, scenarios):
    file = AUTO_FILE if which == "voice" else WHO_FILE
    js = HARNESS.replace("__FILE__", json.dumps(str(file))).replace("__WHICH__", json.dumps(which)).replace("__SCENARIOS__", json.dumps(scenarios))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=90)  # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def lines(result):
    """What Activity got, as (status, title, detail)."""
    return [(i["status"], i["title"], i["detail"]) for i in result["items"]]


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")

# JSON that is not a page, but is not an object either: the page cannot read it, so it counts the same. (A list too: in JavaScript it is an "object".)
NOT_AN_OBJECT = [[], ["x"], "<html>", "", 0, 5, True, False]
ALICE = {"person_id": "per_a1", "name": "QA Alice", "score": 0.83}
BOB = {"person_id": "per_b2", "name": "QA Bob", "score": 0.41}


# ---------- H. the voice check while she listens ----------
@needs_node
def test_a_voice_answer_that_is_a_page_says_that_she_cannot_tell():
    [r] = run_node("voice", [{"answer": None}])
    assert lines(r) == [FAILED + (CANNOT_TELL,)]                                # one Problem line, in words
    assert "Too little speech" not in json.dumps(r["items"])                    # the false line is gone
    assert r["asked"] == 1                                                      # before: twice, because "too little speech" made her ask again at the end
    assert r["last"] is None                                                    # nothing was found, so nothing is kept as found
    assert r["whoSets"] == [] and r["toasts"] == []                             # nothing changes: nobody is picked and nobody is dropped
    assert not any(w in json.dumps(r["items"]) for w in COMPUTER)


@needs_node
def test_after_a_page_she_waits_like_after_any_other_server_problem_and_settings_says_why():
    [page, error, good] = run_node("voice", [{"answer": None}, {"answer": {"__error": "The server answered 500."}}, {"answer": {"verdict": "unsure", "heard": True, "match": None, "closest": BOB}, "talk": "short"}])
    for r in (page, error):
        assert r["available"]["ok"] is False                                    # she does not try again for a couple of minutes
        assert "cannot work now" in r["hint"] and "couple of minutes" in r["hint"]
    assert SAID in page["available"]["why"] and SAID in page["hint"]            # Settings and Check everything tell the person what happened
    assert "500" in error["available"]["why"] and SAID not in error["hint"]
    assert good["available"]["ok"] is True                                      # an answer she can read does not pause her


@needs_node
def test_a_voice_answer_that_is_json_but_not_an_object_counts_the_same():
    shapes = NOT_AN_OBJECT + [{}]                                               # {} has none of the fields the server always sends
    for shape, r in zip(shapes, run_node("voice", [{"answer": s} for s in shapes])):
        assert lines(r) == [FAILED + (CANNOT_TELL,)], (shape, lines(r))
        assert r["asked"] == 1 and r["whoSets"] == [] and r["last"] is None, shape


@needs_node
def test_a_short_talk_is_asked_once_at_the_end_and_a_page_says_the_same():
    [r] = run_node("voice", [{"answer": None, "talk": "short"}])
    assert lines(r) == [FAILED + (CANNOT_TELL,)] and r["asked"] == 1


@needs_node
def test_a_voice_answer_that_can_be_read_says_what_it_said_before():
    older_match = {"heard": True, "match": ALICE, "closest": ALICE}              # an older server has no verdict word
    older_unsure = {"heard": True, "match": None}
    older_nothing = {"heard": False, "match": None}
    answers = [
        {"verdict": "match", "heard": True, "match": ALICE, "closest": ALICE},
        {"verdict": "other", "heard": True, "match": None, "closest": BOB},
        {"verdict": "unsure", "heard": True, "match": None, "closest": {**BOB, "score": 0.55}},
        {"verdict": "unheard", "heard": False, "match": None, "closest": None, "speech": 0.4, "seconds": 1.9},
        {"verdict": "nobody", "heard": True, "match": None, "closest": None},
        older_match, older_unsure, older_nothing,
        {"verdict": "something-new", "heard": True, "match": None, "closest": None},
    ]
    done = lambda detail: [("done", "Checked who is speaking", detail)]
    expected = [
        done("It sounded like QA Alice (83% sure)."),
        done("It sounded like nobody she knows (best match 41%)."),
        done("Not sure whose voice it was (closest: QA Bob, 55%)."),
        done("Too little speech to tell (0.4 seconds of speech)."),
        done("She does not know any voice yet."),
        done("It sounded like QA Alice (83% sure)."),
        done("Not sure whose voice it was."),
        done("Too little speech to tell."),
        done("She could not tell."),
    ]
    results = run_node("voice", [{"answer": a, "talk": "short"} for a in answers])
    for a, want, r in zip(answers, expected, results):
        assert lines(r) == want, (a, lines(r))
        assert r["available"]["ok"] is True, a                                   # a real answer never pauses her
    assert results[0]["whoSets"] == [[{"person_id": "per_a1", "name": "QA Alice"}, "voice", 0.83]]   # a clear match still sets Who is here
    assert results[0]["toasts"] == ["I know your voice, QA Alice."]
    assert results[1]["whoSets"] == [] and results[2]["whoSets"] == []           # "nobody I know" and "not sure" change nothing when nobody is picked


@needs_node
def test_too_little_speech_still_makes_her_ask_once_more_but_only_when_the_server_said_it():
    unheard = {"verdict": "unheard", "heard": False, "match": None, "closest": None, "speech": 0.4, "seconds": 1.9}
    [said, page] = run_node("voice", [{"answer": unheard}, {"answer": None}])
    assert said["asked"] == 2 and len(said["items"]) == 2                       # as before: the early clip had too little speech, so she asks at the end
    assert page["asked"] == 1                                                    # a page is not "too little speech"


@needs_node
def test_a_voice_answer_with_an_error_status_is_said_as_before():
    [r] = run_node("voice", [{"answer": {"__error": "The server answered 500."}}])
    assert lines(r) == [FAILED + ("The server answered 500.",)] and r["asked"] == 1
    assert r["available"]["ok"] is False and "The server answered 500." in r["hint"] and SAID not in json.dumps(r)


@needs_node
def test_with_a_page_she_asks_the_server_once_and_only_the_one_question():
    [r] = run_node("voice", [{"answer": None}])
    assert r["paths"] == ["/v1/identity/voice/verify"]


# ---------- N. the "Who are you?" window ----------
@needs_node
def test_a_people_answer_that_is_a_page_says_that_she_cannot_tell():
    [r] = run_node("who", [{"answer": None}])
    assert r["note"] == CANNOT_LIST and r["buttons"] == 0 and r["asked"] == ["/v1/identity/people"]
    assert NOBODY not in r["note"] and not any(w in r["note"] for w in COMPUTER)


@needs_node
def test_a_people_answer_that_is_json_but_not_an_object_counts_the_same():
    shapes = NOT_AN_OBJECT + [
        {},                                                                      # none of the fields
        [{"person_id": "p1", "name": "Sara"}],                                   # a list that holds people: before, it said that she knows nobody
        {"people": None}, {"people": "x"}, {"people": {"a": 1}},                 # a "people" that is not a list
    ]
    for shape, r in zip(shapes, run_node("who", [{"answer": s} for s in shapes])):
        assert r["note"] == CANNOT_LIST and r["buttons"] == 0, (shape, r["note"])


@needs_node
def test_a_people_answer_that_can_be_read_says_what_it_said_before():
    two = {"people": [{"person_id": "p1", "name": "Sara", "faces": 1, "voices": 0}, {"person_id": "p2", "name": "Omar", "faces": 0, "voices": 2}]}
    empty, both, error, quiet = run_node("who", [{"answer": {"people": []}}, {"answer": two}, {"answer": {"__error": "The server answered 503."}},
                                                 {"answer": {"__error": ""}}])
    assert empty["note"] == NOBODY and empty["buttons"] == 0                     # the list was read, and it was empty: that is true
    assert both["note"] == "" and both["labels"] == ["I am Sara", "I am Omar"]   # the names, as before
    assert error["note"] == "I could not load the people she knows. The server answered 503." and error["buttons"] == 0
    assert quiet["note"] == "I could not load the people she knows. "


@needs_node
def test_a_page_after_a_good_answer_does_not_keep_the_old_names():
    good = {"people": [{"person_id": "p1", "name": "Sara", "faces": 1, "voices": 0}]}
    [r] = run_node("who", [{"answers": [good, None]}])
    assert r["asked"] == ["/v1/identity/people", "/v1/identity/people"]          # each time the window opens, it asks again
    assert r["note"] == CANNOT_LIST and r["buttons"] == 0                        # it does not show names that may be gone
    [back] = run_node("who", [{"answers": [None, good]}])
    assert back["note"] == "" and back["labels"] == ["I am Sara"]                # and a good answer after a page is read normally
