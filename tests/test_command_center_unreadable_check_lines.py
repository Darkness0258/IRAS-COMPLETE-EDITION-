"""Check everything says it cannot tell, instead of a computer message or a false line (the page side, update 18).

Updates 13 to 17 did this for the Identity screen and the PC screen. Check everything (Settings) had the same problem in two lines.
IRAS.api gives back null, and does not fail, when the server says OK with a page that is not JSON (a wrong address, a sign-in
page, a proxy that is waking the server up).

  J. The Calendar line read s.available of that null and showed the computer's message
     "Cannot read properties of null (reading 'available')". The second question, the events, had the same hole ("reading 'problems'").
     Now it says "I cannot tell if your calendar works." and that the server answered, but not in a way it can read.
  K. The Your PC line counted a page as "no PC": "No paired PC is online." That is a false line, because the PC may be on.
     Now it says "I cannot tell which PC is online." (the same words as the PC screen, update 17).

An empty list of PCs is still "No paired PC is online.": that one is true, and a test pins it. Both lines are a Problem, like the
two lines of update 12 (Left behind, Forget completely) are for a page. Nothing new is asked and nothing is sent: no server change.

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a pretend server
(they press the real "Run checks"). The real browser test (qa/browser-test.cjs, the section "Check everything: pages that are not
JSON") tries the same in a real Chrome with the real test server.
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
CALENDAR = "I cannot tell if your calendar works. " + SAID
WHICH_PC = "I cannot tell which PC is online. " + SAID
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(SCRIPT)
CAL = CODE[CODE.index('{ id: "calendar"'): CODE.index('{ id: "rightnow"')]
PC = CODE[CODE.index('{ id: "pc"'): CODE.index('{ id: "mic"')]
OLD_TWO = CODE[CODE.index('{ id: "leftbehind"'): CODE.index('{ id: "calendar"')]


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    for line in (
        'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);',
        'const UNREADABLE = "The server answered, but not in a way I can read.";',
        'const LOOK_AGAIN = "Look at the Render logs, then check again.";',
        'const WHICH_PC = "I cannot tell which PC is online. " + UNREADABLE;',
        'const CALENDAR_UNREADABLE = "I cannot tell if your calendar works. " + UNREADABLE;',
    ):
        assert SCRIPT.count(line) == 1, line
        assert line in PAGE, line                                             # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                            # the sentence is written once, and every line uses it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files


def test_the_two_lines_look_at_the_answer_before_they_read_anything_from_it():
    # J. the status is looked at before s.available is read, and the events before e.problems is read
    assert "if (!readable(s)) return fail(CALENDAR_UNREADABLE, LOOK_AGAIN);" in CAL
    assert CAL.index("if (!readable(s))") < CAL.index("s.available") < CAL.index("s.feeds")
    assert "if (!readable(e)) return fail(CALENDAR_UNREADABLE, LOOK_AGAIN);" in CAL
    assert CAL.index("if (!readable(e))") < CAL.index("e.problems") < CAL.index("e.events")
    # K. the list of PCs is looked at before it is filtered, and a page is no longer the same as "no PC"
    assert "if (!readable(r) || !Array.isArray(r.devices)) return fail(WHICH_PC, LOOK_AGAIN);" in PC
    assert PC.index("if (!readable(r)") < PC.index("r.devices.filter")
    assert "(r && r.devices) || []" not in PC


def test_the_two_lines_ask_the_same_questions_as_before_and_send_nothing():
    assert re.findall(r'IRAS\.api\("([^"]+)"\)', CAL) == ["/v1/calendar/status", "/v1/calendar/events?days=7"]
    assert re.findall(r'IRAS\.api\("([^"]+)"\)', PC) == ["/v1/devices", "/v1/remote/policy"]
    for word in ("method", "POST", "DELETE", "PUT", "PATCH", "fetch(", "json(", "localStorage", "sessionStorage", "store.", "toast("):
        assert word not in CAL + PC, word
    assert CODE.count("method:") == 1 and 'fetch(server() + "/v1/tts"' in CODE   # the whole script: still only the one tiny speech request


def test_the_two_older_lines_use_the_one_sentence_and_say_it_the_same_way():
    # Left behind and Forget completely (update 12) wrote the sentence themselves. They use the one constant now; their words are the same.
    assert OLD_TWO.count("fail(UNREADABLE, LOOK_AGAIN)") == 2
    assert SAID not in OLD_TWO and LOGS not in OLD_TWO


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const SCENARIOS = __SCENARIOS__;
const BASE = "https://iras.example.test", TOKEN = "TOKEN-SECRET-123";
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
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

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
    if (path === "/health") return { ok: true, status: 200, json: async () => ({ service: "IRAS Cloud", version: "9", uptime_seconds: 7200 }) };
    if (path === "/ready") return { ok: true, status: 200, json: async () => ({ database: "postgres", database_ok: true }) };
    if (path === "/v1/tts") return { ok: true, status: 200, headers: { get: () => "" }, blob: async () => ({ size: 4000 }) };
    return { ok: false, status: 404, json: async () => ({}) };
  };
  const ctx = vm.createContext({
    setTimeout, clearTimeout, URL, $, console,
    esc: (s) => String(s), icon: () => "", announce() {}, toast() {},
    settings: { server: BASE, voiceProfile: "iras_human", voiceMood: "warm" },
    store: { sget: () => TOKEN },
    IRAS: { api, rightNow: { enabled: () => false }, autoid: { hint: () => "on" } },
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
    """The report line of one check, as the person would paste it: '[FAIL] Calendar: ... -> what to do'."""
    found = [x for x in result["report"].splitlines() if x.startswith("[") and "] " + name + ": " in x]
    assert len(found) == 1, (name, result["report"])
    return found[0]


def no_computer_message(result):
    return not any(w in result["report"] for w in COMPUTER)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")

STATUS = "/v1/calendar/status"
EVENTS = "/v1/calendar/events?days=7"
DEVICES = "/v1/devices"
POLICY = "/v1/remote/policy"
FEED = {"feed_id": "feed_1", "name": "QA calendar"}
# JSON that is not a page, but is not an object either: the page cannot read it, so it counts the same
NOT_AN_OBJECT = [[], ["x"], "<html>", "", 0, 5, True, False]


# ---------- J. the Calendar line ----------
@needs_node
def test_a_calendar_status_that_is_a_page_says_it_cannot_tell_and_never_a_computer_message():
    [r] = run_node([{"answers": {STATUS: None}}])
    assert line(r, "Calendar") == "[FAIL] Calendar: " + CALENDAR + "  -> " + LOGS
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_calendar_events_answer_that_is_a_page_says_the_same():
    [r] = run_node([{"answers": {STATUS: {"available": True, "feeds": [FEED]}, EVENTS: None}}])
    assert line(r, "Calendar") == "[FAIL] Calendar: " + CALENDAR + "  -> " + LOGS
    assert no_computer_message(r), r["report"]
    assert [c["path"] for c in r["calls"] if "calendar" in c["path"]] == [STATUS, EVENTS]   # it did ask for the events, and the events were the page


@needs_node
def test_a_calendar_answer_that_is_json_but_not_an_object_counts_the_same():
    status = run_node([{"answers": {STATUS: shape}} for shape in NOT_AN_OBJECT])
    events = run_node([{"answers": {STATUS: {"available": True, "feeds": [FEED]}, EVENTS: shape}} for shape in NOT_AN_OBJECT])
    for shape, a, b in zip(NOT_AN_OBJECT, status, events):
        for r in (a, b):
            assert line(r, "Calendar") == "[FAIL] Calendar: " + CALENDAR + "  -> " + LOGS, (shape, line(r, "Calendar"))
            assert no_computer_message(r), (shape, r["report"])


@needs_node
def test_a_calendar_that_can_be_read_says_what_it_said_before():
    feeds = [FEED]
    cases = [
        ({STATUS: {"available": False, "reason": "icalendar is not installed"}},
         "[FAIL] Calendar: Not available. icalendar is not installed  -> Look at the Render build log and the server logs."),
        ({STATUS: {"available": True}},
         "[WARN] Calendar: No calendar is linked yet.  -> Open Agents, then Calendar, and paste your private iCal link."),
        ({STATUS: {"available": True, "feeds": []}},
         "[WARN] Calendar: No calendar is linked yet.  -> Open Agents, then Calendar, and paste your private iCal link."),
        ({STATUS: {"available": True, "feeds": feeds}, EVENTS: {"events": [], "problems": ["The link answered 404"]}},
         "[WARN] Calendar: Could not read your calendar: The link answered 404  -> Use the private iCal address from your calendar's settings, not the page link. Then add it again."),
        ({STATUS: {"available": True, "feeds": [{"name": "Work", "last_error": "timeout"}]}, EVENTS: {"events": [], "problems": []}},
         "[WARN] Calendar: The last sync of Work failed: timeout  -> Press sync in Agents, Calendar. If it keeps failing, add the link again."),
        ({STATUS: {"available": True, "feeds": feeds}, EVENTS: {"events": [{"title": "x"}]}},
         "[OK] Calendar: Read 1 event in the next 7 days from 1 calendar."),
        ({STATUS: {"available": True, "feeds": feeds + [{"feed_id": "feed_2", "name": "QA two"}]}, EVENTS: {"events": [{}, {}, {}]}},
         "[OK] Calendar: Read 3 events in the next 7 days from 2 calendars."),
        ({STATUS: {"available": True, "feeds": feeds}, EVENTS: {}},
         "[OK] Calendar: Read 0 events in the next 7 days from 1 calendar."),
    ]
    results = run_node([{"answers": answers} for answers, _ in cases])
    for (answers, want), r in zip(cases, results):
        assert line(r, "Calendar") == want, (answers, line(r, "Calendar"))
        assert no_computer_message(r), r["report"]


# ---------- K. the Your PC line ----------
@needs_node
def test_a_list_of_PCs_that_is_a_page_says_it_cannot_tell_which_PC_is_online():
    [r] = run_node([{"answers": {DEVICES: None}}])
    assert line(r, "Your PC") == "[FAIL] Your PC: " + WHICH_PC + "  -> " + LOGS
    assert "No paired PC is online" not in r["report"]          # that is what it said for a page before, and the PC may be on
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_list_of_PCs_that_is_json_but_has_no_list_counts_the_same():
    shapes = NOT_AN_OBJECT + [{}, {"devices": None}, {"devices": "x"}, {"devices": {}}, {"devices": 3}, {"ok": True}]
    results = run_node([{"answers": {DEVICES: shape}} for shape in shapes])
    for shape, r in zip(shapes, results):
        assert line(r, "Your PC") == "[FAIL] Your PC: " + WHICH_PC + "  -> " + LOGS, (shape, line(r, "Your PC"))
        assert "No paired PC is online" not in r["report"], shape
        assert no_computer_message(r), (shape, r["report"])


@needs_node
def test_an_empty_list_of_PCs_is_still_no_paired_PC_is_online_because_that_one_is_true():
    nobody = "[WARN] Your PC: No paired PC is online. Your server allows sessions up to Control.  -> Turn the PC on and open the IRAS Windows app. Then check again."
    asleep = {"devices": [{"display_name": "QA PC", "online": False}, {"display_name": "QA laptop"}]}
    a, b, c = run_node([{"answers": {DEVICES: {"devices": []}}}, {"answers": {DEVICES: asleep}}, {}])   # {}: the default answer, an empty list
    assert line(a, "Your PC") == nobody
    assert line(b, "Your PC") == nobody                          # PCs that are paired but not online
    assert line(c, "Your PC") == nobody


@needs_node
def test_PCs_that_are_online_are_said_with_the_limit_as_before():
    one = {"devices": [{"display_name": "QA PC", "online": True}]}
    two = {"devices": [{"display_name": "QA PC", "online": True}, {"display_name": "QA laptop", "online": True}, {"display_name": "Old PC", "online": False}]}
    caps = {"READ": "Look only", "SAFE_ACTION": "Control", "SYSTEM_ACTION": "Control", "CRITICAL": "Full", "NEW_LEVEL": "NEW_LEVEL"}
    results = run_node([{"answers": {DEVICES: one}}, {"answers": {DEVICES: two}}] + [{"answers": {DEVICES: one, POLICY: {"cap": cap}}} for cap in caps])
    assert line(results[0], "Your PC") == "[OK] Your PC: QA PC is online. Your server allows sessions up to Control."
    assert line(results[1], "Your PC") == "[OK] Your PC: QA PC, QA laptop are online. Your server allows sessions up to Control."
    for cap, r in zip(caps, results[2:]):
        assert line(r, "Your PC") == "[OK] Your PC: QA PC is online. Your server allows sessions up to " + caps[cap] + ".", cap


@needs_node
def test_a_limit_that_cannot_be_read_only_leaves_the_limit_out():
    one = {"devices": [{"display_name": "QA PC", "online": True}]}
    older = {"__error": "Not Found"}          # an older server does not have the question at all
    nothing_to_say = (None, older, [], "x", {}, {"cap": ""}, {"cap": None})   # a page, an older server, and answers that hold no level
    results = run_node([{"answers": {DEVICES: one, POLICY: p}} for p in nothing_to_say] + [{"answers": {DEVICES: {"devices": []}, POLICY: None}}])
    for p, r in zip(nothing_to_say, results):
        assert line(r, "Your PC") == "[OK] Your PC: QA PC is online.", (p, line(r, "Your PC"))   # never "up to undefined"
        assert no_computer_message(r), (p, r["report"])
    assert line(results[-1], "Your PC") == "[WARN] Your PC: No paired PC is online.  -> Turn the PC on and open the IRAS Windows app. Then check again."


@needs_node
def test_a_null_inside_the_list_of_PCs_is_skipped_like_on_the_PC_screen():
    answers = {DEVICES: {"devices": [None, {"display_name": "QA PC", "online": True}]}}
    [r] = run_node([{"answers": answers}])
    assert line(r, "Your PC") == "[OK] Your PC: QA PC is online. Your server allows sessions up to Control."
    assert no_computer_message(r), r["report"]


@needs_node
def test_a_list_of_PCs_that_fails_is_said_in_the_servers_words_as_before():
    [r] = run_node([{"answers": {DEVICES: {"__error": "The server answered 500."}}}])
    assert line(r, "Your PC") == "[FAIL] Your PC: The server answered 500.  -> Look at the Render logs, then check again."
    [r] = run_node([{"answers": {STATUS: {"__error": "The server answered 500."}}}])
    assert line(r, "Calendar") == "[FAIL] Calendar: The server answered 500.  -> Look at the Render logs, then check again."


# ---------- both lines together, and the lines around them ----------
@needs_node
def test_both_lines_are_skipped_when_the_token_is_refused_or_the_server_cannot_be_reached():
    pages = {STATUS: None, DEVICES: None}
    refused, down = run_node([{"token": "bad", "answers": pages}, {"down": True, "answers": pages}])
    for name in ("Calendar", "Your PC"):
        assert line(refused, name) == f"[SKIP] {name}: Skipped: fix the access token first."
        assert line(down, name) == f"[SKIP] {name}: Skipped: the server could not be reached."
    for r in (refused, down):   # skipped means not asked at all
        assert not any(c["path"].startswith(("/v1/calendar/", "/v1/devices", "/v1/remote/")) for c in r["calls"])


@needs_node
def test_the_summary_and_the_report_count_the_two_problems_and_hold_nothing_private():
    [r] = run_node([{"answers": {STATUS: None, DEVICES: None}}])
    assert r["summary"] == "2 problems. Start with: Calendar."
    assert "Summary: 11 ok, 0 to look at, 2 problems." in r["report"]                       # 11 ok, and Forget completely and Right now are skipped
    assert len([x for x in r["report"].splitlines() if x.startswith("[")]) == 15          # every one of the fifteen lines is in the report
    for private in ("TOKEN-SECRET-123", "iras.example.test/v1", "https://"):
        assert private not in r["report"], private
    assert "Server: iras.example.test" in r["report"]                                      # the server's name is fine, its full address is not
    assert no_computer_message(r), r["report"]


@needs_node
def test_with_only_the_PC_unreadable_the_summary_starts_with_the_PC_and_the_calendar_keeps_its_own_line():
    [r] = run_node([{"answers": {DEVICES: None}}])
    assert r["summary"] == "1 problem and 1 thing to look at. Start with: Your PC."          # the calendar (none linked) is still a thing to look at
    assert line(r, "Calendar") == "[WARN] Calendar: No calendar is linked yet.  -> Open Agents, then Calendar, and paste your private iCal link."


@needs_node
def test_the_other_unreadable_lines_of_update_12_still_say_the_same_words():
    [r] = run_node([{"answers": {"/v1/identity/leftovers": None, "/v1/identity/people": {"people": [{"person_id": "per_a1"}]}, "/v1/identity/people/per_a1/forget-preview": None}}])
    assert line(r, "Left behind") == "[FAIL] Left behind: " + SAID + "  -> " + LOGS
    assert line(r, "Forget completely") == "[FAIL] Forget completely: " + SAID + "  -> " + LOGS
