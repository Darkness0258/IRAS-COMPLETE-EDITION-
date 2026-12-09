"""A check or a teach that cannot be confirmed is said out loud (the page side, update 16).

Updates 13 to 15 did this for what the Identity screen LOADS, DELETES and CHANGES. Four buttons that use the camera and the
microphone had the same problem. IRAS.api gives back null, and does not fail, when the server says OK with a page that is not JSON
(a wrong address, a sign-in page, a proxy that is waking the server up).

  F. "Who is this?" (the face check) read the answer without looking at it: a page gave the computer's message "Cannot read
     properties of null (reading 'liveness')". "Who is speaking?" (the voice check) did the same, but its error was lost, so the
     line stayed on "Checking..." and showed nothing. Now both say "I cannot tell who this is." / "I cannot tell who is speaking."
     and "The server answered, but not in a way I can read. Try again." A check changes nothing, so trying again is all there is.
  G. "Teach her my face" and "Teach her my voice" counted a page as taught (and ticked the voice line), so the screen could say
     "Done. I know your face now" when the server did not keep it. Now only an answer that says ok: true counts (the server answers
     that for every picture and recording it kept, and every failure is an error). A page that is not JSON is not a "no" either:
     the server may have kept it. So it says "I cannot tell if she kept your face. Look at the list." (voice: the same with
     "voice"). The list on that card is read again, and shows the truth. If it cannot be read either, the sentence says
     "I could not look again." and why, and "Look at the list" goes.

These tests read the source and the built page, and they run the REAL script under Node with a pretend page, a pretend camera,
a pretend microphone and a pretend server (they press the real buttons). The real browser test (qa/browser-test.cjs) tries the
same in a real browser with Chrome's fake camera and microphone.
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
WHO_FACE = "I cannot tell who this is. " + SAID + " Try again."
WHO_VOICE = "I cannot tell who is speaking. " + SAID + " Try again."
KEEP_FACE = "I cannot tell if she kept your face."
KEEP_VOICE = "I cannot tell if she kept your voice."
LOST_PICTURE = "I cannot tell if she kept that picture."
LOST_RECORDING = "I cannot tell if she kept that recording."
COMPUTER = "Cannot read properties of null"


def code_only(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


HELPERS = code_only(SCRIPT[: SCRIPT.index("/* ---------- Face ID ---------- */")])
FACE = code_only(SCRIPT[SCRIPT.index("/* ---------- Face ID ---------- */"): SCRIPT.index("/* ---------- Voice ID: recording ---------- */")])
FACE_TEACH = FACE[FACE.index("async function enroll()"): FACE.index("async function check()")]
FACE_CHECK = FACE[FACE.index("async function check()"):]
VOICE = code_only(SCRIPT[SCRIPT.index("/* ---------- Voice ID: teaching and checking ---------- */"): SCRIPT.index("/* ---------- who she knows ---------- */")])
VOICE_TEACH = VOICE[VOICE.index("async function teachVoice()"): VOICE.index("async function checkVoice()")]
VOICE_CHECK = VOICE[VOICE.index("async function checkVoice()"):]
REFRESH = code_only(SCRIPT[SCRIPT.index("async function refresh()"): SCRIPT.index("function lastOne")])


# ---------- the source and the built page ----------
def test_the_new_sentences_and_checks_are_written_once_and_are_in_the_built_page():
    for line in (
        'const kept = (a) => readable(a) && a.ok === true;',
        'const cannotWho = (what) => "I cannot tell " + what + ". " + UNREADABLE + " Try again.";',
        'const cannotKeep = (what) => "I cannot tell if she kept your " + what + ".";',
        'const notKept = (what) => Object.assign(new Error("I cannot tell if she kept that " + what + "."), { unsure: true });',
    ):
        assert SCRIPT.count(line) == 1, line
        assert line in PAGE, line                                             # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                            # the update 13 sentence is still written once, and these use it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files


def test_both_checks_look_at_the_answer_before_they_read_anything_from_it():
    assert "if (!readable(r))" in FACE_CHECK and 'say(cannotWho("who this is"))' in FACE_CHECK
    assert FACE_CHECK.index("if (!readable(r))") < FACE_CHECK.index("r.liveness") < FACE_CHECK.index("r.faces")
    assert "if (!readable(r))" in VOICE_CHECK and 'hear(cannotWho("who is speaking"))' in VOICE_CHECK
    assert VOICE_CHECK.index("if (!readable(r))") < VOICE_CHECK.index("r.heard") < VOICE_CHECK.index("r.match")


def test_both_teaches_read_the_answer_and_count_a_picture_or_a_recording_only_when_it_says_ok():
    assert 'const r = await IRAS.api("/v1/identity/face/enroll"' in FACE_TEACH                 # the answer is no longer thrown away
    assert FACE_TEACH.index("if (!kept(r))") < FACE_TEACH.index("good++;")
    assert 'const r = await IRAS.api("/v1/identity/voice/enroll"' in VOICE_TEACH
    assert VOICE_TEACH.index("if (!kept(r))") < VOICE_TEACH.index("good++;") < VOICE_TEACH.index('state[i] = "done";')   # no tick before the yes
    # the order of the three endings: Done (enough were kept), then "I cannot tell", then "I only got"
    assert FACE_TEACH.index("good >= 3") < FACE_TEACH.index("else if (unsure)") < FACE_TEACH.index('"I only got "')
    assert VOICE_TEACH.index("good >= 2") < VOICE_TEACH.index("else if (unsure)") < VOICE_TEACH.index('"I only got "')
    assert 'cannotKeep("face") + LOOK' in FACE_TEACH and 'cannotKeep("voice") + LOOK' in VOICE_TEACH


def test_the_lists_are_read_again_after_a_teach_and_the_page_is_told_if_that_worked():
    assert "lookAgain(said," in FACE_TEACH and "lookAgain(said," in VOICE_TEACH
    assert "refresh();" not in FACE_TEACH and "refresh();" not in VOICE_TEACH               # only through lookAgain, which still refreshes
    assert 'return "";' in REFRESH and "return m;" in REFRESH
    assert REFRESH.index('return "";') < REFRESH.index("catch (e)") < REFRESH.index("return m;")
    assert 'said.replace(LOOK, "") + " I could not look again. " + why' in HELPERS


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const SCRIPT = fs.readFileSync(__FILE__, "utf8");
const CASES = __CASES__;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function run(cfg) {
  const els = {}, calls = [], toasts = [], spoken = [], whoSet = [], faceSaid = [], voiceSaid = [], listeners = {};
  let stopped = 0, clock = 0;
  const mk = () => ({
    dataset: {}, textContent: "", innerHTML: "", value: "", disabled: false, hidden: false, className: "",
    style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    on: {}, addEventListener(type, fn) { this.on[type] = fn; }, setAttribute() {}, removeAttribute() {},
    querySelector: () => mk(), querySelectorAll: () => [], closest: () => null, scrollIntoView() {}, focus() {},
  });
  // every sentence that was ever put on the two prompts is kept, so a test can say "this was never said, not even for a moment"
  const watch = (el, log) => { let v = ""; Object.defineProperty(el, "textContent", { get: () => v, set: (x) => { v = String(x); log.push(v); } }); return el; };
  const $ = (sel) => els[sel] || (els[sel] = mk());
  els["#faceVideo"] = Object.assign(mk(), { play: () => Promise.resolve(), videoWidth: 640, videoHeight: 480 });
  watch($("#facePrompt"), faceSaid); watch($("#voicePrompt"), voiceSaid);
  $("#faceName").value = "Sara"; $("#voiceName").value = "Sara";

  const counters = {};
  const next = (key, list) => { const n = counters[key] || 0; counters[key] = n + 1; return list[Math.min(n, list.length - 1)]; };
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const GOOD = {
    status: { available: true, models_ready: true, voice: { available: true, models_ready: true } },
    people: { people: [{ person_id: "per_sara", name: "Sara", faces: 3, voices: 2 }] },
    styles: { people: [], shared: { words: [] } },
    leftovers: { nothing: true },
  };
  const get = (key, list) => reply(next(key, list || cfg[key] || [GOOD[key]]));
  const api = (path, opts) => {
    const method = (opts && opts.method) || "GET";
    calls.push(method + " " + path);
    if (path === "/v1/identity/status") { const d = next("statusDelay", cfg.statusDelays || [0]); return d ? wait(d).then(() => get("status")) : get("status"); }
    if (path === "/v1/identity/people") return get("people");
    if (path === "/v1/personality/people") return get("styles");
    if (path === "/v1/identity/leftovers") return get("leftovers");
    if (path === "/v1/identity/face/enroll") return get("faceEnroll", cfg.faceEnroll);
    if (path === "/v1/identity/face/verify") return get("faceVerify", cfg.faceVerify);
    if (path === "/v1/identity/voice/enroll") return get("voiceEnroll", cfg.voiceEnroll);
    if (path === "/v1/identity/voice/verify") return get("voiceVerify", cfg.voiceVerify);
    return Promise.reject(new Error("unexpected call " + method + " " + path));
  };

  class FakeAudio {
    constructor() { this.state = "running"; this.sampleRate = 16000; this.destination = {}; }
    resume() { return Promise.resolve(); }
    close() { return Promise.resolve(); }
    createMediaStreamSource() {
      return { connect(node) { setTimeout(() => node.onaudioprocess && node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(4096).fill(0.05) } }), 1); }, disconnect() {} };
    }
    createScriptProcessor() { return { onaudioprocess: null, connect() {}, disconnect() {} }; }
    createGain() { return { gain: { value: 1 }, connect() {}, disconnect() {} }; }
  }
  const ctx = {
    $, esc: (s) => String(s), icon: () => "", clamp: (v, a, b) => Math.min(b, Math.max(a, v)),
    toast: (m) => toasts.push(String(m)),
    S: { cam: "off", mic: "off" },
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit() {} },
    IRAS: {
      api, people: { use() {} },
      who: { current: () => null, clear() {}, set: (p, via, score) => whoSet.push(p.name + "/" + via + "/" + score) },
      voice: { speak: (t) => spoken.push(String(t)) },
    },
    window: { confirm: () => true, AudioContext: FakeAudio },
    navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() { stopped++; } }] }) } },
    document: { createElement: () => ({ width: 0, height: 0, getContext: () => ({ drawImage() {} }), toDataURL: () => "data:image/jpeg;base64,AAAA" }) },
    performance: { now: () => (clock += 1000) },   // every look at the clock is one second later, so an 8 second recording takes a few milliseconds
    Blob, FileReader: class { readAsDataURL() { this.result = "data:audio/wav;base64,AAAA"; setTimeout(() => this.onload && this.onload(), 0); } },
    console, Promise,
    setTimeout: (fn) => setTimeout(fn, 0), clearTimeout, setInterval: (fn) => setInterval(fn, 2), clearInterval,
  };
  vm.createContext(ctx);
  vm.runInContext(SCRIPT, ctx, { filename: "75-identity.js" });
  ctx.IRAS.initIdentity();

  const snap = () => ({
    facePrompt: $("#facePrompt").textContent, voicePrompt: $("#voicePrompt").textContent, faceSaid: faceSaid.slice(), voiceSaid: voiceSaid.slice(),
    faceHint: $("#faceHint").textContent, voiceHint: $("#voiceHint").textContent,
    faceList: $("#faceList").innerHTML, voiceList: $("#voiceList").innerHTML, lines: $("#voiceLines").innerHTML,
    calls: calls.slice(), spoken: spoken.slice(), whoSet: whoSet.slice(), toasts: toasts.slice(), stopped,
  });
  const press = {
    faceTeach: () => $("#faceEnroll").on.click(), faceCheck: () => $("#faceCheck").on.click(),
    voiceTeach: () => $("#voiceEnroll").on.click(), voiceCheck: () => $("#voiceCheck").on.click(),
  };
  // waits until nothing has changed for a moment: the teach and the look after it have both finished
  async function settle() {
    let last = "", same = 0;
    for (let i = 0; i < 160 && same < 4; i++) {
      await wait(25);
      const now = JSON.stringify([calls.length, faceSaid.length, voiceSaid.length, toasts.length]);
      same = now === last ? same + 1 : 0; last = now;
    }
  }
  listeners.view({ view: "identity" });   // opening the screen, like the real page does
  await settle();
  const out = { opened: snap(), steps: [] };
  for (const step of cfg.steps || []) {
    const quick = step.endsWith("!");   // no waiting: the next press comes while the lists are still being read again
    let threw = "";   // a button that throws leaves an error in the browser's console and its line unchanged: it is recorded, not hidden
    try { await press[quick ? step.slice(0, -1) : step](); } catch (e) { threw = String((e && e.message) || e); }
    if (!quick) await settle();
    out.steps.push(Object.assign(snap(), { threw }));
  }
  await settle();
  out.end = snap();
  return out;
}

(async () => {
  const results = [];
  for (const cfg of CASES) results.push(await run(cfg));
  console.log(JSON.stringify(results));
})().catch((e) => { console.error((e && e.stack) || e); process.exit(1); });
"""

KINDS = (("null", None), ("a string", "ok"), ("a number", 7), ("true", True), ("a list", []))   # null is what IRAS.api gives for a page that is not JSON
NOT_YES = (("an empty object", {}), ("ok is false", {"ok": False}), ("ok is a word", {"ok": "yes"}))   # an object, but not a yes from the server
FAILS = {"__error": "The server answered 503."}
STATUS = {"available": True, "models_ready": True, "voice": {"available": True, "models_ready": True}}
PEOPLE = {"people": [{"person_id": "per_sara", "name": "Sara", "faces": 3, "voices": 2}]}
PERSON = {"person_id": "per_sara", "name": "Sara"}
FACE_OK = {"ok": True, "person": PERSON, "samples": 1, "quality": {"score": 0.9, "width": 200}}
VOICE_OK = {"ok": True, "person": PERSON, "samples": 1, "quality": {"speech": 6.0, "seconds": 8.0}}
FACE_MATCH = {"faces": 1, "match": {"person_id": "per_sara", "name": "Sara", "score": 0.93}, "closest": None, "liveness": {"checked": True, "passed": True}, "message": ""}
VOICE_MATCH = {"heard": True, "match": {"person_id": "per_sara", "name": "Sara", "score": 0.9}, "closest": None, "verdict": "match", "message": ""}


def all_cases() -> dict:
    cases = {}
    for kind, value in KINDS:
        cases["face check: " + kind] = {"faceVerify": [value], "steps": ["faceCheck"]}
        cases["voice check: " + kind] = {"voiceVerify": [value], "steps": ["voiceCheck"]}
        cases["face teach: all " + kind] = {"faceEnroll": [value], "steps": ["faceTeach"]}
        cases["voice teach: all " + kind] = {"voiceEnroll": [value], "steps": ["voiceTeach"]}
    for kind, value in NOT_YES:
        cases["face teach: all " + kind] = {"faceEnroll": [value], "steps": ["faceTeach"]}
        cases["voice teach: all " + kind] = {"voiceEnroll": [value], "steps": ["voiceTeach"]}
    cases["face check: null, twice"] = {"faceVerify": [None], "steps": ["faceCheck", "faceCheck"]}
    cases["voice check: null, twice"] = {"voiceVerify": [None], "steps": ["voiceCheck", "voiceCheck"]}
    # a check that could be read says what it said before
    cases["face check: a match"] = {"faceVerify": [FACE_MATCH], "steps": ["faceCheck"]}
    cases["face check: no face"] = {"faceVerify": [{"faces": 0, "match": None, "closest": None, "liveness": None, "message": "I cannot see a face."}], "steps": ["faceCheck"]}
    cases["face check: a face she does not know"] = {"faceVerify": [{"faces": 1, "match": None, "closest": None, "liveness": None, "message": "I do not know you yet."}], "steps": ["faceCheck"]}
    cases["face check: the server fails"] = {"faceVerify": [FAILS], "steps": ["faceCheck"]}
    cases["voice check: a match"] = {"voiceVerify": [VOICE_MATCH], "steps": ["voiceCheck"]}
    cases["voice check: too little speech"] = {"voiceVerify": [{"heard": False, "match": None, "closest": None, "verdict": "unheard", "message": "I heard too little speech."}], "steps": ["voiceCheck"]}
    cases["voice check: a voice she does not know"] = {"voiceVerify": [{"heard": True, "match": None, "closest": {"person_id": "per_sara", "name": "Sara", "score": 0.41}, "verdict": "unsure", "message": "I am not sure who that is."}], "steps": ["voiceCheck"]}
    cases["voice check: the server fails"] = {"voiceVerify": [FAILS], "steps": ["voiceCheck"]}
    # a teach: the mixes
    cases["face teach: all kept"] = {"faceEnroll": [FACE_OK], "steps": ["faceTeach"]}
    cases["face teach: 2 kept, then unreadable"] = {"faceEnroll": [FACE_OK, FACE_OK, None], "steps": ["faceTeach"]}
    cases["face teach: 3 kept, then unreadable"] = {"faceEnroll": [FACE_OK, FACE_OK, FACE_OK, None], "steps": ["faceTeach"]}
    cases["face teach: 1 kept, then the server fails"] = {"faceEnroll": [FACE_OK, FAILS], "steps": ["faceTeach"]}
    cases["face teach: the server always fails"] = {"faceEnroll": [FAILS], "steps": ["faceTeach"]}
    cases["face teach: 2 fail, then unreadable"] = {"faceEnroll": [FAILS, FAILS, None], "steps": ["faceTeach"]}
    cases["voice teach: all kept"] = {"voiceEnroll": [VOICE_OK], "steps": ["voiceTeach"]}
    cases["voice teach: 2 kept, then unreadable"] = {"voiceEnroll": [VOICE_OK, VOICE_OK, None], "steps": ["voiceTeach"]}
    cases["voice teach: 1 kept, then unreadable"] = {"voiceEnroll": [VOICE_OK, None], "steps": ["voiceTeach"]}
    cases["voice teach: 1 kept, then the server fails"] = {"voiceEnroll": [VOICE_OK, FAILS], "steps": ["voiceTeach"]}
    cases["voice teach: the server always fails"] = {"voiceEnroll": [FAILS], "steps": ["voiceTeach"]}
    # a teach that cannot be confirmed, and then the lists cannot be read either
    cases["face teach: unreadable, the lists too"] = {"faceEnroll": [None], "status": [STATUS, None], "people": [PEOPLE, None], "steps": ["faceTeach"]}
    cases["face teach: unreadable, the server fails after"] = {"faceEnroll": [None], "status": [STATUS, FAILS], "people": [PEOPLE, FAILS], "steps": ["faceTeach"]}
    cases["voice teach: unreadable, the lists too"] = {"voiceEnroll": [None], "status": [STATUS, None], "people": [PEOPLE, None], "steps": ["voiceTeach"]}
    cases["voice teach: unreadable, the server fails after"] = {"voiceEnroll": [None], "status": [STATUS, FAILS], "people": [PEOPLE, FAILS], "steps": ["voiceTeach"]}
    cases["face teach: kept, the lists cannot be read"] = {"faceEnroll": [FACE_OK], "status": [STATUS, None], "people": [PEOPLE, None], "steps": ["faceTeach"]}
    # something newer was said while the lists were being read again: it stays
    cases["face teach: unreadable, then a check says something newer"] = {
        "faceEnroll": [None], "status": [STATUS, None], "people": [PEOPLE, None], "statusDelays": [0, 200],
        "faceVerify": [FACE_MATCH], "steps": ["faceTeach!", "faceCheck"],
    }
    cases["voice teach: unreadable, then a check says something newer"] = {
        "voiceEnroll": [None], "status": [STATUS, None], "people": [PEOPLE, None], "statusDelays": [0, 200],
        "voiceVerify": [VOICE_MATCH], "steps": ["voiceTeach!", "voiceCheck"],
    }
    return cases


def run_node(cases: dict) -> dict:
    names = list(cases)
    js = HARNESS.replace("__FILE__", json.dumps(str(SCRIPT_FILE))).replace("__CASES__", json.dumps([cases[n] for n in names]))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert done.returncode == 0, done.stderr
    return dict(zip(names, json.loads(done.stdout)))


@pytest.fixture(scope="module")
def ran():
    if shutil.which("node") is None:
        pytest.skip("Node is not installed here; the real browser test covers the same behaviour")
    return run_node(all_cases())


def posts(calls, path):
    return [c for c in calls if c == "POST " + path]


def people_reads(calls):
    return sum(1 for c in calls if c == "GET /v1/identity/people")


def ticks(step):
    return step["lines"].count('data-s="done"')


def said_anywhere(step, key):
    return " | ".join(step[key])


# ---------- F: the face check ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_face_check_that_cannot_be_read_says_so_and_not_the_computers_message(ran, kind):
    step = ran["face check: " + kind]["steps"][0]
    assert step["threw"] == ""
    assert step["facePrompt"] == WHO_FACE
    assert COMPUTER not in said_anywhere(step, "faceSaid") and "undefined" not in said_anywhere(step, "faceSaid")
    assert len(posts(step["calls"], "/v1/identity/face/verify")) == 1
    assert step["spoken"] == [] and step["whoSet"] == []                                      # nobody was greeted and nobody was picked
    assert not any(w in step["facePrompt"] for w in ("It is ", "I cannot see a face", "I do not know you"))   # no guess in either direction


def test_after_an_unreadable_face_check_the_button_works_again(ran):
    steps = ran["face check: null, twice"]["steps"]
    assert steps[0]["facePrompt"] == WHO_FACE and steps[1]["facePrompt"] == WHO_FACE
    assert len(posts(steps[1]["calls"], "/v1/identity/face/verify")) == 2                     # the second press was sent: it did not stay busy


def test_a_face_check_that_can_be_read_says_what_it_said_before(ran):
    step = ran["face check: a match"]["steps"][0]
    assert step["facePrompt"] == "It is Sara (93% sure). I saw you turn your head. I will use your name in chat."
    assert step["whoSet"] == ["Sara/face/0.93"] and step["spoken"] == ["Hey Sara. It is you."]
    assert ran["face check: no face"]["steps"][0]["facePrompt"] == "I cannot see a face."
    assert ran["face check: a face she does not know"]["steps"][0]["facePrompt"] == "I do not know you yet."
    assert ran["face check: the server fails"]["steps"][0]["facePrompt"] == "The server answered 503."


# ---------- F: the voice check ----------
@pytest.mark.parametrize("kind", [k for k, _ in KINDS])
def test_a_voice_check_that_cannot_be_read_says_so_and_does_not_stay_on_checking(ran, kind):
    step = ran["voice check: " + kind]["steps"][0]
    assert step["threw"] == ""                                                                # the old button threw here, and its line stayed on "Checking…"
    assert step["voicePrompt"] == WHO_VOICE
    assert step["voicePrompt"] != "Checking…" and step["voiceSaid"][-1] == WHO_VOICE          # the last thing said, not only a thing said once
    assert len(posts(step["calls"], "/v1/identity/voice/verify")) == 1
    assert step["spoken"] == [] and step["whoSet"] == []
    assert step["stopped"] >= 1                                                               # the microphone was let go
    assert not any(w in step["voicePrompt"] for w in ("It is ", "I do not know your voice", "I am not sure"))


def test_after_an_unreadable_voice_check_the_button_works_again(ran):
    steps = ran["voice check: null, twice"]["steps"]
    assert steps[0]["threw"] == "" and steps[1]["threw"] == ""
    assert steps[0]["voicePrompt"] == WHO_VOICE and steps[1]["voicePrompt"] == WHO_VOICE
    assert len(posts(steps[1]["calls"], "/v1/identity/voice/verify")) == 2


def test_a_voice_check_that_can_be_read_says_what_it_said_before(ran):
    step = ran["voice check: a match"]["steps"][0]
    assert step["voicePrompt"] == "It is Sara (90% sure). I will use your name in chat."
    assert step["whoSet"] == ["Sara/voice/0.9"] and step["spoken"] == ["Hey Sara. I know your voice."]
    assert ran["voice check: too little speech"]["steps"][0]["voicePrompt"] == "I heard too little speech."
    assert ran["voice check: a voice she does not know"]["steps"][0]["voicePrompt"] == "I am not sure who that is. The closest voice I know is Sara (41%)."
    assert ran["voice check: the server fails"]["steps"][0]["voicePrompt"] == "The server answered 503."


# ---------- G: Teach her my face ----------
FACE_UNREADABLE = ["face teach: all " + k for k, _ in KINDS] + ["face teach: all " + k for k, _ in NOT_YES]


@pytest.mark.parametrize("name", FACE_UNREADABLE)
def test_a_face_teach_that_cannot_be_confirmed_does_not_say_done_and_sends_you_to_the_list(ran, name):
    step = ran[name]["steps"][0]
    assert step["facePrompt"] == KEEP_FACE + LOOK
    said = said_anywhere(step, "faceSaid")
    assert "Done." not in said and "I know your face" not in said and "I only got" not in said   # not even for a moment
    assert said.count(LOST_PICTURE) == 5                                                       # every picture said so, while it happened
    assert COMPUTER not in said
    assert len(posts(step["calls"], "/v1/identity/face/enroll")) == 5                         # she still tried all five
    assert step["spoken"] == []                                                                # and did not say "I will remember you"
    assert people_reads(step["calls"]) == 2                                                    # the list was read again, so "the list" is the truth
    assert "Sara" in step["faceList"] and "3 pictures" in step["faceList"] and step["faceHint"] == ""   # and it is there to look at


def test_a_face_teach_that_was_kept_says_done_as_before(ran):
    step = ran["face teach: all kept"]["steps"][0]
    assert step["facePrompt"] == "Done. I know your face now, Sara."
    assert step["spoken"] == ["Okay Sara. I will remember you."]
    assert "I cannot tell" not in said_anywhere(step, "faceSaid")
    assert len(posts(step["calls"], "/v1/identity/face/enroll")) == 5 and people_reads(step["calls"]) == 2


def test_enough_kept_pictures_still_say_done_when_some_answers_could_not_be_read(ran):
    step = ran["face teach: 3 kept, then unreadable"]["steps"][0]
    assert step["facePrompt"] == "Done. I know your face now, Sara."                         # three were confirmed, so it is true
    assert said_anywhere(step, "faceSaid").count(LOST_PICTURE) == 2


def test_too_few_kept_pictures_with_some_that_cannot_be_read_do_not_say_i_only_got(ran):
    step = ran["face teach: 2 kept, then unreadable"]["steps"][0]
    assert step["facePrompt"] == KEEP_FACE + LOOK                                              # she may have kept the other three
    assert "I only got" not in said_anywhere(step, "faceSaid")
    step = ran["face teach: 2 fail, then unreadable"]["steps"][0]
    assert step["facePrompt"] == KEEP_FACE + LOOK


def test_a_face_teach_where_the_server_says_no_is_told_as_before(ran):
    assert ran["face teach: 1 kept, then the server fails"]["steps"][0]["facePrompt"] == "I only got 1 good pictures. Try again in better light."
    assert ran["face teach: the server always fails"]["steps"][0]["facePrompt"] == "I only got 0 good pictures. Try again in better light."
    assert "The server answered 503." in said_anywhere(ran["face teach: the server always fails"]["steps"][0], "faceSaid")


def test_when_the_lists_cannot_be_read_again_either_a_face_teach_says_both_and_not_look_at_the_list(ran):
    step = ran["face teach: unreadable, the lists too"]["steps"][0]
    assert step["facePrompt"] == KEEP_FACE + " I could not look again. " + SAID
    assert LOOK not in step["facePrompt"] and COMPUTER not in step["facePrompt"]
    assert step["faceSaid"][-2] == KEEP_FACE + LOOK                                            # it was said first, then it was made true
    assert step["faceHint"] == SAID                                                            # the card says the same under the list
    step = ran["face teach: unreadable, the server fails after"]["steps"][0]
    assert step["facePrompt"] == KEEP_FACE + " I could not look again. The server answered 503."


def test_a_kept_face_teach_is_not_changed_when_the_lists_cannot_be_read_after_it(ran):
    step = ran["face teach: kept, the lists cannot be read"]["steps"][0]
    assert step["facePrompt"] == "Done. I know your face now, Sara."                         # it was kept: that is not in doubt
    assert step["faceHint"] == SAID


def test_something_newer_that_was_said_while_the_lists_were_read_again_is_not_written_over(ran):
    steps = ran["face teach: unreadable, then a check says something newer"]["steps"]
    final = ran["face teach: unreadable, then a check says something newer"]["end"]
    assert steps[1]["facePrompt"] == "It is Sara (93% sure). I saw you turn your head. I will use your name in chat."
    assert final["facePrompt"] == steps[1]["facePrompt"]                                       # still, after the late answer came
    assert "I could not look again" not in said_anywhere(final, "faceSaid")
    assert final["faceHint"] == SAID                                                           # the card itself still says it could not read


# ---------- G: Teach her my voice ----------
VOICE_UNREADABLE = ["voice teach: all " + k for k, _ in KINDS] + ["voice teach: all " + k for k, _ in NOT_YES]


@pytest.mark.parametrize("name", VOICE_UNREADABLE)
def test_a_voice_teach_that_cannot_be_confirmed_does_not_say_done_or_tick_a_line(ran, name):
    step = ran[name]["steps"][0]
    assert step["voicePrompt"] == KEEP_VOICE + LOOK
    said = said_anywhere(step, "voiceSaid")
    assert "Done." not in said and "I know your voice" not in said and "I only got" not in said
    assert said.count(LOST_RECORDING) == 3
    assert COMPUTER not in said
    assert ticks(step) == 0                                                                    # a tick says "she has it": nobody can tell
    assert len(posts(step["calls"], "/v1/identity/voice/enroll")) == 3
    assert step["spoken"] == [] and step["stopped"] >= 1                                       # and the microphone was let go
    assert people_reads(step["calls"]) == 2
    assert "Sara" in step["voiceList"] and "2 recordings" in step["voiceList"] and step["voiceHint"] == ""


def test_a_voice_teach_that_was_kept_says_done_and_ticks_every_line_as_before(ran):
    step = ran["voice teach: all kept"]["steps"][0]
    assert step["voicePrompt"] == "Done. I know your voice now, Sara."
    assert ticks(step) == 3 and step["spoken"] == ["Okay Sara. I will remember your voice."]
    assert "I cannot tell" not in said_anywhere(step, "voiceSaid")


def test_enough_kept_recordings_still_say_done_when_one_answer_could_not_be_read(ran):
    step = ran["voice teach: 2 kept, then unreadable"]["steps"][0]
    assert step["voicePrompt"] == "Done. I know your voice now, Sara."
    assert ticks(step) == 2                                                                    # only the two that were confirmed
    assert said_anywhere(step, "voiceSaid").count(LOST_RECORDING) == 1


def test_too_few_kept_recordings_with_some_that_cannot_be_read_do_not_say_i_only_got(ran):
    step = ran["voice teach: 1 kept, then unreadable"]["steps"][0]
    assert step["voicePrompt"] == KEEP_VOICE + LOOK
    assert ticks(step) == 1 and "I only got" not in said_anywhere(step, "voiceSaid")


def test_a_voice_teach_where_the_server_says_no_is_told_as_before(ran):
    assert ran["voice teach: 1 kept, then the server fails"]["steps"][0]["voicePrompt"] == "I only got 1 good recording. Try again in a quiet place, close to the microphone."
    assert ran["voice teach: the server always fails"]["steps"][0]["voicePrompt"] == "I only got 0 good recordings. Try again in a quiet place, close to the microphone."


def test_when_the_lists_cannot_be_read_again_either_a_voice_teach_says_both_and_not_look_at_the_list(ran):
    step = ran["voice teach: unreadable, the lists too"]["steps"][0]
    assert step["voicePrompt"] == KEEP_VOICE + " I could not look again. " + SAID
    assert LOOK not in step["voicePrompt"] and COMPUTER not in step["voicePrompt"]
    assert step["voiceSaid"][-2] == KEEP_VOICE + LOOK
    assert step["voiceHint"] == SAID
    step = ran["voice teach: unreadable, the server fails after"]["steps"][0]
    assert step["voicePrompt"] == KEEP_VOICE + " I could not look again. The server answered 503."


def test_something_newer_said_while_the_lists_were_read_again_is_not_written_over_on_the_voice_card(ran):
    case = ran["voice teach: unreadable, then a check says something newer"]
    assert case["steps"][1]["voicePrompt"] == "It is Sara (90% sure). I will use your name in chat."
    assert case["end"]["voicePrompt"] == case["steps"][1]["voicePrompt"]
    assert "I could not look again" not in said_anywhere(case["end"], "voiceSaid")


def test_no_button_threw_an_error_in_any_case(ran):
    for name, case in ran.items():
        for step in case["steps"]:
            assert step["threw"] == "", name


def test_every_sentence_that_was_said_is_free_of_the_computers_words(ran):
    for name, case in ran.items():
        for step in case["steps"]:
            for key in ("faceSaid", "voiceSaid"):
                assert COMPUTER not in said_anywhere(step, key), name
                assert "undefined" not in said_anywhere(step, key) and "[object" not in said_anywhere(step, key), name
