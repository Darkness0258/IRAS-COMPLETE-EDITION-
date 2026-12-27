"""Check everything: the last lines that showed the computer's message, or a made-up cause, for a web page (update 20).

Update 18 did the Calendar and Your PC lines. Update 19 did Server, Access token, Her voice, Forget completely and Right now. Four lines
were left that read their answer without looking at it, so a web page (IRAS.api gives back null for "OK, but not JSON") or a JSON list
gave the computer's own message, or a cause that was made up:

  P. AI, Face ID and Voice ID: "Cannot read properties of null (reading 'providers')" (and 'available', and 'voice'). For a JSON list
     they said "No AI provider has a key.", "Not available." and "The server does not know Voice ID yet.": causes nobody checked.
  Q. Database: "Unexpected token '<', ... is not valid JSON". For a JSON list it said "No database is set, so the server uses temporary
     local storage."
  U. (Found by the same run, and not on the list.) A JSON list passed the old check "is it an object?", because in JavaScript a list
     is an object. So the Left behind line said "Only old reminder notices are left: ." (with nothing after it), and, much worse, a
     person's own "what would Forget completely delete?" answer that was a list gave an OK line: "would delete, all together: nothing
     but their names". That is a made-up safety answer, right before a button that deletes. Both lines use the same rule as all the others now.

Now each of these lines says that it cannot tell, in words, and is a Problem. A wrong address (a web page for every question) gives
12 lines that say "I cannot tell" (Left behind and the person's own question say the bare sentence of update 12), and not one computer
message. What was true before is still said: an answer that can be read says what it said before, and so do an error, a refused token
and a server that cannot be reached. Nothing new is asked and nothing is sent: no server change.

An object that can be read but has none of the fields (for example {}) is still read as "nothing" by several lines. The real server
never sends that; it is not pinned here, and it is in the notes of update 20 as found, not fixed.

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a pretend server (they
press the real "Run checks"). The real browser test (qa/browser-test.cjs, the section "Check everything: four lines that showed the
computer's message for pages that are not JSON") tries the same in a real Chrome.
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
SCRIPT_FILE = CC / "src" / "js" / "81-check.js"
SCRIPT = SCRIPT_FILE.read_text(encoding="utf-8")

SAID = "The server answered, but not in a way I can read."
LOGS = "Look at the Render logs, then check again."
ADDRESS = ("Check the address in Connection above. A sleeping service takes about a minute to wake, so wait a minute and check again. "
           "If it stays, look at the Render logs.")
SERVER = "I cannot tell if the server is running. " + SAID
TOKEN = "I cannot tell if the server accepted your token. " + SAID
VOICE = "I cannot tell if she can speak. " + SAID
LIST = "I cannot tell if anybody is on her list. " + SAID
RIGHT = "I cannot tell if Right now works. " + SAID
CALENDAR = "I cannot tell if your calendar works. " + SAID
WHICH_PC = "I cannot tell which PC is online. " + SAID
AI = "I cannot tell if an AI is ready. " + SAID
DATABASE = "I cannot tell if the database is connected. " + SAID
FACE = "I cannot tell if Face ID works. " + SAID
VOICE_ID = "I cannot tell if Voice ID works. " + SAID
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON", "Unexpected token")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(SCRIPT)


def between(first: str, last: str) -> str:
    return CODE[CODE.index(first): CODE.index(last)]


AI_LINE = between('{ id: "ai"', '{ id: "database"')
DATABASE_LINE = between('{ id: "database"', '{ id: "voice"')
FACE_LINE = between('{ id: "face"', '{ id: "voiceid"')
VOICE_ID_LINE = between('{ id: "voiceid"', '{ id: "leftbehind"')
LEFT_LINE = between('{ id: "leftbehind"', '{ id: "forgetq"')
FORGET_LINE = between('{ id: "forgetq"', '{ id: "calendar"')


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    for line in (
        'const AI_UNREADABLE = "I cannot tell if an AI is ready. " + UNREADABLE;',
        'const DATABASE_UNREADABLE = "I cannot tell if the database is connected. " + UNREADABLE;',
        'const FACE_UNREADABLE = "I cannot tell if Face ID works. " + UNREADABLE;',
        'const VOICE_ID_UNREADABLE = "I cannot tell if Voice ID works. " + UNREADABLE;',
    ):
        assert SCRIPT.count(line) == 1, line
        assert line in PAGE, line                                             # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                            # the shared sentence is still written once, and every line uses it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files
    for new in (AI, DATABASE, FACE, VOICE_ID):
        assert SCRIPT.count(new) == 0                                         # only built from the constant, never written out twice


def test_each_line_looks_at_its_answer_before_it_reads_anything_from_it():
    # P. AI: the answer is looked at before .providers is read
    assert "if (!readable(p)) return fail(AI_UNREADABLE, LOOK_AGAIN);" in AI_LINE
    assert AI_LINE.index("if (!readable(p))") < AI_LINE.index("p.providers") < AI_LINE.index("No AI provider has a key.")
    # Q. Database: a web page is caught, and the answer is looked at before any field is read
    assert "try { j = await r.json(); } catch (e)" in DATABASE_LINE and "const j = await r.json();" not in DATABASE_LINE
    assert "if (!readable(j)) return fail(DATABASE_UNREADABLE, LOOK_AGAIN);" in DATABASE_LINE
    assert DATABASE_LINE.index("if (!r.ok)") < DATABASE_LINE.index("r.json()") < DATABASE_LINE.index("if (!readable(j))") < DATABASE_LINE.index("j.database_help")
    # P. Face ID and Voice ID: the answer they share is looked at by each, before .available and .voice are read
    assert "if (!readable(s)) return fail(FACE_UNREADABLE, LOOK_AGAIN);" in FACE_LINE
    assert FACE_LINE.index("if (!readable(s))") < FACE_LINE.index("s.available") < FACE_LINE.index("Not available.")
    assert "if (!readable(s)) return fail(VOICE_ID_UNREADABLE, LOOK_AGAIN);" in VOICE_ID_LINE
    assert VOICE_ID_LINE.index("if (!readable(s))") < VOICE_ID_LINE.index("s.voice") < VOICE_ID_LINE.index("does not know Voice ID yet")
    # U. Left behind and a person's own question: the same rule, and not "typeof ... is an object" (a list is an object in JavaScript)
    assert "if (!readable(p)) return fail(UNREADABLE, LOOK_AGAIN);" in LEFT_LINE
    assert "if (!readable(plan)) return fail(UNREADABLE, LOOK_AGAIN);" in FORGET_LINE
    assert "typeof p !==" not in CODE and "typeof plan !==" not in CODE


def test_nothing_new_is_asked_and_nothing_is_sent():
    addresses = set(re.findall(r'"(/(?:v1/|health|ready)[^"]*)"', CODE))
    assert addresses == {"/health", "/ready", "/v1/calendar/events?days=7", "/v1/calendar/status", "/v1/devices", "/v1/identity/leftovers",
                         "/v1/identity/people", "/v1/identity/people/", "/v1/identity/status", "/v1/providers/status", "/v1/remote/policy",
                         "/v1/right-now?", "/v1/tts"}, addresses
    assert CODE.count("IRAS.api(") == 10 and CODE.count("fetch(") == 3           # the same questions as before update 20
    assert CODE.count("method:") == 1 and 'fetch(server() + "/v1/tts"' in CODE   # the whole script: still only the one tiny speech request
    for word in ("DELETE", "PUT", "PATCH", "localStorage", "sessionStorage", "/leftovers/clean", "forget-everything"):
        assert word not in CODE, word
    for new in (AI, DATABASE, FACE, VOICE_ID):
        assert not re.search(r"https?:|www\.|@", new), new                       # a sentence holds no address, no secret


def test_the_sentences_of_updates_18_and_19_are_still_there():
    for line in (
        'const CALENDAR_UNREADABLE = "I cannot tell if your calendar works. " + UNREADABLE;',
        'const SERVER_UNREADABLE = "I cannot tell if the server is running. " + UNREADABLE;',
        'const TOKEN_UNREADABLE = "I cannot tell if the server accepted your token. " + UNREADABLE;',
        'const VOICE_UNREADABLE = "I cannot tell if she can speak. " + UNREADABLE;',
        'const LIST_UNREADABLE = "I cannot tell if anybody is on her list. " + UNREADABLE;',
        'const RIGHT_NOW_UNREADABLE = "I cannot tell if Right now works. " + UNREADABLE;',
    ):
        assert SCRIPT.count(line) == 1, line


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const SCENARIOS = __SCENARIOS__;
const BASE = "https://iras.example.test", TOKEN = "TOKEN-SECRET-123";
const RIGHT_NOW = "/v1/right-now?tz=Asia/Karachi";
const FINE = {
  "/v1/providers/status": { providers: [{ name: "Gemini", ready: true }], configured_count: 1, available_count: 1, active_model: "m" },
  "/v1/identity/status": { available: true, models_ready: true, people: 2, voice: { available: true, models_ready: true } },
  "/v1/identity/leftovers": { nothing: true },
  "/v1/identity/people": { people: [] },
  "/v1/calendar/status": { available: true, feeds: [] },
  "/v1/calendar/events?days=7": { events: [], problems: [] },
  "/v1/devices": { devices: [] },
  "/v1/remote/policy": { cap: "SAFE_ACTION" },
};
FINE[RIGHT_NOW] = { clock: "4:19 PM", who: { kind: "person" }, calendar: { state: "none" }, reminders: { items: [] } };
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
// what the browser gives for "OK, but a web page": the answer is fine (200), it says text/html, and it is not JSON
const aPage = () => ({ ok: true, status: 200, headers: { get: (k) => (/^content-type$/i.test(k) ? "text/html; charset=utf-8" : "") },
  json: async () => { throw new SyntaxError("Unexpected token '<', \"<!doctype \"... is not valid JSON"); }, blob: async () => ({ size: 3000 }) });

async function scenario(cfg) {
  const calls = [], fetches = [], els = {};
  const answers = cfg.answers || {};
  const mk = () => ({ dataset: {}, textContent: "", innerHTML: "", hidden: false, disabled: false, querySelector: () => ({ textContent: "" }), addEventListener() {} });
  const $ = (sel) => (/data-check/.test(sel) ? null : (els[sel] || (els[sel] = mk())));
  // null is what IRAS.api gives back for "OK, but a page that is not JSON"; {"__error": "..."} is a call that fails
  const api = (path, opts) => {
    calls.push({ path, opts: opts === undefined ? null : opts });
    if (cfg.token === "bad" && path === "/v1/providers/status") return Promise.reject(new Error("The server refused the access token."));
    const v = has(answers, path) ? answers[path] : has(FINE, path) ? FINE[path] : undefined;
    if (v === undefined) return Promise.reject(new Error("unexpected call " + path));
    if (v && typeof v === "object" && !Array.isArray(v) && v.__error !== undefined) return Promise.reject(new Error(v.__error));
    return Promise.resolve(v);
  };
  const fetchStub = async (url, opts) => {
    fetches.push({ url: String(url), method: (opts && opts.method) || "GET" });
    if (cfg.down) throw new Error("network");
    const path = String(url).replace(BASE, "");
    if (path === "/health") {
      const h = cfg.health;                                                     // "page", {"status": 500}, {"json": anything}, or the good answer
      if (h === "page") return aPage();
      if (h && h.status) return { ok: false, status: h.status, json: async () => ({}) };
      if (h && has(h, "json")) return { ok: true, status: 200, json: async () => h.json };
      return { ok: true, status: 200, json: async () => ({ service: "IRAS Cloud", version: "9", uptime_seconds: 7200 }) };
    }
    if (path === "/ready") {
      const rd = cfg.ready;                                                     // "page", {"status": 503}, {"json": anything}, or the good answer
      if (rd === "page") return aPage();
      if (rd && rd.status) return { ok: false, status: rd.status, json: async () => ({}) };
      if (rd && has(rd, "json")) return { ok: true, status: 200, json: async () => rd.json };
      return { ok: true, status: 200, json: async () => ({ database: "postgres", database_ok: true }) };
    }
    if (path === "/v1/tts") {
      const t = cfg.tts;                                                        // "page", {"type", "used", "size"}, or the old answer with no headers at all
      if (t === "page") return aPage();
      if (t) return { ok: true, status: 200, headers: { get: (k) => (/^content-type$/i.test(k) ? (t.type || "") : /^x-iras-voice$/i.test(k) ? (t.used || "") : "") }, blob: async () => ({ size: t.size === undefined ? 4000 : t.size }) };
      return { ok: true, status: 200, headers: { get: () => "" }, blob: async () => ({ size: 4000 }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };
  const ctx = vm.createContext({
    setTimeout, clearTimeout, URL, $, console,
    esc: (s) => String(s), icon: () => "", announce() {}, toast() {},
    settings: { server: BASE, voiceProfile: "iras_human", voiceMood: "warm" },
    store: { sget: () => TOKEN },
    IRAS: { api, rightNow: { enabled: () => !!cfg.rightNow, query: () => "tz=Asia/Karachi" }, autoid: { hint: () => "on" } },
    fetch: fetchStub,
    window: { isSecureContext: true, SpeechRecognition: function () {} },
    navigator: { mediaDevices: { getUserMedia() {} }, permissions: { query: async () => ({ state: "granted" }) }, userAgent: "node-test" },
  });
  vm.runInContext(CODE, ctx);
  await ctx.IRAS.check.run();
  return { report: ctx.IRAS.check.report(), summary: els["#checkSummary"].textContent, calls, fetches };
}

(async () => {
  const out = [];
  for (const cfg of SCENARIOS) out.push(await scenario(cfg));
  console.log(JSON.stringify(out));
})();
"""


def run_node(scenarios):
    js = HARNESS.replace("__FILE__", json.dumps(str(SCRIPT_FILE))).replace("__SCENARIOS__", json.dumps(scenarios))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)  # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def line(result, name):
    """The report line of one check, as the person would paste it: '[FAIL] Server: ... -> what to do'."""
    found = [x for x in result["report"].splitlines() if x.startswith("[") and "] " + name + ": " in x]
    assert len(found) == 1, (name, result["report"])
    return found[0]


def no_computer_message(result):
    return not any(w in result["report"] for w in COMPUTER)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")

PROVIDERS = "/v1/providers/status"
IDENTITY = "/v1/identity/status"
LEFTOVERS = "/v1/identity/leftovers"
PEOPLE = "/v1/identity/people"
PREVIEW = "/v1/identity/people/per_a1/forget-preview"
RIGHT_NOW = "/v1/right-now?tz=Asia/Karachi"
# JSON that is not a page, but is not an object either: the page cannot read it, so it counts the same. (A list too: in JavaScript it is an "object".)
NOT_AN_OBJECT = [[], ["x"], "<html>", "", 0, 5, True, False]
ALL_PATHS = (PROVIDERS, IDENTITY, LEFTOVERS, PEOPLE, "/v1/calendar/status", "/v1/devices", RIGHT_NOW)
EVERYTHING = {"health": "page", "ready": "page", "tts": "page", "rightNow": True, "answers": {p: None for p in ALL_PATHS}}
EVERY_LIST = {"health": {"json": []}, "ready": {"json": []}, "tts": {"type": "application/json", "size": 3000}, "rightNow": True,
              "answers": {p: [] for p in ALL_PATHS}}
SAYS = {"Server": SERVER, "Access token": TOKEN, "AI": AI, "Database": DATABASE, "Her voice": VOICE, "Face ID": FACE, "Voice ID": VOICE_ID,
        "Forget completely": LIST, "Calendar": CALENDAR, "Right now": RIGHT, "Your PC": WHICH_PC}


# ---------- P. the AI line ----------
@needs_node
def test_a_providers_answer_that_is_a_page_says_it_cannot_tell_if_an_ai_is_ready():
    [r] = run_node([{"answers": {PROVIDERS: None}}])
    assert line(r, "AI") == "[FAIL] AI: " + AI + "  -> " + LOGS
    assert "reading 'providers'" not in r["report"] and "No AI provider has a key" not in r["report"]    # the computer's message, and a cause nobody checked
    assert line(r, "Access token") == "[FAIL] Access token: " + TOKEN + "  -> " + LOGS                     # the two lines read the same answer, and say the same
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_providers_answer_that_is_json_but_not_an_object_counts_the_same():
    for shape, r in zip(NOT_AN_OBJECT, run_node([{"answers": {PROVIDERS: s}} for s in NOT_AN_OBJECT])):
        assert line(r, "AI") == "[FAIL] AI: " + AI + "  -> " + LOGS, (shape, line(r, "AI"))
        assert "No AI provider has a key" not in r["report"], shape


@needs_node
def test_a_providers_answer_that_can_be_read_says_what_it_said_before():
    good, none, waiting = run_node([
        {},
        {"answers": {PROVIDERS: {"providers": [], "configured_count": 0, "available_count": 0}}},
        {"answers": {PROVIDERS: {"providers": [{"name": "Gemini", "ready": False}], "configured_count": 1, "available_count": 0}}},
    ])
    assert line(good, "AI") == "[OK] AI: Gemini is ready (m)."
    assert line(none, "AI") == ("[FAIL] AI: No AI provider has a key.  -> Add an AI key in Render, under Environment (for example GEMINI_API_KEY), "
                                "and redeploy.")                                                              # the server said it: that one is true
    assert line(waiting, "AI") == ("[WARN] AI: A provider is set up but none has answered yet.  -> Send one message in Chat. "
                                   "If it still fails, check the key in Render.")


# ---------- Q. the Database line ----------
@needs_node
def test_a_ready_answer_that_is_a_page_says_it_cannot_tell_if_the_database_is_connected():
    [r] = run_node([{"ready": "page"}])
    assert line(r, "Database") == "[FAIL] Database: " + DATABASE + "  -> " + LOGS
    assert "Unexpected token" not in r["report"] and "is not valid JSON" not in r["report"]
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_ready_answer_that_is_json_but_not_an_object_counts_the_same():
    shapes = NOT_AN_OBJECT + [None]
    for shape, r in zip(shapes, run_node([{"ready": {"json": s}} for s in shapes])):
        assert line(r, "Database") == "[FAIL] Database: " + DATABASE + "  -> " + LOGS, (shape, line(r, "Database"))
        assert "No database is set" not in r["report"], shape                                                  # a cause nobody checked


@needs_node
def test_a_ready_answer_that_can_be_read_says_what_it_said_before():
    shapes = [
        {"database": "postgres", "database_ok": True},
        {"database": "postgres", "database_ok": False, "database_help": ""},
        {"database": "sqlite-fallback", "database_help": "The password was refused."},
        {"database": "sqlite-local"},
    ]
    good, down, fallback, local = run_node([{"ready": {"json": s}} for s in shapes])
    assert line(good, "Database") == "[OK] Database: Your database (Postgres, for example Supabase) is connected."
    assert line(down, "Database") == "[FAIL] Database: The database is set up but not answering.  -> Check DATABASE_URL in Render."
    assert line(fallback, "Database") == ("[FAIL] Database: The server could not reach your database, so it is using temporary storage.  -> "
                                          "The password was refused. Anything saved now is lost when Render restarts. Check DATABASE_URL in Render.")
    assert line(local, "Database") == ("[WARN] Database: No database is set, so the server uses temporary local storage.  -> On Render, memory, people "
                                       "and calendars are lost on every restart. Add your Supabase connection as DATABASE_URL.")


@needs_node
def test_a_ready_answer_with_an_error_status_is_said_as_before():
    [r] = run_node([{"ready": {"status": 503}}])
    assert line(r, "Database") == ("[WARN] Database: The server did not give its database status (it answered 503).  -> "
                                   "Deploy the latest version, then check again.")


# ---------- P. the Face ID and Voice ID lines ----------
@needs_node
def test_an_identity_answer_that_is_a_page_says_it_cannot_tell_for_face_id_and_for_voice_id():
    [r] = run_node([{"answers": {IDENTITY: None}}])
    assert line(r, "Face ID") == "[FAIL] Face ID: " + FACE + "  -> " + LOGS
    assert line(r, "Voice ID") == "[FAIL] Voice ID: " + VOICE_ID + "  -> " + LOGS
    assert "reading 'available'" not in r["report"] and "reading 'voice'" not in r["report"]
    assert "Not available." not in r["report"] and "does not know Voice ID yet" not in r["report"]            # causes nobody checked
    assert no_computer_message(r), r["report"]
    assert line(r, "Left behind").startswith("[OK] Left behind:")                                            # their own question: not touched


@needs_node
def test_an_identity_answer_that_is_json_but_not_an_object_counts_the_same():
    for shape, r in zip(NOT_AN_OBJECT, run_node([{"answers": {IDENTITY: s}} for s in NOT_AN_OBJECT])):
        assert line(r, "Face ID") == "[FAIL] Face ID: " + FACE + "  -> " + LOGS, (shape, line(r, "Face ID"))
        assert line(r, "Voice ID") == "[FAIL] Voice ID: " + VOICE_ID + "  -> " + LOGS, (shape, line(r, "Voice ID"))


@needs_node
def test_an_identity_answer_that_can_be_read_says_what_it_said_before():
    answers = [
        {"available": True, "models_ready": True, "people": 1, "voice": {"available": True, "models_ready": True}},
        {"available": False, "reason": "numpy is missing"},
        {"available": True, "models_ready": False, "people": 0, "voice": {"available": True, "models_ready": False}},
        {"available": True, "models_ready": True, "people": 2},
        {"available": True, "models_ready": True, "people": 2, "voice": {"available": False, "reason": "no model"}},
    ]
    one, gone, waiting, old, novoice = run_node([{"answers": {IDENTITY: a}} for a in answers])
    assert line(one, "Face ID") == "[OK] Face ID: Ready. 1 person is known."
    assert line(one, "Voice ID") == "[OK] Voice ID: Ready. Voice check while you talk: on"
    assert line(gone, "Face ID") == ("[FAIL] Face ID: Not available. numpy is missing  -> These need numpy, onnxruntime and OpenCV on the server. "
                                     "Look at the Render build log for the install step.")
    assert line(waiting, "Face ID") == ("[WARN] Face ID: Ready, but the face models are not downloaded yet.  -> The first picture downloads about 15 MB. "
                                        "After each Render restart it downloads again.")
    assert line(waiting, "Voice ID") == ("[WARN] Voice ID: Ready, but the voice model is not downloaded yet.  -> The first recording downloads about 26 MB. "
                                         "After each Render restart it downloads again.")
    assert line(old, "Voice ID") == "[WARN] Voice ID: The server does not know Voice ID yet.  -> Deploy the latest update."   # a server that sends no voice part: true
    assert line(novoice, "Voice ID") == ("[FAIL] Voice ID: Not available. no model  -> It needs numpy and onnxruntime on the server. "
                                         "Look at the Render build log.")


# ---------- U. Left behind, and a person's own question, when the answer is a list ----------
@needs_node
def test_a_left_behind_answer_that_is_a_list_or_a_word_says_the_bare_sentence_of_update_12():
    for shape, r in zip(NOT_AN_OBJECT, run_node([{"answers": {LEFTOVERS: s}} for s in NOT_AN_OBJECT])):
        assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS, (shape, line(r, "Left behind"))
        assert "Only old reminder notices" not in r["report"], shape                                         # "left: ." with nothing after it was made up


@needs_node
def test_a_person_s_own_answer_that_is_a_list_or_a_word_is_not_ok():
    people = {"people": [{"person_id": "per_a1"}]}
    shapes = NOT_AN_OBJECT + [None]
    for shape, r in zip(shapes, run_node([{"answers": {PEOPLE: people, PREVIEW: s}} for s in shapes])):
        assert line(r, "Forget completely") == "[FAIL] Forget completely: " + SAID + "  -> " + LOGS, (shape, line(r, "Forget completely"))
        assert "nothing but their names" not in r["report"], shape                                          # the made-up safety answer


@needs_node
def test_left_behind_and_a_person_s_own_answer_say_what_they_said_before_when_they_can_be_read():
    good = run_node([{"answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: {"faces": 3, "voices": 2, "memories": 1}}}])[0]
    assert line(good, "Left behind") == "[OK] Left behind: Nothing is left behind. Everything private she keeps belongs to someone on her list."
    assert line(good, "Forget completely") == ("[OK] Forget completely: Asked about 1 person. The server answered each time. Forget completely would "
                                               "delete, all together: 3 face pictures, 2 voice recordings and 1 memory. Nothing was deleted.")
    # a person who has nothing but a name: that one is true, and it is still said (the server sends its counts, all 0)
    bare = {"person_id": "per_a1", "faces": 0, "voices": 0, "memories": 0}
    names = run_node([{"answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: bare}}])[0]
    assert line(names, "Forget completely").startswith("[OK] Forget completely: Asked about 1 person.")
    assert "nothing but their names" in line(names, "Forget completely")


# ---------- all of them together ----------
@needs_node
def test_with_a_page_for_every_question_every_line_says_what_is_true_and_none_shows_a_computer_message():
    [r] = run_node([EVERYTHING])
    for name, said in SAYS.items():
        assert line(r, name).startswith(f"[FAIL] {name}: {said}  -> "), (name, line(r, name))
    assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS                  # update 12
    assert no_computer_message(r), r["report"]                                                          # before update 20: four lines showed one
    assert "[SKIP]" not in r["report"] and "[WARN]" not in r["report"] and "[OK] Server" not in r["report"]
    assert "Summary: 3 ok, 0 to look at, 12 problems." in r["report"]                                    # only the three lines of the browser are good
    assert r["summary"] == "12 problems. Start with: Server."


@needs_node
def test_with_a_json_list_for_every_question_every_line_says_the_same():
    [r] = run_node([EVERY_LIST])
    for name, said in SAYS.items():
        assert line(r, name).startswith(f"[FAIL] {name}: {said}  -> "), (name, line(r, name))
    assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS
    for made_up in ("No AI provider has a key", "No database is set", "Not available.", "does not know Voice ID", "Only old reminder notices",
                    "nothing but their names", "nobody is on her list", "No paired PC is online", "time zone", "A voice answered", "IRAS Cloud"):
        assert made_up not in r["report"], made_up
    assert "[OK] Access token" not in r["report"]                                                      # "The server accepted your token." was the old false line
    assert no_computer_message(r), r["report"]
    assert r["summary"] == "12 problems. Start with: Server."


@needs_node
def test_the_report_counts_every_line_and_holds_nothing_private():
    [r] = run_node([EVERYTHING])
    assert len([x for x in r["report"].splitlines() if x.startswith("[")]) == 15
    for private in ("TOKEN-SECRET-123", "iras.example.test/v1", "https://"):
        assert private not in r["report"], private
    assert "Server: iras.example.test" in r["report"]                                                  # the server's name is fine, its full address is not


@needs_node
def test_the_lines_that_say_good_things_do_not_change_when_all_the_answers_can_be_read():
    [r] = run_node([{"rightNow": True, "tts": {"type": "audio/mpeg", "used": "edge:x", "size": 4000},
                     "answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: {"faces": 3, "voices": 2, "memories": 1},
                                 "/v1/devices": {"devices": [{"display_name": "QA PC", "online": True}]}}}])
    want = [
        "[OK] Server: IRAS Cloud 9 is running, up 2 hours.",
        "[OK] Access token: The server accepted your token.",
        "[OK] AI: Gemini is ready (m).",
        "[OK] Database: Your database (Postgres, for example Supabase) is connected.",
        "[OK] Her voice: edge:x answered (4 KB). Press \"Test her voice\" above to listen.",
        "[OK] Face ID: Ready. 2 people are known.",
        "[OK] Voice ID: Ready. Voice check while you talk: on",
        "[OK] Left behind: Nothing is left behind. Everything private she keeps belongs to someone on her list.",
        ("[OK] Forget completely: Asked about 1 person. The server answered each time. Forget completely would delete, all together: "
         "3 face pictures, 2 voice recordings and 1 memory. Nothing was deleted."),
        "[WARN] Calendar: No calendar is linked yet.  -> Open Agents, then Calendar, and paste your private iCal link.",
        "[OK] Right now: Works, as the person who is here. No calendar is linked. No reminder is due soon.",
        "[OK] Your PC: QA PC is online. Your server allows sessions up to Control.",
    ]
    got = [x for x in r["report"].splitlines() if x.startswith("[")]
    assert got[:12] == want, got
    assert "Summary: 14 ok, 1 to look at, 0 problems." in r["report"]


@needs_node
def test_a_refused_token_and_a_server_that_cannot_be_reached_still_skip_what_they_skipped():
    refused, down = run_node([{"token": "bad"}, {"down": True}])
    for name in ("AI", "Face ID", "Voice ID"):
        assert line(refused, name) == f"[SKIP] {name}: Skipped: fix the access token first.", name
    assert line(refused, "Database").startswith("[OK] Database:")                                      # it needs the server, not the token
    for name in ("AI", "Database", "Face ID", "Voice ID"):
        assert line(down, name) == f"[SKIP] {name}: Skipped: the server could not be reached.", name


@needs_node
def test_a_page_does_not_make_the_lines_send_anything():
    [r] = run_node([EVERYTHING])
    assert [f["url"] for f in r["fetches"] if f["method"] == "POST"] == ["https://iras.example.test/v1/tts"]
    assert [f["url"] for f in r["fetches"] if f["method"] != "POST"] == ["https://iras.example.test/health", "https://iras.example.test/ready"]


# ---------- V. an answer with none of the server's fields, such as {} (update 25) ----------
LEFT_CANNOT = "I cannot tell what is left behind. " + SAID
FORGET_CANNOT = "I cannot tell what Forget completely would delete. " + SAID
EMPTY_SAYS = {**SAYS, "Left behind": LEFT_CANNOT}
EVERY_EMPTY = {"health": {"json": {}}, "ready": {"json": {}}, "tts": {"type": "application/json", "size": 3000}, "rightNow": True,
               "answers": {p: {} for p in ALL_PATHS}}


@needs_node
def test_every_line_says_it_cannot_tell_when_the_answer_is_empty():
    [r] = run_node([EVERY_EMPTY])
    for name, sentence in EMPTY_SAYS.items():
        fix = ADDRESS if name == "Server" else LOGS
        assert line(r, name) == f"[FAIL] {name}: {sentence}  -> {fix}", (name, line(r, name))
    for sure in ("IRAS Cloud", "The server accepted your token.", "No AI provider", "No database is set", "Not available", "does not know Voice ID",
                 "Only old reminder notices", "time zone", "nothing but their names", "Read 0 events"):
        assert sure not in r["report"], sure


@needs_node
def test_empty_parts_of_an_answer_are_not_sure_either():
    person = {"people": [{"person_id": "per_a1"}]}
    status = {"available": True, "feeds": [{"feed_id": "f1", "name": "QA"}]}
    preview, events, voice, left = run_node([
        {"answers": {PEOPLE: person, PREVIEW: {}}},
        {"answers": {"/v1/calendar/status": status, "/v1/calendar/events?days=7": {}}},
        {"answers": {IDENTITY: {"available": True, "models_ready": True, "people": 1, "voice": {}}}},
        {"answers": {LEFTOVERS: {"nothing": False}}},
    ])
    assert line(preview, "Forget completely") == f"[FAIL] Forget completely: {FORGET_CANNOT}  -> {LOGS}"
    assert line(events, "Calendar") == f"[FAIL] Calendar: {CALENDAR}  -> {LOGS}"
    assert line(voice, "Voice ID") == f"[FAIL] Voice ID: {VOICE_ID}  -> {LOGS}"
    assert line(left, "Left behind") == f"[FAIL] Left behind: {LEFT_CANNOT}  -> {LOGS}"


@needs_node
def test_an_older_server_without_voice_id_is_still_told_apart():
    [r] = run_node([{"answers": {IDENTITY: {"available": True, "models_ready": True, "people": 1}}}])
    assert line(r, "Voice ID") == "[WARN] Voice ID: The server does not know Voice ID yet.  -> Deploy the latest update."
