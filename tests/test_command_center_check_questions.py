"""Check everything asks the two read-only questions about forgetting (the page side, update 12).

Check everything (Settings) has two new lines. "Left behind" asks what people she forgot before left behind, and
"Forget completely" asks what the button Forget completely would delete, for each person on her list. They are the
same read-only questions the Identity screen asks before it deletes anything, so on Render with Supabase they are a
safe first try of those database words. They only ask. These tests read the source and the built page, and they run
the REAL script under Node with a pretend page and a pretend server, so a later change cannot quietly break what
matters: nothing is deleted or changed (only plain reads), a line holds numbers only (no name, no id, no secret
text), an older server and a failing server are told apart, a person forgotten while it asks is not a failure,
only the first ten people are asked, and the two lines are skipped when the server or the token is not working.
The real behaviour is also tried in a real browser by clients/web/command-center/qa/browser-test.cjs (the section
"Check everything: what is left behind and what Forget completely would delete").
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
VIEW = (CC / "src" / "views" / "settings.html").read_text(encoding="utf-8")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(SCRIPT)
LINES = CODE[CODE.index('{ id: "leftbehind"'): CODE.index('{ id: "calendar"')]   # the two new lines, nothing else


# ---------- where they are and what they use ----------
def test_the_two_lines_are_in_the_built_page():
    for needle in ('id: "leftbehind"', 'id: "forgetq"', 'name: "Left behind"', 'name: "Forget completely"',
                   "/v1/identity/leftovers", "/forget-preview", "what people she forgot before left behind",
                   "what Forget completely would delete"):
        assert needle in PAGE, needle
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)   # the key's name stays out of the web files


def test_the_lines_come_after_voice_id_and_before_calendar_and_need_the_token():
    ids = re.findall(r'\{ id: "([a-z]+)", name: "([^"]+)"', CODE)
    order = [i for i, _ in ids]
    assert order == ["server", "token", "ai", "database", "voice", "face", "voiceid", "leftbehind", "forgetq",
                     "calendar", "rightnow", "pc", "mic", "cam", "listen"]
    assert dict(ids)["leftbehind"] == "Left behind" and dict(ids)["forgetq"] == "Forget completely"
    assert LINES.count("needsToken: true") == 2   # skipped when the server is down or the token is refused, like the lines around them
    assert "needsServer" not in LINES


def test_they_only_ask_nothing_is_sent_that_deletes_or_changes():
    paths = set(re.findall(r'"(/[a-z][^"]*)"', LINES))   # every address the two lines write down: three starts and one end
    assert paths == {"/v1/identity/leftovers", "/v1/identity/people", "/v1/identity/people/", "/forget-preview"}
    for word in ("clean", "forget-everything", "confirm", "method", "json(", "fetch(", "POST", "DELETE", "PUT", "PATCH",
                 "window.confirm", "localStorage", "sessionStorage", "store."):
        assert word not in LINES, word
    assert LINES.count("IRAS.api(") == 3            # one for her list, one for each preview, one for what is left behind
    assert CODE.count("method:") == 1 and 'fetch(server() + "/v1/tts"' in CODE   # the whole script: still only the one tiny speech request
    assert "/leftovers/clean" not in CODE and "forget-everything" not in CODE


def test_a_line_holds_numbers_only_never_a_name_an_id_or_a_text():
    assert LINES.count("person_id") == 1 and 'encodeURIComponent(person.person_id)' in LINES   # the id is only used to ask, never written
    assert not re.search(r"\.(name|text|title|url|link|email|prompt|value)\b", LINES)
    assert "innerHTML" not in LINES and "toast(" not in LINES
    assert "said(e).slice(0, 160)" in LINES          # a server's words are cut short, and they never hold anything private


def test_only_the_first_ten_people_are_asked_one_after_the_other():
    assert "const ASK_AT_MOST = 10;" in CODE
    assert "list.slice(0, ASK_AT_MOST)" in LINES
    assert "Promise.all" not in LINES                 # one after the other: gentle on the free plan, and it stops at the first problem
    assert "for (const person of" in LINES


def test_the_settings_card_says_what_it_asks_and_that_it_never_deletes():
    card = VIEW[VIEW.index('id="setCheck"'): VIEW.index('id="checkRun"')]
    assert "what people she forgot before left behind" in card and "what Forget completely would delete" in card
    assert "only ask, they never delete" in card and "It changes nothing" in card


def test_the_lines_do_not_sit_between_right_now_and_your_pc():
    # the Right now test reads the part of the script between those two lines and forbids titles and texts in it
    assert CODE.index('id: "rightnow"') < CODE.index('id: "pc"')
    assert CODE.index('id: "forgetq"') < CODE.index('id: "rightnow"')


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const SCENARIOS = __SCENARIOS__;
const BASE = "https://iras.example.test", TOKEN = "TOKEN-SECRET-123";

async function scenario(cfg) {
  const calls = [], fetches = [], els = {};
  const mk = () => ({ dataset: {}, textContent: "", innerHTML: "", hidden: false, disabled: false, querySelector: () => ({ textContent: "" }), addEventListener() {} });
  const $ = (sel) => (/data-check/.test(sel) ? null : (els[sel] || (els[sel] = mk())));
  const answer = (v) => (v && typeof v === "object" && v.error !== undefined ? Promise.reject(new Error(v.error)) : Promise.resolve(v));
  const api = (path, opts) => {
    calls.push({ path, opts: opts === undefined ? null : opts });
    if (cfg.token === "bad" && path === "/v1/providers/status") return Promise.reject(new Error("The server refused the access token."));
    if (path === "/v1/providers/status") return Promise.resolve({ providers: [{ name: "Gemini", ready: true }], configured_count: 1, available_count: 1, active_model: "m" });
    if (path === "/v1/identity/status") return Promise.resolve({ available: true, models_ready: true, people: 2, voice: { available: true, models_ready: true } });
    if (path === "/v1/calendar/status") return Promise.resolve({ available: true, feeds: [] });
    if (path === "/v1/devices") return Promise.resolve({ devices: [] });
    if (path === "/v1/remote/policy") return Promise.resolve({ cap: "SAFE_ACTION" });
    if (path === "/v1/identity/leftovers") return answer(cfg.leftovers);
    if (path === "/v1/identity/people") return cfg.people && cfg.people.error !== undefined ? answer(cfg.people) : Promise.resolve({ people: cfg.people || [] });
    const m = /^\/v1\/identity\/people\/([^/]+)\/forget-preview$/.exec(path);
    if (m) return answer((cfg.previews || {})[decodeURIComponent(m[1])]);
    return Promise.reject(new Error("unexpected call " + path));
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
    """The report line of one check, as the person would paste it: '[WARN] Left behind: ... -> what to do'."""
    found = [x for x in result["report"].splitlines() if x.startswith("[") and "] " + name + ": " in x]
    assert len(found) == 1, (name, result["report"])
    return found[0]


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")

MAYA = {"person_id": "per_maya01", "name": "Maya Private", "faces": 2, "voices": 1}
OMAR = {"person_id": "per_omar02", "name": "Omar Private", "faces": 1, "voices": 2}
SEEN = {
    "per_maya01": {"person_id": "per_maya01", "name": "Maya Private", "faces": 2, "voices": 1, "memories": 3, "facts": 1, "style": True,
                   "calendars": 1, "reminders": 2, "reminders_waiting": 1, "calendar_reminders": 4},
    "per_omar02": {"person_id": "per_omar02", "name": "Omar Private", "faces": 1, "voices": 2, "memories": 0, "facts": 2, "style": False,
                   "calendars": 0, "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0},
}
SOMETHING_LEFT = {"nothing": False, "people": 2, "memories": 14, "facts": 2, "styles": 1, "calendars": 1, "reminders": 3, "reminders_waiting": 1,
                  "calendar_reminders": 2, "phone_messages": 1, "notices": 2, "check": "0123456789abcdef"}
TOO_OLD = "Push the new version to GitHub and let Render redeploy. Then check again."


@needs_node
def test_what_is_left_behind_is_listed_with_numbers_and_nothing_else():
    [r] = run_node([{"leftovers": SOMETHING_LEFT, "people": [MAYA, OMAR], "previews": SEEN}])
    want = ("[WARN] Left behind: She still keeps things for 2 people who are not on her list any more: 14 memories, 2 facts, 1 calendar, "
            "3 reminders (1 has not gone off yet), 2 old reminders that a calendar made, 1 phone message, 2 old reminder notices and how she talked to 1 person.  -> ")
    assert line(r, "Left behind").startswith(want), line(r, "Left behind")
    assert 'press Clean up if the numbers are what you expect. If they surprise you, do not press it, and tell me.' in line(r, "Left behind")


@needs_node
def test_one_person_is_said_in_the_singular_and_only_notices_has_its_own_words():
    one = dict(SOMETHING_LEFT, people=1, memories=1, facts=0, styles=0, calendars=0, reminders=1, reminders_waiting=0, calendar_reminders=0, phone_messages=0, notices=0)
    only_notices = {"nothing": False, "people": 0, "memories": 0, "facts": 0, "styles": 0, "calendars": 0, "reminders": 0, "reminders_waiting": 0,
                    "calendar_reminders": 0, "phone_messages": 0, "notices": 1, "check": "f" * 16}
    a, b = run_node([{"leftovers": one}, {"leftovers": only_notices}])
    assert line(a, "Left behind").startswith("[WARN] Left behind: She still keeps things for 1 person who is not on her list any more: 1 memory and 1 reminder.  -> ")
    assert line(b, "Left behind").startswith("[WARN] Left behind: Only old reminder notices are left: 1 old reminder notice.  -> ")


@needs_node
def test_nothing_left_is_good_and_a_list_with_nobody_is_skipped_not_called_good():
    [r] = run_node([{"leftovers": {"nothing": True, "people": 0, "check": "x"}, "people": []}])
    assert line(r, "Left behind") == "[OK] Left behind: Nothing is left behind. Everything private she keeps belongs to someone on her list."
    assert line(r, "Forget completely") == ("[SKIP] Forget completely: Skipped: nobody is on her list yet, so there is nothing to ask about. "
                                            "Teach her a face or a voice in Identity, then check again.")
    assert not any("forget-preview" in c["path"] for c in r["calls"])   # nobody to ask about, so nothing was asked


@needs_node
def test_the_numbers_of_everyone_are_added_up_and_nothing_is_deleted():
    [r] = run_node([{"leftovers": {"nothing": True}, "people": [MAYA, OMAR], "previews": SEEN}])
    assert line(r, "Forget completely") == (
        "[OK] Forget completely: Asked about 2 people. The server answered each time. Forget completely would delete, all together: "
        "3 face pictures, 3 voice recordings, 3 memories, 3 facts, 1 calendar, 2 reminders (1 has not gone off yet), "
        "4 reminders that calendars made and how she talks to 1 person. Nothing was deleted.")
    asked = sorted(c["path"] for c in r["calls"] if "forget-preview" in c["path"])
    assert asked == ["/v1/identity/people/per_maya01/forget-preview", "/v1/identity/people/per_omar02/forget-preview"]


@needs_node
def test_a_person_with_only_a_name_adds_nothing_and_one_person_is_said_in_the_singular():
    bare = {"person_id": "per_bare03", "name": "Bare Private", "faces": 0, "voices": 0}
    seen = {"per_bare03": {"person_id": "per_bare03", "name": "Bare Private", "faces": 0, "voices": 0, "memories": 0, "facts": 0, "style": False,
                           "calendars": 0, "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0}}
    [r] = run_node([{"leftovers": {"nothing": True}, "people": [bare], "previews": seen}])
    assert line(r, "Forget completely") == ("[OK] Forget completely: Asked about 1 person. The server answered each time. "
                                            "Forget completely would delete, all together: nothing but their names. Nothing was deleted.")


@needs_node
def test_no_name_no_id_and_no_token_is_ever_in_the_report():
    [r] = run_node([{"leftovers": SOMETHING_LEFT, "people": [MAYA, OMAR], "previews": SEEN}])
    for private in ("Maya", "Omar", "Private", "per_maya01", "per_omar02", "TOKEN-SECRET-123", "iras.example.test/v1", "0123456789abcdef"):
        assert private not in r["report"], private
    assert "Server: iras.example.test" in r["report"]           # the server's name is fine, its full address is not
    assert "https://" not in r["report"]


@needs_node
def test_an_older_server_is_told_apart_from_a_failing_one():
    old = {"leftovers": {"error": "Not Found"}, "people": [MAYA], "previews": {"per_maya01": {"error": "Not Found"}}}
    cannot = {"leftovers": {"error": "This server cannot clean up what forgotten people left behind."}, "people": [MAYA],
              "previews": {"per_maya01": {"error": "This server cannot forget everything about a person."}}}
    broken = {"leftovers": {"error": "The server answered 500."}, "people": [MAYA], "previews": {"per_maya01": {"error": "The server answered 500."}}}
    a, b, c = run_node([old, cannot, broken])
    for r in (a, b):
        assert line(r, "Left behind") == "[WARN] Left behind: The server cannot say yet what people she forgot before left behind.  -> " + TOO_OLD
        assert line(r, "Forget completely") == "[WARN] Forget completely: The server cannot say yet what Forget completely would delete.  -> " + TOO_OLD
    assert line(c, "Left behind") == "[FAIL] Left behind: The server answered 500.  -> Look at the Render logs, then check again."
    assert line(c, "Forget completely") == (
        "[FAIL] Forget completely: The server could not say what Forget completely would delete for a person on her list. The server answered 500."
        "  -> Look at the Render logs. Until this works, the button Forget completely cannot ask its question, so it deletes nothing.")


@needs_node
def test_a_page_that_is_not_json_is_a_problem_not_a_good_line():
    nothing = {"leftovers": None, "people": [MAYA], "previews": {"per_maya01": None}}
    [r] = run_node([nothing])
    assert line(r, "Left behind").startswith("[FAIL] Left behind: The server answered, but not in a way I can read.")
    assert line(r, "Forget completely").startswith("[FAIL] Forget completely: The server answered, but not in a way I can read.")


@needs_node
def test_a_person_forgotten_while_it_asks_is_not_a_failure():
    gone = {"error": "I do not know that person."}
    one_gone, all_gone = run_node([
        {"leftovers": {"nothing": True}, "people": [MAYA, OMAR], "previews": {"per_maya01": SEEN["per_maya01"], "per_omar02": gone}},
        {"leftovers": {"nothing": True}, "people": [MAYA, OMAR], "previews": {"per_maya01": gone, "per_omar02": gone}},
    ])
    assert line(one_gone, "Forget completely").startswith("[OK] Forget completely: Asked about 1 person. ")
    assert "3 memories" in line(one_gone, "Forget completely") and "Nothing was deleted." in line(one_gone, "Forget completely")
    assert line(all_gone, "Forget completely").startswith("[SKIP] Forget completely: Skipped: nobody is on her list yet")


@needs_node
def test_a_list_of_people_that_cannot_be_read_is_a_problem():
    [r] = run_node([{"leftovers": {"nothing": True}, "people": {"error": "The server answered 500."}}])
    assert line(r, "Forget completely") == "[FAIL] Forget completely: The server answered 500.  -> Look at the Render logs, then check again."


@needs_node
def test_only_the_first_ten_people_are_asked_and_it_says_so():
    people = [{"person_id": f"per_p{i:02d}", "name": f"Person {i}", "faces": 1, "voices": 0} for i in range(12)]
    seen = {p["person_id"]: {"person_id": p["person_id"], "name": p["name"], "faces": 1, "voices": 0, "memories": 1, "facts": 0, "style": False,
                             "calendars": 0, "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0} for p in people}
    [r] = run_node([{"leftovers": {"nothing": True}, "people": people, "previews": seen}])
    asked = [c["path"] for c in r["calls"] if "forget-preview" in c["path"]]
    assert asked == [f"/v1/identity/people/per_p{i:02d}/forget-preview" for i in range(10)]   # the first ten, in order
    assert line(r, "Forget completely") == ("[OK] Forget completely: Asked about 10 people (the first 10 of 12). The server answered each time. "
                                            "Forget completely would delete, all together: 10 face pictures and 10 memories. Nothing was deleted.")


@needs_node
def test_it_stops_at_the_first_problem_and_does_not_ask_everybody():
    people = [{"person_id": f"per_p{i:02d}", "name": f"Person {i}", "faces": 0, "voices": 0} for i in range(6)]
    [r] = run_node([{"leftovers": {"nothing": True}, "people": people, "previews": {p["person_id"]: {"error": "The server answered 500."} for p in people}}])
    assert len([c for c in r["calls"] if "forget-preview" in c["path"]]) == 1
    assert line(r, "Forget completely").startswith("[FAIL] Forget completely: The server could not say what Forget completely would delete for a person on her list. The server answered 500.")


@needs_node
def test_both_lines_are_skipped_when_the_token_is_refused_or_the_server_cannot_be_reached():
    refused, down = run_node([{"token": "bad", "leftovers": {"nothing": True}, "people": [MAYA], "previews": SEEN},
                              {"down": True, "leftovers": {"nothing": True}, "people": [MAYA], "previews": SEEN}])
    for name in ("Left behind", "Forget completely"):
        assert line(refused, name) == f"[SKIP] {name}: Skipped: fix the access token first."
        assert line(down, name) == f"[SKIP] {name}: Skipped: the server could not be reached."
    for r in (refused, down):   # skipped means not asked at all
        assert not any(c["path"].startswith("/v1/identity/") and c["path"] != "/v1/identity/status" for c in r["calls"])


@needs_node
def test_every_call_is_a_plain_read_and_only_the_tiny_speech_request_posts():
    [r] = run_node([{"leftovers": SOMETHING_LEFT, "people": [MAYA, OMAR], "previews": SEEN}])
    for c in r["calls"]:
        assert c["opts"] is None, c        # IRAS.api(path) with no method and no body: a plain GET
    assert [f["method"] for f in r["fetches"] if f["method"] != "GET"] == ["POST"]
    assert [f["url"] for f in r["fetches"] if f["method"] == "POST"] == ["https://iras.example.test/v1/tts"]
    assert not any("clean" in c["path"] or "forget-everything" in c["path"] for c in r["calls"])


@needs_node
def test_the_summary_counts_the_new_lines_too():
    [r] = run_node([{"leftovers": SOMETHING_LEFT, "people": [MAYA, OMAR], "previews": SEEN}])
    assert r["summary"] == "3 things to look at. Start with: Left behind."   # Left behind, Calendar (none linked) and Your PC (none online)
    assert "Summary: 11 ok, 3 to look at, 0 problems." in r["report"]       # 11 ok, 3 to look at, and Right now is skipped
    assert len([x for x in r["report"].splitlines() if x.startswith("[")]) == 15   # every one of the fifteen lines is in the report
