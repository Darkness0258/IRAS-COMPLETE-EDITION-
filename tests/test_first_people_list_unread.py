"""Update 25, fix 2: when the very first list of people cannot be read, she says she cannot tell.

Before, an empty list looked the same as "she knows nobody". The real 36-people.js, 39-autoid.js, 60-agents.js and
78-rightnow.js run together under Node, with a pretend page and scripted server answers.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CC = Path(__file__).resolve().parents[1] / "clients" / "web" / "command-center"
JS = CC / "src" / "js"
NEEDS_NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
SAID = "The server answered, but not in a way I can read."

SARA = {"people": [{"person_id": "p1", "name": "Sara", "faces": 1, "voices": 0}]}
BAD = {"a web page": None, "a JSON list": [], "{}": {}, "an error": {"__error": "The server answered 503."}}

HARNESS = r'''
"use strict";
const fs = require("fs"), vm = require("vm");
const FILES = __FILES__, CASES = JSON.parse(fs.readFileSync(0, "utf8"));
const tick = () => new Promise((r) => setTimeout(r, 40));
const text = (h) => String(h).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

async function one(cfg) {
  const els = {}, handlers = {}, events = [];
  const $ = (s) => els[s] || (els[s] = { innerHTML: "", textContent: "", hidden: false, open: false, dataset: {}, setAttribute() {}, addEventListener() {}, classList: { toggle() {}, add() {}, remove() {} } });
  const bus = { on: (n, f) => (handlers[n] = handlers[n] || []).push(f), emit: (n, d) => { events.push(n); (handlers[n] || []).forEach((f) => f(d || {})); } };
  let people = cfg.first;
  const api = (path) => {
    if (path === "/v1/identity/people") return people && people.__error ? Promise.reject(new Error(people.__error)) : Promise.resolve(people);
    if (path === "/v1/v5/schedules") return Promise.resolve({ schedules: [{ job_id: "j1", name: "water", prompt: "[reminder:p1] water the plants", enabled: true, interval_seconds: 0 }] });
    if (path.startsWith("/v1/right-now")) return Promise.resolve({ calendar: { state: "none" }, reminders: { items: [] } });
    return Promise.resolve({ runs: [], schedules: [], goals: [], monitors: [], feeds: [], events: [], available: true });
  };
  const ctx = vm.createContext({
    console, Date, JSON, Math, Promise, URLSearchParams, Intl, setTimeout, clearTimeout, setInterval() {}, $, $$: () => [], bus,
    esc: (s) => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"),
    icon: () => "", toast() {}, fmtTime: () => "12:00", audit: { items: [], add() {} }, store: { sget: (k, d) => d, sset() {} },
    settings: { source: "live", server: "http://server", autoWho: true, rightNow: true },
    window: { AudioContext: function () {}, addEventListener() {} }, navigator: { userAgent: "Desktop", mediaDevices: { getUserMedia() {} } },
    document: { hidden: false, addEventListener() {} },
    IRAS: { api, live: { ok: true }, who: { current: () => null, forChat: () => undefined }, view: () => "home", openDialog() {}, closeDialog() {}, run() {} },
  });
  for (const f of FILES) vm.runInContext(fs.readFileSync(f, "utf8"), ctx, { filename: f });
  ctx.IRAS.initAutoId(); ctx.IRAS.initAgents(); ctx.IRAS.initRightNow();
  bus.emit("sync", { state: "synced" });
  bus.emit("view", { view: "agents" });
  const snap = async () => {
    await tick();
    const who = /is-who[\s\S]*?<\/li>/.exec($("#rnBody").innerHTML);
    return { who: who ? text(who[0].replace(/^is-who[^>]*>/, "")) : "", hint: ctx.IRAS.autoid.hint(), routines: text($("#routineList").innerHTML),
             choices: ctx.IRAS.people.options({ first: [["", "Everyone"]] }), unread: ctx.IRAS.people.unread(), events: events.filter((n) => /^people/.test(n)) };
  };
  const out = [await snap()];
  for (const next of cfg.then || []) { people = next; await ctx.IRAS.people.load(true); out.push(await snap()); }
  return out;
}
(async () => { const out = []; for (const c of CASES) out.push(await one(c)); process.stdout.write(JSON.stringify(out)); })();
'''


def run(cases):
    files = [str(JS / name) for name in ("36-people.js", "39-autoid.js", "60-agents.js", "78-rightnow.js")]
    script = HARNESS.replace("__FILES__", json.dumps(files))
    done = subprocess.run(["node", "-e", script], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8", timeout=60)  # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@NEEDS_NODE
@pytest.mark.parametrize("kind", list(BAD))
def test_no_first_list_is_not_nobody(kind):
    [[first, again, good]] = run([{"first": BAD[kind], "then": [BAD[kind], SARA]}])
    why = "error" if kind == "an error" else "unreadable"

    assert first["unread"] == why and first["events"] == ["peopleUnread"]
    assert first["who"] == "Who is here No one picked I cannot tell who she knows"
    said = SAID if why == "unreadable" else "I could not get the list of people."
    assert first["hint"] == "On. I cannot tell if she has learned a voice. " + said
    assert "For Someone (I cannot tell who)" in first["routines"] and "no longer knows" not in first["routines"]
    assert "disabled>I cannot tell who she knows</option>" in first["choices"]

    assert again["events"] == ["peopleUnread"]   # the same trouble is not news again

    # the list comes through: every screen says what is true
    assert good["unread"] == "" and good["events"] == ["peopleUnread", "people"]
    assert good["who"] == "Who is here No one picked Showing what is shared with everyone"
    assert good["hint"].startswith("On. Teach her a voice")   # she knows Sara, and has no voice of anybody
    assert "For Sara" in good["routines"]
    assert "cannot tell" not in good["choices"] and ">Sara</option>" in good["choices"]


@NEEDS_NODE
def test_a_list_that_is_really_empty_still_means_nobody():
    [[first, empty]] = run([{"first": None, "then": [{"people": []}]}])
    assert first["unread"] == "unreadable"
    assert empty["unread"] == "" and empty["events"] == ["peopleUnread", "people"]   # even an empty first list redraws the screens
    assert empty["who"] == "Who is here No one picked Tap to say who is here"
    assert empty["hint"].startswith("On. Teach her a voice")
    assert "For Someone she no longer knows" in empty["routines"]
    assert "cannot tell" not in empty["choices"]


@NEEDS_NODE
def test_a_later_bad_answer_keeps_what_was_read():
    [[first, later]] = run([{"first": SARA, "then": [None]}])
    assert first["unread"] == "" and later["unread"] == ""
    assert "For Sara" in later["routines"] and later["events"] == ["people"]
    assert later["who"] == "Who is here No one picked Showing what is shared with everyone"


def test_memory_and_the_who_window_use_it_too():
    memory = (JS / "70-memory.js").read_text(encoding="utf-8")
    assert 'IRAS.people.unread() ? "Someone (I cannot tell who)" : "Someone she no longer knows"' in memory
    assert 'bus.on("peopleUnread", namesChanged);' in memory
    assert "IRAS.people.use(r.people);" in (JS / "76-who.js").read_text(encoding="utf-8")
    assert 'bus.on("peopleUnread", autoWho);' in (JS / "80-settings.js").read_text(encoding="utf-8")


def test_the_real_browser_test_has_it():
    qa = (CC / "qa" / "browser-test.cjs").read_text(encoding="utf-8")
    assert "The people list: when the first list cannot be read, she says she cannot tell" in qa
