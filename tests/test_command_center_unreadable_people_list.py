"""The shared list of people: an answer that cannot be read must not make her forget the names (update 23).

36-people.js keeps the names for every screen. A web page (IRAS.api gives back null for it), a JSON list or {} was read as
"there are no people": the names were gone, so the voice check said "Teach her a voice on the Identity screen first" and the other
screens had nobody to show. The Identity screen did the same with {}: it handed in an empty list and said she knows nobody.

Now only an answer that really holds a list of people changes the names. Anything else is treated like an error: what she had
is kept, and the next load asks again. A list that was read and is empty still empties (that is true).

These run the REAL 36-people.js and 75-identity.js together under Node with a pretend page and a pretend server.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CC = ROOT / "clients" / "web" / "command-center"
PEOPLE_FILE = CC / "src" / "js" / "36-people.js"
IDENTITY_FILE = CC / "src" / "js" / "75-identity.js"
PAGE = (ROOT / "clients" / "web" / "index.html").read_text(encoding="utf-8")

NOBODY = "She does not know anyone yet. Teach her a face or a voice above."
SAID = "The server answered, but not in a way I can read."
SARA = {"person_id": "per_sara", "name": "Sara", "faces": 1, "voices": 2}
ALI = {"person_id": "per_ali", "name": "Ali", "faces": 1, "voices": 0}
GOOD = {"people": [SARA, ALI]}
# null is what IRAS.api gives back for "OK, but a page that is not JSON"
BAD = {
    "a web page": None, "a list": [], "a list that holds people": [SARA], "an empty object": {},
    "people is null": {"people": None}, "people is an object": {"people": {}}, "people is text": {"people": "Sara"},
    "a string": "ok", "a number": 7, "true": True,
}
FAILS = {"__error": "The server answered 503."}

HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const PEOPLE = fs.readFileSync(__PEOPLE__, "utf8"), IDENTITY = fs.readFileSync(__IDENTITY__, "utf8");
const CASES = __CASES__;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function run(cfg) {
  const els = {}, events = [], listeners = {}, calls = [];
  const $ = (s) => els[s] || (els[s] = { textContent: "", innerHTML: "", value: "", disabled: false, hidden: false, on: {},
    addEventListener(n, f) { this.on[n] = f; }, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, querySelector: () => null });
  let n = 0;
  const reply = (v) => (v && typeof v === "object" && v.__error !== undefined ? Promise.reject(new Error(v.__error)) : Promise.resolve(v));
  const api = (path) => {
    calls.push(path);
    if (path === "/v1/identity/people") { const i = n++; return reply(cfg.answers[Math.min(i, cfg.answers.length - 1)]); }
    if (path === "/v1/identity/status") return reply({ available: true, models_ready: true, voice: { available: true, models_ready: true } });
    if (path === "/v1/personality/people") return reply({ people: [], shared: { words: [] } });
    return reply({ nothing: true });
  };
  const ctx = {
    $, esc: (s) => String(s), icon: () => "", clamp: (v, a, b) => Math.min(b, Math.max(a, v)), toast() {},
    bus: { on: (name, fn) => { listeners[name] = fn; }, emit: (name, d) => { if (name === "people") events.push(d.count); } },
    IRAS: { api, who: { current: () => null, clear() {} } },
    window: { confirm: () => true }, document: {}, navigator: {}, console, setTimeout, clearTimeout, setInterval, clearInterval, Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(PEOPLE, ctx, { filename: "36-people.js" });
  const people = ctx.IRAS.people;
  const snap = () => ({ names: people.all().map((p) => p.name), voices: people.voices("per_sara"), known: people.known("per_sara"),
    events: events.slice(), asked: calls.filter((c) => c === "/v1/identity/people").length,
    own: $("#ownHint").textContent, face: $("#faceHint").textContent });
  const out = [];
  if (cfg.screen) {
    vm.runInContext(IDENTITY, ctx, { filename: "75-identity.js" });
    ctx.IRAS.initIdentity();
    for (let i = 0; i < cfg.times; i++) { listeners.view({ view: "identity" }); await wait(30); out.push(snap()); }
  } else {
    for (const step of cfg.steps) { await people.load(step === "force"); out.push(snap()); }
  }
  return out;
}

(async () => {
  const results = [];
  for (const cfg of CASES) results.push(await run(cfg));
  console.log(JSON.stringify(results));
})().catch((e) => { console.error((e && e.stack) || e); process.exit(1); });
"""


def all_cases() -> dict:
    cases = {}
    for kind, value in list(BAD.items()) + [("an error", FAILS)]:
        cases["kept: " + kind] = {"answers": [GOOD, value], "steps": ["load", "force"]}
        cases["first: " + kind] = {"answers": [value, GOOD], "steps": ["load", "load"]}
    for kind, value in BAD.items():
        cases["screen: " + kind] = {"screen": True, "answers": [GOOD, value], "times": 2}
    cases["read: empty list"] = {"answers": [GOOD, {"people": []}], "steps": ["load", "force"]}
    cases["read: new list"] = {"answers": [GOOD, {"people": [ALI]}], "steps": ["load", "force"]}
    cases["read: not asked twice in 30 seconds"] = {"answers": [GOOD], "steps": ["load", "load"]}
    cases["screen: empty list"] = {"screen": True, "answers": [{"people": []}], "times": 1}
    return cases


@pytest.fixture(scope="module")
def ran():
    if shutil.which("node") is None:
        pytest.skip("Node is not installed here; the real browser test covers the same behaviour")
    cases = all_cases()
    js = (HARNESS.replace("__PEOPLE__", json.dumps(str(PEOPLE_FILE))).replace("__IDENTITY__", json.dumps(str(IDENTITY_FILE)))
          .replace("__CASES__", json.dumps(list(cases.values()))))
    done = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return dict(zip(cases, json.loads(done.stdout)))


@pytest.mark.parametrize("kind", [*BAD, "an error"])
def test_the_names_are_kept(ran, kind):
    good, after = ran["kept: " + kind]
    assert good["names"] == ["Sara", "Ali"] and good["voices"] == 2
    assert after["asked"] == 2
    assert after["names"] == ["Sara", "Ali"] and after["voices"] == 2 and after["known"]
    assert after["events"] == [2]                      # no screen was told that the list changed


@pytest.mark.parametrize("kind", [*BAD, "an error"])
def test_a_first_answer_that_cannot_be_read_is_asked_again(ran, kind):
    first, second = ran["first: " + kind]
    assert first["names"] == [] and first["events"] == []
    assert second["asked"] == 2 and second["names"] == ["Sara", "Ali"]      # not held for 30 seconds as "nobody"


@pytest.mark.parametrize("kind", list(BAD))
def test_the_identity_screen_keeps_the_names_and_says_it_cannot_tell(ran, kind):
    good, after = ran["screen: " + kind]
    assert good["names"] == ["Sara", "Ali"]
    assert after["names"] == ["Sara", "Ali"] and after["events"] == [2]
    assert after["own"] == SAID and after["face"] == SAID
    assert NOBODY not in after["own"]


def test_an_answer_that_can_be_read_is_used_as_before(ran):
    assert ran["read: empty list"][1]["names"] == [] and ran["read: empty list"][1]["events"] == [2, 0]
    assert ran["read: new list"][1]["names"] == ["Ali"]
    assert ran["read: not asked twice in 30 seconds"][1]["asked"] == 1
    assert ran["screen: empty list"][0]["own"] == NOBODY


def test_the_built_page_has_the_new_rules():
    assert "if (!Array.isArray(rows)) return list;" in PAGE
    assert "if (!Array.isArray(p.people)) throw UNREAD;" in PAGE
