"""A remote session that cannot be confirmed is said out loud (the page side, update 17).

Updates 13 to 16 did this for the Identity screen. The PC screen (remote control) had the same problem. IRAS.api gives back null, and
does not fail, when the server says OK with a page that is not JSON (a wrong address, a sign-in page, a proxy that is waking the
server up).

  I. "Start session" read the answer without looking at it: a page gave the computer's message "Cannot read properties of null
     (reading 'mode')", after it had already thrown away the session the window held. Now nothing is kept and nothing is thrown
     away, and it says "I cannot tell if a session started." and that this window did not get one. If the server did start one, it
     ends by itself (the session has its own time). The same words come out of "Show my screen", "Run" and "Check the PC", which
     start a session when there is none.
  Same family, same file, found on the way:
  I2. "Which PC is online" counted a page as "no PC" and said "No paired PC is online. Open the IRAS app on your Windows PC."
  I3. "End session" said "Session ended." for a page. Now it says the session is gone from this window, and that it cannot tell
      if the server ended it.
  I4. An action on the PC (the screen picture, "Run", "Check the PC") counted a page as an empty answer: "Run" printed {} and wrote
      "Ran the PC action ..." in Activity, and the screen said "The PC sent no picture." Now it says "I cannot tell what happened
      on the PC." (and for an action that may change something: look at the PC before you run it again).

These tests read the source and the built page, and they run the REAL script under Node with a pretend page and a pretend server
(they press the real buttons). The real browser test (qa/browser-test.cjs) tries the same in a real browser with the real server.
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
SCRIPT_FILE = CC / "src" / "js" / "77-pc.js"
SCRIPT = SCRIPT_FILE.read_text(encoding="utf-8")

SAID = "The server answered, but not in a way I can read."
WHICH_PC = "I cannot tell which PC is online. " + SAID + " Try again."
WHAT = "I cannot tell what happened on the PC. " + SAID
CAREFUL = " If it changes something, look at the PC before you run it again."
NOT_ENDED = "The session is gone from this window, but I cannot tell if the server ended it. " + SAID + " It ends by itself when its time is up."
COULD_NOT_CONFIRM = "The session is gone from this window, but the server could not confirm it. It ends by itself when its time is up."
NONE_ONLINE = "No paired PC is online. Open the IRAS app on your Windows PC."
NONE_ONLINE_START = "No paired IRAS computer is online. Open the IRAS app on your Windows PC."
COMPUTER = "Cannot read properties of null"
UNSURE_END_SAID = "Session ended in this window. The server did not confirm it."


def not_started(span: str) -> str:
    return ("I cannot tell if a session started. " + SAID + " This window did not get one. "
            "If the server did start one, it ends by itself in at most " + span + ". Try again.")


def code_only(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


CODE = code_only(SCRIPT)
FIND = CODE[CODE.index("async function findDevice()"): CODE.index("async function loadPolicy()")]
START = CODE[CODE.index("async function startSession("): CODE.index("async function endSession(")]
END = CODE[CODE.index("async function endSession("): CODE.index("async function invokeRemoteAction(")]
INVOKE = CODE[CODE.index("async function invokeRemoteAction("): CODE.index("const SAFE_IMAGE")]
DIRECT = CODE[CODE.index("async function runDirectAction()"): CODE.index("const remainingOf")]


# ---------- the source and the built page ----------
def test_the_new_sentences_and_checks_are_written_once_and_are_in_the_built_page():
    for line in (
        'const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);',
        'const yes = (a) => readable(a) && a.ok === true;',
        'const usable = (s) => readable(s) && typeof s.session_id === "string" && !!s.session_id && typeof s.session_token === "string" && !!s.session_token && Object.prototype.hasOwnProperty.call(MODES, s.mode);',
        'const UNREADABLE = "The server answered, but not in a way I can read.";',
        'const WHICH_PC = "I cannot tell which PC is online. " + UNREADABLE + " Try again.";',
        'const WHAT_HAPPENED = "I cannot tell what happened on the PC. " + UNREADABLE;',
        'const CAREFUL = " If it changes something, look at the PC before you run it again.";',
        'const NOT_ENDED = "The session is gone from this window, but I cannot tell if the server ended it. " + UNREADABLE + " It ends by itself when its time is up.";',
        'const notStarted = (ttl) => "I cannot tell if a session started. " + UNREADABLE + " This window did not get one. If the server did start one, it ends by itself in at most " + span(ttl) + ". Try again.";',
    ):
        assert SCRIPT.count(line) == 1, line
        assert line in PAGE, line                                             # the page was rebuilt
    assert SCRIPT.count(SAID) == 1                                            # the sentence is written once, and the others use it
    assert not re.search(r"OPENROUTER_[A-Z_]+", PAGE)                        # the key's name stays out of the web files


def test_the_four_places_look_at_the_answer_before_they_read_anything_from_it():
    # I. start: the answer is looked at before it is kept, before the page is drawn, and before s.mode is read
    assert "if (!usable(s)) throw new Error(notStarted(ttl));" in START
    assert START.index("if (!usable(s))") < START.index("keepSession(s)") < START.index("tickOn()") < START.index("s.mode")
    # I2. the list of PCs
    assert "if (!readable(r) || !Array.isArray(r.devices)) throw new Error(WHICH_PC);" in FIND
    assert FIND.index("if (!readable(r)") < FIND.index("r.devices.filter")
    assert "(r && r.devices) || []" not in FIND                              # a page is no longer the same as "no PC"
    # I3. end: the window lets go first, as before, and then only a yes from the server is "Session ended."
    assert END.index("keepSession(null)") < END.index("IRAS.api(")
    assert "if (yes(r))" in END and "toast(NOT_ENDED" in END
    # I4. an action: a yes from the server before .result is read
    assert "if (!yes(j)) throw unsure(WHAT_HAPPENED);" in INVOKE
    assert INVOKE.index("if (!r.ok)") < INVOKE.index("if (!yes(j))") < INVOKE.index("j.result")
    assert "(j && j.result) || {}" not in INVOKE


def test_a_direct_action_that_may_change_something_says_to_look_at_the_PC_first():
    assert "e.unsure" in DIRECT and "CAREFUL" in DIRECT
    assert DIRECT.index("invokeRemoteAction(action, args, 60)") < DIRECT.index("CAREFUL") < DIRECT.index('log("Ran the PC action')
    assert "need.varies" in DIRECT                                           # an action that depends on its arguments is not "only looking"


# ---------- the real script, run under Node ----------
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const SCRIPT = fs.readFileSync(__FILE__, "utf8");
const CASES = __CASES__;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const KEY = "iras-remote-session";
const LEVEL = { read_only: "READ", control: "SYSTEM_ACTION", full: "CRITICAL" };

async function run(cfg) {
  const els = {}, calls = [], toasts = [], told = [], logs = [], asked = [], dialogs = [], listeners = {}, store = new Map(), watched = {};
  const mk = () => ({
    dataset: {}, textContent: "", innerHTML: "", value: "", checked: false, disabled: false, hidden: false, className: "", title: "", src: "",
    style: {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    on: {}, addEventListener(type, fn) { this.on[type] = fn; }, setAttribute() {}, removeAttribute(name) { if (name === "src") this.src = ""; },
    querySelector: () => mk(), querySelectorAll: () => [], closest: () => null, focus() {},
  });
  // every sentence that was ever put on a line is kept, so a test can say "this was never said, not even for a moment"
  const watch = (sel, el) => { const log = (watched[sel] = []); let v = ""; Object.defineProperty(el, "textContent", { get: () => v, set: (x) => { v = String(x); log.push(v); }, configurable: true }); };
  const smalls = [];
  const modes = ["read_only", "control", "full"].map((value) => {
    const small = mk(); small.textContent = "what it can do";
    smalls.push(small);
    return { value, checked: value === (cfg.mode || "read_only"), disabled: false, closest: () => ({ querySelector: () => small }) };
  });
  const okSpan = mk();
  const $ = (sel) => {
    if (sel === '#pcModes input[name="pcMode"]:checked') return modes.find((m) => m.checked) || null;
    if (sel === '#pcModes input[value="read_only"]') return modes[0];
    return els[sel] || (els[sel] = mk());
  };
  const $$ = (sel) => (sel === '#pcModes input[name="pcMode"]' ? modes : []);
  els["#screenImg"] = Object.assign(mk(), { hidden: true });          // like the page: the picture starts hidden
  els["#pcAskOk"] = Object.assign(mk(), { querySelector: () => okSpan });
  els["#pcTtl"] = Object.assign(mk(), { value: String(cfg.ttl || 1800) });
  for (const sel of ["#pcHint", "#pcDevice", "#screenInfo", "#directOut", "#masterOut"]) watch(sel, $(sel));
  $("#directOut").textContent = "Ready.";

  const counters = {};
  const next = (key, list) => { const n = counters[key] || 0; counters[key] = n + 1; return list[Math.min(n, list.length - 1)]; };
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const PC = { device_id: "dev_1", display_name: "Sara's PC", platform: "windows", online: true };
  const GOOD = {
    devices: { devices: [PC] },
    policy: { cap: "CRITICAL", modes: { read_only: true, control: true, full: true }, actions: [
      { name: "screen_preview", level: "READ", varies: false }, { name: "system_info", level: "READ", varies: false },
      { name: "read_text", level: "READ", varies: false }, { name: "run_command", level: "READ", varies: true },
      { name: "write_file", level: "SYSTEM_ACTION", varies: false }, { name: "power_off", level: "CRITICAL", varies: false } ] },
  };
  const RESULT = {
    screen_preview: { base64: "AAAA", mime: "image/jpeg", source_width: 1920, source_height: 1080 },
    system_info: { user: "sara" },
    read_text: { text: JSON.stringify({ enabled: true, persistent: true, allow_shell: true, allow_power: false, autonomous: false }) },
  };
  const session = (mode, ttl, scopes, id) => ({
    session_id: id, session_token: "tok_" + id, device_id: "dev_1", device_name: "Sara's PC", mode, max_permission: LEVEL[mode],
    scopes: scopes || ["windows"], expires_at: Date.now() / 1000 + ttl, ttl_seconds: ttl,
  });
  if (cfg.session) store.set(KEY, JSON.stringify(session(cfg.session.mode || "read_only", 1500, cfg.session.master ? ["windows", "master"] : ["windows"], "s_old")));

  const get = (key, list) => reply(next(key, list));
  const api = (path, opts) => {
    const method = (opts && opts.method) || "GET";
    calls.push(method + " " + path);
    if (path === "/v1/devices") return get("devices", cfg.devices || [GOOD.devices]);
    if (path === "/v1/remote/policy") return get("policy", cfg.policy || [GOOD.policy]);
    if (path === "/v1/remote/sessions" && method === "POST") {
      const body = JSON.parse(opts.body);
      asked.push(body);
      const v = next("start", cfg.start || [{ __good: true }]);
      return reply(v && v.__good ? session(body.mode, body.ttl_seconds, body.scopes, "s_new" + asked.length) : v);
    }
    if (path.startsWith("/v1/remote/sessions/") && method === "DELETE") return get("end", cfg.end || [{ ok: true, revoked: true }]);
    return Promise.reject(new Error("unexpected call " + method + " " + path));
  };
  const fetchFn = (url, opts) => {
    const body = JSON.parse(opts.body);
    calls.push("INVOKE " + body.action);
    const list = (cfg.invokeBy && cfg.invokeBy[body.action]) || cfg.invoke || [{ body: { ok: true, result: RESULT[body.action] || { done: true } } }];
    const spec = next("invoke:" + body.action, list);
    const status = spec.status || 200;
    return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => ("page" in spec ? Promise.reject(new SyntaxError("Unexpected token <")) : Promise.resolve(spec.body)) });
  };

  const ctx = {
    $, $$, esc: (s) => String(s), icon: () => "",
    toast: (m) => toasts.push(String(m)), announce: (t) => told.push(String(t)),
    audit: { add: (item) => logs.push(String(item.title)) },
    settings: { server: "http://iras.test" },
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit() {} },
    IRAS: {
      api, view: () => "pc", go() {},
      openDialog() {   // the question is answered at once: yes, unless the test says no
        dialogs.push({ title: $("#pcAskTitle").textContent, confirm: okSpan.textContent });
        setTimeout(() => (cfg.ask === "no" ? $("#pcAskNo") : $("#pcAskOk")).on.click(), 0);
      },
      closeDialog() {},
    },
    sessionStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) },
    fetch: fetchFn, AbortController, document: { hidden: false }, navigator: { clipboard: { writeText: () => Promise.resolve() } },
    console,
    setTimeout: (fn, ms) => (ms >= 1000 ? 0 : setTimeout(fn, ms)),   // the 60 second cut-off never fires
    clearTimeout: (id) => { if (id) clearTimeout(id); },
    setInterval: () => 1, clearInterval() {},
  };
  vm.createContext(ctx);
  vm.runInContext(SCRIPT, ctx, { filename: "77-pc.js" });
  ctx.IRAS.initPc();

  const snap = () => {
    const raw = store.get(KEY);
    return {
      hint: $("#pcHint").textContent, device: $("#pcDevice").textContent, badge: $("#pcBadge").textContent,
      startHidden: $("#pcStart").hidden, endHidden: $("#pcEnd").hidden, startDisabled: $("#pcStart").disabled,
      screenInfo: $("#screenInfo").textContent, imgHidden: $("#screenImg").hidden, imgSrc: $("#screenImg").src,
      directOut: $("#directOut").textContent, masterOut: $("#masterOut").textContent, masterBadge: $("#masterBadge").textContent,
      session: raw ? JSON.parse(raw) : null,
      said: { hint: watched["#pcHint"].slice(), device: watched["#pcDevice"].slice(), screen: watched["#screenInfo"].slice(), direct: watched["#directOut"].slice(), master: watched["#masterOut"].slice() },
      toasts: toasts.slice(), told: told.slice(), logs: logs.slice(), calls: calls.slice(), asked: asked.slice(), dialogs: dialogs.slice(),
    };
  };
  const press = {
    start: () => $("#pcStart").on.click(),
    end: () => $("#pcEnd").on.click(),
    rescan: () => $("#pcRescan").on.click(),
    screen: () => $("#screenButton").on.click(),
    direct: (action) => { $("#directAction").value = action; return $("#runDirect").on.click(); },
    check: () => $("#masterRefresh").on.click(),
    attach: () => $("#masterEnable").on.click(),
    detach: () => $("#masterDisable").on.click(),
  };
  // waits until nothing has changed for a moment
  async function settle() {
    let last = "", same = 0;
    for (let i = 0; i < 200 && same < 3; i++) {
      await wait(4);
      const now = JSON.stringify([calls.length, toasts.length, told.length, logs.length, dialogs.length, watched["#pcHint"].length, watched["#pcDevice"].length, watched["#screenInfo"].length, watched["#directOut"].length, watched["#masterOut"].length]);
      same = now === last ? same + 1 : 0; last = now;
    }
  }
  listeners.view({ view: "pc" });   // opening the screen, like the real page does
  await settle();
  const out = { opened: snap(), steps: [] };
  for (const step of cfg.steps || []) {
    const [name, arg] = step.split(":");
    let threw = "";   // a button that throws leaves an error in the browser's console: it is recorded, not hidden
    try { await press[name](arg); } catch (e) { threw = String((e && e.message) || e); }
    await settle();
    out.steps.push(Object.assign(snap(), { threw }));
  }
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
NOT_A_LIST = (("an empty object", {}), ("devices is a word", {"devices": "x"}), ("devices is an object", {"devices": {}}))
NOT_YES = (("an empty object", {}), ("ok is false", {"ok": False}), ("ok is a word", {"ok": "yes"}))   # an object, but not a yes from the server
FAILS = {"__error": "The server answered 503."}
GOOD_START = {"__good": True}
ID, KEY, MODE = "session_id", "session_token", "mode"
NOT_USABLE = (
    ("an empty object", {}),
    ("an id and no key", {ID: "s_x", MODE: "read_only"}),
    ("a key and no id", {KEY: "t_x", MODE: "read_only"}),
    ("an empty id and key", {ID: "", KEY: "", MODE: "read_only"}),
    ("numbers for the id and the key", {ID: 5, KEY: 6, MODE: "read_only"}),
    ("a level the page does not know", {ID: "s_x", KEY: "t_x", MODE: "bogus"}),
    ("a level that is a built-in word", {ID: "s_x", KEY: "t_x", MODE: "constructor"}),
    ("no level", {ID: "s_x", KEY: "t_x"}),
)
PC_ONLINE = {"device_id": "dev_1", "display_name": "Sara's PC", "platform": "windows", "online": True}
LOOK, CONTROL, FULL = {"mode": "read_only"}, {"mode": "control"}, {"mode": "full"}
PAGE_ANSWER = {"page": True}                      # the invoke route answers 200 with a web page
INVOKE_KINDS = tuple((kind, {"body": value}) for kind, value in KINDS) + (("a page", PAGE_ANSWER),)
INVOKE_NOT_YES = tuple((kind, {"body": value}) for kind, value in NOT_YES)


def all_cases() -> dict:
    c = {}
    # ---- I2. which PC is online
    for kind, value in KINDS + NOT_A_LIST:
        c["devices: " + kind] = {"devices": [value], "steps": []}
    c["devices: none online (an empty list)"] = {"devices": [{"devices": []}], "steps": []}
    c["devices: one that is offline"] = {"devices": [{"devices": [dict(PC_ONLINE, online=False)]}], "steps": []}
    c["devices: the server fails"] = {"devices": [FAILS], "steps": []}
    c["devices: one online"] = {"steps": []}
    c["devices: a null in the list"] = {"devices": [{"devices": [None, PC_ONLINE]}], "steps": []}
    c["devices: unreadable, then the rescan reads it"] = {"devices": [None, {"devices": [PC_ONLINE]}], "steps": ["rescan"]}
    c["devices: unreadable, then the rescan is unreadable too"] = {"devices": [None], "steps": ["rescan"]}
    c["start: the list of PCs cannot be read"] = {"devices": [None], "steps": ["start"]}
    c["start: no PC is online"] = {"devices": [{"devices": []}], "steps": ["start"]}
    # ---- I. start session
    for kind, value in KINDS + NOT_USABLE:
        c["start: " + kind] = {"start": [value], "steps": ["start"]}
    c["start: a page, twice"] = {"start": [None], "steps": ["start", "start"]}
    c["start: a page, then a good answer"] = {"start": [None, GOOD_START], "steps": ["start", "start"]}
    c["start: a good answer"] = {"steps": ["start"]}
    c["start: a good answer, Control"] = {"mode": "control", "steps": ["start"]}
    c["start: the server fails"] = {"start": [FAILS], "steps": ["start"]}
    c["start: you say no"] = {"ask": "no", "start": [None], "steps": ["start"]}
    c["start: a page, 1 hour"] = {"ttl": 3600, "start": [None], "steps": ["start"]}
    c["start: a page, 4 hours"] = {"ttl": 14400, "start": [None], "steps": ["start"]}
    c["start: a page, 15 minutes, Full"] = {"ttl": 900, "mode": "full", "start": [None], "steps": ["start"]}
    # the same words come out of the buttons that start a session when there is none
    c["screen: no session, the start cannot be read"] = {"start": [None], "steps": ["screen"]}
    c["direct: no session, the start cannot be read"] = {"start": [None], "steps": ["direct:system_info"]}
    c["check the PC: the start cannot be read"] = {"start": [None], "steps": ["check"]}
    # a session the window already holds is not thrown away by a start that cannot be read
    c["master: a new session cannot be read, the old one stays"] = {"session": CONTROL, "start": [None], "steps": ["attach"]}
    c["master: a good session replaces the old one"] = {"session": CONTROL, "steps": ["attach"]}
    # ---- I3. end session
    for kind, value in KINDS + NOT_YES:
        c["end: " + kind] = {"session": LOOK, "end": [value], "steps": ["end"]}
    c["end: confirmed"] = {"session": LOOK, "steps": ["end"]}
    c["end: confirmed, it was already gone"] = {"session": LOOK, "end": [{"ok": True, "revoked": False}], "steps": ["end"]}
    c["end: the server fails"] = {"session": LOOK, "end": [FAILS], "steps": ["end"]}
    c["end: a Master session, a page"] = {"session": {"mode": "full", "master": True}, "end": [None], "steps": ["end"]}
    c["end: nothing to end"] = {"steps": ["end"]}
    c["end: the short session of the check, a page"] = {"end": [None], "steps": ["check"]}
    c["end: the short session of the check, confirmed"] = {"steps": ["check"]}
    c["detach: a Master session, a page"] = {"session": {"mode": "full", "master": True}, "end": [None], "steps": ["detach"]}
    # ---- I4. one action on the PC
    for kind, answer in INVOKE_KINDS + INVOKE_NOT_YES:
        c["screen: " + kind] = {"session": LOOK, "invoke": [answer], "steps": ["screen"]}
    c["screen: a good picture"] = {"session": LOOK, "steps": ["screen"]}
    c["screen: a page, then a good picture"] = {"session": LOOK, "invoke": [PAGE_ANSWER, {"body": {"ok": True, "result": {"base64": "AAAA", "mime": "image/jpeg"}}}], "steps": ["screen", "screen"]}
    c["screen: a web page with the status 502"] = {"session": LOOK, "invoke": [{"status": 502, "page": True}], "steps": ["screen"]}
    c["screen: the session ended on the server"] = {"session": LOOK, "invoke": [{"status": 401, "body": {"detail": "Remote session is invalid, expired, or revoked."}}], "steps": ["screen"]}
    c["screen: ok, and no picture"] = {"session": LOOK, "invoke": [{"body": {"ok": True, "result": {}}}], "steps": ["screen"]}
    for kind, answer in INVOKE_KINDS + INVOKE_NOT_YES:
        c["direct (only looks): " + kind] = {"session": LOOK, "invoke": [answer], "steps": ["direct:system_info"]}
        c["direct (changes things): " + kind] = {"session": CONTROL, "invoke": [answer], "steps": ["direct:write_file"]}
    c["direct (depends on its arguments): a page"] = {"session": LOOK, "invoke": [PAGE_ANSWER], "steps": ["direct:run_command"]}
    c["direct (critical): a page"] = {"session": FULL, "invoke": [PAGE_ANSWER], "steps": ["direct:power_off"]}
    c["direct (the level is not known, the policy is a page): a page"] = {"policy": [None], "session": CONTROL, "invoke": [PAGE_ANSWER], "steps": ["direct:write_file"]}
    c["direct (only looks): a good answer"] = {"session": LOOK, "steps": ["direct:system_info"]}
    c["direct (changes things): ok and no result"] = {"session": CONTROL, "invoke": [{"body": {"ok": True}}], "steps": ["direct:write_file"]}
    c["direct (changes things): the server fails"] = {"session": CONTROL, "invoke": [{"status": 503, "body": {"detail": "The PC is busy."}}], "steps": ["direct:write_file"]}
    c["direct (changes things): a page, then a good answer"] = {"session": CONTROL, "invoke": [PAGE_ANSWER, {"body": {"ok": True, "result": {"written": True}}}], "steps": ["direct:write_file", "direct:write_file"]}
    c["check the PC: system_info is a page"] = {"session": LOOK, "invokeBy": {"system_info": [PAGE_ANSWER]}, "steps": ["check"]}
    c["check the PC: the Master file is a page"] = {"session": LOOK, "invokeBy": {"read_text": [PAGE_ANSWER]}, "steps": ["check"]}
    c["check the PC: all good"] = {"session": LOOK, "steps": ["check"]}
    c["master: system_info is a page"] = {"session": CONTROL, "invokeBy": {"system_info": [PAGE_ANSWER]}, "steps": ["attach"]}
    return c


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


def last(ran, name):
    return ran[name]["steps"][-1]


def never(step, key, text):
    assert not any(text in said for said in step["said"][key]), (key, text, step["said"][key])


# ---------- every case: no computer message, no button that throws ----------
def test_no_case_ever_shows_a_computer_message_or_lets_a_button_throw(ran):
    for name, result in ran.items():
        for step in [result["opened"]] + result["steps"] + [result["end"]]:
            assert not step.get("threw"), (name, step["threw"])
            for key, lines in step["said"].items():
                for said in lines:
                    assert "Cannot read properties" not in said and "TypeError" not in said and "undefined" not in said, (name, key, said)
            for said in step["toasts"] + step["told"]:
                assert "Cannot read properties" not in said and "undefined" not in said, (name, said)


# ---------- I2. which PC is online ----------
@pytest.mark.parametrize("name", ["devices: " + k for k, _ in KINDS + NOT_A_LIST])
def test_a_list_of_PCs_that_cannot_be_read_does_not_say_that_no_PC_is_online(ran, name):
    assert ran[name]["opened"]["device"] == WHICH_PC
    never(ran[name]["opened"], "device", "No paired PC")
    assert ran[name]["opened"]["said"]["device"] == [WHICH_PC]               # said once, and nothing else was shown first


def test_a_list_that_can_be_read_says_what_it_said_before(ran):
    assert ran["devices: none online (an empty list)"]["opened"]["device"] == NONE_ONLINE
    assert ran["devices: one that is offline"]["opened"]["device"] == NONE_ONLINE
    assert ran["devices: one online"]["opened"]["device"] == "Sara's PC is online."
    assert ran["devices: the server fails"]["opened"]["device"] == "The server answered 503."


def test_something_odd_inside_a_list_that_can_be_read_is_skipped_and_is_not_a_computer_message(ran):
    # the server never sends it, but a null in the list gave "Cannot read properties of null (reading 'online')"
    assert ran["devices: a null in the list"]["opened"]["device"] == "Sara's PC is online."


def test_the_rescan_looks_again_and_says_the_truth(ran):
    assert last(ran, "devices: unreadable, then the rescan reads it")["device"] == "Sara's PC is online."
    assert last(ran, "devices: unreadable, then the rescan is unreadable too")["device"] == WHICH_PC


def test_start_with_no_PC_says_why(ran):
    step = last(ran, "start: the list of PCs cannot be read")
    assert step["hint"] == WHICH_PC                                           # not "No paired IRAS computer is online"
    never(step, "hint", "No paired")
    assert not any(c.startswith("POST /v1/remote/sessions") for c in step["calls"])      # nothing was asked of the server
    assert last(ran, "start: no PC is online")["hint"] == NONE_ONLINE_START   # the old sentence for an answer that can be read


# ---------- I. start session ----------
START_BAD = ["start: " + k for k, _ in KINDS + NOT_USABLE]


@pytest.mark.parametrize("name", START_BAD)
def test_a_start_that_cannot_be_read_says_so_and_keeps_nothing(ran, name):
    step = last(ran, name)
    assert step["hint"] == not_started("30 minutes")
    never(step, "hint", COMPUTER)
    assert step["session"] is None                                           # nothing was kept
    assert step["badge"] == "No session" and step["startHidden"] is False and step["endHidden"] is True
    assert not any("Session started" in t for t in step["told"])             # no "Session started. ..."
    assert not any(t.startswith("Started a") for t in step["logs"])          # no "Started a ... session" in Activity
    assert step["startDisabled"] is False                                    # the button is free again
    assert sum(c.startswith("POST /v1/remote/sessions") for c in step["calls"]) == 1


def test_a_start_that_cannot_be_read_twice_says_the_same_and_the_button_still_works(ran):
    step = last(ran, "start: a page, twice")
    assert step["hint"] == not_started("30 minutes") and step["session"] is None
    assert sum(c.startswith("POST /v1/remote/sessions") for c in step["calls"]) == 2


def test_a_good_start_after_one_that_cannot_be_read_clears_the_sentence(ran):
    step = last(ran, "start: a page, then a good answer")
    assert step["hint"] == "" and step["session"]["session_id"] == "s_new2"
    assert step["startHidden"] is True and step["endHidden"] is False


def test_the_sentence_names_the_time_the_session_would_have(ran):
    assert last(ran, "start: a page, 1 hour")["hint"] == not_started("1 hour")
    assert last(ran, "start: a page, 4 hours")["hint"] == not_started("4 hours")
    assert last(ran, "start: a page, 15 minutes, Full")["hint"] == not_started("15 minutes")


def test_a_start_that_can_be_read_says_what_it_said_before(ran):
    step = last(ran, "start: a good answer")
    assert step["hint"] == "" and step["session"]["mode"] == "read_only"
    assert re.fullmatch(r"Look only · \d+ min left", step["badge"]), step["badge"]
    assert step["told"] == ["Session started. Look only."] and step["logs"] == ["Started a Look only session"]
    assert step["startHidden"] is True and step["endHidden"] is False
    control = last(ran, "start: a good answer, Control")
    assert control["session"]["mode"] == "control" and control["told"] == ["Session started. Control."]
    assert last(ran, "start: the server fails")["hint"] == "The server answered 503." and last(ran, "start: the server fails")["session"] is None
    no = last(ran, "start: you say no")
    assert no["hint"] == "" and no["session"] is None and not any(c.startswith("POST /v1/remote/sessions") for c in no["calls"])


def test_the_buttons_that_start_a_session_for_you_say_the_same_words(ran):
    assert last(ran, "screen: no session, the start cannot be read")["screenInfo"] == not_started("30 minutes")
    assert last(ran, "direct: no session, the start cannot be read")["directOut"] == "Error: " + not_started("30 minutes")
    assert last(ran, "check the PC: the start cannot be read")["masterOut"] == "Master status error: " + not_started("5 minutes")
    for name in ("screen: no session, the start cannot be read", "direct: no session, the start cannot be read", "check the PC: the start cannot be read"):
        step = last(ran, name)
        assert step["session"] is None and not any(c.startswith("INVOKE") for c in step["calls"])      # nothing was sent to the PC


def test_a_session_the_window_already_holds_is_not_thrown_away_by_a_start_that_cannot_be_read(ran):
    step = last(ran, "master: a new session cannot be read, the old one stays")
    assert step["masterOut"] == "Master error: " + not_started("30 minutes")
    assert step["session"]["session_id"] == "s_old" and step["session"]["mode"] == "control"        # the old one is still held, so it can still be ended
    assert step["badge"].startswith("Control") and step["endHidden"] is False
    assert not any(c.startswith("DELETE") for c in step["calls"])             # and nothing was ended on the server
    good = last(ran, "master: a good session replaces the old one")
    assert good["session"]["session_id"] == "s_new1" and good["session"]["scopes"] == ["windows", "master"]
    assert "DELETE /v1/remote/sessions/s_old" in good["calls"]


# ---------- I3. end session ----------
END_BAD = ["end: " + k for k, _ in KINDS + NOT_YES]


@pytest.mark.parametrize("name", END_BAD)
def test_an_end_that_is_not_a_yes_says_it_cannot_tell(ran, name):
    step = last(ran, name)
    assert step["toasts"] == [NOT_ENDED]                                     # said once, and "Session ended." never
    assert step["session"] is None and step["badge"] == "No session"         # the window lets go first, as before
    assert step["told"] == [UNSURE_END_SAID]
    assert step["logs"] == ["Ended a Look only session, but the server did not confirm it"]


def test_an_end_that_the_server_confirms_says_what_it_said_before(ran):
    for name in ("end: confirmed", "end: confirmed, it was already gone"):
        step = last(ran, name)
        assert step["toasts"] == ["Session ended."] and step["told"] == ["Session ended."] and step["logs"] == ["Ended a Look only session"]
        assert step["session"] is None
    assert last(ran, "end: nothing to end")["toasts"] == []


def test_an_end_that_fails_says_what_it_said_before_and_is_not_called_confirmed(ran):
    step = last(ran, "end: the server fails")
    assert step["toasts"] == [COULD_NOT_CONFIRM] and step["session"] is None
    assert step["told"] == [UNSURE_END_SAID] and step["logs"] == ["Ended a Look only session, but the server did not confirm it"]


def test_a_master_session_that_cannot_be_confirmed_says_so_too(ran):
    for name in ("end: a Master session, a page", "detach: a Master session, a page"):
        step = last(ran, name)
        assert NOT_ENDED in step["toasts"] and "Session ended." not in step["toasts"]
        assert step["logs"] == ["Ended a Full session (Master), but the server did not confirm it"] and step["session"] is None


def test_the_short_session_of_the_check_says_when_it_cannot_confirm_the_end(ran):
    bad = last(ran, "end: the short session of the check, a page")
    assert bad["toasts"] == [NOT_ENDED] and bad["session"] is None            # the window does not keep it, and says so even though the check was quiet
    assert bad["badge"] == "No session" and bad["masterBadge"] == "PC: ON"    # and the check itself still worked
    good = last(ran, "end: the short session of the check, confirmed")
    assert good["toasts"] == [] and good["session"] is None                   # quiet, as before
    assert "DELETE /v1/remote/sessions/s_new1" in good["calls"]


# ---------- I4. one action on the PC ----------
SCREEN_BAD = ["screen: " + k for k, _ in INVOKE_KINDS + INVOKE_NOT_YES]


@pytest.mark.parametrize("name", SCREEN_BAD)
def test_a_picture_that_cannot_be_confirmed_says_so_and_shows_no_picture(ran, name):
    step = last(ran, name)
    assert step["screenInfo"] == WHAT
    never(step, "screen", "The PC sent no picture.")
    assert step["imgHidden"] is True and step["imgSrc"] == ""
    assert step["session"] is not None                                       # the session is still there: it was not told that it ended


def test_a_picture_that_can_be_read_says_what_it_said_before(ran):
    good = last(ran, "screen: a good picture")
    assert good["imgHidden"] is False and good["imgSrc"] == "data:image/jpeg;base64,AAAA"
    assert good["screenInfo"].startswith("Updated ") and "your screen is 1920×1080" in good["screenInfo"]
    again = last(ran, "screen: a page, then a good picture")
    assert again["imgHidden"] is False and again["screenInfo"].startswith("Updated ")
    assert last(ran, "screen: a web page with the status 502")["screenInfo"] == "The server answered 502."
    ended = last(ran, "screen: the session ended on the server")
    assert ended["screenInfo"] == "The session ended. Start a new one." and ended["session"] is None
    assert last(ran, "screen: ok, and no picture")["screenInfo"] == "The PC sent no picture."          # a real yes with nothing in it


DIRECT_LOOK = ["direct (only looks): " + k for k, _ in INVOKE_KINDS + INVOKE_NOT_YES]
DIRECT_CHANGE = ["direct (changes things): " + k for k, _ in INVOKE_KINDS + INVOKE_NOT_YES]


@pytest.mark.parametrize("name", DIRECT_LOOK)
def test_an_action_that_only_looks_and_cannot_be_confirmed_says_so(ran, name):
    step = last(ran, name)
    assert step["directOut"] == "Error: " + WHAT
    assert not any(t.startswith("Ran the PC action") for t in step["logs"])  # it did not write "Ran the PC action" in Activity
    never(step, "direct", "{}")                                              # and never printed an empty answer


@pytest.mark.parametrize("name", DIRECT_CHANGE)
def test_an_action_that_may_change_something_says_to_look_at_the_PC(ran, name):
    step = last(ran, name)
    assert step["directOut"] == "Error: " + WHAT + CAREFUL
    assert not any(t.startswith("Ran the PC action") for t in step["logs"])
    never(step, "direct", "{}")


def test_an_action_that_may_change_something_is_careful_when_the_level_is_not_known(ran):
    assert last(ran, "direct (depends on its arguments): a page")["directOut"] == "Error: " + WHAT + CAREFUL
    assert last(ran, "direct (critical): a page")["directOut"] == "Error: " + WHAT + CAREFUL
    assert last(ran, "direct (the level is not known, the policy is a page): a page")["directOut"] == "Error: " + WHAT + CAREFUL
    assert last(ran, "direct (critical): a page")["dialogs"][-1]["title"] == "Run a critical action?"     # it still asked first


def test_an_action_that_can_be_read_says_what_it_said_before(ran):
    good = last(ran, "direct (only looks): a good answer")
    assert json.loads(good["directOut"]) == {"user": "sara"} and good["logs"] == ["Ran the PC action system_info"]
    empty = last(ran, "direct (changes things): ok and no result")
    assert empty["directOut"] == "{}" and empty["logs"] == ["Ran the PC action write_file"]                   # a real yes with an empty result
    assert last(ran, "direct (changes things): the server fails")["directOut"] == "Error: The PC is busy."
    after = last(ran, "direct (changes things): a page, then a good answer")
    assert json.loads(after["directOut"]) == {"written": True} and after["logs"] == ["Ran the PC action write_file"]


def test_the_check_of_the_PC_says_when_the_PC_cannot_be_asked(ran):
    first = last(ran, "check the PC: system_info is a page")
    assert first["masterOut"] == "Master status error: " + WHAT
    second = last(ran, "check the PC: the Master file is a page")
    assert second["masterOut"].startswith("I could not read the PC's Master Control file. " + WHAT) and second["masterBadge"] == "Could not check"
    good = last(ran, "check the PC: all good")
    assert good["masterBadge"] == "PC: ON" and "Local owner elevation is active." in good["masterOut"]
    attach = last(ran, "master: system_info is a page")
    assert attach["masterOut"] == "Master error: " + WHAT                      # "Attach Master Session" runs the same check first
    assert attach["session"]["session_id"] == "s_old"                          # and the session it had is untouched
