"""Update 25, fix 1: a watched website that is down must not stay "healthy".

The server tests run the real monitor and the real website checker, with a pretend site in place of the network.
The screen tests run the real 60-agents.js under Node with a pretend page.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import types
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from iras.v5.encrypted_sync import EncryptedSync
from iras.v5.runtime import V5Runtime

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "clients" / "web" / "command-center" / "src" / "js" / "60-agents.js"
NEEDS_NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")

NO_ANSWER = [httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ProxyError]


class PretendSite:
    """Stands in for httpx.get. mode is "up", an error code, or an exception class that the call raises."""

    def __init__(self):
        self.mode = "up"

    def __call__(self, url, **kwargs):
        if isinstance(self.mode, type):
            raise self.mode("pretend: it did not work")
        return httpx.Response(200 if self.mode == "up" else self.mode, request=httpx.Request("GET", url))


@pytest.fixture()
def site(monkeypatch):
    pretend = PretendSite()
    monkeypatch.setattr(httpx, "get", pretend)
    return pretend


@pytest.fixture()
def rt(tmp_path, monkeypatch):
    monkeypatch.setenv("IRAS_VAULT_MASTER_KEY", EncryptedSync.new_key())
    return V5Runtime(tmp_path)


def watch(rt, url="https://shop.example"):
    return rt.monitoring.add(name="shop", kind="website", config={"url": url})["monitor_id"]


def notices(rt):
    return [(n["title"], n["body"], n["severity"]) for n in rt.notifications.list()][::-1]


@pytest.mark.parametrize("no_answer", NO_ANSWER)
def test_a_site_that_gives_no_answer_is_not_healthy(rt, site, no_answer):
    mid = watch(rt)
    rt.monitoring.check(mid)
    assert rt.monitoring.get(mid)["last_healthy"] == 1

    site.mode = no_answer
    result = rt.monitoring.check(mid)   # before this update it raised, and "Check now" got a server error
    assert result["healthy"] is False and result["reachable"] is False and result["summary"] == "cannot be reached"

    row = rt.monitoring.get(mid)
    assert row["last_healthy"] == 0 and row["last_summary"] == "cannot be reached"
    assert no_answer.__name__ in row["last_error"]   # the reason is still kept for whoever needs it
    assert notices(rt)[-1] == ("Monitor error: shop", "The site cannot be reached.", "error")


def test_a_site_that_was_never_reached_is_not_shown_as_not_checked(rt, site):
    site.mode = httpx.ConnectError
    mid = watch(rt)
    rt.monitoring.check(mid)
    row = rt.monitoring.get(mid)
    assert row["last_healthy"] == 0 and row["last_summary"] == "cannot be reached"


def test_automatic_checks_record_it_too(rt, site):
    mid = watch(rt)
    rt.monitoring.check(mid)
    site.mode = httpx.ConnectError
    rt.monitoring.db.execute("UPDATE v5_monitors SET next_check=? WHERE monitor_id=?", ("2000-01-01T00:00:00+00:00", mid))
    [result] = rt.monitoring.check_due()
    assert result["healthy"] is False and result["reachable"] is False
    assert rt.monitoring.get(mid)["last_healthy"] == 0
    assert notices(rt)[-1][1] == "The site cannot be reached."


def test_when_it_comes_back_she_says_healthy(rt, site):
    mid = watch(rt)
    rt.monitoring.check(mid)
    site.mode = httpx.ConnectError
    rt.monitoring.check(mid)

    site.mode = "up"
    result = rt.monitoring.check(mid)
    row = rt.monitoring.get(mid)
    assert result["healthy"] is True and row["last_healthy"] == 1 and row["last_error"] == "" and row["failure_count"] == 0
    title, body, severity = notices(rt)[-1]
    assert (title, severity) == ("Monitor changed: shop", "info") and body.startswith("It is healthy now. HTTP 200 in ")

    # the phone app shows the title and body of this event
    sent = rt.monitoring.db.execute("SELECT payload_json FROM v5_mobile_events WHERE kind=?", ("monitor.changed",), fetch="all")
    last = json.loads(sent[-1]["payload_json"])
    assert last["title"] == "Monitor changed: shop" and last["body"].startswith("It is healthy now.")


def test_an_error_code_is_an_answer(rt, site):
    mid = watch(rt)
    rt.monitoring.check(mid)
    site.mode = 500
    result = rt.monitoring.check(mid)
    row = rt.monitoring.get(mid)
    assert result["healthy"] is False and result.get("reachable") is not False
    assert row["last_summary"] == "it answered with code 500" and row["last_error"] == ""
    assert notices(rt)[-1] == ("Monitor changed: shop", "it answered with code 500", "warning")


@pytest.mark.parametrize("url, mode, why", [
    ("http://shop.example", "up", "Proactive HTTP monitors require HTTPS."),
    ("https://shop.example", httpx.TooManyRedirects, "pretend: it did not work"),
])
def test_other_failed_checks_are_not_healthy_either(rt, site, url, mode, why):
    site.mode = mode
    mid = watch(rt, url)
    result = rt.monitoring.check(mid)
    row = rt.monitoring.get(mid)
    assert result["healthy"] is False and result["reachable"] is True
    assert row["last_healthy"] == 0 and row["last_summary"] == why
    assert notices(rt)[-1][1].endswith(why)


def test_a_monitor_that_is_not_there_still_raises(rt):
    with pytest.raises(KeyError):
        rt.monitoring.check("mon_nothing")


# ---------- the real "Check now" route ----------
@pytest.fixture()
def server(tmp_path, monkeypatch, rt):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    try:
        from iras import cloud_api
    except ImportError as exc:
        pytest.skip(f"the cloud server cannot load in this environment ({exc})")
    monkeypatch.setattr(cloud_api, "v5_runtime", rt)
    try:
        monkeypatch.setattr(cloud_api.settings, "api_token", "tok-for-test")
    except Exception:  # a frozen settings object
        monkeypatch.setattr(cloud_api, "settings", types.SimpleNamespace(api_token="tok-for-test"))
    client = TestClient(cloud_api.app, raise_server_exceptions=False)
    client.headers.update({"Authorization": "Bearer tok-for-test"})
    return client


def test_check_now_answers_instead_of_a_server_error(server, rt, site):
    mid = watch(rt)
    site.mode = httpx.ConnectError
    answer = server.post(f"/v1/v5/monitors/{mid}/check")
    assert answer.status_code == 200
    body = answer.json()
    assert body["monitor_id"] == mid and body["healthy"] is False and body["reachable"] is False
    [row] = server.get("/v1/v5/monitors").json()["monitors"]
    assert row["last_healthy"] == 0 and row["last_summary"] == "cannot be reached"


# ---------- the screen ----------
HARNESS = r'''
"use strict";
const fs = require("fs"), vm = require("vm");
const CODE = fs.readFileSync(__FILE__, "utf8");
const CASES = JSON.parse(fs.readFileSync(0, "utf8"));
const tick = () => new Promise((r) => setTimeout(r, 30));
const text = (h) => String(h).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

async function one(cfg) {
  const els = {}, handlers = {}, toasts = [];
  const on = (key, fn) => (handlers[key] = handlers[key] || []).push(fn);
  const $ = (s) => els[s] || (els[s] = { innerHTML: "", dataset: {}, open: false, addEventListener: (t, f) => on(s + ":" + t, f) });
  const api = (path, opts = {}) => {
    if ((opts.method || "GET") === "POST") return Promise.resolve(cfg.answer);
    if (path === "/v1/v5/monitors") return Promise.resolve({ monitors: cfg.monitors });
    return Promise.resolve({ runs: [], schedules: [], goals: [], feeds: [], events: [], available: true });
  };
  const ctx = vm.createContext({
    console, Date, JSON, Math, Promise, setTimeout, clearTimeout, setInterval() {}, $, $$: () => [],
    esc: (s) => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;"),
    icon: () => "", toast: (m, o) => toasts.push([m, o && o.icon]), fmtTime: () => "12:00", audit: { items: [] },
    bus: { on: (n, f) => on("bus:" + n, f), emit() {} }, document: { hidden: false }, window: {},
    IRAS: { api, people: { name: () => "", options: () => "", known: () => false, load: () => Promise.resolve([]) }, openDialog() {}, closeDialog() {}, run() {} },
  });
  vm.runInContext(CODE, ctx);
  ctx.IRAS.initAgents();
  handlers["bus:view"].forEach((f) => f({ view: "agents" }));   // the screen opens and reads its lists
  await tick();
  const list = text($("#monitorList").innerHTML);
  if (cfg.answer !== undefined) {
    const button = { dataset: { checkMon: "m1" } };
    button.closest = (q) => (q === "[data-check-mon]" ? button : null);
    await handlers["#monitorList:click"][0]({ target: button });
    await tick();
  }
  return { list, toasts };
}
(async () => { const out = []; for (const c of CASES) out.push(await one(c)); process.stdout.write(JSON.stringify(out)); })();
'''


def screen(cases):
    script = HARNESS.replace("__FILE__", json.dumps(str(AGENTS)))
    done = subprocess.run(["node", "-e", script], input=json.dumps(cases), capture_output=True, text=True, encoding="utf-8", timeout=60)  # utf-8: no wrong characters on Windows
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def row(**fields):
    return {"monitor_id": "m1", "name": "shop", "kind": "website", "enabled": True, **fields}


@NEEDS_NODE
def test_what_the_list_says():
    cases = [
        (row(last_healthy=None), "not checked yet"),
        (row(last_healthy=1, last_error=""), "healthy"),
        (row(last_healthy=0, last_summary="cannot be reached", last_error="Unreachable: ConnectError: no"), "problem: cannot be reached"),
        (row(last_healthy=0, last_summary="it answered with code 500", last_error=""), "problem: it answered with code 500"),
        # rows saved before this update: the old server kept "healthy" next to the error
        (row(last_healthy=1, last_summary="HTTP 200 in 9ms", last_error="ConnectError: no"), "problem: ConnectError: no"),
        (row(last_healthy=None, last_error="ConnectError: no"), "problem: ConnectError: no"),
        (row(last_healthy=0, last_summary="", last_error=""), "problem: no answer"),
    ]
    out = screen([{"monitors": [r]} for r, _ in cases])
    for (_, says), got in zip(cases, out):
        assert got["list"] == f"shop website, {says}"


@NEEDS_NODE
def test_what_check_now_says():
    well = row(last_healthy=1, last_error="")
    down = row(last_healthy=0, last_summary="cannot be reached", last_error="Unreachable: ConnectError: no")
    up = {"monitor_id": "m1", "healthy": True}
    cases = [
        (well, up, "Checked.", "check"),
        (down, up, "Checked. It is healthy now.", "check"),
        (well, {"monitor_id": "m1", "healthy": False, "reachable": False, "summary": "cannot be reached"},
         "Checked. The site cannot be reached.", "shield-alert"),
        (well, {"monitor_id": "m1", "healthy": False, "summary": "it answered with code 500"},
         "Checked. Problem: it answered with code 500", "shield-alert"),
        (well, {"monitor_id": "m1", "healthy": False, "reachable": True, "summary": "Proactive HTTP monitors require HTTPS."},
         "Checked. Problem: Proactive HTTP monitors require HTTPS.", "shield-alert"),
        (well, {"monitor_id": "m1", "healthy": False}, "Checked. Problem: no answer", "shield-alert"),
    ]
    out = screen([{"monitors": [r], "answer": a} for r, a, _, _ in cases])
    for (_, _, says, mark), got in zip(cases, out):
        assert got["toasts"] == [[says, mark]]


def test_the_built_page_and_the_browser_test_have_it():
    page = (ROOT / "clients" / "web" / "index.html").read_text(encoding="utf-8")
    assert "Checked. The site cannot be reached." in page
    qa = (ROOT / "clients" / "web" / "command-center" / "qa" / "browser-test.cjs").read_text(encoding="utf-8")
    assert "Agents screen: a website that cannot be reached, answers with an error, and comes back" in qa
