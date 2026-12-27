"""Check everything stops saying something false when the server sends a web page (the page side, update 19).

Update 18 fixed two lines of Check everything (Calendar, Your PC). A run of the whole of Check everything with a web page for every
question showed five more lines that said something false or good. IRAS.api gives back null, and does not fail, when the server says OK
with a page that is not JSON (a wrong address, a sign-in page, a proxy that is waking the server up). A line that read that null as
"nothing" said what it never asked:

  O. The Server line said "IRAS Cloud  is running." and the Access token line said "The server accepted your token." Both are good
     lines, so a wrong address looked fine at the top of the list. Now they say they cannot tell, and are a Problem.
  R. The Forget completely line said "Skipped: nobody is on her list yet ...", although her list was a page. A skipped line is grey,
     so it hid the problem. Now it says "I cannot tell if anybody is on her list." and is a Problem.
  S. The Right now line blamed the time zone: "The server could not read this device's time zone ...". Now it says it cannot tell.
  T. (Found by the same run. It was not on the list.) The Her voice line said "A voice answered (3 KB)" for a web page of 3 KB. A
     speech answer is sound (audio/wav or audio/mpeg); an answer that says it is something else cannot be a voice.

What was true before is still said: an empty list of people is still "Skipped: nobody is on her list yet", an answer without a time
zone still blames the time zone, and an answer that can be read says what it said. Nothing new is asked and nothing is sent: no server
change. The lines AI, Face ID, Voice ID and Database (computer messages for a page) were done in update 20 (see
test_command_center_unreadable_check_last_lines.py), and these tests do not pin their words.

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a pretend server (they
press the real "Run checks"). The real browser test (qa/browser-test.cjs, the section "Check everything: Server, Access token, Her
voice, Forget completely and Right now when the server answers pages that are not JSON") tries the same in a real Chrome.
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
NOBODY = "Skipped: nobody is on her list yet, so there is nothing to ask about. Teach her a face or a voice in Identity, then check again."
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(SCRIPT)


def between(first: str, last: str) -> str:
    return CODE[CODE.index(first): CODE.index(last)]


SERVER_LINE = between('{ id: "server"', '{ id: "token"')
TOKEN_LINE = between('{ id: "token"', '{ id: "ai"')
VOICE_LINE = between('{ id: "voice"', '{ id: "face"')
FORGET_LINE = between('{ id: "forgetq"', '{ id: "calendar"')
RIGHT_LINE = between('{ id: "rightnow"', '{ id: "pc"')


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    for line in (
        'const SERVER_UNREADABLE = "I cannot tell if the server is running. " + UNREADABLE;',
        'const TOKEN_UNREADABLE = "I cannot tell if the server accepted your token. " + UNREADABLE;',
        'const VOICE_UNREADABLE = "I cannot tell if she can speak. " + UNREADABLE;',
        'const LIST_UNREADABLE = "I cannot tell if anybody is on her list. " + UNREADABLE;',
        'const RIGHT_NOW_UNREADABLE = "I cannot tell if Right now works. " + UNREADABLE;',
        'const CHECK_ADDRESS = "' + ADDRESS + '";',
    ):
        assert SCRIPT.count(line) == 1, line
        assert line in PAGE, line                                             # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                            # the shared sentence is still written once, and every line uses it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files
    for new in (SERVER, TOKEN, VOICE, LIST, RIGHT):
        assert SCRIPT.count(new) == 0                                         # only built from the constant, never written out twice


def test_each_line_looks_at_its_answer_before_it_says_anything_good():
    # O. the Server line: the answer is looked at before the service name and the version are read
    assert "if (!readable(j)) return fail(SERVER_UNREADABLE, CHECK_ADDRESS);" in SERVER_LINE
    assert SERVER_LINE.index("if (!readable(j))") < SERVER_LINE.index("j.service") < SERVER_LINE.index('" is running"')
    assert ".catch(() => ({}))" not in SERVER_LINE                              # a page was turned into an empty object before: that was the false line
    # O. the Access token line: a page is not "accepted", and it does not mark the token as bad (that is not known)
    assert "if (!readable(p)) return fail(TOKEN_UNREADABLE, LOOK_AGAIN);" in TOKEN_LINE
    assert TOKEN_LINE.index("if (!readable(p))") < TOKEN_LINE.index('ok("The server accepted your token.")')
    assert TOKEN_LINE.count("ctx.tokenBad = true") == 1 and TOKEN_LINE.index("ctx.tokenBad") < TOKEN_LINE.index("if (!readable(p))")
    # T. the Her voice line: an answer that says it is not sound is looked at before it is counted as a voice
    assert 'if (kind && !/^audio\\//i.test(kind)) return fail(VOICE_UNREADABLE, LOOK_AGAIN);' in VOICE_LINE
    assert VOICE_LINE.index("if (kind &&") < VOICE_LINE.index('"X-IRAS-Voice"') < VOICE_LINE.index("r.blob()") < VOICE_LINE.index("answered (")
    # R. the Forget completely line: the list is looked at before it is taken for "nobody"
    assert "if (!readable(answer) || !Array.isArray(answer.people)) return fail(LIST_UNREADABLE, LOOK_AGAIN);" in FORGET_LINE
    assert FORGET_LINE.index("if (!readable(answer)") < FORGET_LINE.index("answer.people;") < FORGET_LINE.index("list.slice(0, ASK_AT_MOST)")
    assert "|| {})" not in FORGET_LINE and "|| [];" not in FORGET_LINE            # the two ways a page became an empty list
    assert "skip(NOBODY)" in FORGET_LINE                                         # an empty list that can be read is still skipped: that one is true
    # S. the Right now line: a page is looked at before the clock is read, and the time zone sentence is only for an answer that was read
    assert "if (!readable(f)) return fail(RIGHT_NOW_UNREADABLE, LOOK_AGAIN);" in RIGHT_LINE
    assert RIGHT_LINE.index("if (!readable(f))") < RIGHT_LINE.index("f.clock") < RIGHT_LINE.index("time zone")
    assert "!f ||" not in RIGHT_LINE and RIGHT_LINE.count("time zone") == 1


def test_nothing_new_is_asked_and_nothing_is_sent():
    addresses = set(re.findall(r'"(/(?:v1/|health|ready)[^"]*)"', CODE))
    assert addresses == {"/health", "/ready", "/v1/calendar/events?days=7", "/v1/calendar/status", "/v1/devices", "/v1/identity/leftovers",
                         "/v1/identity/people", "/v1/identity/people/", "/v1/identity/status", "/v1/providers/status", "/v1/remote/policy",
                         "/v1/right-now?", "/v1/tts"}, addresses
    assert CODE.count("IRAS.api(") == 10 and CODE.count("fetch(") == 3           # the same questions as before update 19
    assert CODE.count("method:") == 1 and 'fetch(server() + "/v1/tts"' in CODE   # the whole script: still only the one tiny speech request
    for word in ("DELETE", "PUT", "PATCH", "localStorage", "sessionStorage", "/leftovers/clean", "forget-everything"):
        assert word not in CODE, word
    for new in (SERVER, TOKEN, VOICE, LIST, RIGHT, ADDRESS):
        assert not re.search(r"https?:|www\.|@", new), new                       # a sentence holds no address, no secret


def test_the_older_lines_keep_their_words_in_the_source():
    assert 'return fail(UNREADABLE, LOOK_AGAIN);' in between('{ id: "leftbehind"', '{ id: "forgetq"')           # Left behind (update 12)
    assert FORGET_LINE.count("fail(UNREADABLE, LOOK_AGAIN)") == 1                                                # one preview that is a page (update 12)
    assert "I cannot tell if your calendar works." in SCRIPT and "I cannot tell which PC is online." in SCRIPT   # the two lines of update 18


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
    if (path === "/ready") return cfg.ready === "page" ? aPage() : { ok: true, status: 200, json: async () => ({ database: "postgres", database_ok: true }) };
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
PEOPLE = "/v1/identity/people"
PREVIEW = "/v1/identity/people/per_a1/forget-preview"
RIGHT_NOW = "/v1/right-now?tz=Asia/Karachi"
# JSON that is not a page, but is not an object either: the page cannot read it, so it counts the same
NOT_AN_OBJECT = [[], ["x"], "<html>", "", 0, 5, True, False]


# ---------- O. the Server line ----------
@needs_node
def test_a_health_answer_that_is_a_page_says_it_cannot_tell_if_the_server_is_running():
    [r] = run_node([{"health": "page"}])
    assert line(r, "Server") == "[FAIL] Server: " + SERVER + "  -> " + ADDRESS
    assert "IRAS Cloud" not in r["report"]                                          # the false line was "IRAS Cloud  is running." (with a double space)
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_health_answer_that_is_json_but_not_an_object_counts_the_same():
    shapes = NOT_AN_OBJECT + [None]
    for shape, r in zip(shapes, run_node([{"health": {"json": s}} for s in shapes])):
        assert line(r, "Server") == "[FAIL] Server: " + SERVER + "  -> " + ADDRESS, (shape, line(r, "Server"))
        assert "IRAS Cloud" not in r["report"], shape
        assert no_computer_message(r), (shape, r["report"])


@needs_node
def test_a_health_answer_that_can_be_read_says_what_it_said_before():
    [r] = run_node([{}])
    assert line(r, "Server") == "[OK] Server: IRAS Cloud 9 is running, up 2 hours."
    assert line(r, "Access token") == "[OK] Access token: The server accepted your token."


@needs_node
def test_a_server_that_cannot_be_reached_or_answers_an_error_is_said_as_before_and_skips_the_rest():
    down, broken = run_node([{"down": True}, {"health": {"status": 500}}])
    assert line(down, "Server") == ("[FAIL] Server: Could not reach iras.example.test.  -> On Render, open the dashboard and check the service is running. "
                                    "A sleeping service takes about a minute to wake, so try again. Also check the address above.")
    assert line(broken, "Server") == "[FAIL] Server: The server answered 500.  -> Open the Render logs and look for the error."
    for r in (down, broken):
        assert line(r, "Access token") == "[SKIP] Access token: Skipped: the server could not be reached."
        assert line(r, "Database") == "[SKIP] Database: Skipped: the server could not be reached."


@needs_node
def test_a_health_page_does_not_mark_the_server_as_down_so_the_lines_after_it_still_ask():
    [r] = run_node([{"health": "page"}])
    assert line(r, "Access token") == "[OK] Access token: The server accepted your token."       # its own answer, not a skip
    assert line(r, "Database").startswith("[OK] Database:")
    assert PROVIDERS in [c["path"] for c in r["calls"]]
    assert "Skipped: the server could not be reached." not in r["report"]
    assert r["summary"] == "1 problem and 2 things to look at. Start with: Server."               # no calendar linked and no PC paired are still things to look at


# ---------- O. the Access token line ----------
@needs_node
def test_a_providers_answer_that_is_a_page_says_it_cannot_tell_if_the_token_was_accepted():
    [r] = run_node([{"answers": {PROVIDERS: None}}])
    assert line(r, "Access token") == "[FAIL] Access token: " + TOKEN + "  -> " + LOGS
    assert "accepted your token" not in r["report"].replace("accepted your token. " + SAID, "")   # only the new sentence has those words
    assert line(r, "Server").startswith("[OK] Server:")                                          # the server line is its own question


@needs_node
def test_a_providers_answer_that_is_json_but_not_an_object_counts_the_same():
    for shape, r in zip(NOT_AN_OBJECT, run_node([{"answers": {PROVIDERS: s}} for s in NOT_AN_OBJECT])):
        assert line(r, "Access token") == "[FAIL] Access token: " + TOKEN + "  -> " + LOGS, (shape, line(r, "Access token"))


@needs_node
def test_a_token_that_may_be_fine_does_not_skip_the_lines_after_it():
    [r] = run_node([{"answers": {PROVIDERS: None}}])
    assert "fix the access token first" not in r["report"]                                       # not known, so not said
    paths = [c["path"] for c in r["calls"]]
    for asked in ("/v1/calendar/status", "/v1/devices", "/v1/identity/leftovers", PEOPLE):
        assert asked in paths, asked


@needs_node
def test_a_refused_token_is_said_as_before_and_skips_the_lines_that_need_it():
    [r] = run_node([{"token": "bad"}])
    assert line(r, "Access token") == ("[FAIL] Access token: The server refused the access token.  -> Copy the value of IRAS_API_TOKEN from Render "
                                       "(Environment) into Access token above, then press Test connection.")
    for name in ("AI", "Her voice", "Forget completely", "Calendar", "Your PC"):
        assert line(r, name) == f"[SKIP] {name}: Skipped: fix the access token first.", name


# ---------- T. the Her voice line ----------
@needs_node
def test_a_speech_answer_that_is_a_page_says_it_cannot_tell_if_she_can_speak():
    [r] = run_node([{"tts": "page"}])
    assert line(r, "Her voice") == "[FAIL] Her voice: " + VOICE + "  -> " + LOGS
    assert "A voice answered" not in r["report"] and "KB" not in r["report"]                    # the false line, and its size
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_speech_answer_that_says_it_is_not_sound_counts_the_same():
    types = ["text/html", "text/html; charset=utf-8", "text/plain; charset=utf-8", "application/json", "application/xml"]
    for kind, r in zip(types, run_node([{"tts": {"type": kind, "used": "", "size": 3000}} for kind in types])):
        assert line(r, "Her voice") == "[FAIL] Her voice: " + VOICE + "  -> " + LOGS, (kind, line(r, "Her voice"))


@needs_node
def test_a_speech_answer_that_is_sound_says_what_it_said_before():
    sound = [("audio/mpeg", "edge:en-US-AvaNeural", 4096), ("audio/wav", "gemini:Kore", 20480), ("Audio/MPEG; charset=binary", "edge:x", 4000)]
    for (kind, used, size), r in zip(sound, run_node([{"tts": {"type": t, "used": u, "size": s}} for t, u, s in sound])):
        assert line(r, "Her voice") == f"[OK] Her voice: {used} answered ({max(1, round(size / 1024))} KB). Press \"Test her voice\" above to listen.", kind


@needs_node
def test_a_speech_answer_with_no_type_at_all_is_still_judged_by_its_size_as_before():
    quiet, little = run_node([{}, {"tts": {"type": "audio/mpeg", "used": "edge:x", "size": 100}}])
    assert line(quiet, "Her voice") == "[OK] Her voice: A voice answered (4 KB). Press \"Test her voice\" above to listen."   # the old pretend server sends no headers
    assert line(little, "Her voice") == "[FAIL] Her voice: The server sent no sound.  -> Look at the Render logs."


@needs_node
def test_the_speech_request_is_still_the_only_one_that_sends_anything():
    [r] = run_node([{"tts": "page"}])
    assert [f["url"] for f in r["fetches"] if f["method"] == "POST"] == ["https://iras.example.test/v1/tts"]
    assert [f["url"] for f in r["fetches"] if f["method"] != "POST"] == ["https://iras.example.test/health", "https://iras.example.test/ready"]


# ---------- R. the Forget completely line ----------
@needs_node
def test_a_list_of_people_that_is_a_page_says_it_cannot_tell_and_is_not_skipped():
    [r] = run_node([{"answers": {PEOPLE: None}}])
    assert line(r, "Forget completely") == "[FAIL] Forget completely: " + LIST + "  -> " + LOGS
    assert "nobody is on her list" not in r["report"] and "[SKIP] Forget completely" not in r["report"]   # a grey line hid the problem before
    assert not any("forget-preview" in c["path"] for c in r["calls"])                            # no list, nobody to ask about
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_list_of_people_that_is_json_but_has_no_list_counts_the_same():
    shapes = NOT_AN_OBJECT + [{}, {"people": None}, {"people": "x"}, {"people": {}}, {"people": 3}, {"ok": True}]
    for shape, r in zip(shapes, run_node([{"answers": {PEOPLE: s}} for s in shapes])):
        assert line(r, "Forget completely") == "[FAIL] Forget completely: " + LIST + "  -> " + LOGS, (shape, line(r, "Forget completely"))
        assert "nobody is on her list" not in r["report"], shape


@needs_node
def test_an_empty_list_of_people_is_still_skipped_because_that_one_is_true():
    a, b = run_node([{"answers": {PEOPLE: {"people": []}}}, {}])      # {}: the default answer, an empty list
    assert line(a, "Forget completely") == "[SKIP] Forget completely: " + NOBODY
    assert line(b, "Forget completely") == "[SKIP] Forget completely: " + NOBODY


@needs_node
def test_a_list_with_a_person_still_asks_and_says_what_it_said_before():
    preview = {"faces": 3, "voices": 2, "memories": 1, "facts": 0, "calendars": 0, "reminders": 0}
    good, page, broken = run_node([
        {"answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: preview}},
        {"answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: None}},
        {"answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: {"__error": "The server answered 500."}}},
    ])
    assert line(good, "Forget completely") == ("[OK] Forget completely: Asked about 1 person. The server answered each time. Forget completely would delete, "
                                               "all together: 3 face pictures, 2 voice recordings and 1 memory. Nothing was deleted.")
    assert line(page, "Forget completely") == "[FAIL] Forget completely: " + SAID + "  -> " + LOGS                  # a preview that is a page: the words of update 12
    assert line(broken, "Forget completely").startswith("[FAIL] Forget completely: The server could not say what Forget completely would delete")
    assert [c["path"] for c in good["calls"] if "forget-preview" in c["path"]] == [PREVIEW]


# ---------- S. the Right now line ----------
@needs_node
def test_a_right_now_answer_that_is_a_page_says_it_cannot_tell_and_does_not_blame_the_time_zone():
    [r] = run_node([{"rightNow": True, "answers": {RIGHT_NOW: None}}])
    assert line(r, "Right now") == "[FAIL] Right now: " + RIGHT + "  -> " + LOGS
    assert "time zone" not in r["report"] and "time of day" not in r["report"]
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_right_now_answer_that_is_json_but_not_an_object_counts_the_same():
    for shape, r in zip(NOT_AN_OBJECT, run_node([{"rightNow": True, "answers": {RIGHT_NOW: s}} for s in NOT_AN_OBJECT])):
        assert line(r, "Right now") == "[FAIL] Right now: " + RIGHT + "  -> " + LOGS, (shape, line(r, "Right now"))


@needs_node
def test_an_answer_without_a_clock_still_blames_the_time_zone_because_that_one_is_true():
    shapes = [{"clock": ""}, {"clock": None}, {"who": {"kind": "guest"}}]   # a bare {} moved in update 25: it has nothing the server sends, so "cannot tell"
    for shape, r in zip(shapes, run_node([{"rightNow": True, "answers": {RIGHT_NOW: s}} for s in shapes])):
        assert line(r, "Right now") == ("[WARN] Right now: The server could not read this device's time zone, so she has no time of day.  "
                                        "-> Reload the page and check again."), shape


@needs_node
def test_right_now_says_what_it_said_before_when_it_is_off_working_or_missing_on_an_older_server():
    off, good, old = run_node([{}, {"rightNow": True}, {"rightNow": True, "answers": {RIGHT_NOW: {"__error": "Not Found"}}}])
    assert line(off, "Right now") == "[SKIP] Right now: It is switched off in Settings (Right now). Switch it on to see the card and to give her these facts."
    assert line(good, "Right now") == "[OK] Right now: Works, as the person who is here. No calendar is linked. No reminder is due soon."
    assert line(old, "Right now") == ("[FAIL] Right now: The server does not have Right now yet.  -> Push the new version to GitHub "
                                      "and let Render redeploy. Then check again.")


# ---------- all of them together, and the lines around them ----------
ALL_PAGES = {"health": "page", "ready": "page", "tts": "page", "rightNow": True,
             "answers": {p: None for p in (PROVIDERS, "/v1/identity/status", "/v1/identity/leftovers", PEOPLE, "/v1/calendar/status", "/v1/devices", RIGHT_NOW)}}


@needs_node
def test_with_a_page_for_every_question_no_line_says_something_good_or_false():
    [r] = run_node([ALL_PAGES])
    for name, said in (("Server", SERVER), ("Access token", TOKEN), ("Her voice", VOICE), ("Forget completely", LIST), ("Right now", RIGHT),
                       ("Calendar", CALENDAR), ("Your PC", WHICH_PC)):
        assert line(r, name).startswith(f"[FAIL] {name}: {said}  -> "), (name, line(r, name))
    assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS                  # update 12
    for name in ("AI", "Database", "Face ID", "Voice ID"):
        assert not line(r, name).startswith("[OK]"), name                                               # their words came in update 20; they must not say good
    for false_line in ("IRAS Cloud", "A voice answered", "nobody is on her list", "time zone", "No paired PC is online", "Nothing is left behind", "[SKIP]"):
        assert false_line not in r["report"], false_line
    assert "Summary: 3 ok, 0 to look at, 12 problems." in r["report"]                                  # only the three lines of the browser are good
    assert r["summary"] == "12 problems. Start with: Server."                                          # before: "7 problems and 1 thing to look at. Start with: AI."


@needs_node
def test_the_report_counts_every_line_and_holds_nothing_private():
    [r] = run_node([ALL_PAGES])
    assert len([x for x in r["report"].splitlines() if x.startswith("[")]) == 15
    for private in ("TOKEN-SECRET-123", "iras.example.test/v1", "https://"):
        assert private not in r["report"], private
    assert "Server: iras.example.test" in r["report"]                                                  # the server's name is fine, its full address is not


@needs_node
def test_the_lines_that_say_good_things_do_not_change_when_all_the_answers_can_be_read():
    preview = {"faces": 3, "voices": 2, "memories": 1}
    [r] = run_node([{"rightNow": True, "tts": {"type": "audio/mpeg", "used": "edge:x", "size": 4096},
                     "answers": {PEOPLE: {"people": [{"person_id": "per_a1"}]}, PREVIEW: preview, "/v1/devices": {"devices": [{"display_name": "QA PC", "online": True}]}}}])
    want = {
        "Server": "[OK] Server: IRAS Cloud 9 is running, up 2 hours.",
        "Access token": "[OK] Access token: The server accepted your token.",
        "Her voice": "[OK] Her voice: edge:x answered (4 KB). Press \"Test her voice\" above to listen.",
        "Right now": "[OK] Right now: Works, as the person who is here. No calendar is linked. No reminder is due soon.",
        "Your PC": "[OK] Your PC: QA PC is online. Your server allows sessions up to Control.",
    }
    for name, said in want.items():
        assert line(r, name) == said, name
    assert line(r, "Forget completely").startswith("[OK] Forget completely: Asked about 1 person.")
    assert "Summary: 14 ok, 1 to look at, 0 problems." in r["report"]                                  # the calendar (none linked) is the one thing to look at
    assert no_computer_message(r), r["report"]


@needs_node
def test_the_two_lines_of_update_18_and_left_behind_still_say_the_same_words_with_a_page():
    [r] = run_node([{"answers": {"/v1/calendar/status": None, "/v1/devices": None, "/v1/identity/leftovers": None}}])
    assert line(r, "Calendar") == "[FAIL] Calendar: " + CALENDAR + "  -> " + LOGS
    assert line(r, "Your PC") == "[FAIL] Your PC: " + WHICH_PC + "  -> " + LOGS
    assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS
