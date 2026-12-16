"""The Agents screen: the list of runs and the four small lists, for a web page (update 22).

Updates 13 to 21 made the screens say what is true when the server answers "OK" but sends a web page (IRAS.api gives back null for that),
a JSON list or {}. The Agents screen (60-agents.js) was still reading its six answers without looking at them:

  L. The list of runs. A page made it say "Cannot reach your server", with the computer's message "Cannot read properties of null
     (reading 'runs')". The server was reached: it answered. A JSON list or {} was worse: it said "No runs yet", which is false.
  M. The lists of routines, goals and things she watches, and the calendar list. A page made them keep what they showed before, with
     no word (they were never told that the answer could not be read). A JSON list or {} emptied them and they said "Nothing yet",
     "No goals yet", "Nothing watched yet" and "No calendar yet", and the two numbers said "0 of 0".

Now every one of them says that it cannot tell, in words, and shows nothing it is not sure of:
  L. "I cannot tell what she is working on. The server answered, but not in a way I can read."
  M. "I cannot tell which routines she has. ...", "I cannot tell which goals she has. ...", "I cannot tell what she is watching. ...",
     "I cannot tell what is in your calendar. ..." The two numbers that come from those lists say "?" and "I cannot tell".
Each list is read on its own: one that cannot be read does not hide the others. The lists ask again every 5 seconds by themselves, so
the sentences go away as soon as the server answers in a way she can read. An old list is not kept on the screen while she cannot tell.

What was true before is still said: an answer that can be read says what it said before (an empty list still says "Nothing yet"), an error
status or a server that cannot be reached is said as before ("Cannot reach your server" for the runs, and the lists keep what they had),
and a calendar that is not available still says why. Nothing new is asked and nothing is sent: no server change.

An answer that is an object but has none of the fields the server always sends (for example {}) counts as unreadable here too. The real
server never sends it. (Check everything still reads it as "nothing", see the notes of update 21.)

These tests read the sources and the built page, and they run the REAL script under Node with a pretend page and a pretend server. The
real browser test (qa/browser-test.cjs, the section "Agents screen: the lists and the runs when the server answers pages that are not
JSON") tries the same in a real Chrome, and also lets the real test server answer, to be sure its real answers are still read.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CC = ROOT / "clients" / "web" / "command-center"
AGENTS_FILE = CC / "src" / "js" / "60-agents.js"
PAGE = (ROOT / "clients" / "web" / "index.html").read_text(encoding="utf-8")
AGENTS = AGENTS_FILE.read_text(encoding="utf-8")

SAID = "The server answered, but not in a way I can read."
CANNOT = {
    "runs": "I cannot tell what she is working on. " + SAID,
    "routines": "I cannot tell which routines she has. " + SAID,
    "goals": "I cannot tell which goals she has. " + SAID,
    "watching": "I cannot tell what she is watching. " + SAID,
    "calendar": "I cannot tell what is in your calendar. " + SAID,
}
NOTHING = {   # what an empty list that WAS read says: that is true, and it is said as before
    "runs": "No runs yet Press New task and describe what she should do. Its steps appear here.",
    "routines": "Nothing yet. Add a routine and she does it on her own.",
    "goals": "No goals yet. Add one and she works toward it.",
    "watching": "Nothing watched yet. Add a website and she tells you if it breaks.",
    "calendar": "No calendar yet. Add your private iCal link and she reminds you before each event, out loud.",
}
KINDS = tuple(CANNOT)
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON", "Unexpected token", "reading '", "null")
FALSE_NOTHING = ("No runs yet", "Nothing yet.", "No goals yet", "Nothing watched yet", "No calendar yet", "Cannot reach your server")
ASKED = ["/v1/orchestration/runs?limit=15", "/v1/v5/schedules", "/v1/v5/goals", "/v1/v5/monitors", "/v1/calendar/status", "/v1/calendar/events?days=7"]
KEYS = ("runs", "schedules", "goals", "monitors", "status", "events")   # the six answers
FIELD = {"runs": "runs", "schedules": "schedules", "goals": "goals", "monitors": "monitors", "status": "feeds", "events": "events"}   # the list each one always holds
LIST_OF = {"routines": "schedules", "goals": "goals", "watching": "monitors"}
ALL_STATS = "Routines on 1 of 1 set up Watching 1 of 1 sites Actions today 0 all in Activity Waiting for you 0 nothing needs you"


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(AGENTS)


def between(code: str, first: str, last: str) -> str:
    return code[code.index(first): code.index(last)]


RUNS = between(CODE, "async function pullRuns()", "const sw = ")
SIDE = between(CODE, "async function pullSide()", "let cal = ")
CAL = between(CODE, "async function pullCal()", "const refresh = ")


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    lines = [
        'const UNREADABLE = "The server answered, but not in a way I can read.";',
        'const cannotTell = (what) => "I cannot tell " + what + ".";',
        'const CANNOT_ROUTINES = cannotTell("which routines she has") + " " + UNREADABLE;',
        'const CANNOT_GOALS = cannotTell("which goals she has") + " " + UNREADABLE;',
        'const CANNOT_WATCHING = cannotTell("what she is watching") + " " + UNREADABLE;',
        'const CANNOT_CALENDAR = cannotTell("what is in your calendar") + " " + UNREADABLE;',
    ]
    for line in lines:
        assert AGENTS.count(line) == 1, line
        assert line in PAGE, line                                               # the page was rebuilt
    assert 'empty(cannotTell("what she is working on"), UNREADABLE)' in AGENTS and 'empty(cannotTell("what she is working on"), UNREADABLE)' in PAGE
    assert AGENTS.count(SAID) == 1                                              # the shared sentence is written once in the file (comments too)
    for what in ("which routines she has", "which goals she has", "what she is watching", "what is in your calendar", "what she is working on"):
        assert AGENTS.count(what) == 1, what                                    # each new sentence is written once, and built from the shared one
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                           # the key's name stays out of the web files
    for new in CANNOT.values():
        assert not re.search(r"https?:|www\.|@", new), new                      # a sentence holds no address, no secret


def test_each_answer_is_looked_at_before_anything_is_read_from_it():
    assert 'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);' in CODE
    assert 'const rowsOf = (a, key) => (readable(a) && Array.isArray(a[key]) ? a[key] : null);' in CODE
    # L. the runs: the list is the only thing taken from the answer, and a page does not become an empty list
    assert 'const list = rowsOf(await IRAS.api("/v1/orchestration/runs?limit=15"), "runs");' in RUNS
    assert "if (!list) { runList.innerHTML = empty(" in RUNS and 'lastSig = ""; return; }' in RUNS
    assert RUNS.index("IRAS.api(") < RUNS.index("if (!list)") < RUNS.index("JSON.stringify(list)") < RUNS.index("runList.innerHTML = list.length")
    # M. the three lists: each on its own, and an old list is only replaced by a list that was read
    assert 'const rs = rowsOf(a, "schedules"), rg = rowsOf(b, "goals"), rm = rowsOf(c, "monitors");' in SIDE
    assert "unread = { routines: !rs, goals: !rg, watching: !rm };" in SIDE
    assert "if (rs) sched = rs.filter(" in SIDE and "if (rg) goals = rg;" in SIDE and "if (rm) mons = rm;" in SIDE
    # M. the calendar: the two answers are looked at together, and nothing is kept as "the calendar" unless both were read
    assert 'const feeds = rowsOf(s, "feeds"), events = rowsOf(e, "events");' in CAL
    assert "calUnread = !feeds || !events;" in CAL and "if (!calUnread) cal = {" in CAL
    assert "if (calUnread) { put(el, none(CANNOT_CALENDAR)); return; }" in CODE
    # the old shortcuts are gone: they turned a page, a list or {} into an empty list (or threw the computer's message)
    for field in FIELD.values():
        assert not re.search(r"\." + field + r" \|\| \[\]", CODE), field
    assert "typeof a !==" not in CODE and "typeof r !==" not in CODE            # a list is an object in JavaScript: the helper is the rule


def test_the_lists_and_the_two_numbers_know_when_they_could_not_be_read():
    for place in ('unread.routines ? none(CANNOT_ROUTINES)', 'unread.goals ? none(CANNOT_GOALS)', 'unread.watching ? none(CANNOT_WATCHING)'):
        assert place in CODE, place
    assert 'unread.routines ? "?" : `${on}`, unread.routines ? "I cannot tell" : `of ${sched.length} set up`' in CODE
    assert 'unread.watching ? "?" :' in CODE and 'unread.watching ? "I cannot tell" : `of ${mons.length} sites`' in CODE
    assert '["Actions today", `${today}`, "all in Activity"' in CODE            # the other two numbers are as before
    assert '["Waiting for you", `${waiting}`, waiting ? "open the approval to decide" : "nothing needs you", "shield"]' in CODE


def test_nothing_new_is_asked_nothing_is_sent_and_nothing_is_stored():
    assert set(re.findall(r'"(/v1/[^"]*)"', CODE)) == {
        "/v1/calendar/events?days=7", "/v1/calendar/feeds", "/v1/calendar/feeds/", "/v1/calendar/status", "/v1/orchestration/runs",
        "/v1/orchestration/runs/", "/v1/orchestration/runs?limit=15", "/v1/v5/goals", "/v1/v5/monitors", "/v1/v5/monitors/",
        "/v1/v5/schedules", "/v1/v5/schedules/"}                                # the same twelve addresses as before update 22
    assert CODE.count("IRAS.api(") == 10 and CODE.count("post(") == 11 and CODE.count("method:") == 4 and "fetch(" not in CODE   # the same calls as before
    for word in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "iras-api-token", "OPENROUTER"):
        assert word not in CODE, word


def test_what_was_true_before_is_still_said_by_the_source():
    for sentence in ("Nothing yet. Add a routine and she does it on her own.", "No goals yet. Add one and she works toward it.",
                     "Nothing watched yet. Add a website and she tells you if it breaks.", "Nothing coming up in the next 7 days.",
                     "No calendar yet. Add your private iCal link and she reminds you before each event, out loud.",
                     "Press New task and describe what she should do. Its steps appear here."):
        assert sentence in AGENTS, sentence                                     # an empty list that was read still says so
    assert AGENTS.count('empty("Cannot reach your server", e.message || "Check the address in Settings.")') == 1   # an error: as before
    assert "/* the lists keep what they had */" in AGENTS and "/* an older server has no calendar yet: keep what is shown */" in AGENTS
    assert "if (cal.reason) { put(el, none(esc(cal.reason))); return; }" in CODE   # a calendar that is not available still says why


def test_the_real_browser_test_and_the_test_day_list_know_about_it():
    qa = (CC / "qa" / "browser-test.cjs").read_text(encoding="utf-8")
    assert "Agents screen: the lists and the runs when the server answers pages that are not JSON" in qa
    assert "async function watchAgents(page)" in qa
    day = (ROOT / "TEST-DAY.md").read_text(encoding="utf-8")
    assert "I cannot tell what she is working on." in day and "I cannot tell which routines she has." in day


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const SCENARIOS = __SCENARIOS__;
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
// null is what IRAS.api gives back for "OK, but a page that is not JSON"; {"__error": "..."} is a call that fails
const fails = (a) => !!a && typeof a === "object" && !Array.isArray(a) && a.__error !== undefined;
const ROUTES = {
  "/v1/orchestration/runs?limit=15": "runs", "/v1/v5/schedules": "schedules", "/v1/v5/goals": "goals", "/v1/v5/monitors": "monitors",
  "/v1/calendar/status": "status", "/v1/calendar/events?days=7": "events",
};
const good = () => ({
  runs: { runs: [{ run_id: "r1", objective: "Fix the test", status: "running", created_at: "2026-12-15T10:00:00Z", tasks: [{ title: "Read", status: "done" }] }] },
  schedules: { schedules: [{ job_id: "j1", name: "Morning mail", prompt: "Check my email", enabled: true, paused: false, interval_seconds: 3600, last_run: "" }] },
  goals: { goals: [{ item_id: "g1", title: "Learn Urdu", level: "goal", progress: 0.5 }] },
  monitors: { monitors: [{ monitor_id: "m1", name: "example.com", kind: "website", enabled: true, last_healthy: true }] },
  status: { available: true, reason: "", feeds: [{ feed_id: "f1", name: "Work", host: "calendar.example.com", lead_minutes: 10, owner: "" }] },
  events: { events: [{ title: "Standup", start: new Date(Date.now() + 36e5).toISOString(), all_day: false, owner: "", location: "" }], problems: [] },
});
const text = (h) => String(h || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

async function screen(cfg) {
  const els = {}, handlers = {}, calls = [], timers = [];
  const mk = () => ({ innerHTML: "", textContent: "", value: "", open: false, dataset: {}, classList: { toggle() {}, add() {}, remove() {} }, addEventListener() {}, setAttribute() {}, focus() {} });
  const $ = (s) => els[s] || (els[s] = mk());
  const answers = good();
  let round = {};
  const api = (path) => {
    calls.push(path);
    const key = ROUTES[path], a = key in round ? round[key] : answers[key];
    return fails(a) ? Promise.reject(new Error(a.__error)) : Promise.resolve(a);
  };
  const ctx = vm.createContext({
    console, Date, JSON, Math, Promise, setTimeout, clearTimeout, setInterval: (f) => { timers.push(f); },
    $, $$: () => [], esc: (s) => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"),
    icon: () => "", toast() {}, fmtTime: () => "12:00", audit: { items: (cfg.audit || []).map((status) => ({ ts: Date.now(), status })) },
    bus: { on: (n, f) => { (handlers[n] = handlers[n] || []).push(f); }, emit() {} },
    document: { hidden: false }, window: { prompt: () => "", confirm: () => true },
    IRAS: { api, people: { name: () => "", options: () => "", known: () => false, here: () => "", load: () => Promise.resolve([]) }, openDialog() {}, closeDialog() {}, run() {} },
  });
  vm.runInContext(CODE, ctx);
  ctx.IRAS.initAgents();
  const out = [];
  for (const r of cfg.rounds) {
    round = r;
    const before = calls.length;
    if (r.__tick) timers.forEach((f) => f());                  // the 5-second timer of the open screen: it does not reset anything
    else handlers.view.forEach((f) => f({ view: "agents" }));  // coming back to the screen: she asks all six questions
    await tick(30);
    out.push({ runs: text(els["#runList"].innerHTML), routines: text(els["#routineList"].innerHTML), goals: text(els["#goalList"].innerHTML),
               watching: text(els["#monitorList"].innerHTML), calendar: text(els["#calendarList"].innerHTML), stats: text(els["#agentStats"].innerHTML),
               asked: calls.slice(before) });
  }
  return out;
}

(async () => {
  const out = [];
  for (const cfg of SCENARIOS) out.push(await screen(cfg));
  console.log(JSON.stringify(out));
})();
"""


def run_node(scenarios):
    js = HARNESS.replace("__FILE__", json.dumps(str(AGENTS_FILE))).replace("__SCENARIOS__", json.dumps(scenarios))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=90)   # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def screens(*rounds_each, audit=None):
    """Each argument is one screen's story: a list of rounds, and a round says what the server answers (a key that is missing gets a good answer)."""
    return run_node([{"rounds": list(r), "audit": audit or []} for r in rounds_each])


def one(*rounds, audit=None):
    return screens(rounds, audit=audit)[0]


def everywhere(value):
    return {k: value for k in KEYS}


def unlike(**changes):
    return changes


def shown(round_):
    """What the screen showed, without the list of questions she asked."""
    return {k: v for k, v in round_.items() if k != "asked"}


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")

# JSON that is not a page, but is not an object either: the page cannot read it, so it counts the same. (A list too: in JavaScript it is an "object".)
NOT_AN_OBJECT = [[], ["x"], "<html>", "", 0, 5, True, False]
ERROR_503 = {"__error": "The server answered 503."}


def not_readable_as(field):
    """Shapes the server never sends for an answer that must hold a list called `field`."""
    return NOT_AN_OBJECT + [
        {},                                                                      # none of the fields
        [{"x": 1}],                                                              # a bare list that even holds something: before, the list was not looked for in it
        {field: None}, {field: "x"}, {field: {"a": 1}},                          # a field that is not a list
    ]


def clean(round_):
    for kind in KINDS:
        text = round_[kind]
        assert not any(w in text for w in COMPUTER), (kind, text)
        assert not any(f in text for f in FALSE_NOTHING), (kind, text)


# ---------- L. the list of runs ----------
@needs_node
def test_a_runs_answer_that_is_a_page_says_that_she_cannot_tell():
    [r] = one(unlike(runs=None))
    assert r["runs"] == CANNOT["runs"]                                           # one card: what she cannot tell, and why
    assert "Cannot reach your server" not in r["runs"] and "No runs yet" not in r["runs"]
    assert not any(w in r["runs"] for w in COMPUTER)                             # before: "Cannot read properties of null (reading 'runs')"


@needs_node
def test_a_runs_answer_that_is_json_but_not_a_list_of_runs_counts_the_same():
    shapes = not_readable_as("runs") + [[{"run_id": "r1", "objective": "Fix the test", "status": "running"}]]
    for shape, [r] in zip(shapes, screens(*[[unlike(runs=s)] for s in shapes])):
        assert r["runs"] == CANNOT["runs"], (shape, r["runs"])


@needs_node
def test_a_runs_answer_that_can_be_read_says_what_it_said_before():
    empty, good, error, quiet = [x[0] for x in screens([unlike(runs={"runs": []})], [{}], [unlike(runs=ERROR_503)], [unlike(runs={"__error": ""})])]
    assert empty["runs"] == NOTHING["runs"]                                      # the list was read, and it was empty: that is true
    assert "Fix the test" in good["runs"] and "Running" in good["runs"] and "Pause" in good["runs"] and "I cannot tell" not in good["runs"]
    assert error["runs"] == "Cannot reach your server The server answered 503."  # an error status: as before
    assert quiet["runs"] == "Cannot reach your server Check the address in Settings."


# ---------- M. the three lists, the calendar, and the two numbers ----------
@needs_node
def test_a_page_for_every_list_says_what_she_cannot_tell_and_the_two_numbers_say_a_question_mark():
    [r] = one(everywhere(None))
    for kind in KINDS:
        assert r[kind] == CANNOT[kind], kind
    clean(r)                                                                      # no "nothing yet", no "Cannot reach your server", no computer message
    assert r["stats"] == "Routines on ? I cannot tell Watching ? I cannot tell Actions today 0 all in Activity Waiting for you 0 nothing needs you"
    [busy] = run_node([{"rounds": [everywhere(None)], "audit": ["done", "done", "waiting"]}])
    assert busy[0]["stats"] == "Routines on ? I cannot tell Watching ? I cannot tell Actions today 3 all in Activity Waiting for you 1 open the approval to decide"


@needs_node
def test_json_that_is_not_an_object_or_has_no_list_counts_the_same_for_every_list():
    shapes = not_readable_as("x")[:-3]                                            # the shapes that do not depend on the field
    for shape, [r] in zip(shapes, screens(*[[everywhere(s)] for s in shapes])):
        assert all(r[k] == CANNOT[k] for k in KINDS), (shape, r)
        assert r["stats"].startswith("Routines on ? I cannot tell Watching ? I cannot tell"), (shape, r["stats"])
    # and one list at a time, with the field that this list always holds
    for answer, kind in (("schedules", "routines"), ("goals", "goals"), ("monitors", "watching"), ("status", "calendar"), ("events", "calendar")):
        shapes = not_readable_as(FIELD[answer])
        for shape, [r] in zip(shapes, screens(*[[{answer: s}] for s in shapes])):
            assert r[kind] == CANNOT[kind], (answer, shape, r[kind])


@needs_node
def test_one_list_that_cannot_be_read_does_not_hide_the_others():
    [good] = one({})
    for answer, kind in (("schedules", "routines"), ("goals", "goals"), ("monitors", "watching"), ("status", "calendar"), ("events", "calendar")):
        [r] = one({answer: None})
        assert r[kind] == CANNOT[kind], answer
        for other in KINDS:
            if other != kind:
                assert r[other] == good[other], (answer, other, r[other])        # what the others show is what they show with good answers
    [two] = one(unlike(schedules=None, monitors={}))
    assert two["routines"] == CANNOT["routines"] and two["watching"] == CANNOT["watching"]
    assert two["goals"] == good["goals"] and two["runs"] == good["runs"] and two["calendar"] == good["calendar"]
    assert two["stats"] == "Routines on ? I cannot tell Watching ? I cannot tell Actions today 0 all in Activity Waiting for you 0 nothing needs you"
    [only_routines] = one(unlike(schedules=None))
    assert only_routines["stats"] == "Routines on ? I cannot tell Watching 1 of 1 sites Actions today 0 all in Activity Waiting for you 0 nothing needs you"


@needs_node
def test_a_page_after_good_answers_does_not_keep_the_old_lists_and_the_next_good_answers_draw_them_again():
    good, page, back = one({}, everywhere(None), {})
    assert page["runs"] == CANNOT["runs"] and all(page[k] == CANNOT[k] for k in KINDS)
    assert not any(name in json.dumps(page) for name in ("Fix the test", "Morning mail", "Learn Urdu", "example.com", "Standup"))   # it does not show lists that may be gone
    assert shown(back) == shown(good)                                            # the same runs as before are drawn again
    first, first_page = one(everywhere(None), {})
    assert all(first[k] == CANNOT[k] for k in KINDS) and shown(first_page) == shown(good)   # and a good answer after a page is read normally


@needs_node
def test_the_five_second_timer_of_an_open_screen_draws_the_runs_again_after_a_page_even_when_they_are_the_same():
    # the screen stays open while a server wakes up: the timer asks again, and it does not reset what the runs list remembers
    good, page, back = one({}, {**everywhere(None), "__tick": True}, {"__tick": True})
    assert page["runs"] == CANNOT["runs"] and all(page[k] == CANNOT[k] for k in KINDS)
    assert shown(back) == shown(good)


@needs_node
def test_lists_that_can_be_read_say_what_they_said_before():
    [good] = one({})
    assert "Fix the test" in good["runs"] and "Read" in good["runs"]
    assert "Morning mail" in good["routines"] and "Check my email" in good["routines"] and "Every 1 h" in good["routines"] and "Last: not yet" in good["routines"]
    assert good["goals"] == "Learn Urdu goal, 50% done"
    assert good["watching"] == "example.com website, healthy"
    assert "Standup" in good["calendar"] and "Work calendar.example.com, reminder 10 min before" in good["calendar"] and "Whose calendar?" in good["calendar"]
    assert good["stats"] == ALL_STATS
    nothing = {"runs": {"runs": []}, "schedules": {"schedules": []}, "goals": {"goals": []}, "monitors": {"monitors": []},
               "status": {"available": True, "reason": "", "feeds": []}, "events": {"events": [], "problems": []}}
    [empty] = one(nothing)
    for kind in KINDS:
        assert empty[kind] == NOTHING[kind], kind                                # the lists were read, and they were empty: that is true
    assert empty["stats"] == "Routines on 0 of 0 set up Watching 0 of 0 sites Actions today 0 all in Activity Waiting for you 0 nothing needs you"
    [no_events] = one(unlike(events={"events": [], "problems": []}))
    assert no_events["calendar"].startswith("Nothing coming up in the next 7 days.") and "Work calendar.example.com" in no_events["calendar"]
    [off] = one(unlike(status={"available": False, "reason": "The calendar library is not installed.", "feeds": []}, events={"events": [], "problems": []}))
    assert off["calendar"] == "The calendar library is not installed."          # a calendar that is not available still says why


@needs_node
def test_a_server_error_keeps_what_the_lists_had_and_says_it_as_before():
    good, routines_down = one({}, unlike(schedules=ERROR_503))
    assert shown(routines_down) == shown(good)                                   # an error keeps the three lists and the numbers, with no word, as before
    good, calendar_down = one({}, unlike(status=ERROR_503))
    assert shown(calendar_down) == shown(good)                                   # an older server has no calendar yet: keep what is shown
    good, runs_down = one({}, unlike(runs=ERROR_503))
    assert runs_down["runs"] == "Cannot reach your server The server answered 503." and runs_down["routines"] == good["routines"]


@needs_node
def test_with_a_page_she_asks_the_same_six_questions_and_no_more():
    for r in one({}, everywhere(None), everywhere([]), everywhere({})):
        assert sorted(r["asked"]) == sorted(ASKED), r["asked"]                   # nothing new is asked, and a page does not make her ask again


@needs_node
def test_the_words_hold_no_computer_message_for_any_shape():
    shapes = not_readable_as("runs")
    for shape, [r] in zip(shapes, screens(*[[everywhere(s)] for s in shapes])):
        clean(r)
