"""The Agents screen: the buttons that do something, and the reminder and calendar forms, when the server answers what
cannot be read (update 24).

Updates 13 to 23 made the lists and the screens say what is true when the server answers "OK" but sends a web page
(IRAS.api gives back null for that), a JSON list or {}. The buttons that DO something on the Agents screen
(60-agents.js) still took those answers as "done":

  Y. Eight buttons, switches and pickers said that what was asked for was done:
     Y1 New task said "Started. Watch the steps below."       Y2 Add routine said "Routine added."
     Y3 Add goal said "Goal added."                            Y4 Add website said "Now watching it."
     Y5 the routine switch said "Routine is on." / "Routine is paused." and stayed where it was moved
     Y6 Check now said "Checked."                              Y7 the calendar owner picker said nothing (no toast)
     Y8 the reminder form closed and said "Okay. I will remind you at 12:00."
  Z. Add calendar threw "Cannot read properties of null (reading 'upcoming')" after it closed the dialog, put the
     computer's message in the form and emptied the secret link box.

Now every one of them looks at the answer first, with the same helper the lists use:
  Y. A good answer (one with the field the server always sends: run_id, job_id, item_id, monitor_id, or a readable
     feed) still says exactly what it said before. A page, a list, a string, {}, an answer missing that field, or a
     field that is not a text says instead, in a toast:
       "I cannot tell <what>. The server answered, but not in a way I can read. Look at the list. Try again."
     The routine switch goes back to where it was and says what is true now (on or paused). The owner picker goes back
     to the owner it showed and asks the calendar again (the calendar list says if that cannot be read either).
     Y8 keeps the reminder dialog open, in words in the dialog, with no toast.
  Z. Add calendar keeps the dialog open, puts "I cannot tell if the calendar was added. ..." in the form, does not
     close the dialog (so the link box is not emptied), does not call the calendar again and says no toast but
     "Reading your calendar…". The secret link is never put in a sentence.
A real error says what it said before ("Could not add it. <the server's message>", and so on), and the dialog stays
open with it in the form for the reminder and the calendar. The silent actions are left alone on purpose: Pause / Resume
/ Try again on a run, the monitor switch, and the deletes of a routine, a monitor and a calendar still do not claim
anything when they cannot read the answer.

What was true before is still said: a good answer says the same sentence with the same icon, an empty list that was
read says what it did, and nothing new is asked, sent or stored. No server change.

These tests read the sources and the built page, and they run the REAL script under Node with a pretend page and a
pretend server. The real browser test (qa/browser-test.cjs, the section "Agents screen: the buttons, the switches and
the two forms when the server answers pages that are not JSON") tries the same in a real Chrome, with scripted answers
and with the real test server's answers.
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
LOOK = "Look at the list."
TRY = "Try again."
WHAT = {
    "task": "if the task was started", "routine_add": "if the routine was added", "goal_add": "if the goal was added",
    "watch_add": "if she is watching it now", "routine_on": "if the routine is on", "routine_paused": "if the routine is paused",
    "checked": "if she checked it", "owner": "whose calendar it is now", "remind_set": "if the reminder was set",
    "cal_add": "if the calendar was added",
}
CONST = {
    "CANNOT_TASK": "task", "CANNOT_ROUTINE_ADD": "routine_add", "CANNOT_GOAL_ADD": "goal_add", "CANNOT_WATCH_ADD": "watch_add",
    "CANNOT_ROUTINE_ON": "routine_on", "CANNOT_ROUTINE_PAUSED": "routine_paused", "CANNOT_CHECKED": "checked",
    "CANNOT_OWNER": "owner", "CANNOT_REMIND_SET": "remind_set", "CANNOT_CAL_ADD": "cal_add",
}
CANNOT = {k: "I cannot tell " + what + ". " + SAID + " " + LOOK + " " + TRY for k, what in WHAT.items()}
COMPUTER = ("Cannot read properties", "undefined", "[object", "is not valid JSON", "Unexpected token", "reading '", "null")
SECRET = "https://secret.example/private.ics"
CLOUD_OFF = {"icon": "cloud-off", "timeout": 8000}


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(AGENTS)


def between(code: str, first: str, last: str) -> str:
    return code[code.index(first): code.index(last)]


# ---------- the source and the built page ----------
def test_the_new_sentences_are_written_once_and_are_in_the_built_page():
    lines = [
        'const UNREADABLE = "The server answered, but not in a way I can read.";',
        'const LOOK = " Look at the list.";',
        'const TRY = " Try again.";',
        'const cannotTell = (what) => "I cannot tell " + what + ".";',
    ]
    for line in lines:
        assert AGENTS.count(line) == 1, line
        assert line in PAGE, line
    assert AGENTS.count(SAID) == 1                                              # the shared sentence is written once in the file (comments too)
    assert AGENTS.count('" Look at the list."') == 1 and AGENTS.count('" Try again."') == 1
    for name, key in CONST.items():
        what = WHAT[key]
        line = f'const {name} = cannotTell("{what}") + " " + UNREADABLE + LOOK + TRY;'
        assert AGENTS.count(line) == 1, line
        assert PAGE.count(line) == 1, line                                      # the page was rebuilt
        assert AGENTS.count(f'cannotTell("{what}")') == 1, what                  # each new sentence is written once, and built from the shared one
        assert AGENTS.count(what) == 1, what
        assert what not in PAGE.replace(line, "") or PAGE.count(line) == 1
    for new in CANNOT.values():
        assert new not in AGENTS, new                                          # it is put together from its parts, not typed twice
        assert not re.search(r"https?:|www\.|@", new), new                      # a sentence holds no address, no secret
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                           # the key's name stays out of the web files


def test_each_answer_is_looked_at_before_anything_is_read_from_it():
    assert 'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);' in CODE
    looked = [
        'if (readable(r) && typeof r.run_id === "string" && r.run_id) toast("Started. Watch the steps below.", { icon: "check" });',
        'else toast(CANNOT_TASK, { icon: "cloud-off", timeout: 8000 });',
        'if (readable(r) && typeof r.job_id === "string" && r.job_id) toast("Routine added.", { icon: "check" });',
        'else toast(CANNOT_ROUTINE_ADD, { icon: "cloud-off", timeout: 8000 });',
        'if (readable(r) && typeof r.item_id === "string" && r.item_id) toast("Goal added.", { icon: "check" });',
        'else toast(CANNOT_GOAL_ADD, { icon: "cloud-off", timeout: 8000 });',
        'if (readable(r) && typeof r.monitor_id === "string" && r.monitor_id) toast("Now watching it.", { icon: "check" });',
        'else toast(CANNOT_WATCH_ADD, { icon: "cloud-off", timeout: 8000 });',
        'if (readable(r) && typeof r.job_id === "string" && r.job_id) toast(t.checked ? "Routine is on." : "Routine is paused.", { icon: t.checked ? "check" : "pause" });',
        'else { t.checked = !t.checked; toast(t.checked ? CANNOT_ROUTINE_PAUSED : CANNOT_ROUTINE_ON, { icon: "cloud-off", timeout: 8000 }); }',
        'if (readable(r) && typeof r.monitor_id === "string" && r.monitor_id) toast("Checked.", { icon: "check" });',
        'else toast(CANNOT_CHECKED, { icon: "cloud-off", timeout: 8000 });',
        'if (readable(r) && readable(r.feed)) toast(owner ? "Okay. It is now " + whoName(owner) + "\\u2019s calendar." : "Okay. It is now a shared calendar.", { icon: "check" });',
        'else { sel.value = was; toast(CANNOT_OWNER, { icon: "cloud-off", timeout: 8000 }); }',
        'if (readable(r) && typeof r.job_id === "string" && r.job_id) {',
        'msg.textContent = CANNOT_REMIND_SET;',
        'if (readable(r) && readable(r.feed) && typeof r.upcoming === "number" && typeof r.feed.lead_minutes === "number") {',
        'msg.textContent = CANNOT_CAL_ADD;',
    ]
    for line in looked:
        assert AGENTS.count(line) == 1, line                                    # once in the script, and built from the shared sentence
    assert 'const cannotTell = (what) => "I cannot tell " + what + ".";' in CODE
    assert AGENTS.count('{ icon: "cloud-off", timeout: 8000 }') == 8            # the eight new cannot-tell answers (Y8 and Z write in the form, not in a toast)
    assert AGENTS.count('{ icon: "cloud-off", timeout: 8000 }') == 8 and PAGE.count('{ icon: "cloud-off", timeout: 8000 }') == 9
    assert "toast(CANNOT_REMIND_SET" not in AGENTS and "toast(CANNOT_CAL_ADD" not in AGENTS   # the two forms keep the dialog open and put it in the form


def test_the_forms_stay_open_on_a_bad_answer_and_error_paths_are_as_before():
    assert AGENTS.count('IRAS.closeDialog($("#remindDlg"))') == 3 and AGENTS.count('IRAS.closeDialog($("#calDlg"))') == 3
    assert AGENTS.count("finally { go.disabled = false; }") == 2
    remind_good = between(AGENTS, 'if (readable(r) && typeof r.job_id === "string" && r.job_id) {', "} else {\n        msg.textContent = CANNOT_REMIND_SET;")
    assert remind_good.index('IRAS.closeDialog($("#remindDlg"))') < remind_good.index('toast("Okay. I will remind "') < remind_good.index("pullSide();")
    cal_bad = between(AGENTS, "} else {\n        msg.textContent = CANNOT_CAL_ADD;", "} catch (e) {")
    assert "pullCal()" not in cal_bad and "closeDialog" not in cal_bad          # a bad answer does not ask again or close the dialog
    # a real error still says what it said before, in the form or in a toast
    assert 'msg.textContent = "Could not set it. " + (e.message || "");' in AGENTS
    assert 'msg.textContent = "Could not add it. " + (e.message || "");' in AGENTS
    assert 'msg.textContent = "Could not add it. " + (e.message || "");' in CODE
    for call in ('err(e, "Could not start it.")', 'err(e, "Could not add it.")', 'err(x, "Could not delete it.")',
                 'err(x, "Could not do that.")', 'err(x, "Could not remove it.")'):
        assert call in CODE, call
    assert CODE.count('err(x, "Could not change it.")') == 3                    # owner, routine switch and monitor switch
    assert 'const err = (e, what) => toast(what + " " + (e.message || ""), { icon: "cloud-off", timeout: 8000 });' in CODE
    # the silent actions are left alone on purpose
    for silent in (
        'try { await post("/v1/orchestration/runs/" + encodeURIComponent(b.dataset.id) + "/" + b.dataset.act); lastSig = ""; pullRuns(); } catch (x) { err(x, "Could not do that."); }',
        'try { await post("/v1/v5/monitors/" + encodeURIComponent(t.dataset.mon) + (t.checked ? "/resume" : "/pause")); } catch (x) { t.checked = !t.checked; err(x, "Could not change it."); }',
        'try { await IRAS.api("/v1/v5/schedules/" + encodeURIComponent(b.dataset.delJob), { method: "DELETE" }); } catch (x) { err(x, "Could not delete it."); }',
        'else if (d && window.confirm("Stop watching this?")) await IRAS.api("/v1/v5/monitors/" + encodeURIComponent(d.dataset.delMon), { method: "DELETE" });',
        'try { await IRAS.api("/v1/calendar/feeds/" + encodeURIComponent(b.dataset.delCal), { method: "DELETE" }); } catch (x) { err(x, "Could not remove it."); }',
    ):
        assert AGENTS.count(silent) == 1, silent


def test_nothing_new_is_asked_nothing_is_sent_and_nothing_is_stored():
    assert set(re.findall(r'"(/v1/[^"]*)"', CODE)) == {
        "/v1/calendar/events?days=7", "/v1/calendar/feeds", "/v1/calendar/feeds/", "/v1/calendar/status", "/v1/orchestration/runs",
        "/v1/orchestration/runs/", "/v1/orchestration/runs?limit=15", "/v1/v5/goals", "/v1/v5/monitors", "/v1/v5/monitors/",
        "/v1/v5/schedules", "/v1/v5/schedules/"}                                # the same twelve addresses as before update 24
    assert CODE.count("IRAS.api(") == 10 and CODE.count("post(") == 11 and CODE.count("method:") == 4 and "fetch(" not in CODE
    for word in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "iras-api-token", "OPENROUTER"):
        assert word not in CODE, word


def test_what_was_true_before_is_still_said_by_the_source():
    for sentence in ("Started. Watch the steps below.", "Routine added.", "Goal added.", "Now watching it.", "Routine is on.",
                     "Routine is paused.", "Checked.", "Okay. It is now a shared calendar.", "Okay. I will remind ",
                     "Calendar added: ", "Reading your calendar…"):
        assert sentence in AGENTS, sentence                                    # a good answer says what it said before
    for old in ('"Started. Watch the steps below.", { icon: "check" }', '"Routine added.", { icon: "check" }',
                '"Goal added.", { icon: "check" }', '"Now watching it.", { icon: "check" }', '"Checked.", { icon: "check" }',
                't.checked ? "Routine is on." : "Routine is paused.", { icon: t.checked ? "check" : "pause" }',
                '"Okay. It is now a shared calendar.", { icon: "check" }', 'toast("Reading your calendar…", { icon: "info", timeout: 3000 });',
                '"Calendar added: " + r.upcoming + " events in the next 7 days. I will remind " + (owner ? whoName(owner) : "you") + " " + r.feed.lead_minutes + " minutes before each one.", { icon: "check", timeout: 9000 }',
                '"Okay. I will remind " + (owner ? whoName(owner) : "you") + " at " + fmtTime(at.getTime()) + "."'):
        assert old in AGENTS, old


def test_the_real_browser_test_and_the_test_day_list_know_about_it():
    qa = (CC / "qa" / "browser-test.cjs").read_text(encoding="utf-8")
    assert "Agents screen: the buttons, the switches and the two forms when the server answers pages that are not JSON" in qa
    assert "Agents screen: the lists and the runs when the server answers pages that are not JSON" in qa
    assert "async function watchAgents(page)" in qa
    day = (ROOT / "TEST-DAY.md").read_text(encoding="utf-8")
    assert "I cannot tell if the task was started." in day and "I cannot tell if the calendar was added." in day
    assert "Look at the list." in day and "Try again." in day


# ---------- run the real script under Node with a pretend page and scripted answers ----------
HARNESS = r'''
"use strict";
const fs = require("fs"), vm = require("vm");
const FILE = __FILE__;
const SCENARIOS = JSON.parse(fs.readFileSync(0, "utf8"));
const CODE = fs.readFileSync(FILE, "utf8");
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
const text = (h) => String(h == null ? "" : h).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

function makeScreen(cfg = {}) {
  const els = {}, handlers = {}, toasts = [], callsLog = [], timers = [];
  const matchSel = (e, q) => {
    const m = /^\[([a-z-]+)\]$/.exec(q);
    if (m) { const k = m[1].replace(/^data-/, "").replace(/-([a-z])/g, (_, c) => c.toUpperCase()); return k in e.dataset; }
    return false;
  };
  const mkEl = (sel) => {
    const e = {
      sel, innerHTML: "", textContent: "", value: "", open: false, dataset: {}, disabled: false, checked: false,
      classList: { toggle() {}, add() {}, remove() {} },
      addEventListener(type, fn) { (handlers[sel + ":" + type] = handlers[sel + ":" + type] || []).push(fn); },
      setAttribute() {}, focus() {},
      closest(q) { return matchSel(e, q) ? e : null; },
      showModal() { e.open = true; },
      close() { if (!e.open) return; e.open = false; (handlers[sel + ":close"] || []).forEach((f) => f({ target: e })); },
    };
    return e;
  };
  const $ = (s) => {
    if (s === "#remindForm button[type=submit]" || s === "#calForm button[type=submit]") return els[s] || (els[s] = mkEl(s));
    return els[s] || (els[s] = mkEl(s));
  };
  const answers = {
    "GET /v1/orchestration/runs?limit=15": { runs: [] }, "GET /v1/v5/schedules": { schedules: [] },
    "GET /v1/v5/goals": { goals: [] }, "GET /v1/v5/monitors": { monitors: [] },
    "GET /v1/calendar/status": { available: true, reason: "", feeds: [] },
    "GET /v1/calendar/events?days=7": { events: [], problems: [] },
  };
  const api = (path, opts = {}) => {
    const method = (opts.method || "GET").toUpperCase(), key = method + " " + path;
    callsLog.push(key);
    const a = key in (cfg.answers || {}) ? cfg.answers[key] : answers[key];
    if (a && typeof a === "object" && !Array.isArray(a) && a.__error !== undefined) return Promise.reject(new Error(a.__error));
    if (a === undefined) return Promise.reject(new Error("no scripted answer for " + key));
    return Promise.resolve(a);
  };
  const prompts = (cfg.prompts || []).slice();
  const ctx = vm.createContext({
    console, Date, JSON, Math, Promise, setTimeout, clearTimeout, setInterval: (f) => { timers.push(f); },
    $, $$: () => [],
    esc: (s) => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"),
    icon: () => "", toast: (m, o) => toasts.push({ msg: m, icon: o && o.icon, timeout: o && o.timeout }), fmtTime: () => "12:00",
    audit: { items: [] },
    bus: { on: (n, f) => { (handlers["bus:" + n] = handlers["bus:" + n] || []).push(f); }, emit() {} },
    document: { hidden: false },
    window: { prompt: () => (prompts.length ? prompts.shift() : ""), confirm: () => true },
    IRAS: {
      api,
      people: { name: (id) => (id === "p1" ? "Sara" : ""), options: () => "", known: (id) => id === "p1", here: () => "", load: () => Promise.resolve([]) },
      openDialog: (d) => d.showModal(),
      closeDialog: (d) => { if (d && d.open) d.close(); },
      run() {},
    },
  });
  vm.runInContext(CODE, ctx);
  ctx.IRAS.initAgents();
  const fire = async (sel, type, ev = {}) => {
    const e = { preventDefault() {}, target: $((ev.target || elFor(sel)).sel || (ev.target || "")), ...ev };
    if (typeof ev.target === "string") e.target = $(ev.target);
    for (const f of (handlers[sel + ":" + type] || [])) await f(e);
    await tick(40);
  };
  const elFor = (sel) => { for (const e of Object.values(els)) if (e.sel === sel) return e; return mkEl(sel); };
  return { $, els, handlers, toasts, callsLog, timers, fire, mkEl, ctx };
}

async function act(s, cfg) {
  const a = cfg.do;
  if (a === "newTask") return s.fire("#newTask", "click");
  if (a === "addRoutine") return s.fire("#addRoutine", "click");
  if (a === "addGoal") return s.fire("#addGoal", "click");
  if (a === "addMonitor") return s.fire("#addMonitor", "click");
  if (a === "check") {
    const c = s.mkEl("[data-check-mon]"); c.dataset.checkMon = cfg.mon || "m1";
    await s.fire("#monitorList", "click", { target: c });
    return {};
  }
  if (a === "routine") {
    const t = s.mkEl("[data-job]"); t.dataset.job = cfg.job || "j1"; t.checked = !!cfg.checked;
    await s.fire("#routineList", "change", { target: t });
    return { checked: t.checked };
  }
  if (a === "owner") {
    const sel = s.mkEl("[data-cal-owner]"); sel.dataset.calOwner = cfg.feed || "f1"; sel.value = cfg.value || "";
    await s.fire("#calendarList", "change", { target: sel });
    return { value: sel.value };
  }
  if (a === "remind") {
    s.$("#remindWhat").value = "Take out bins"; s.$("#remindWhen").value = "in 10 minutes"; s.$("#remindFor").value = cfg.owner || "";
    s.$("#remindDlg").open = true;
    await s.fire("#remindForm", "submit");
    return {};
  }
  if (a === "cal") {
    s.$("#calUrl").value = cfg.secret; s.$("#calWhose").value = cfg.owner || ""; s.$("#calDlg").open = true;
    await s.fire("#calForm", "submit");
    return {};
  }
  if (a === "run") {
    const b = s.mkEl("[data-act]"); b.dataset.id = cfg.runId || "r1"; b.dataset.act = cfg.runAction || "pause";
    await s.fire("#runList", "click", { target: b });
    return {};
  }
  if (a === "monitorSwitch") {
    const t = s.mkEl("[data-mon]"); t.dataset.mon = cfg.mon || "m1"; t.checked = !!cfg.checked;
    await s.fire("#monitorList", "change", { target: t });
    return { checked: t.checked };
  }
  if (a === "delRoutine") {
    const b = s.mkEl("[data-del-job]"); b.dataset.delJob = cfg.job || "j1";
    await s.fire("#routineList", "click", { target: b });
    return {};
  }
  if (a === "delMonitor") {
    const d = s.mkEl("[data-del-mon]"); d.dataset.delMon = cfg.mon || "m1";
    await s.fire("#monitorList", "click", { target: d });
    return {};
  }
  if (a === "delCal") {
    const b = s.mkEl("[data-del-cal]"); b.dataset.delCal = cfg.feed || "f1";
    await s.fire("#calendarList", "click", { target: b });
    return {};
  }
  throw new Error("unknown action " + a);
}

(async () => {
  const out = [];
  for (const cfg of SCENARIOS) {
    const s = makeScreen(cfg);
    await tick(10);
    s.callsLog.length = 0;
    let extra = null, thrown = null;
    try { extra = await act(s, cfg); } catch (e) { thrown = String(e && e.message || e); }
    await tick(40);
    out.push(Object.assign({
      name: cfg.name, thrown,
      toasts: s.toasts.map((t) => ({ msg: t.msg, icon: t.icon == null ? null : t.icon, timeout: t.timeout == null ? null : t.timeout })),
      calls: s.callsLog.slice(),
      remindDlgOpen: s.$("#remindDlg").open, calDlgOpen: s.$("#calDlg").open,
      remindError: s.$("#remindError").textContent, calError: s.$("#calError").textContent,
      calUrl: s.$("#calUrl").value,
      remindGoDisabled: s.$("#remindForm button[type=submit]").disabled,
      calGoDisabled: s.$("#calForm button[type=submit]").disabled,
      lists: {
        runs: text(s.$("#runList").innerHTML), routines: text(s.$("#routineList").innerHTML),
        goals: text(s.$("#goalList").innerHTML), monitors: text(s.$("#monitorList").innerHTML),
        calendar: text(s.$("#calendarList").innerHTML), stats: text(s.$("#agentStats").innerHTML),
      },
    }, extra || {}));
  }
  console.log(JSON.stringify(out));
})();
'''

NEEDS_NODE = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is needed to run the real Agents script")
NOT_OBJECT = [None, [], ["x"], "<html>", "", 0, 5, True, False]
ERR503 = {"__error": "The server answered 503."}
ERR_SAID = "The server answered 503."
REFRESH_GETS = ["GET /v1/orchestration/runs?limit=15", "GET /v1/v5/schedules", "GET /v1/v5/goals",
                "GET /v1/v5/monitors", "GET /v1/calendar/status", "GET /v1/calendar/events?days=7"]
RUN_GET = ["GET /v1/orchestration/runs?limit=15"]
SIDE_GETS = ["GET /v1/v5/schedules", "GET /v1/v5/goals", "GET /v1/v5/monitors"]
CAL_GETS = ["GET /v1/calendar/status", "GET /v1/calendar/events?days=7"]
READING = {"msg": "Reading your calendar…", "icon": "info", "timeout": 3000}
USER_SAYS = "Cannot reach your server"


@NEEDS_NODE
def run_node(scenarios):
    js = HARNESS.replace("__FILE__", json.dumps(str(AGENTS_FILE).replace("\\", "/")))
    done = subprocess.run(["node", "-e", js], input=json.dumps(scenarios, ensure_ascii=False), capture_output=True,
                          text=True, encoding="utf-8", timeout=90)
    assert done.returncode == 0, done.stderr[-1500:]
    rows = json.loads(done.stdout.strip().splitlines()[-1])
    assert len(rows) == len(scenarios)
    return {r["name"]: r for r in rows}


def toast(msg, icon, timeout=None):
    return {"msg": msg, "icon": icon, "timeout": timeout}


def cannot(name):
    return toast(CANNOT[name], "cloud-off", 8000)


def wrong_shapes(field):
    return NOT_OBJECT + [{}, {"other": 1}, {field: None}, {field: ""}, {field: 7},
                         {field: []}, {field: {}}, {field: True}, {field: False}]


def checked_result(rows, cases):
    assert set(rows) == {c["name"] for c in cases}
    for c in cases:
        r = rows[c["name"]]
        assert r["thrown"] is None, (c["name"], r)
        for t in [x["msg"] for x in r["toasts"]] + [r["remindError"], r["calError"]]:
            for bad in COMPUTER:
                assert bad not in t, (c["name"], bad, t)
            assert SECRET not in t, (c["name"], t)
            assert USER_SAYS not in t, (c["name"], t)
    return [rows[c["name"]] for c in cases]


def expect(r, toasts, calls, **fields):
    assert r["thrown"] is None, r
    assert r["toasts"] == toasts, (r["name"], r["toasts"])
    assert r["calls"] == calls, (r["name"], r["calls"])
    for k, v in fields.items():
        assert r[k] == v, (r["name"], k, r[k], v)


@NEEDS_NODE
def test_y1_to_y4_the_four_add_buttons_look_at_the_answer_first():
    add = [
        ("Y1", "newTask", "POST /v1/orchestration/runs", ["water the plants"], "run_id",
         {"run_id": "r1"}, "Started. Watch the steps below.", "check", "task", "Could not start it.", REFRESH_GETS),
        ("Y2", "addRoutine", "POST /v1/v5/schedules", ["Check email", "3600"], "job_id",
         {"job_id": "j2", "name": "Check email", "prompt": "Check email", "enabled": True},
         "Routine added.", "check", "routine_add", "Could not add it.", SIDE_GETS),
        ("Y3", "addGoal", "POST /v1/v5/goals", ["Learn Urdu"], "item_id",
         {"item_id": "g2", "title": "Learn Urdu"}, "Goal added.", "check", "goal_add", "Could not add it.", SIDE_GETS),
        ("Y4", "addMonitor", "POST /v1/v5/monitors", ["https://example.com"], "monitor_id",
         {"monitor_id": "m2", "name": "example.com"}, "Now watching it.", "check", "watch_add", "Could not add it.", SIDE_GETS),
    ]
    cases = []
    for label, do, key, prompts, field, good, said, icon, cname, err_what, follow in add:
        for i, shape in enumerate(wrong_shapes(field)):
            cases.append({"name": f"{label} bad {i}", "do": do, "prompts": prompts, "answers": {key: shape}})
        cases.append({"name": f"{label} 503", "do": do, "prompts": prompts, "answers": {key: ERR503}})
        cases.append({"name": f"{label} good", "do": do, "prompts": prompts, "answers": {key: good}})
    rows = run_node(cases)
    checked_result(rows, cases)
    for label, do, key, prompts, field, good, said, icon, cname, err_what, follow in add:
        for i in range(len(wrong_shapes(field))):
            expect(rows[f"{label} bad {i}"], [cannot(cname)], [key] + follow)
        expect(rows[f"{label} 503"], [toast(err_what + " " + ERR_SAID, "cloud-off", 8000)], [key])
        expect(rows[f"{label} good"], [toast(said, icon)], [key] + follow)


@NEEDS_NODE
def test_y5_the_routine_switch_goes_back_when_the_answer_cannot_be_read():
    on_key, off_key = "POST /v1/v5/schedules/j1/resume", "POST /v1/v5/schedules/j1/pause"
    shapes = wrong_shapes("job_id")
    cases = []
    for i, shape in enumerate(shapes):
        cases.append({"name": f"on bad {i}", "do": "routine", "job": "j1", "checked": True, "answers": {on_key: shape}})
        cases.append({"name": f"off bad {i}", "do": "routine", "job": "j1", "checked": False, "answers": {off_key: shape}})
    cases += [
        {"name": "on 503", "do": "routine", "job": "j1", "checked": True, "answers": {on_key: ERR503}},
        {"name": "off 503", "do": "routine", "job": "j1", "checked": False, "answers": {off_key: ERR503}},
        {"name": "on good", "do": "routine", "job": "j1", "checked": True, "answers": {on_key: {"job_id": "j1", "enabled": True}}},
        {"name": "off good", "do": "routine", "job": "j1", "checked": False, "answers": {off_key: {"job_id": "j1", "enabled": False}}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(len(shapes)):
        expect(rows[f"on bad {i}"], [cannot("routine_on")], [on_key] + SIDE_GETS, checked=False)
        expect(rows[f"off bad {i}"], [cannot("routine_paused")], [off_key] + SIDE_GETS, checked=True)
    expect(rows["on 503"], [toast("Could not change it. " + ERR_SAID, "cloud-off", 8000)], [on_key] + SIDE_GETS, checked=False)
    expect(rows["off 503"], [toast("Could not change it. " + ERR_SAID, "cloud-off", 8000)], [off_key] + SIDE_GETS, checked=True)
    expect(rows["on good"], [toast("Routine is on.", "check")], [on_key] + SIDE_GETS, checked=True)
    expect(rows["off good"], [toast("Routine is paused.", "pause")], [off_key] + SIDE_GETS, checked=False)


@NEEDS_NODE
def test_y6_check_now_looks_at_the_answer_first():
    key = "POST /v1/v5/monitors/m1/check"
    shapes = wrong_shapes("monitor_id")
    cases = [{"name": f"bad {i}", "do": "check", "mon": "m1", "answers": {key: s}} for i, s in enumerate(shapes)]
    cases += [
        {"name": "503", "do": "check", "mon": "m1", "answers": {key: ERR503}},
        {"name": "good", "do": "check", "mon": "m1", "answers": {key: {"monitor_id": "m1", "healthy": True}}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(len(shapes)):
        expect(rows[f"bad {i}"], [cannot("checked")], [key] + SIDE_GETS)
    expect(rows["503"], [toast("Could not do that. " + ERR_SAID, "cloud-off", 8000)], [key] + SIDE_GETS)
    expect(rows["good"], [toast("Checked.", "check")], [key] + SIDE_GETS)


@NEEDS_NODE
def test_y7_the_calendar_owner_picker_goes_back_and_says_it_cannot_tell():
    key = "POST /v1/calendar/feeds/f1/owner"
    shapes = NOT_OBJECT + [{}, {"other": 1}, {"feed": None}, {"feed": "x"}, {"feed": 5}, {"feed": []},
                           {"feed": True}, {"feed": False}]
    cases = [{"name": f"bad {i}", "do": "owner", "feed": "f1", "value": "p1", "answers": {key: s}}
             for i, s in enumerate(shapes)]
    cases += [
        {"name": "503", "do": "owner", "feed": "f1", "value": "p1", "answers": {key: ERR503}},
        {"name": "good shared", "do": "owner", "feed": "f1", "value": "",
         "answers": {key: {"feed": {"feed_id": "f1", "owner": ""}, "reminders_set": 2}}},
        {"name": "good p1", "do": "owner", "feed": "f1", "value": "p1",
         "answers": {key: {"feed": {"feed_id": "f1", "owner": "p1"}, "reminders_set": 2}}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(len(shapes)):
        expect(rows[f"bad {i}"], [cannot("owner")], [key] + CAL_GETS, value="")
    expect(rows["503"], [toast("Could not change it. " + ERR_SAID, "cloud-off", 8000)], [key] + CAL_GETS, value="")
    expect(rows["good shared"], [toast("Okay. It is now a shared calendar.", "check")], [key] + CAL_GETS, value="")
    expect(rows["good p1"], [toast("Okay. It is now Sara\u2019s calendar.", "check")], [key] + CAL_GETS, value="p1")


@NEEDS_NODE
def test_y8_the_reminder_form_stays_open_and_says_it_cannot_tell():
    key = "POST /v1/v5/schedules"
    shapes = wrong_shapes("job_id")
    cases = [{"name": f"bad {i}", "do": "remind", "answers": {key: s}} for i, s in enumerate(shapes)]
    cases += [
        {"name": "503", "do": "remind", "answers": {key: ERR503}},
        {"name": "good", "do": "remind", "answers": {key: {"job_id": "j3"}}},
        {"name": "good p1", "do": "remind", "owner": "p1", "answers": {key: {"job_id": "j4"}}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(len(shapes)):
        expect(rows[f"bad {i}"], [], [key], remindDlgOpen=True, remindError=CANNOT["remind_set"],
               remindGoDisabled=False, calError="", calUrl="")
    expect(rows["503"], [], [key], remindDlgOpen=True, remindError="Could not set it. " + ERR_SAID,
           remindGoDisabled=False)
    expect(rows["good"], [toast("Okay. I will remind you at 12:00.", "check")], [key] + SIDE_GETS,
           remindDlgOpen=False, remindError="", remindGoDisabled=False)
    expect(rows["good p1"], [toast("Okay. I will remind Sara at 12:00.", "check")], [key] + SIDE_GETS,
           remindDlgOpen=False, remindError="", remindGoDisabled=False)


CAL_SHAPES = NOT_OBJECT + [
    {}, {"upcoming": 3}, {"feed": {"lead_minutes": 10}}, {"feed": None, "upcoming": 3},
    {"feed": [], "upcoming": 3}, {"feed": {}, "upcoming": 3},
    {"upcoming": "3", "feed": {"lead_minutes": 10}}, {"upcoming": 3, "feed": {"lead_minutes": "10"}},
]
CAL_GOOD = {"feed": {"feed_id": "f2", "name": "Home", "host": "calendar.example.com", "lead_minutes": 10, "owner": ""},
            "upcoming": 3, "reminders_set": 3}
CAL_SAID = "Calendar added: 3 events in the next 7 days. I will remind you 10 minutes before each one."
CAL_SAID_P1 = "Calendar added: 3 events in the next 7 days. I will remind Sara 10 minutes before each one."


@NEEDS_NODE
def test_z_the_calendar_form_keeps_the_dialog_open_and_never_shows_the_link():
    key = "POST /v1/calendar/feeds"
    cases = [{"name": f"bad {i}", "do": "cal", "secret": SECRET, "answers": {key: s}} for i, s in enumerate(CAL_SHAPES)]
    cases += [
        {"name": "503", "do": "cal", "secret": SECRET, "answers": {key: ERR503}},
        {"name": "good", "do": "cal", "secret": SECRET, "answers": {key: CAL_GOOD}},
        {"name": "good p1", "do": "cal", "secret": SECRET, "owner": "p1", "answers": {key: CAL_GOOD}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(len(CAL_SHAPES)):
        expect(rows[f"bad {i}"], [READING], [key], calDlgOpen=True, calError=CANNOT["cal_add"],
               calUrl=SECRET, calGoDisabled=False, remindDlgOpen=False, remindError="")
    expect(rows["503"], [READING], [key], calDlgOpen=True, calError="Could not add it. " + ERR_SAID,
           calUrl=SECRET, calGoDisabled=False)
    expect(rows["good"], [READING, toast(CAL_SAID, "check", 9000)], [key] + CAL_GETS,
           calDlgOpen=False, calError="", calUrl="", calGoDisabled=False)
    expect(rows["good p1"], [READING, toast(CAL_SAID_P1, "check", 9000)], [key] + CAL_GETS,
           calDlgOpen=False, calError="", calUrl="", calGoDisabled=False)


@NEEDS_NODE
def test_silent_actions_stay_silent_and_keep_their_old_error_words():
    cases = []
    for i, shape in enumerate([None, {}, []]):
        cases.append({"name": f"run pause {i}", "do": "run", "runId": "r1", "runAction": "pause",
                      "answers": {"POST /v1/orchestration/runs/r1/pause": shape}})
        cases.append({"name": f"mon switch off {i}", "do": "monitorSwitch", "mon": "m1", "checked": False,
                      "answers": {"POST /v1/v5/monitors/m1/pause": shape}})
        cases.append({"name": f"del routine {i}", "do": "delRoutine", "job": "j1",
                      "answers": {"DELETE /v1/v5/schedules/j1": shape}})
        cases.append({"name": f"del monitor {i}", "do": "delMonitor", "mon": "m1",
                      "answers": {"DELETE /v1/v5/monitors/m1": shape}})
        cases.append({"name": f"del cal {i}", "do": "delCal", "feed": "f1",
                      "answers": {"DELETE /v1/calendar/feeds/f1": shape}})
    cases += [
        {"name": "run resume good", "do": "run", "runId": "r1", "runAction": "resume",
         "answers": {"POST /v1/orchestration/runs/r1/resume": {}}},
        {"name": "run retry good", "do": "run", "runId": "r1", "runAction": "retry",
         "answers": {"POST /v1/orchestration/runs/r1/retry": []}},
        {"name": "mon switch on good", "do": "monitorSwitch", "mon": "m1", "checked": True,
         "answers": {"POST /v1/v5/monitors/m1/resume": None}},
        {"name": "run 503", "do": "run", "runId": "r1", "runAction": "pause",
         "answers": {"POST /v1/orchestration/runs/r1/pause": ERR503}},
        {"name": "mon switch 503", "do": "monitorSwitch", "mon": "m1", "checked": False,
         "answers": {"POST /v1/v5/monitors/m1/pause": ERR503}},
        {"name": "del routine 503", "do": "delRoutine", "job": "j1", "answers": {"DELETE /v1/v5/schedules/j1": ERR503}},
        {"name": "del monitor 503", "do": "delMonitor", "mon": "m1", "answers": {"DELETE /v1/v5/monitors/m1": ERR503}},
        {"name": "del cal 503", "do": "delCal", "feed": "f1", "answers": {"DELETE /v1/calendar/feeds/f1": ERR503}},
    ]
    rows = run_node(cases)
    checked_result(rows, cases)
    for i in range(3):
        expect(rows[f"run pause {i}"], [], ["POST /v1/orchestration/runs/r1/pause"] + RUN_GET)
        expect(rows[f"mon switch off {i}"], [], ["POST /v1/v5/monitors/m1/pause"] + SIDE_GETS, checked=False)
        expect(rows[f"del routine {i}"], [], ["DELETE /v1/v5/schedules/j1"] + SIDE_GETS)
        expect(rows[f"del monitor {i}"], [], ["DELETE /v1/v5/monitors/m1"] + SIDE_GETS)
        expect(rows[f"del cal {i}"], [], ["DELETE /v1/calendar/feeds/f1"] + CAL_GETS)
    for name, key in [("run resume good", "POST /v1/orchestration/runs/r1/resume"),
                      ("run retry good", "POST /v1/orchestration/runs/r1/retry")]:
        expect(rows[name], [], [key] + RUN_GET)
    expect(rows["mon switch on good"], [], ["POST /v1/v5/monitors/m1/resume"] + SIDE_GETS, checked=True)
    expect(rows["run 503"], [toast("Could not do that. " + ERR_SAID, "cloud-off", 8000)],
           ["POST /v1/orchestration/runs/r1/pause"])
    expect(rows["mon switch 503"], [toast("Could not change it. " + ERR_SAID, "cloud-off", 8000)],
           ["POST /v1/v5/monitors/m1/pause"] + SIDE_GETS, checked=True)
    expect(rows["del routine 503"], [toast("Could not delete it. " + ERR_SAID, "cloud-off", 8000)],
           ["DELETE /v1/v5/schedules/j1"] + SIDE_GETS)
    expect(rows["del monitor 503"], [toast("Could not do that. " + ERR_SAID, "cloud-off", 8000)],
           ["DELETE /v1/v5/monitors/m1"] + SIDE_GETS)
    expect(rows["del cal 503"], [toast("Could not remove it. " + ERR_SAID, "cloud-off", 8000)],
           ["DELETE /v1/calendar/feeds/f1"] + CAL_GETS)

