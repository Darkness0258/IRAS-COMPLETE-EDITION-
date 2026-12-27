#!/usr/bin/env node
"use strict";
/* ==========================================================================
   Browser test: each person's own memory, calendar and reminders, how she talks to each person, forgetting a person completely, and cleaning up what people forgotten before left behind, and the PC screen when the server answers pages that are not JSON, and the voice check and the Who window with the same pages, and the lists and the runs on the Agents screen with the same pages.

   It opens the real page in a real Chrome (puppeteer-core with @sparticuz/chromium),
   against the test server in qa/test_server.py, and checks the Memory, Identity and
   Agents screens, the private reminder notices, phone widths (360 to 412 px),
   accessibility (axe-core) and a fake microphone file. The "Voice check" sections test the new voice check
   while she listens: a fake speech recognizer, Chrome's fake microphone and a scripted server answer, so every
   case can be tried (a clear match, another person, "nobody I know", a slow server, Stop, guest mode, a microphone
   that gives no sound or cannot be shared, the Android app, a phone's browser). Try only those: QA_ONLY="voice check".

   1. Tools, in a folder OUTSIDE the project (so the page tests never read them):
        mkdir ~/iras-qa-tools && cd ~/iras-qa-tools
        npm init -y && npm i puppeteer-core @sparticuz/chromium axe-core
   2. Test server (writes a new token to the file; never prints it):
        python clients/web/command-center/qa/test_server.py --port 8765 --token-file /tmp/iras-qa-token
   3. The test:
        QA_NODE_DIR=~/iras-qa-tools IRAS_TOKEN_FILE=/tmp/iras-qa-token \
          node clients/web/command-center/qa/browser-test.cjs

   It creates people, memories, reminders and a calendar named "QA ..." and deletes them at
   the end. It only runs against a server on this computer (127.0.0.1 or localhost).
   Screenshots go to QA_SHOTS (default: the temp folder). The exit code is 1 if a check fails.
   ========================================================================== */

const fs = require("fs");
const os = require("os");
const path = require("path");
const { createRequire } = require("module");

const BASE = (process.env.IRAS_URL || "http://127.0.0.1:8765").replace(/\/+$/, "");
const TOKEN = process.env.IRAS_TOKEN || (process.env.IRAS_TOKEN_FILE ? fs.readFileSync(process.env.IRAS_TOKEN_FILE, "utf8").trim() : "");
if (!TOKEN) { console.error("Give the access token with IRAS_TOKEN_FILE (a file) or IRAS_TOKEN."); process.exit(2); }
if (!/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(BASE) && process.env.QA_ALLOW_REMOTE !== "1") {
  console.error("This test writes data, so it only runs against a server on this computer. Start qa/test_server.py.");
  process.exit(2);
}

const SHOTS = process.env.QA_SHOTS || path.join(os.tmpdir(), "iras-qa-shots");
fs.mkdirSync(SHOTS, { recursive: true });
const MIC = path.join(os.tmpdir(), "iras-qa-fake-mic.wav");

const nodeRequire = createRequire(path.join(process.env.QA_NODE_DIR || __dirname, "noop.js"));
const puppeteer = nodeRequire("puppeteer-core");
const chromiumModule = nodeRequire("@sparticuz/chromium");
const chromium = chromiumModule.default || chromiumModule;
const AXE_SOURCE = fs.readFileSync(nodeRequire.resolve("axe-core/axe.min.js"), "utf8");

/* ---------- a tiny test kit ---------- */
const results = [];
const pageProblems = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log((ok ? "PASS " : "FAIL ") + name + (!ok && detail !== undefined ? "   [" + String(detail).slice(0, 300) + "]" : ""));
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 8000, step = 100) {
  const t = Date.now();
  for (;;) {
    try { const v = await fn(); if (v) return v; } catch (e) { /* try again */ }
    if (Date.now() - t > ms) return false;
    await sleep(step);
  }
}
const ONLY = (process.env.QA_ONLY || "").toLowerCase().split(",").map((x) => x.trim()).filter(Boolean);   // for example QA_ONLY=private,phone
let lastPage = null;
async function section(name, fn) {
  if (ONLY.length && !ONLY.some((o) => name.toLowerCase().includes(o))) return;
  console.log("\n== " + name + " ==");
  try { await fn(); } catch (e) {
    check(name + ": the test itself stopped", false, (e && e.message || e).toString().split("\n")[0]);
    if (lastPage) {
      try { await lastPage.screenshot({ path: path.join(SHOTS, "stopped-" + name.replace(/\W+/g, "-") + ".png") }); } catch (x) { /* ignore */ }
      try { console.log("     page then: " + JSON.stringify(await lastPage.evaluate(() => ({ view: IRAS.view(), openDialogs: Array.from(document.querySelectorAll("dialog[open]")).map((d) => d.id), scrollY: Math.round(scrollY), width: innerWidth }))) + "  problems: " + JSON.stringify(pageProblems.slice(-4))); } catch (x) { /* the page is gone */ }
    }
  }
}

/* ---------- the server, through its own API ---------- */
async function api(method, p, body) {
  const r = await fetch(BASE + p, { method, headers: { Authorization: "Bearer " + TOKEN, "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await r.text();
  let data = null;
  try { data = JSON.parse(text); } catch (e) { /* not json */ }
  if (!r.ok) throw new Error(method + " " + p + " gave " + r.status + " " + String((data && data.detail) || text).slice(0, 120));
  return data;
}
const made = { people: [] };
async function makePerson(name) { const r = await api("POST", "/v1/identity/people", { name }); made.people.push(r.person.person_id); return r.person; }
const makeMemory = (text, namespace) => api("POST", "/v1/v5/memory", { text, namespace, kind: "note", source: "qa" });
async function mems(ns) { return (await api("GET", "/v1/v5/memory/search?limit=200&q=" + (ns ? "&namespace=" + encodeURIComponent(ns) : ""))).memories || []; }
const texts = (list) => list.map((m) => String(m.text));
async function jobs() { return (await api("GET", "/v1/v5/schedules")).schedules || []; }
async function feeds() { return (await api("GET", "/v1/calendar/status")).feeds || []; }

async function cleanup() {
  const tries = [
    async () => { for (const m of await mems("")) if (/^QA/.test(String(m.text))) await api("DELETE", "/v1/v5/memory/" + encodeURIComponent(m.memory_id)); },
    async () => { for (const j of await jobs()) if (/QA/.test(j.name + " " + j.prompt)) await api("DELETE", "/v1/v5/schedules/" + encodeURIComponent(j.job_id)); },
    async () => { for (const f of await feeds()) if (/^QA/.test(f.name)) await api("DELETE", "/v1/calendar/feeds/" + encodeURIComponent(f.feed_id)); },
    async () => { for (const id of made.people) await api("DELETE", "/v1/identity/people/" + encodeURIComponent(id)); },
  ];
  for (const t of tries) { try { await t(); } catch (e) { /* best effort */ } }
}

/* ---------- a fake microphone: 12 seconds of a voice-like sound ---------- */
function makeMicFile(file) {
  const rate = 16000, n = rate * 12, buf = Buffer.alloc(44 + n * 2);
  buf.write("RIFF", 0); buf.writeUInt32LE(36 + n * 2, 4); buf.write("WAVE", 8); buf.write("fmt ", 12);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(1, 22); buf.writeUInt32LE(rate, 24);
  buf.writeUInt32LE(rate * 2, 28); buf.writeUInt16LE(2, 32); buf.writeUInt16LE(16, 34); buf.write("data", 36); buf.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) {
    const t = i / rate, f0 = 120 + 25 * Math.sin(2 * Math.PI * 0.7 * t), ph = 2 * Math.PI * f0 * t;
    const env = 0.55 + 0.45 * Math.sin(2 * Math.PI * 3 * t);
    const s = env * (0.5 * Math.sin(ph) + 0.25 * Math.sin(2 * ph) + 0.15 * Math.sin(3 * ph) + 0.1 * Math.sin(5.1 * ph));
    buf.writeInt16LE(Math.round(s * 0.6 * 32767), 44 + i * 2);
  }
  fs.writeFileSync(file, buf);
}

/* ---------- the page ---------- */
const DESKTOP = { width: 1280, height: 900 };
const PHONES = [{ width: 360, height: 740 }, { width: 390, height: 844 }, { width: 412, height: 915 }];

async function openPage(browser, size, theme = "light", who = null, fakeNotices = false, before = []) {
  const ctx = await browser.createBrowserContext();
  try { await ctx.overridePermissions(BASE, ["microphone", "camera"]); } catch (e) { /* the fake-device flags cover it */ }
  const page = await ctx.newPage();
  lastPage = page;
  const phone = size.width < 600;
  await page.setViewport({ width: size.width, height: size.height, deviceScaleFactor: 1, isMobile: phone, hasTouch: phone });
  let fake = null;   // with fakeNotices, the page is given the list in fake.list instead of the server's
  if (fakeNotices) {
    fake = { list: [] };
    await page.setRequestInterception(true);
    page.on("request", (r) => {
      if (r.method() === "GET" && new URL(r.url()).pathname === "/v1/v5/notifications") r.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ notifications: fake.list }) });
      else r.continue();
    });
  }
  page.on("pageerror", (e) => pageProblems.push("page error: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") pageProblems.push("console: " + m.text()); });
  page.on("response", (r) => { if (r.status() >= 400) pageProblems.push("HTTP " + r.status() + " " + r.request().method() + " " + new URL(r.url()).pathname); });
  await page.evaluateOnNewDocument((base, token, th, who) => {
    try {
      localStorage.setItem("iras-cc-settings", JSON.stringify({ theme: th, skin: "cobalt", perf: "lite", motion: "reduce", source: "live", server: base, realMic: true, speakReplies: false }));
      sessionStorage.setItem("iras-api-token", token);
      if (who) sessionStorage.setItem("iras-who", JSON.stringify({ kind: "person", person_id: who.person_id, name: who.name, via: "chosen", at: Date.now() }));
    } catch (e) { /* ignore */ }
    // Nothing is really spoken: from the first moment, what she would say is only written down.
    window.__spoken = [];
    window.IRAS = window.IRAS || {};
    let real = null;
    Object.defineProperty(window.IRAS, "voice", {
      configurable: true, enumerable: true,
      get() { return real; },
      set(v) { real = v; try { Object.defineProperty(v, "speak", { configurable: true, enumerable: true, get() { return (t) => { window.__spoken.push(String(t)); }; }, set() { /* keep ours */ } }); } catch (e) { /* ignore */ } },
    });
    // Every message box that appears is written down too, from the first moment.
    window.__toasts = [];
    // (The page keeps at most 3 boxes and removes older ones at once, so the box is read from the record, not from the page.)
    new MutationObserver((list) => list.forEach((m) => {
      if (!m.target || m.target.id !== "toasts") return;
      m.addedNodes.forEach((n) => { if (n.nodeType === 1) { const t = (n.textContent || "").trim(); if (t) window.__toasts.push(t); } });
    })).observe(document, { childList: true, subtree: true });
  }, BASE, TOKEN, theme, who ? { person_id: who.person_id, name: who.name } : null);
  for (const fn of [].concat(before)) await page.evaluateOnNewDocument(fn);   // for example a fake speech recognizer (see fakeSpeech)
  await page.goto(BASE + "/", { waitUntil: "load" });
  const live = await until(() => page.evaluate(() => typeof IRAS !== "undefined" && IRAS.live && IRAS.live.ok === true), 20000);
  if (!live) throw new Error("the page never reached the test server");
  return { page, ctx, fake };
}
async function go(page, view) {
  await page.bringToFront();
  await page.evaluate((v) => IRAS.go(v), view);
  await until(() => page.evaluate((v) => IRAS.view() === v, view));
  await sleep(250);
}
const setWho = (page, p) => page.evaluate((x) => IRAS.who.set(x, "chosen"), { person_id: p.person_id, name: p.name });
const guestOn = (page) => page.evaluate(() => IRAS.who.guest());
const nobody = (page) => page.evaluate(() => IRAS.who.clear());
const toasts = (page) => page.evaluate(() => window.__toasts.slice());
const spoken = (page) => page.evaluate(() => window.__spoken.slice());
function nextDialog(page, accept) {
  return new Promise((resolve) => page.once("dialog", async (d) => { const m = d.message(); await (accept ? d.accept() : d.dismiss()); resolve(m); }));
}
/* Press a button on a phone: bring it to the middle, wait until the page stops moving under it, then press. */
async function tap(page, sel) {
  await until(() => page.evaluate(() => document.querySelectorAll("#toasts > *").length === 0), 15000, 300);   // message boxes can cover a button on a small screen
  const place = () => page.$eval(sel, (e) => { e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return Math.round(r.top) + "," + Math.round(r.left); });
  let last = await place();
  for (let i = 0; i < 25; i++) {
    await sleep(250);
    const now = await place();
    if (now === last) break;
    last = now;
  }
  await page.click(sel);
}
async function shot(page, name) { try { await page.screenshot({ path: path.join(SHOTS, name + ".png") }); } catch (e) { /* not important */ } }
const valueOf = (page, sel) => page.$eval(sel, (e) => e.value);
const innerText = (page, sel) => page.$eval(sel, (e) => e.innerText.replace(/\s+/g, " ").trim());
const options = (page, sel) => page.$$eval(sel + " option", (os) => os.map((o) => ({ value: o.value, label: o.textContent.trim() })));
const rows = (page) => page.$$eval("#memList .mem-item", (els) => els.map((e) => ({ text: e.innerText.replace(/\s+/g, " ").trim(), owner: ((e.querySelector(".badge.owner") || {}).textContent || "").trim() })));

async function axeRun(page, label, expect = []) {
  await page.evaluate(AXE_SOURCE);
  const found = await page.evaluate(async () => {
    const r = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }, resultTypes: ["violations"] });
    return r.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.slice(0, 3).map((n) => n.target.join(" ")) }));
  });
  const bad = found.filter((v) => !expect.includes(v.id));
  check("accessibility (axe): " + label, bad.length === 0, bad.map((v) => v.id + " [" + v.impact + "] " + v.nodes.join(" | ")).join("; "));
  return found;
}
const noSideways = (page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const insideScreen = (page, sel) => page.$eval(sel, (e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1 && r.top >= 0 && r.bottom <= window.innerHeight + 1; });

/* ---------- the voice check while she listens: a fake speech recognizer, a watched microphone, a server we can script ---------- */
function fakeSpeech() {   // runs inside the page, before it loads: nothing is really listened to, the test says what she "heard"
  window.__sr = { starts: 0, stops: 0, last: null };
  class FakeSpeech {
    constructor() { window.__sr.last = this; this.on = false; }
    start() { window.__sr.starts++; this.on = true; setTimeout(() => this.onstart && this.onstart(), 20); }
    stop() { window.__sr.stops++; this.finish(); }
    abort() { this.finish(); }
    finish() { if (!this.on) return; this.on = false; setTimeout(() => this.onend && this.onend(), 20); }
    say(text) { const r = [{ transcript: text }]; r.isFinal = true; this.onresult && this.onresult({ resultIndex: 0, results: [r] }); }
  }
  window.SpeechRecognition = FakeSpeech;
}
function watchedMic() {   // runs inside the page: every microphone stream is written down, and the test can make it silent or busy
  window.__streams = []; window.__mic = "real"; window.__gum = 0;
  const md = navigator.mediaDevices, real = md.getUserMedia.bind(md);
  md.getUserMedia = async (c) => {
    window.__gum++;
    if (window.__mic === "busy") throw new DOMException("The microphone is in use.", "NotReadableError");
    if (window.__mic === "silent") { const dest = new AudioContext().createMediaStreamDestination(); window.__streams.push(dest.stream); return dest.stream; }
    const s = await real(c); window.__streams.push(s); return s;
  };
}
function androidApp() {   // runs inside the page: it looks like the Android app, which listens with the phone's own speech recognizer
  window.IRASNative = { canListen: () => true, listen() {}, stop() {}, reload() {}, openClassic() {} };
}
function phoneBrowser() {   // runs inside the page: a phone's browser says so in its name
  Object.defineProperty(navigator, "userAgent", { get: () => "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36" });
}

function parseWav(url) {   // what the server would receive: a 16-bit mono WAV in a data URL
  const m = /^data:audio\/wav;base64,(.+)$/.exec(url || "");
  if (!m) return null;
  const b = Buffer.from(m[1], "base64");
  if (b.length < 45 || b.toString("ascii", 0, 4) !== "RIFF" || b.toString("ascii", 8, 12) !== "WAVE") return null;
  const ch = b.readUInt16LE(22), rate = b.readUInt32LE(24), bits = b.readUInt16LE(34), bytes = b.readUInt32LE(40);
  let peak = 0;
  for (let i = 44; i + 1 < b.length; i += 2) peak = Math.max(peak, Math.abs(b.readInt16LE(i)) / 32768);
  return { ch, rate, bits, seconds: bytes / (rate * ch * (bits / 8)), peak, bytes: b.length };
}

/* An answer of "OK" that is a web page, not JSON (a sleeping server, a wrong address). */
const A_WEB_PAGE = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><head><title>Please wait</title></head><body><h1>Your service is waking up</h1></body></html>" };

/* Watches the voice-check call and the chat call of one page, and answers them from a script.
   The list of people comes from the test (with how many voices each has). Everything else goes to the real server.
   plan.verify holds the answers of the voice check: { body, delay }, or { page: true } for a web page that is not JSON.
   now.people says what the list of people is: "list" (the real list), "empty" ({ people: [] }), "array" (a bare JSON list of people),
   "object" ({}) or "page" (a web page that is not JSON). */
async function watchVoice(page, people) {
  const seen = { verify: [], chat: [] };
  const plan = { verify: [] };   // answers, used one by one: { body, delay }, or { page: true }
  const now = { people: "list" };
  await page.setRequestInterception(true);
  page.on("request", async (r) => {
    const p = new URL(r.url()).pathname;
    if (r.method() === "GET" && p === "/v1/identity/people") {
      if (now.people === "page") return r.respond(A_WEB_PAGE);
      const body = now.people === "array" ? people : now.people === "object" ? {} : now.people === "empty" ? { people: [] } : { people };
      return r.respond({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    }
    if (r.method() === "POST" && p === "/v1/identity/voice/verify") {
      const body = JSON.parse(r.postData() || "{}");
      body._auth = /^Bearer .+/.test(String(r.headers().authorization || ""));
      seen.verify.push(body);
      const next = plan.verify.shift() || { body: { heard: false, match: null, closest: null, speech: 0, seconds: 0, verdict: "unheard", message: "no answer planned" } };
      if (next.delay) await sleep(next.delay);
      if (next.page) return r.respond(A_WEB_PAGE);
      return r.respond({ status: 200, contentType: "application/json", body: JSON.stringify(next.body) });
    }
    if (r.method() === "POST" && p === "/v1/chat/stream") {
      seen.chat.push(JSON.parse(r.postData() || "{}"));
      return r.respond({ status: 200, contentType: "text/event-stream", body: "event: start\ndata: {\"thread_id\":\"qa\"}\n\nevent: done\ndata: {}\n\n" });   // a reply with no words: there is nothing to read out loud
    }
    return r.continue();
  });
  await until(() => page.evaluate(() => IRAS.live.ok === true), 10000);   // she does nothing until the server is connected
  /* The page may already be loading the real list (then a new load is handed that same answer), so ask until it holds ours. */
  const voices = people.reduce((n, x) => n + x.voices, 0);
  const got = await until(async () => {
    await page.evaluate(() => IRAS.people.load(true));
    return page.evaluate((n, count) => IRAS.people.all().length === count && IRAS.people.all().reduce((a, x) => a + x.voices, 0) === n, voices, people.length);
  }, 10000, 150);
  if (!got) throw new Error("the page never received the scripted list of people");
  return { seen, plan, now };
}

/* Watches the six answers that fill the Agents screen (the runs, the routines, the goals, the sites she watches, and the two calendar answers)
   and answers them from a script. Everything else goes to the real server.
   now.mode says what they get: "real" (the real server), "scripted" (good answers made by this test), "page" (a web page that is not JSON),
   "array" (a bare JSON list that even holds the items), "object" ({}), "empty" (answers that can be read, and hold nothing) or "error" (a 503).
   now.only gives one address a mode of its own, for example { "/v1/v5/schedules": "page" }. kit.asked lists the addresses she asked, in order. */
const AGENT_KEYS = { "/v1/orchestration/runs": "runs", "/v1/v5/schedules": "schedules", "/v1/v5/goals": "goals", "/v1/v5/monitors": "monitors", "/v1/calendar/status": "feeds", "/v1/calendar/events": "events" };
async function watchAgents(page) {
  const now = { mode: "real", only: {} }, asked = [];
  const good = () => ({
    "/v1/orchestration/runs": { runs: [{ run_id: "qa_run_1", objective: "QA tidy the notes", status: "running", created_at: new Date().toISOString(), tasks: [{ title: "Read the notes", status: "done" }] }] },
    "/v1/v5/schedules": { schedules: [{ job_id: "qa_job_1", name: "QA morning mail", prompt: "Check my email", enabled: true, paused: false, interval_seconds: 3600, last_run: "" }] },
    "/v1/v5/goals": { goals: [{ item_id: "qa_goal_1", title: "QA learn Urdu", level: "goal", progress: 0.5 }] },
    "/v1/v5/monitors": { monitors: [{ monitor_id: "qa_mon_1", name: "qa.example.org", kind: "website", enabled: true, last_healthy: true }] },
    "/v1/calendar/status": { available: true, reason: "", feeds: [{ feed_id: "qa_feed_1", name: "QA work", host: "calendar.example.org", lead_minutes: 10, owner: "" }] },
    "/v1/calendar/events": { events: [{ title: "QA standup", start: new Date(Date.now() + 3600e3).toISOString(), all_day: false, owner: "", location: "" }], problems: [] },
  });
  const nothing = {   // what a server that has nothing yet answers
    "/v1/orchestration/runs": { runs: [] }, "/v1/v5/schedules": { schedules: [] }, "/v1/v5/goals": { goals: [] }, "/v1/v5/monitors": { monitors: [] },
    "/v1/calendar/status": { available: true, reason: "", feeds: [] }, "/v1/calendar/events": { events: [], problems: [] },
  };
  const fixed = good();   // made once: the same answers every time, so "the same runs as before" is true to the letter
  await page.setRequestInterception(true);
  page.on("request", (r) => {
    const p = new URL(r.url()).pathname;
    if (r.method() !== "GET" || !AGENT_KEYS[p]) return r.continue();
    asked.push(p);
    const mode = now.only[p] || now.mode;
    if (mode === "real") return r.continue();
    if (mode === "page") return r.respond(A_WEB_PAGE);
    if (mode === "error") return r.respond({ status: 503, contentType: "application/json", body: "{}" });
    const body = mode === "array" ? fixed[p][AGENT_KEYS[p]] : mode === "object" ? {} : mode === "empty" ? nothing[p] : fixed[p];
    return r.respond({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
  return { now, asked };
}

/* Records the chat messages one page sends and answers each with an empty reply. Everything else goes to the real server. */
async function watchChat(page) {
  const sent = [];
  await page.setRequestInterception(true);
  page.on("request", (r) => {
    if (r.method() === "POST" && new URL(r.url()).pathname === "/v1/chat/stream") {
      sent.push(JSON.parse(r.postData() || "{}"));
      return r.respond({ status: 200, contentType: "text/event-stream", body: "event: start\ndata: {\"thread_id\":\"qa\"}\n\nevent: done\ndata: {}\n\n" });
    }
    return r.continue();
  });
  return sent;
}
/* The four rows of the Right now card, as text: { time, who, event, reminders } */
const cardRows = (page) => page.evaluate(() => {
  const rows = {};
  document.querySelectorAll("#rnBody .rn-row").forEach((li) => { rows[li.className.replace(/.*is-/, "")] = li.innerText.replace(/\s+/g, " ").trim(); });
  return rows;
});

const answerFor = (verdict, p, score = 0.8) => ({
  heard: verdict !== "unheard", speech: verdict === "unheard" ? 1.1 : 3.1, seconds: 3.3, verdict, message: "",
  match: verdict === "match" ? { person_id: p.person_id, name: p.name, score } : null,
  closest: verdict === "unheard" || !p ? null : { person_id: p.person_id, name: p.name, score: verdict === "match" ? score : verdict === "other" ? 0.12 : 0.41 },
});
const whoNow = (page) => page.evaluate(() => { const w = IRAS.who.current(); return w ? { kind: w.kind, id: w.person_id || "", name: w.name || "", via: w.via || "" } : null; });
const settleUi = (page) => until(() => page.evaluate(() => document.body.dataset.uiState === "idle"), 15000, 100);

/* One talk: she starts to listen, the person talks for talkMs, the fake recognizer "hears" the words, and the chat goes out. */
async function voiceTurn(page, kit, o = {}) {
  kit.plan.verify.length = 0;   // an answer that was planned but never asked for must not leak into this turn
  if (o.answer) kit.plan.verify.push({ body: o.answer, delay: o.delay || 0 });
  if (o.answers) o.answers.forEach((a) => kit.plan.verify.push(a));
  await settleUi(page);
  const was = { verify: kit.seen.verify.length, chat: kit.seen.chat.length, gum: await page.evaluate(() => window.__gum) };
  await page.evaluate(() => IRAS.voice.toggle());
  await sleep(o.talkMs || 2600);
  const whileTalking = kit.seen.verify.length - was.verify;
  await page.evaluate((t) => { window.__sr.last.say(t); window.__sr.last.stop(); }, o.say || "what is on my calendar today");
  const t0 = Date.now();
  const sent = await until(() => kit.seen.chat.length > was.chat, o.limit || 12000, 40);
  const waited = Date.now() - t0;
  return {
    sent, waited, whileTalking,
    asked: kit.seen.verify.length - was.verify,
    gum: (await page.evaluate(() => window.__gum)) - was.gum,
    chat: kit.seen.chat[kit.seen.chat.length - 1] || null,
    verify: kit.seen.verify[kit.seen.verify.length - 1] || null,
  };
}

/* ==========================================================================
   The run
   ========================================================================== */
(async () => {
  makeMicFile(MIC);
  const args = chromium.args.filter((a) => !/^--single-process/.test(a)).concat([
    "--no-sandbox", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
    "--use-file-for-fake-audio-capture=" + MIC, "--autoplay-policy=no-user-gesture-required",
  ]);
  const browser = await puppeteer.launch({ executablePath: await chromium.executablePath(), headless: "shell", args });
  console.log("Browser: " + (await browser.version()) + "   Server: " + BASE + "   Screenshots: " + SHOTS);

  /* Test people and memories. "shared" is the name she uses when she saves something for the household. */
  const alice = await makePerson("QA Alice");
  const bob = await makePerson("QA Bob");
  let carol = null;   // made when the voice sections need her
  const voicePeople = () => [
    { person_id: alice.person_id, name: alice.name, faces: 0, voices: 3 },
    { person_id: bob.person_id, name: bob.name, faces: 0, voices: 2 },
    { person_id: carol.person_id, name: carol.name, faces: 1, voices: 0 },   // her face is known, her voice is not
  ];
  await makeMemory("QA shared note: the house wifi is slow", "default");
  await makeMemory("QA household note: bins go out on Tuesday", "shared");
  await makeMemory("QA Alice likes jasmine tea", "person:" + alice.person_id);
  await makeMemory("QA Bob likes football", "person:" + bob.person_id);

  /* ------------------------------------------------------------------ Memory */
  await section("Memory screen (desktop)", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "memory");
    await until(async () => (await rows(page)).length >= 5);                       // four memories and "You"
    await page.evaluate(() => document.querySelector("input[name='memView'][value='list']").click());
    await sleep(300);

    const h2 = await page.$$eval("#memList h2", (e) => e.length), h3 = await page.$$eval("#memList h3", (e) => e.length);
    check("list headings are h2, and there is no h3", h2 >= 2 && h3 === 0, h2 + " h2, " + h3 + " h3");

    let r = await rows(page);
    const ownerOf = (word) => ((r.find((x) => x.text.includes(word)) || {}).owner || "(no row)");
    check("owner label: a shared memory says Shared", ownerOf("house wifi") === "Shared", ownerOf("house wifi"));
    check('owner label: a memory saved as "shared" says Shared', ownerOf("bins go out") === "Shared", ownerOf("bins go out"));
    check("owner label: Alice's memory says QA Alice", ownerOf("jasmine") === "QA Alice", ownerOf("jasmine"));
    check("owner label: Bob's memory says QA Bob", ownerOf("football") === "QA Bob", ownerOf("football"));

    const filter = await options(page, "#memFilter");
    check("filter has All, Shared and each person", filter.length === 4 && filter[0].label === "All memories" && filter[1].label === "Shared memories" && /^QA Alice.*memories$/.test(filter[2].label) && /^QA Bob.*memories$/.test(filter[3].label), JSON.stringify(filter));
    check("filter values are '', default, person:<id>", filter[0].value === "" && filter[1].value === "default" && filter[2].value === "person:" + alice.person_id, JSON.stringify(filter.map((f) => f.value)));

    await page.select("#memFilter", "person:" + alice.person_id);
    await until(async () => (await rows(page)).filter((x) => x.owner).length === 1);
    r = await rows(page);
    check("filter Alice: only her memory is listed", r.filter((x) => x.owner).length === 1 && r.some((x) => x.text.includes("jasmine")), JSON.stringify(r.map((x) => x.text.slice(0, 30))));
    await page.select("#memFilter", "default");
    await until(async () => (await rows(page)).filter((x) => x.owner).length === 2);
    r = await rows(page);
    check('filter Shared: both the "default" and the "shared" memories', r.filter((x) => x.owner).length === 2 && r.some((x) => x.text.includes("house wifi")) && r.some((x) => x.text.includes("bins go out")), JSON.stringify(r.map((x) => x.text.slice(0, 30))));
    await page.select("#memFilter", "");
    await until(async () => (await rows(page)).filter((x) => x.owner).length === 4);
    check("filter All: all four", (await rows(page)).filter((x) => x.owner).length === 4);

    /* "Whose memory?" */
    check('the label says exactly "Whose memory?"', (await page.$eval("label[for=memWhose]", (e) => e.textContent.trim())) === "Whose memory?");
    const whose = await options(page, "#memWhose");
    check("Whose memory? has Shared, then each person", whose.length === 3 && /^Shared/.test(whose[0].label) && whose[0].value === "default" && whose[1].value === "person:" + alice.person_id, JSON.stringify(whose));
    check("with nobody here it starts on Shared", (await valueOf(page, "#memWhose")) === "default");

    /* choose Alice with the real "Who is here?" pop-up on Home */
    await go(page, "home");
    await page.click("[data-who-open]");
    await page.waitForSelector("#whoDlg[open] [data-pick]", { timeout: 8000 });
    await page.click("#whoDlg [data-pick='" + alice.person_id + "']");
    await sleep(400);
    await go(page, "memory");
    check("Who is here = Alice: Whose memory? starts on Alice", (await valueOf(page, "#memWhose")) === "person:" + alice.person_id, await valueOf(page, "#memWhose"));
    check("the hint says it is private", /only QA Alice|Private/i.test(await innerText(page, "#memWhoseHint")), await innerText(page, "#memWhoseHint"));

    /* save for Bob, then for everyone */
    await page.select("#memWhose", "person:" + bob.person_id);
    await page.type("#memNew", "QA saved for Bob from the screen");
    await page.click("#memAdd");
    const savedBob = await until(async () => (await mems("person:" + bob.person_id)).some((m) => m.text.includes("saved for Bob from the screen")));
    check("saving for Bob puts it in person:<Bob id>", savedBob);
    check("the message says it was saved for Bob", await until(async () => (await toasts(page)).some((t) => /Saved for QA Bob/.test(t)), 6000), JSON.stringify(await toasts(page)));
    check("after saving, the choice goes back to the person who is here", await until(async () => (await valueOf(page, "#memWhose")) === "person:" + alice.person_id, 4000), await valueOf(page, "#memWhose"));
    await page.select("#memWhose", "default");
    await page.type("#memNew", "QA saved as shared from the screen");
    await page.click("#memAdd");
    check("saving as shared puts it in default", await until(async () => (await mems("default")).some((m) => m.text.includes("saved as shared from the screen"))));

    /* the node card names the owner. The page reloads its list a moment after a save, and the reload clears what is selected.
       On a slow computer the click can land just before it, so click again until the card shows (update 9: this check used to click once). */
    const cardShown = await until(async () => {
      if (!/Whose memory/.test(await innerText(page, "#nodeCard"))) await page.evaluate(() => { const b = document.querySelector("#memList .mem-item[data-go]:not([data-go='you'])"); if (b) b.click(); });
      await sleep(150);
      return /Whose memory/.test(await innerText(page, "#nodeCard")) && (await page.$("#nodeCard .badge.owner")) !== null;
    }, 6000, 100);
    check("the memory card says whose memory it is", cardShown, await innerText(page, "#nodeCard"));

    /* a person made while the page is open is in the choices as soon as the Identity screen has looked */
    const carol = await makePerson("QA Carol");
    await go(page, "identity");
    await until(() => page.$$eval("#ownList .own-row", (e) => e.length >= 3));
    await go(page, "memory");
    check("a new person is in Whose memory? and Show at once", (await options(page, "#memWhose")).some((o) => o.label === "QA Carol") && (await options(page, "#memFilter")).some((o) => /QA Carol/.test(o.label)));
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(carol.person_id));
    await go(page, "identity");
    await until(() => page.$$eval("#ownList .own-row", (e) => e.length === 2));
    await go(page, "memory");
    check("a forgotten person is gone from the choices at once", !(await options(page, "#memWhose")).some((o) => /Carol/.test(o.label)) && !(await options(page, "#memFilter")).some((o) => /Carol/.test(o.label)));

    await shot(page, "memory-desktop");
    await axeRun(page, "Memory list (desktop)");
    await page.evaluate(() => document.querySelector("input[name='memView'][value='graph']").click());
    await sleep(400);
    await axeRun(page, "Memory map (desktop)");
    await ctx.close();
  });

  /* ---------------------------------------------------------------- Identity */
  await section("Identity screen: each person's own memories", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "identity");
    await until(() => page.$$eval("#ownList .own-row", (e) => e.length >= 2));
    check("the card has an h2 with the right title", (await page.$eval("#ownTitle", (e) => e.tagName + ":" + e.textContent.trim())) === "H2:Each person's own memories");
    const names = await page.$$eval("#ownList .own-row strong", (e) => e.map((x) => x.textContent.trim()));
    check("every person is listed", names.includes("QA Alice") && names.includes("QA Bob"), JSON.stringify(names));
    const labels = await page.$$eval("#ownList .own-row", (e) => e.map((r) => [r.querySelector("[data-claim]").textContent.trim(), r.querySelector("[data-share]").textContent.trim()]));
    check('buttons say "Make the old memories mine" and "Share all of their memories"', labels.every((l) => l[0] === "Make the old memories mine" && l[1] === "Share all of their memories"), JSON.stringify(labels[0]));
    const aria = await page.$eval("[data-share='" + alice.person_id + "']", (e) => e.getAttribute("aria-label"));
    check("each button names the person for a screen reader", /Share all of their memories/.test(aria) && /QA Alice/.test(aria), aria);

    const before = { shared: (await mems("default")).length, alice: (await mems("person:" + alice.person_id)).length, bob: (await mems("person:" + bob.person_id)).length };

    /* Share: the question says ALL, and "No" moves nothing */
    let asked = nextDialog(page, false);
    await page.click("[data-share='" + alice.person_id + "']");
    let msg = await asked;
    check("Share asks first, and says it moves ALL of their memories", /ALL of QA Alice's memories/.test(msg) && /everyone/i.test(msg), msg.replace(/\n/g, " / "));
    await sleep(500);
    check("answering No moves nothing", (await mems("person:" + alice.person_id)).length === before.alice);
    asked = nextDialog(page, true);
    await page.click("[data-share='" + alice.person_id + "']");
    await asked;
    const moved1 = await until(async () => (await mems("person:" + alice.person_id)).length === 0);
    const afterShare = (await mems("default")).length;
    check("answering Yes shares them all", moved1 && afterShare === before.shared + before.alice, "shared now " + afterShare + ", expected " + (before.shared + before.alice));
    const movedHint = await until(async () => /memor/.test(await innerText(page, "#ownHint")), 6000, 100);   // the text appears a moment after the server has moved them
    check("the screen tells you how many moved", !!movedHint, await innerText(page, "#ownHint"));

    /* Claim: the old memories become Bob's */
    asked = nextDialog(page, false);
    await page.click("[data-claim='" + bob.person_id + "']");
    msg = await asked;
    check("Claim asks first, and names who gets them", /QA Bob's own/.test(msg), msg.replace(/\n/g, " / "));
    asked = nextDialog(page, true);
    await page.click("[data-claim='" + bob.person_id + "']");
    await asked;
    const moved2 = await until(async () => (await mems("default")).length === 0);
    const bobNow = (await mems("person:" + bob.person_id)).length;
    check("answering Yes gives the old memories to Bob", moved2 && bobNow === before.bob + afterShare, "Bob has " + bobNow + ", expected " + (before.bob + afterShare));
    check('memories saved as "shared" stay shared', (await mems("shared")).length === 1);

    /* the Yes, and the step gets a page that is not JSON (update 15): the screen must not say "nothing was shared" or what Bob "now has".
       The answer is pretended, so nothing really moves. */
    await page.setRequestInterception(true);
    let moveMode = "not-json";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (moveMode === "not-json" && r.method() === "POST" && /\/(claim|share)-memory$/.test(u)) r.respond(aPage);
      else r.continue();
    });
    const bobBefore = (await mems("person:" + bob.person_id)).length;
    const sharedBefore = (await mems("default")).length;
    for (const [what, sel] of [["Share", "[data-share='" + bob.person_id + "']"], ["Claim", "[data-claim='" + bob.person_id + "']"]]) {
      asked = nextDialog(page, true);
      await page.click(sel);
      await asked;
      const unsure = await until(async () => (await innerText(page, "#ownHint")) === "I cannot tell if the memories were moved. Look at the Memory screen.", 8000, 100);
      check(what + ": when the step gets a page that is not JSON, the screen says nobody can tell if the memories were moved", !!unsure, await innerText(page, "#ownHint"));
      check(what + ": it does not say that nothing was shared or what Bob now has, and the buttons work again", !/nothing shared|now has|no memories of their own|are shared again/.test(await innerText(page, "#ownHint")) && (await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled))), await innerText(page, "#ownHint"));
      check(what + ": a message box says the same", (await toasts(page)).some((t) => t === "I cannot tell if the memories were moved. Look at the Memory screen."), JSON.stringify(await toasts(page)));
    }
    check("the real server moved nothing (the answer was pretended)", (await mems("person:" + bob.person_id)).length === bobBefore && (await mems("default")).length === sharedBefore, bobBefore + " / " + sharedBefore);
    moveMode = "off";   // from here every request simply goes on

    await shot(page, "identity-desktop");
    await axeRun(page, "Identity (desktop)");
    await ctx.close();
  });

  /* ------------------------------------------------- How she talks to each person */
  await section("Identity screen: how she talks to each person", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "identity");
    await until(() => page.$$eval("#styleList .style-row", (e) => e.length >= 3));
    const rows = () => page.$$eval("#styleList .style-row", (e) => e.map((r) => ({ id: r.dataset.styleRow, text: r.innerText.replace(/\s+/g, " ").trim() })));
    const of = (list, id) => (list.find((r) => r.id === id) || { text: "" }).text;
    const wordsOf = async (id) => ((await api("GET", "/v1/personality/people")).people.find((x) => x.person_id === id) || { words: [] }).words.map((w) => w.value).join(" / ");
    const reopen = async () => { await go(page, "home"); await go(page, "identity"); await until(() => page.$$eval("#styleList .style-row", (e) => e.length >= 3)); };

    check("the card has an h2 with the right title", (await page.$eval("#styleTitle", (e) => e.tagName + ":" + e.textContent.trim())) === "H2:How she talks to each person");
    let list = await rows();
    check("every person is listed, and Everyone else comes last", of(list, alice.person_id).includes("QA Alice") && of(list, bob.person_id).includes("QA Bob") && list[list.length - 1].id === "shared" && /Everyone else/.test(of(list, "shared")), JSON.stringify(list));
    check("nobody has learned a style yet, so each person says they use the shared one", [alice, bob].every((x) => /Uses the shared style/.test(of(list, x.person_id))), JSON.stringify(list));
    check("the words are plain", /Answers Short Jokes A little Warmth Very warm Tone Casual/.test(of(list, "shared")), of(list, "shared"));
    check("there is no Start over button while nobody has a style of their own", (await page.$$("[data-style-reset]")).length === 0);

    /* Alice teaches her: only Alice changes */
    await api("POST", "/qa/teach-style", { person_id: alice.person_id, text: "make it short and simple", times: 4 });
    await reopen();
    await until(() => page.$("[data-style-reset='" + alice.person_id + "']"));
    list = await rows();
    check("Alice now has her own style, and her answers are shorter", /Her own style/.test(of(list, alice.person_id)) && /Answers Very short/.test(of(list, alice.person_id)), of(list, alice.person_id));
    check("Bob and the shared style did not change", /Uses the shared style/.test(of(list, bob.person_id)) && /Answers Short Jokes/.test(of(list, bob.person_id)) && /Answers Short Jokes/.test(of(list, "shared")), of(list, bob.person_id) + " | " + of(list, "shared"));
    const label = await page.$eval("[data-style-reset='" + alice.person_id + "']", (e) => [e.textContent.trim(), e.getAttribute("aria-label")]);
    check("the button says Start over and names the person for a screen reader", label[0] === "Start over" && /QA Alice/.test(label[1]), JSON.stringify(label));
    check("only the person with a style of their own has the button", (await page.$$("[data-style-reset]")).length === 1);

    /* a guest teaches her nothing */
    await api("POST", "/qa/teach-style", { guest: true, text: "make it short and simple", times: 6 });
    await reopen();
    list = await rows();
    check("a guest does not change the shared style", /Answers Short Jokes A little/.test(of(list, "shared")), of(list, "shared"));

    /* Start over: the question names who, No changes nothing, Yes takes only Alice back */
    let asked = nextDialog(page, false);
    await page.click("[data-style-reset='" + alice.person_id + "']");
    const msg = await asked;
    check("Start over asks first, and names who", /Start over for QA Alice\?/.test(msg) && /nobody else's style changes/i.test(msg), msg.replace(/\n/g, " / "));
    await sleep(400);
    check("answering No changes nothing", /^Very short/.test(await wordsOf(alice.person_id)), await wordsOf(alice.person_id));
    asked = nextDialog(page, true);
    await page.click("[data-style-reset='" + alice.person_id + "']");
    await asked;
    const back = await until(async () => /^Short/.test(await wordsOf(alice.person_id)));
    check("answering Yes takes Alice back to how she starts out", !!back, await wordsOf(alice.person_id));
    const said = await until(async () => /back to how she starts out with QA Alice/.test(await innerText(page, "#styleHint")), 6000, 100);
    check("the screen says what happened", !!said, await innerText(page, "#styleHint"));
    check("Bob did not change", /^Short \/ A little/.test(await wordsOf(bob.person_id)), await wordsOf(bob.person_id));

    /* Bob wants something else: his own style, and Alice keeps hers */
    await api("POST", "/qa/teach-style", { person_id: bob.person_id, text: "be serious, stop joking", times: 6 });
    await reopen();
    list = await rows();
    check("Bob's own style has fewer jokes, and Alice's did not follow", /Her own style/.test(of(list, bob.person_id)) && /Jokes (None|Rare)/.test(of(list, bob.person_id)) && /Jokes A little/.test(of(list, alice.person_id)), of(list, bob.person_id) + " | " + of(list, alice.person_id));

    /* Start over, and the step gets a page that is not JSON (update 15): the card must not say "She is back to how she starts out".
       The answer is pretended, so nothing is really reset and Bob really keeps his own style. */
    await page.setRequestInterception(true);
    let styleMode = "reset-not-json";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (styleMode === "reset-not-json" && r.method() === "POST" && /^\/v1\/personality\/people\/[^/]+\/reset$/.test(u)) r.respond(aPage);
      else r.continue();
    });
    asked = nextDialog(page, true);
    await page.click("[data-style-reset='" + bob.person_id + "']");
    await asked;
    const unsure = await until(async () => (await innerText(page, "#styleHint")) === "I cannot tell if she started over with QA Bob. Look at the list.", 8000, 100);
    check("when Start over gets a page that is not JSON, the card says nobody can tell if she started over", !!unsure, await innerText(page, "#styleHint"));
    check("it does not say she is back to how she starts out, on the card or in a message box", !/back to how she starts out with QA Bob/.test(await innerText(page, "#styleHint")) && !(await toasts(page)).some((t) => /back to how she starts out with QA Bob/.test(t)), JSON.stringify(await toasts(page)));
    check("a message box says the same", (await toasts(page)).some((t) => t === "I cannot tell if she started over with QA Bob. Look at the list."), JSON.stringify(await toasts(page)));
    list = await rows();
    check("the card looked again and shows the truth: Bob still has his own style, with the button", /Her own style/.test(of(list, bob.person_id)) && /Jokes (None|Rare)/.test(of(list, bob.person_id)) && !!(await page.$("[data-style-reset='" + bob.person_id + "']")) && !(await page.$eval("[data-style-reset='" + bob.person_id + "']", (b) => b.disabled)), of(list, bob.person_id));
    styleMode = "off";   // from here every request simply goes on (interception stays on: turning it off while a request is in flight breaks that request)

    /* forgetting a person forgets their style, and only theirs */
    const dave = await makePerson("QA Dave");
    await api("POST", "/qa/teach-style", { person_id: dave.person_id, text: "make it short and simple", times: 3 });
    const withDave = (await api("GET", "/qa/style-keys")).keys;
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(dave.person_id));
    const afterDave = (await api("GET", "/qa/style-keys")).keys;
    check("forgetting a person also forgets their style, and nobody else's", withDave.some((k) => k.endsWith(dave.person_id)) && !afterDave.some((k) => k.endsWith(dave.person_id)) && afterDave.some((k) => k.endsWith(alice.person_id)) && afterDave.some((k) => k.endsWith(bob.person_id)), JSON.stringify([withDave.length, afterDave.length]));

    check("the setting never shows up as a memory", !texts(await mems("")).some((t) => /personality/i.test(t)));
    await reopen();
    await shot(page, "identity-styles-desktop");
    await axeRun(page, "Identity: how she talks (desktop)");
    await ctx.close();
  });

  /* ------------------------------------------------- Forget a person completely */
  await section("Identity screen: forget a person completely", async () => {
    const eve = await makePerson("QA Eve");       // knows a lot: memories, a fact, a style, a reminder, a calendar
    const quiet = await makePerson("QA Quiet");   // knows nothing private
    const stuck = await makePerson("QA Stuck");   // for the two failures, which are made by the test
    const inTwoHours = new Date(Date.now() + 2 * 3600 * 1000).toISOString().replace(/\.\d{3}Z$/, "+00:00");
    await makeMemory("QA Eve secret memory one", "person:" + eve.person_id);
    await makeMemory("QA Eve secret memory two", "person:" + eve.person_id);
    await api("POST", "/qa/teach-fact", { person_id: eve.person_id, key: "pet", value: "QA Eve secret fact" });
    await api("POST", "/qa/teach-fact", { person_id: alice.person_id, key: "colour", value: "QA Alice colour" });
    await api("POST", "/qa/teach-style", { person_id: eve.person_id, text: "make it short and simple", times: 4 });
    await api("POST", "/v1/v5/schedules", { name: "Reminder: QA Eve waiting", prompt: "[reminder:" + eve.person_id + "] QA Eve secret reminder", next_run: inTwoHours });
    await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-eve-secret-link.ics", name: "QA Eve calendar", owner: eve.person_id });

    const mine = (id) => new RegExp(id);
    const snapshot = async () => ({
      alice: (await mems("person:" + alice.person_id)).length, bob: (await mems("person:" + bob.person_id)).length, shared: (await mems("default")).length + (await mems("shared")).length,
      facts: (await api("GET", "/qa/fact-keys")).keys.filter((k) => !k.includes(eve.person_id)), styles: (await api("GET", "/qa/style-keys")).keys.filter((k) => !k.endsWith(eve.person_id)),
      jobs: (await jobs()).filter((j) => !mine(eve.person_id).test(j.prompt)).map((j) => j.name).sort(),
      feeds: (await feeds()).filter((f) => f.name !== "QA Eve calendar").map((f) => f.name).sort(),
    });
    const evesThings = async () => ({
      memories: (await mems("person:" + eve.person_id)).length,
      facts: (await api("GET", "/qa/fact-keys")).keys.filter((k) => k.startsWith("p:" + eve.person_id + ":")).length,
      styles: (await api("GET", "/qa/style-keys")).keys.filter((k) => k.endsWith(eve.person_id)).length,
      jobs: (await jobs()).filter((j) => mine(eve.person_id).test(j.prompt)).length,
      feeds: (await feeds()).filter((f) => f.name === "QA Eve calendar").length,
      person: (await api("GET", "/v1/identity/people")).people.some((x) => x.person_id === eve.person_id),
    });
    const before = await snapshot();
    const had = await evesThings();
    check("the test set-up gave Eve memories, a fact, a style, reminders (hers and her calendar's), a calendar, and a place on the list", had.memories === 2 && had.facts === 1 && had.styles === 1 && had.jobs >= 2 && had.feeds === 1 && had.person, JSON.stringify(had));

    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "identity");
    await until(() => page.$$eval("#ownList .own-row", (e) => e.length >= 5));
    const button = (p) => "[data-forget-all='" + p.person_id + "']";
    const labels = await page.$$eval("#ownList .own-row", (e) => e.map((r) => { const b = r.querySelector("[data-forget-all]"); return b ? [b.textContent.trim(), b.getAttribute("aria-label")] : null; }));
    check("every person has a Forget completely button", labels.length >= 5 && labels.every((l) => l && l[0] === "Forget completely"), JSON.stringify(labels[0]));
    check("each one names the person for a screen reader, and starts with the words you see on it", await page.$eval(button(eve), (e) => e.getAttribute("aria-label")) === "Forget completely, for QA Eve");
    check("the card says you can forget a person completely", /forget a person completely/i.test(await innerText(page, "#ownCard header")), await innerText(page, "#ownCard header"));
    check("the button looks like the others on the card (no red: red is only for approvals)", await page.$eval(button(eve), (e) => e.classList.contains("btn") && e.classList.contains("sm") && !/crit|danger|red/.test(e.className)));

    /* the question: says who, counts what goes, shows nothing she knows, and No deletes nothing */
    await page.$eval("#ownCard", (e) => e.scrollIntoView({ block: "center" }));
    let asked = nextDialog(page, false);
    await page.click(button(eve));
    let msg = await asked;
    const flat = msg.replace(/\n/g, " / ");
    check("the question names the person", /^Forget QA Eve completely\?/.test(msg), flat);
    check("it counts their memories and facts, their calendar, their reminders and their style", /2 memories and 1 fact that only QA Eve can use/.test(msg) && /1 calendar \(its secret link goes too/.test(msg) && /1 reminder \(1 has not gone off yet\)/.test(msg) && /how she talks to QA Eve/.test(msg), flat);
    check("it says what stays, and that it cannot be undone", /Shared memories, facts, calendars and reminders stay, and so does everyone else/.test(msg) && /Chats are not saved for one person/.test(msg) && /This cannot be undone\.$/.test(msg), flat);
    check("it says how to keep their memories first", /press Cancel and use "Share all of their memories" first/.test(msg), flat);
    check("it shows numbers only: not one memory, fact, reminder or calendar link", !/QA Eve secret|qa-eve-secret-link|example\.com/i.test(msg), flat);
    await sleep(500);
    const afterNo = await evesThings();
    check("answering No deletes nothing at all", JSON.stringify(afterNo) === JSON.stringify(had), JSON.stringify(afterNo));
    check("and the buttons work again", (await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled))) && (await innerText(page, "#ownHint")) === "", await innerText(page, "#ownHint"));

    /* Yes: Eve and only Eve goes. Eve was the one who is here, so the pill stops showing her. */
    await setWho(page, eve);
    check("Eve is the one who is here", (await page.evaluate(() => IRAS.who.current() && IRAS.who.current().name)) === "QA Eve");
    asked = nextDialog(page, true);
    await page.click(button(eve));
    await asked;
    const gone = await until(async () => !(await page.$(button(eve))), 12000);
    check("answering Yes takes her off the list", !!gone);
    const after = await evesThings();
    check("nothing of Eve is left: no memory, no fact, no style, no reminder, no calendar, no person", after.memories === 0 && after.facts === 0 && after.styles === 0 && after.jobs === 0 && after.feeds === 0 && !after.person, JSON.stringify(after));
    const kept = await snapshot();
    check("and nothing that is not Eve's changed: other people's memories, facts and styles, the shared memories, other reminders and calendars", JSON.stringify(kept) === JSON.stringify(before), JSON.stringify(kept).slice(0, 300) + " <> " + JSON.stringify(before).slice(0, 300));
    check("Alice's own fact is still hers", kept.facts.some((k) => k.includes(alice.person_id)));
    const told = await until(async () => /Forgot QA Eve completely\. Deleted 2 memories, 1 fact, 1 calendar and 1 reminder too\./.test(await innerText(page, "#ownHint")), 6000, 100);
    check("the screen says what was deleted, in plain words", !!told, await innerText(page, "#ownHint"));
    check("a message box says it too", (await toasts(page)).some((t) => /Forgot QA Eve completely/.test(t)), JSON.stringify(await toasts(page)));
    check("the Who is here pill stops showing the person she forgot", (await page.evaluate(() => IRAS.who.current())) === null && /Who is here\?/.test(await innerText(page, "[data-who] .who-pill")), await innerText(page, "[data-who] .who-pill"));
    check("the other people are still listed", !!(await page.$(button(alice))) && !!(await page.$(button(bob))) && !!(await page.$(button(quiet))));
    check("the style card forgot her too", !(await page.$("[data-style-row='" + eve.person_id + "']")));

    /* a person with nothing private: the question is short, and no memory hint */
    asked = nextDialog(page, false);
    await page.click(button(quiet));
    msg = await asked;
    check("for a person with nothing private the question lists only the name", /^Forget QA Quiet completely\?\n\nI will delete, for good:\n\u2022 their name\n\nShared memories/.test(msg) && !/Share all of their memories/.test(msg) && !/calendar|reminder|memory|memories/i.test(msg.split("Shared memories")[0]), msg.replace(/\n/g, " / "));
    asked = nextDialog(page, true);
    await page.click(button(quiet));
    await asked;
    check("it forgets them", !!(await until(async () => !(await page.$(button(quiet))), 12000)));
    const quietTold = await until(async () => (await innerText(page, "#ownHint")) === "Forgot QA Quiet completely.", 6000, 100);
    check("and says so without listing things that were not there", !!quietTold, await innerText(page, "#ownHint"));

    /* one request handler for the rest of this section; "mode" says what it pretends */
    await page.setRequestInterception(true);
    let mode = "preview-fails";
    const say = (status, body) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (mode === "preview-fails" && r.method() === "GET" && /\/forget-preview$/.test(u)) r.respond(say(503, { detail: "This server cannot forget everything about a person." }));
      else if (mode === "preview-not-json" && r.method() === "GET" && /\/forget-preview$/.test(u)) r.respond(aPage);
      else if (mode === "forget-not-json" && r.method() === "POST" && /\/forget-everything$/.test(u)) r.respond(aPage);   // pretended: nothing real is deleted here
      else if (mode === "forget-fails" && r.method() === "POST" && /\/forget-everything$/.test(u)) r.respond(say(500, { detail: "I forgot most of it, but not calendars. They are still on her list. Press Forget completely again to finish." }));
      else if (mode === "fake-people" && r.method() === "GET" && u === "/v1/identity/people") r.respond(say(200, { people: [
        { person_id: "per_qa_last", name: "QA Last", faces: 0, voices: 1 },
        { person_id: "per_qa_both", name: "QA Both", faces: 2, voices: 1 },
      ] }));
      else r.continue();
    });

    /* the server cannot check: no question, nothing deleted */
    let dialogSeen = false;
    const watch = (d) => { dialogSeen = true; d.dismiss(); };
    page.on("dialog", watch);
    await page.click(button(stuck));
    const refused = await until(async () => /Could not check what she knows about QA Stuck\. Nothing was deleted\./.test(await innerText(page, "#ownHint")), 6000, 100);
    check("when the server cannot say what it would delete, you are told, and no question is asked", !!refused && !dialogSeen, await innerText(page, "#ownHint"));
    check("and the buttons work again", await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled)));
    page.off("dialog", watch);

    /* the server says OK, but with a page that is not JSON (update 13): you are told, no question is asked, and nothing that deletes is sent.
       Before, the hint stayed on "Checking what she knows about ..." for good. */
    mode = "preview-not-json";
    const sentNow = [];
    const noteSent = (r) => sentNow.push(r.method() + " " + new URL(r.url()).pathname);
    page.on("request", noteSent);
    dialogSeen = false;
    page.on("dialog", watch);
    await page.click(button(stuck));
    const notJson = await until(async () => (await innerText(page, "#ownHint")) === "The server answered, but not in a way I can read. Nothing was deleted.", 6000, 100);
    check("when the server answers with a page that is not JSON, you are told so, and no question is asked", !!notJson && !dialogSeen, await innerText(page, "#ownHint"));
    check("it does not stay on \"Checking what she knows\", and the buttons work again", !/Checking/.test(await innerText(page, "#ownHint")) && (await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled))), await innerText(page, "#ownHint"));
    check("only the one plain read was sent: nothing that deletes", sentNow.filter((x) => /^GET .*forget-preview$/.test(x)).length === 1 && !sentNow.some((x) => !x.startsWith("GET ") || /forget-everything/.test(x)), JSON.stringify(sentNow));
    check("the person is still on the list", !!(await page.$(button(stuck))));
    page.off("dialog", watch);
    page.off("request", noteSent);

    /* the question is answered Yes, and the step that DELETES gets a page that is not JSON (update 14): the screen must not say "Forgot".
       The answer is pretended, so nothing real is deleted and the person is really still on the list. */
    mode = "forget-not-json";
    asked = nextDialog(page, true);
    await page.click(button(stuck));
    await asked;
    const cannotTell = await until(async () => (await innerText(page, "#ownHint")) === "I cannot tell if anything was deleted. Look at the list.", 8000, 100);
    check("when the delete step gets a page that is not JSON, you are told that nobody can tell if anything was deleted", !!cannotTell, await innerText(page, "#ownHint"));
    check("it does not say Forgot, on the screen or in a message box", !/Forgot/.test(await innerText(page, "#ownHint")) && !(await toasts(page)).some((t) => /Forgot QA Stuck/.test(t)), JSON.stringify(await toasts(page)));
    check("a message box says the same", (await toasts(page)).some((t) => t === "I cannot tell if anything was deleted. Look at the list."), JSON.stringify(await toasts(page)));
    check("the list was read again and shows the truth: the person is still on it, and the buttons work", !!(await page.$(button(stuck))) && (await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled))));

    /* the server fails half way: you are told in plain words, and the person is still there to try again */
    mode = "forget-fails";
    asked = nextDialog(page, true);
    await page.click(button(stuck));
    await asked;
    const failedText = await until(async () => /Could not forget QA Stuck completely\. I forgot most of it, but not calendars\./.test(await innerText(page, "#ownHint")), 6000, 100);
    check("when forgetting fails half way you are told, in plain words", !!failedText, await innerText(page, "#ownHint"));
    const again = await until(async () => !!(await page.$(button(stuck))) && (await page.$$eval("#ownList button", (b) => b.every((x) => !x.disabled))), 6000, 100);
    check("the person is still on the list and the buttons work, so you can press it again", !!again);
    check("a message box says it did not work", (await toasts(page)).some((t) => /Could not forget QA Stuck completely/.test(t)));

    /* the old bin buttons: the last face or voice of a person makes them disappear, and the question says what would stay */
    mode = "fake-people";
    await go(page, "home"); await go(page, "identity");
    await until(() => page.$("[data-forget-voice='per_qa_last']"));
    asked = nextDialog(page, false);
    await page.click("[data-forget-voice='per_qa_last']");
    msg = await asked;
    check("the old bin button warns when it is the last way she knows someone", /Forget this voice\?/.test(msg) && /last thing she knows to recognise QA Last by/.test(msg) && /would stay on your server/.test(msg) && /use "Forget completely"/.test(msg), msg.replace(/\n/g, " / "));
    asked = nextDialog(page, false);
    await page.click("[data-forget-voice='per_qa_both']");
    msg = await asked;
    check("and says nothing extra when they keep another way to be known", msg === "Forget this voice? Every voiceprint of them is deleted.", msg.replace(/\n/g, " / "));
    mode = "off";   // from here every request simply goes on (interception stays on: turning it off while a request is in flight breaks that request)

    await go(page, "home"); await go(page, "identity");
    await shot(page, "identity-forget-desktop");
    await axeRun(page, "Identity: forget completely (desktop)");
    await ctx.close();
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(stuck.person_id));   // the one the two failures were about: the next sections expect only Alice and Bob
  });

  /* ------------------------------------------------------------------ what people she forgot before left behind */
  await section("Identity screen: what people she forgot before left behind", async () => {
    /* Before update 10 the bin buttons forgot only a face or a voice. DELETE /v1/identity/people/{id} is that old way: the person goes
       from the list and everything else of theirs stays. So the people made here are forgotten that way, and the card must find what they left. */
    const leftNow = () => api("GET", "/v1/identity/leftovers");
    const start = await leftNow();
    if (!start.nothing) await api("POST", "/v1/identity/leftovers/clean", { confirm: true, check: start.check });   // a clean start, whatever the sections before left
    check("at the start nothing is left behind (and people who are on the list are not counted)", (await leftNow()).nothing === true, JSON.stringify(await leftNow()));

    const rita = await makePerson("QA Rita");   // forgotten the old way: leaves memories, a fact, a reminder and a calendar
    const tom = await makePerson("QA Tom");     // forgotten the old way while the question is open
    const sam = await makePerson("QA Sam");     // stays on the list, with the same kinds of things
    const inTwoHours = new Date(Date.now() + 2 * 3600 * 1000).toISOString().replace(/\.\d{3}Z$/, "+00:00");
    for (const [who, tag] of [[rita, "Rita"], [sam, "Sam"]]) {
      await makeMemory("QA " + tag + " secret memory one", "person:" + who.person_id);
      await makeMemory("QA " + tag + " secret memory two", "person:" + who.person_id);
      await api("POST", "/qa/teach-fact", { person_id: who.person_id, key: "pet", value: "QA " + tag + " secret fact" });
      await api("POST", "/v1/v5/schedules", { name: "Reminder: QA " + tag + " waiting", prompt: "[reminder:" + who.person_id + "] QA " + tag + " secret reminder", next_run: inTwoHours });
      await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-" + tag.toLowerCase() + "-secret-link.ics", name: "QA " + tag + " calendar", owner: who.person_id });
    }
    await makeMemory("QA Tom secret memory", "person:" + tom.person_id);
    await api("POST", "/qa/teach-fact", { person_id: tom.person_id, key: "pet", value: "QA Tom secret fact" });

    const notTheirs = (text) => !text.includes(rita.person_id) && !text.includes(tom.person_id);
    const snapshot = async () => ({
      alice: (await mems("person:" + alice.person_id)).length, bob: (await mems("person:" + bob.person_id)).length, sam: (await mems("person:" + sam.person_id)).length,
      shared: (await mems("default")).length + (await mems("shared")).length,
      facts: (await api("GET", "/qa/fact-keys")).keys.filter(notTheirs),
      jobs: (await jobs()).filter((j) => notTheirs(j.prompt)).map((j) => j.name).sort(),
      feeds: (await feeds()).filter((f) => !/^QA (Rita|Tom) /.test(f.name)).map((f) => f.name).sort(),
      people: (await api("GET", "/v1/identity/people")).people.map((x) => x.person_id).filter(notTheirs).sort(),
    });
    const theirThings = async () => ({
      memories: (await mems("person:" + rita.person_id)).length + (await mems("person:" + tom.person_id)).length,
      facts: (await api("GET", "/qa/fact-keys")).keys.filter((k) => !notTheirs(k)).length,
      jobs: (await jobs()).filter((j) => !notTheirs(j.prompt)).length,
      feeds: (await feeds()).filter((f) => /^QA (Rita|Tom) /.test(f.name)).length,
    });
    const before = await snapshot();   // everything that is not Rita's or Tom's, now

    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "identity");
    const rowsOf = () => page.$$eval("#leftList .left-row", (els) => els.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
    await until(async () => (await rowsOf()).length >= 1);
    const order = await page.evaluate(() => { const at = (id) => document.getElementById(id).getBoundingClientRect().top; return at("ownCard") < at("styleCard") && at("styleCard") < at("leftCard"); });
    check("the card is there, under how she talks to each person", order);
    check("it says Nothing is left behind while nobody was forgotten, and Clean up is off", /^Nothing is left behind\./.test((await rowsOf())[0] || "") && (await page.$eval("#leftClean", (b) => b.disabled)), JSON.stringify(await rowsOf()));
    check("the card has a heading and two buttons with words on them", (await innerText(page, "#leftTitle")) === "Left behind by people she forgot before" && (await innerText(page, "#leftLook")) === "Look again" && (await innerText(page, "#leftClean")) === "Clean up");

    /* Rita is forgotten the old way: only after that does the card have something to show */
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(rita.person_id));
    await tap(page, "#leftLook");
    const found = await until(async () => /^She still keeps things for 1 person who is not on her list any more:/.test((await rowsOf())[0] || ""), 8000, 100);
    const lines = await rowsOf();
    check("Look again finds what she left, and says how many people it is about", !!found, JSON.stringify(lines));
    const one = await leftNow();
    check("the server counts her things as the test made them: 2 memories, 1 fact, 1 calendar, 1 reminder waiting, nothing else of her own", one.people === 1 && one.memories === 2 && one.facts === 1 && one.calendars === 1 && one.reminders === 1 && one.reminders_waiting === 1 && one.styles === 0 && one.notices === 0 && one.phone_messages === 0, JSON.stringify(one));
    const cal = one.calendar_reminders;
    check("every line on the card is a number the server gave", lines.includes("2 memories") && lines.includes("1 fact") && lines.includes("1 calendar (its secret link goes too)") && lines.includes("1 reminder (1 has not gone off yet)") && cal >= 1 && lines.includes(cal + (cal === 1 ? " old reminder" : " old reminders") + " that a calendar made") && lines.length === 6, JSON.stringify(lines));
    check("Sam is on the list, so his things are not counted", !lines.some((l) => /3 memories|2 facts|2 calendars|2 reminders/.test(l)), JSON.stringify(lines));
    const shown = await innerText(page, "#leftCard");
    const LEAK = /QA Rita|QA Tom|QA Sam|qa-rita-secret-link|example\.com|secret (memory|fact|reminder)|per_/i;   // what the test saved: never what the card says itself ("its secret link goes too")
    check("the card shows numbers only: not one memory, fact, reminder or calendar link, not a name and not an id", !LEAK.test(shown), shown.slice(0, 300));
    check("Clean up is on now", await page.$eval("#leftClean", (b) => !b.disabled));
    await shot(page, "identity-leftovers-desktop");
    await axeRun(page, "Identity: what people she forgot before left behind (desktop)");

    /* the question: the same numbers, what stays, and No deletes nothing */
    await page.$eval("#leftCard", (e) => e.scrollIntoView({ block: "center" }));
    let asked = nextDialog(page, false);
    await page.click("#leftClean");
    let msg = await Promise.race([asked, sleep(8000).then(() => "NO QUESTION WAS ASKED")]);
    const flat = msg.replace(/\n/g, " / ");
    check("the question comes first and counts what will be deleted", /^Clean up what people she forgot before left behind\?\n\nI will delete, for good:\n/.test(msg) && /\u2022 2 memories\n/.test(msg) && /\u2022 1 fact\n/.test(msg) && /\u2022 1 calendar \(its secret link goes too\)\n/.test(msg) && /\u2022 1 reminder \(1 has not gone off yet\)\n/.test(msg), flat);
    check("it says whose they are, what stays and that it cannot be undone", /They belong to 1 person who is not on her list any more, so nobody can use them\./.test(msg) && /Everything of the people on her list stays, and so do shared memories, facts, calendars and reminders\./.test(msg) && /Chats are not saved for one person, so they stay too\./.test(msg) && /This cannot be undone\.$/.test(msg), flat);
    check("it shows numbers only: not one memory, fact, reminder or calendar link, and not a name", !LEAK.test(msg), flat);
    await sleep(600);
    const afterNo = await leftNow();
    check("answering No deletes nothing: the same numbers, the same check, her memories are still there", afterNo.check === one.check && afterNo.memories === 2 && (await mems("person:" + rita.person_id)).length === 2, JSON.stringify(afterNo));
    check("and both buttons work again", await page.$$eval(".left-actions button", (b) => b.every((x) => !x.disabled)));

    /* while the question is open somebody else is forgotten: the server deletes nothing and says so, and the card shows both people */
    page.once("dialog", async (d) => { await api("DELETE", "/v1/identity/people/" + encodeURIComponent(tom.person_id)); await d.accept(); });
    await page.click("#leftClean");
    const changed = await until(async () => /Something changed while you were deciding, so I deleted nothing\. Look at the list again\./.test(await innerText(page, "#leftHint")), 8000, 100);
    check("when somebody else was forgotten meanwhile you are told, and nothing is deleted", !!changed && (await mems("person:" + rita.person_id)).length === 2, await innerText(page, "#leftHint"));
    const both = await until(async () => /^She still keeps things for 2 people who are not on her list any more:/.test((await rowsOf())[0] || ""), 8000, 100);
    const twoLines = await rowsOf();
    check("the card then shows both people, with the new numbers", !!both && twoLines.includes("3 memories") && twoLines.includes("2 facts"), JSON.stringify(twoLines));
    check("a message box says it too, and Clean up is on again", (await toasts(page)).some((t) => /Something changed while you were deciding/.test(t)) && (await page.$eval("#leftClean", (b) => !b.disabled)), JSON.stringify(await toasts(page)));

    /* one request handler for the rest of this section; "mode" says what it pretends */
    await page.setRequestInterception(true);
    let mode = "clean-fails";
    const say = (status, body) => ({ status, contentType: "application/json", body: JSON.stringify(body) });
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (mode === "clean-fails" && r.method() === "POST" && u === "/v1/identity/leftovers/clean") r.respond(say(500, { detail: "I cleaned most of it, but not calendars and reminders. It is still there. Press Clean up again to finish." }));
      else if (mode === "cannot" && r.method() === "GET" && u === "/v1/identity/leftovers") r.respond(say(503, { detail: "This server cannot clean up what forgotten people left behind." }));
      else if (mode === "not-json" && r.method() === "GET" && u === "/v1/identity/leftovers") r.respond(aPage);
      else if (mode === "clean-not-json" && r.method() === "POST" && u === "/v1/identity/leftovers/clean") r.respond(aPage);   // pretended: nothing real is deleted here
      else if (mode === "clean-then-not-json" && r.method() === "POST" && u === "/v1/identity/leftovers/clean") r.respond(say(200, { deleted: { memories: 3 } }));   // pretended: nothing real is deleted here
      else if (mode === "clean-then-not-json" && r.method() === "GET" && u === "/v1/identity/leftovers") r.respond(aPage);
      else r.continue();
    });

    /* the server fails half way: you are told in plain words what is still there, and you can press it again */
    asked = nextDialog(page, true);
    await page.click("#leftClean");
    await Promise.race([asked, sleep(8000)]);
    const failedText = await until(async () => /I cleaned most of it, but not calendars and reminders\. It is still there\. Press Clean up again to finish\./.test(await innerText(page, "#leftHint")), 6000, 100);
    check("when cleaning up fails half way you are told what is still there, in plain words", !!failedText, await innerText(page, "#leftHint"));
    check("and the buttons work again, so you can press it again", !!(await until(async () => page.$$eval(".left-actions button", (b) => b.every((x) => !x.disabled)), 6000, 100)));
    check("a message box says it did not finish", (await toasts(page)).some((t) => /I cleaned most of it, but not calendars and reminders/.test(t)));

    /* an older server cannot look: you are told, nothing is listed, and Clean up stays off */
    mode = "cannot";
    await tap(page, "#leftLook");
    const cannot = await until(async () => /Could not look for what people she forgot before left behind\. This server cannot clean up what forgotten people left behind\./.test(await innerText(page, "#leftHint")), 6000, 100);
    check("when the server cannot look you are told, and nothing is listed", !!cannot && (await rowsOf()).length === 0, await innerText(page, "#leftHint"));
    check("Clean up stays off, so nothing can be sent without numbers on the screen", await page.$eval("#leftClean", (b) => b.disabled));

    /* the server says OK, but with a page that is not JSON (update 13): the card says so, lists nothing, and Clean up stays off.
       Before, the card showed nothing and said nothing. */
    mode = "not-json";
    const sentNow = [];
    const noteSent = (r) => sentNow.push(r.method() + " " + new URL(r.url()).pathname);
    page.on("request", noteSent);
    await tap(page, "#leftLook");
    const notJson = await until(async () => (await innerText(page, "#leftHint")) === "The server answered, but not in a way I can read. Nothing was deleted.", 6000, 100);
    check("when the server answers with a page that is not JSON, the card says so, and nothing is listed", !!notJson && (await rowsOf()).length === 0, await innerText(page, "#leftHint"));
    check("Clean up stays off, Look again works, and nothing that deletes was sent", (await page.$eval("#leftClean", (b) => b.disabled)) && (await page.$eval("#leftLook", (b) => !b.disabled)) && !sentNow.some((x) => !x.startsWith("GET ")), JSON.stringify(sentNow));
    page.off("request", noteSent);

    /* a Clean up that went well, and then a look that gets a page that is not JSON: the card must not say that nothing was deleted.
       The server's answer to the clean up is pretended here, so nothing real is deleted and the later parts still have their numbers. */
    mode = "off";
    await tap(page, "#leftLook");
    await until(async () => /^She still keeps things for 2 people/.test((await rowsOf())[0] || ""), 8000, 100);
    mode = "clean-then-not-json";
    asked = nextDialog(page, true);
    await page.click("#leftClean");
    await Promise.race([asked, sleep(8000)]);
    const afterClean = await until(async () => /^Cleaned up\. Deleted 3 memories, and the rest that was left\. I could not look again\. The server answered, but not in a way I can read\.$/.test(await innerText(page, "#leftHint")), 8000, 100);
    check("after a Clean up the card does not say that nothing was deleted, when it cannot look again", !!afterClean && !/Nothing was deleted/.test(await innerText(page, "#leftHint")), await innerText(page, "#leftHint"));
    check("and it lists nothing, with Clean up off and Look again on", (await rowsOf()).length === 0 && (await page.$eval("#leftClean", (b) => b.disabled)) && (await page.$eval("#leftLook", (b) => !b.disabled)));
    check("the real server still has everything the card showed (the pretended answer deleted nothing)", (await leftNow()).nothing !== true, "the server says nothing is left behind: " + ((await leftNow()).nothing === true));

    /* the Yes, and the clean up step gets a page that is not JSON (update 14): the card must not say "Cleaned up." The look that follows works,
       so the numbers are listed again, and the sentence tells you to look at them. The answer is pretended, so nothing real is deleted. */
    mode = "off";
    await tap(page, "#leftLook");
    await until(async () => /^She still keeps things for 2 people/.test((await rowsOf())[0] || ""), 8000, 100);
    mode = "clean-not-json";
    const toastsBefore = (await toasts(page)).length;   // the step before already showed a "Cleaned up." message: only the new ones count
    asked = nextDialog(page, true);
    await page.click("#leftClean");
    await Promise.race([asked, sleep(8000)]);
    const cannotTellCard = await until(async () => (await innerText(page, "#leftHint")) === "I cannot tell if anything was deleted. Look at the list.", 8000, 100);
    check("when the clean up step gets a page that is not JSON, the card says nobody can tell if anything was deleted", !!cannotTellCard, await innerText(page, "#leftHint"));
    check("it does not say Cleaned up, on the card or in a message box", !/Cleaned up/.test(await innerText(page, "#leftHint")) && !(await toasts(page)).slice(toastsBefore).some((t) => /^Cleaned up/.test(t)) && (await toasts(page)).slice(toastsBefore).some((t) => t === "I cannot tell if anything was deleted. Look at the list."), JSON.stringify((await toasts(page)).slice(toastsBefore)));
    check("and the card looked again: the numbers are listed, with Clean up on", /^She still keeps things for 2 people/.test((await rowsOf())[0] || "") && !(await page.$eval("#leftClean", (b) => b.disabled)), JSON.stringify(await rowsOf()));
    mode = "off";   // from here every request simply goes on (interception stays on: turning it off while a request is in flight breaks that request)

    /* the Yes: both people go, with everything of theirs, and only theirs */
    await tap(page, "#leftLook");
    await until(async () => /^She still keeps things for 2 people/.test((await rowsOf())[0] || ""), 8000, 100);
    asked = nextDialog(page, true);
    await page.click("#leftClean");
    msg = await Promise.race([asked, sleep(8000).then(() => "NO QUESTION WAS ASKED")]);
    check("the second question has the new numbers", /They belong to 2 people who are not on her list any more/.test(msg) && /\u2022 3 memories\n/.test(msg) && /\u2022 2 facts\n/.test(msg), msg.replace(/\n/g, " / "));
    const cleaned = await until(async () => /^Nothing is left behind\./.test((await rowsOf())[0] || ""), 12000, 100);
    check("answering Yes: the card says Nothing is left behind", !!cleaned, JSON.stringify(await rowsOf()));
    const left = await theirThings();
    check("nothing of Rita or Tom is left: no memory, no fact, no reminder, no calendar", left.memories === 0 && left.facts === 0 && left.jobs === 0 && left.feeds === 0, JSON.stringify(left));
    const kept = await snapshot();
    check("and nothing that is not theirs changed: people on the list and their memories, facts, reminders and calendars, and the shared memories", JSON.stringify(kept) === JSON.stringify(before), Object.keys(kept).filter((k) => JSON.stringify(kept[k]) !== JSON.stringify(before[k])).map((k) => k + ": " + JSON.stringify(before[k]) + " -> " + JSON.stringify(kept[k])).join("; "));
    check("Sam's own fact and memories are still his", kept.facts.some((k) => k.includes(sam.person_id)) && kept.sam === 2);
    check("the server agrees that nothing is left behind", (await leftNow()).nothing === true);
    const told = await until(async () => /^Cleaned up\. Deleted 3 memories, 2 facts, 1 calendar and 1 reminder, and the rest that was left\.$/.test(await innerText(page, "#leftHint")), 6000, 100);
    check("the screen says what was deleted, in plain words", !!told, await innerText(page, "#leftHint"));
    check("a message box says it too", (await toasts(page)).some((t) => /^Cleaned up\./.test(t)), JSON.stringify(await toasts(page)));
    check("Clean up is off again, because there is nothing to clean", await page.$eval("#leftClean", (b) => b.disabled));
    await go(page, "home"); await go(page, "identity");
    check("opening the screen again looks again by itself", !!(await until(async () => /^Nothing is left behind\./.test((await rowsOf())[0] || ""), 8000, 100)));
    await axeRun(page, "Identity: nothing left behind (desktop)");
    await ctx.close();

    /* the same card, with numbers, on the narrowest phone: nothing sticks out, and the buttons are big enough to press */
    const uma = await makePerson("QA Uma");
    await makeMemory("QA Uma secret memory", "person:" + uma.person_id);
    await api("POST", "/qa/teach-fact", { person_id: uma.person_id, key: "pet", value: "QA Uma secret fact" });
    await api("POST", "/v1/v5/schedules", { name: "Reminder: QA Uma waiting", prompt: "[reminder:" + uma.person_id + "] QA Uma secret reminder", next_run: inTwoHours });
    await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-uma-secret-link.ics", name: "QA Uma calendar", owner: uma.person_id });
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(uma.person_id));   // forgotten the old way
    made.people = made.people.filter((id) => id !== uma.person_id);
    const phone = await openPage(browser, PHONES[0]);
    await go(phone.page, "identity");
    await until(async () => /^She still keeps things for 1 person/.test((await phone.page.$$eval("#leftList .left-row", (e) => e.map((r) => r.textContent.trim())))[0] || ""), 8000, 100);
    await phone.page.$eval("#leftCard", (e) => e.scrollIntoView({ block: "center" }));
    await sleep(400);
    const fit = await phone.page.evaluate(() => { const c = document.getElementById("leftCard").getBoundingClientRect(); const bs = Array.from(document.querySelectorAll(".left-actions button")).map((b) => b.getBoundingClientRect()); return { inside: c.left >= 0 && c.right <= innerWidth + 1 && document.documentElement.scrollWidth <= innerWidth + 1, tall: bs.every((b) => b.height >= 24 && b.width >= 24), rows: document.querySelectorAll("#leftList .left-row").length }; });
    check("on a 360 px phone the card, with numbers on it, fits the screen and its buttons are big enough to press", fit.inside && fit.tall && fit.rows >= 5, JSON.stringify(fit));
    await shot(phone.page, "identity-leftovers-phone");
    await phone.ctx.close();
    const lastOne = await leftNow();
    await api("POST", "/v1/identity/leftovers/clean", { confirm: true, check: lastOne.check });

    /* tidy up: Sam goes completely (update 10's own way), so the next sections see only Alice and Bob */
    await api("POST", "/v1/identity/people/" + encodeURIComponent(sam.person_id) + "/forget-everything", { confirm: true });
    made.people = made.people.filter((id) => ![rita, tom, sam].some((x) => x.person_id === id));
  });

  /* ------------------------------------------------------------------ a whole server answer that cannot be read (update 14) */
  await section("Identity screen: a server that answers pages that are not JSON", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    const { page, ctx } = await openPage(browser, DESKTOP);
    await page.setRequestInterception(true);
    let mode = "off";
    const sentNow = [];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (r.method() !== "GET") sentNow.push(r.method() + " " + u);
      const all = ["/v1/identity/status", "/v1/identity/people", "/v1/personality/people", "/v1/identity/leftovers"];
      if (mode === "all" && r.method() === "GET" && all.includes(u)) r.respond(aPage);
      else if (mode === "style" && r.method() === "GET" && u === "/v1/personality/people") r.respond(aPage);
      else r.continue();
    });
    const hints = () => page.evaluate(() => Object.fromEntries(["faceHint", "voiceHint", "ownHint", "styleHint", "leftHint"].map((id) => [id, (document.getElementById(id) || { textContent: "" }).textContent.trim()])));

    /* A: the whole server answers pages that are not JSON when the screen opens */
    mode = "all";
    await go(page, "identity");
    const allSaid = await until(async () => { const h = await hints(); return h.faceHint === SAID && h.styleHint === SAID && h.leftHint === SAID + " Nothing was deleted."; }, 8000, 100);
    let h = await hints();
    check("when every answer is a page that is not JSON, the hints say so in the same words", !!allSaid && h.faceHint === SAID && h.voiceHint === SAID && h.ownHint === SAID && h.styleHint === SAID, JSON.stringify(h));
    check("the Clean up card says so too, and says that nothing was deleted (a look deletes nothing)", h.leftHint === SAID + " Nothing was deleted.", h.leftHint);
    check("no hint shows the computer's message", !Object.values(h).some((t) => /Cannot read properties|reading 'people'/.test(t)), JSON.stringify(h));
    check("nothing is listed, Clean up is off, and Look again works", (await page.$$eval("#ownList .own-row", (e) => e.length)) === 0 && (await page.$$eval("#styleList .style-row", (e) => e.length)) === 0 && (await page.$$eval("#leftList .left-row", (e) => e.length)) === 0 && (await page.$eval("#leftClean", (b) => b.disabled)) && !(await page.$eval("#leftLook", (b) => b.disabled)));
    check("nothing was sent that changes anything", sentNow.length === 0, JSON.stringify(sentNow));
    await shot(page, "identity-not-json-desktop");
    await axeRun(page, "Identity: a server that answers pages that are not JSON (desktop)");

    /* the next good answers clear the words */
    mode = "off";
    await go(page, "home"); await go(page, "identity");
    const back = await until(async () => { const x = await hints(); return x.faceHint !== SAID && x.ownHint !== SAID && x.styleHint !== SAID && x.leftHint !== SAID + " Nothing was deleted."; }, 8000, 100);
    check("the next good answers clear the words, and the people are listed again", !!back && (await page.$$eval("#ownList .own-row", (e) => e.length)) >= 2, JSON.stringify(await hints()));

    /* B: only "How she talks to each person" gets a page that is not JSON */
    mode = "style";
    await go(page, "home"); await go(page, "identity");
    const styleSaid = await until(async () => (await hints()).styleHint === SAID, 8000, 100);
    h = await hints();
    check("when only how she talks gets a page that is not JSON, that card says so in the same words, not the computer's message", !!styleSaid && !/Cannot read properties|Could not load how she talks/.test(h.styleHint), JSON.stringify(h));
    check("and the rest of the screen is fine: the people are listed and the other hints are clear", (await page.$$eval("#ownList .own-row", (e) => e.length)) >= 2 && h.faceHint !== SAID && h.ownHint !== SAID, JSON.stringify(h));
    mode = "off";
    await go(page, "home"); await go(page, "identity");
    check("and the card comes back with the next good answer", !!(await until(() => page.$$eval("#styleList .style-row", (e) => e.length >= 3), 8000, 100)) && (await hints()).styleHint !== SAID);
    await ctx.close();
  });

  /* ------------------------------------------------------------------ Identity screen: the camera and microphone buttons, with a server that answers pages that are not JSON (update 16) */
  await section("Identity screen: face and voice when the server answers pages that are not JSON", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    const asJson = (body) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const quinn = { person_id: "per_qa_quinn", name: "QA Quinn" };
    const KEPT = {
      "/v1/identity/face/enroll": { ok: true, person: quinn, samples: 1, quality: { score: 0.9, width: 200 } },
      "/v1/identity/voice/enroll": { ok: true, person: quinn, samples: 1, quality: { speech: 6, seconds: 8 } },
    };
    const { page, ctx } = await openPage(browser, DESKTOP);
    await page.setRequestInterception(true);
    const answer = {};      // path -> "page" (a page that is not JSON) or "kept" (a real yes). Anything else goes on to the real test server.
    let lists = "real";     // "page": the calls that fill the lists get a page too
    const sent = [], reads = { people: 0 };
    const LISTS = ["/v1/identity/status", "/v1/identity/people", "/v1/personality/people", "/v1/identity/leftovers"];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname;
      if (r.method() === "POST") sent.push(u);
      if (r.method() === "GET" && u === "/v1/identity/people") reads.people++;
      if (r.method() === "POST" && answer[u] === "page") r.respond(aPage);
      else if (r.method() === "POST" && answer[u] === "kept") r.respond(asJson(KEPT[u]));
      else if (lists === "page" && r.method() === "GET" && LISTS.includes(u)) r.respond(aPage);
      else r.continue();
    });
    const count = (u) => sent.filter((x) => x === u).length;
    await go(page, "identity");
    await page.evaluate(() => {   // every sentence put on the two prompts is kept, so "never said Done, not even for a moment" can be checked
      window.__said = { face: [], voice: [] };
      for (const [k, id] of [["face", "facePrompt"], ["voice", "voicePrompt"]]) {
        const el = document.getElementById(id);
        new MutationObserver(() => window.__said[k].push(el.textContent.trim())).observe(el, { childList: true, characterData: true, subtree: true });
      }
    });
    const saidOn = (k) => page.evaluate((k) => window.__said[k], k);
    const promptIs = (sel, want, ms) => until(async () => (await innerText(page, sel)) === want, ms, 250);
    const computer = (list) => list.some((x) => /Cannot read properties|undefined|\[object/.test(x));

    /* F: Who is this? */
    answer["/v1/identity/face/verify"] = "page";
    await page.click("#faceCheck");
    const wantFace = "I cannot tell who this is. " + SAID + " Try again.";
    const gotFace = await promptIs("#facePrompt", wantFace, 40000);
    check("Who is this? with a page that is not JSON says it cannot tell, in the same words as the other cards", !!gotFace, await innerText(page, "#facePrompt"));
    check("...and shows no computer message", !computer(await saidOn("face")), JSON.stringify(await saidOn("face")));
    check("...and it asked the server once", count("/v1/identity/face/verify") === 1, count("/v1/identity/face/verify"));
    await page.click("#faceCheck");
    check("...and the button works again: the second press is sent too", !!(await until(() => count("/v1/identity/face/verify") === 2, 15000, 200)) && !!(await promptIs("#facePrompt", wantFace, 40000)));

    /* F: Who is speaking? */
    answer["/v1/identity/voice/verify"] = "page";
    await page.click("#voiceCheck");
    const wantVoice = "I cannot tell who is speaking. " + SAID + " Try again.";
    const gotVoice = await promptIs("#voicePrompt", wantVoice, 60000);
    const voiceSaid = await saidOn("voice");
    check("Who is speaking? with a page that is not JSON says it cannot tell, and does not stay on Checking…", !!gotVoice && voiceSaid[voiceSaid.length - 1] === wantVoice, JSON.stringify(voiceSaid.slice(-3)));
    check("...and shows no computer message", !computer(voiceSaid), JSON.stringify(voiceSaid));
    check("...and it asked the server once", count("/v1/identity/voice/verify") === 1, count("/v1/identity/voice/verify"));
    await shot(page, "identity-face-voice-not-json-desktop");
    await axeRun(page, "Identity: face and voice checks with a page that is not JSON (desktop)");

    /* G: Teach her my face, the answers are pages, the lists can be read: "Look at the list" */
    await page.$eval("#faceName", (e) => { e.value = "QA Quinn"; });
    answer["/v1/identity/face/enroll"] = "page";
    const readsBefore = reads.people, fromFace = (await saidOn("face")).length;
    await page.click("#faceEnroll");
    const wantKeep = "I cannot tell if she kept your face. Look at the list.";
    const gotKeep = await promptIs("#facePrompt", wantKeep, 90000);
    const faceNow = (await saidOn("face")).slice(fromFace);
    check("Teach her my face, when every answer is a page that is not JSON, says it cannot tell and sends you to the list", !!gotKeep, await innerText(page, "#facePrompt"));
    check("...it never said Done or \"I only got\", not even for a moment, and no computer message", !faceNow.some((x) => /^Done\.|I know your face|I only got/.test(x)) && !computer(faceNow), JSON.stringify(faceNow.slice(-6)));
    check("...it said so for every picture while it happened", faceNow.filter((x) => x === "I cannot tell if she kept that picture.").length === 5, JSON.stringify(faceNow));
    check("...all five pictures were sent", count("/v1/identity/face/enroll") === 5, count("/v1/identity/face/enroll"));
    check("...and the list was read again, so there is a list to look at", !!(await until(() => reads.people > readsBefore, 15000, 200)) && (await innerText(page, "#faceHint")) !== SAID, await innerText(page, "#faceHint"));

    /* G: Teach her my voice, the answers are pages, and the lists cannot be read either */
    await page.$eval("#voiceName", (e) => { e.value = "QA Quinn"; });
    answer["/v1/identity/voice/enroll"] = "page";
    lists = "page";
    const fromVoice = (await saidOn("voice")).length;
    await page.click("#voiceEnroll");
    const wantBoth = "I cannot tell if she kept your voice. I could not look again. " + SAID;
    const gotBoth = await promptIs("#voicePrompt", wantBoth, 120000);
    const voiceNow = (await saidOn("voice")).slice(fromVoice);
    check("Teach her my voice, with pages for the answers and for the lists, says it cannot tell and that it could not look again", !!gotBoth, await innerText(page, "#voicePrompt"));
    check("...it said \"Look at the list\" first, and then took it back", voiceNow.includes("I cannot tell if she kept your voice. Look at the list.") && voiceNow[voiceNow.length - 1] === wantBoth, JSON.stringify(voiceNow.slice(-3)));
    check("...it never said Done or \"I only got\", and no computer message", !voiceNow.some((x) => /^Done\.|I know your voice|I only got/.test(x)) && !computer(voiceNow), JSON.stringify(voiceNow.slice(-6)));
    check("...no line has a tick, because nobody can tell that she has it", (await page.$$eval('#voiceLines li[data-s="done"]', (e) => e.length)) === 0);
    check("...all three recordings were sent", count("/v1/identity/voice/enroll") === 3, count("/v1/identity/voice/enroll"));
    await shot(page, "identity-teach-not-json-desktop");
    await axeRun(page, "Identity: Teach her my voice with pages that are not JSON (desktop)");
    /* the long sentences, on a small phone */
    await page.setViewport({ width: 360, height: 740, deviceScaleFactor: 1, isMobile: false, hasTouch: false });   // not "mobile": switching that makes Chrome reload the page, and the page keeps the people and the words
    await sleep(400);
    const fit = await page.evaluate(() => {
      const box = (id) => { const r = document.getElementById(id).getBoundingClientRect(); return { left: Math.round(r.left), right: Math.round(r.right) }; };
      return { face: box("facePrompt"), voice: box("voicePrompt"), width: window.innerWidth, page: document.documentElement.scrollWidth };
    });
    check("on a 360 px phone the long sentences fit inside the screen, and the page does not scroll sideways", fit.face.left >= 0 && fit.face.right <= fit.width + 1 && fit.voice.left >= 0 && fit.voice.right <= fit.width + 1 && fit.page <= fit.width + 1, JSON.stringify(fit));
    await shot(page, "identity-teach-not-json-phone");
    await axeRun(page, "Identity: Teach her my voice with pages that are not JSON (360 px phone)");
    await page.setViewport({ width: DESKTOP.width, height: DESKTOP.height, deviceScaleFactor: 1, isMobile: false, hasTouch: false });
    lists = "real";

    /* what was good before is still good: a real yes says Done */
    answer["/v1/identity/face/enroll"] = "kept";
    const fromDone = (await saidOn("face")).length;
    await page.click("#faceEnroll");
    const doneSaid = await promptIs("#facePrompt", "Done. I know your face now, QA Quinn.", 90000);
    check("a real yes from the server still says Done, and says nothing about not being able to tell", !!doneSaid && !(await saidOn("face")).slice(fromDone).some((x) => /I cannot tell/.test(x)), await innerText(page, "#facePrompt"));
    await ctx.close();
  });

  /* ------------------------------------------------------------------ Your PC screen: start, end and an action, when the answer is a page */
  await section("Your PC screen: pages that are not JSON", async () => {
    /* Update 17. IRAS.api gives back null for a page that is not JSON. "Start session" read s.mode of that null and showed the computer's
       message "Cannot read properties of null (reading 'mode')", after throwing away the session the window held. The real test server makes
       the real sessions (so the real answer is checked: its id, its key and its level). The pages are put in by the test, one place at a
       time. The PC is a pretend one: it is paired (and online for 65 seconds after that), and the answers of its actions are made by the test. */
    const SAID = "The server answered, but not in a way I can read.";
    const WHICH_PC = "I cannot tell which PC is online. " + SAID + " Try again.";
    const WHAT = "I cannot tell what happened on the PC. " + SAID;
    const CAREFUL = " If it changes something, look at the PC before you run it again.";
    const NOT_ENDED = "The session is gone from this window, but I cannot tell if the server ended it. " + SAID + " It ends by itself when its time is up.";
    const notStarted = (span) => "I cannot tell if a session started. " + SAID + " This window did not get one. If the server did start one, it ends by itself in at most " + span + ". Try again.";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    const asJson = (body) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const PICTURE = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";   // a picture of one dot
    const pair = () => api("POST", "/v1/devices/pair", { device_id: "qa-pc-00000001", display_name: "QA PC", platform: "windows", capabilities: ["screen_preview"], app_version: "qa", remote_protocol: 1 });
    const openSessions = async () => ((await api("GET", "/v1/remote/sessions")).sessions || []).filter((s) => !s.revoked_at && !s.expired).map((s) => s.session_id);
    const endAll = async () => { for (const id of await openSessions()) { try { await api("DELETE", "/v1/remote/sessions/" + id); } catch (e) { /* best effort */ } } };
    await pair();
    const { page, ctx } = await openPage(browser, DESKTOP);
    await page.setRequestInterception(true);
    const answer = {};     // "METHOD /path" -> "page" (OK, but not JSON) or a function that makes the JSON. Anything else goes on to the real test server.
    const sent = [];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname, key = r.method() + " " + u;
      if (u === "/v1/devices" || u.startsWith("/v1/remote/")) sent.push(key);
      const a = answer[key] || (u.startsWith("/v1/remote/sessions/") ? answer[r.method() + " /v1/remote/sessions/*"] : undefined);
      if (a === "page") r.respond(aPage);
      else if (typeof a === "function") r.respond(asJson(a(r)));
      else r.continue();
    });
    const count = (key) => sent.filter((x) => x === key).length;
    const ended = () => sent.filter((x) => x.startsWith("DELETE /v1/remote/sessions/")).length;
    await go(page, "pc");
    await page.evaluate(() => {   // every sentence put on the five lines is kept, so "never said that, not even for a moment" can be checked
      window.__saidPc = { hint: [], device: [], screen: [], direct: [], master: [] };
      for (const [k, id] of [["hint", "pcHint"], ["device", "pcDevice"], ["screen", "screenInfo"], ["direct", "directOut"], ["master", "masterOut"]]) {
        const el = document.getElementById(id);
        new MutationObserver(() => window.__saidPc[k].push(el.textContent.trim())).observe(el, { childList: true, characterData: true, subtree: true });
      }
    });
    const saidOn = (k) => page.evaluate((k) => window.__saidPc[k].slice(), k);
    const lineIs = (sel, want, ms = 20000) => until(async () => (await innerText(page, sel)) === want, ms, 150);
    const badgeIs = (re) => until(async () => re.test(await innerText(page, "#pcBadge")), 20000, 150);
    const stored = () => page.evaluate(() => { try { return JSON.parse(sessionStorage.getItem("iras-remote-session") || "null"); } catch (e) { return null; } });
    const okQuestion = async () => { await page.waitForSelector("#pcAskDlg[open]", { timeout: 10000 }); await page.click("#pcAskOk"); };
    const startNow = async () => { await pair(); await page.click("#pcStart"); await okQuestion(); };   // press Start session and say yes to the question
    const typeAction = (name) => page.$eval("#directAction", (e, n) => { e.value = n; e.dispatchEvent(new Event("input", { bubbles: true })); }, name);
    const computer = (list) => list.some((x) => /Cannot read properties|undefined|\[object/.test(x));

    /* which PC is online */
    check("the screen finds the pretend PC, with the real server", !!(await lineIs("#pcDevice", "QA PC is online.")), await innerText(page, "#pcDevice"));
    answer["GET /v1/devices"] = "page";
    const fromDevice = (await saidOn("device")).length;
    await page.click("#pcRescan");
    check("Look for my PC again, when the list is a page that is not JSON, says it cannot tell which PC is online", !!(await lineIs("#pcDevice", WHICH_PC)), await innerText(page, "#pcDevice"));
    const deviceNow = (await saidOn("device")).slice(fromDevice);
    check("...it never said \"No paired PC is online\", not even for a moment, and no computer message", !deviceNow.some((x) => /No paired/.test(x)) && !computer(deviceNow), JSON.stringify(deviceNow));
    delete answer["GET /v1/devices"];
    await pair();
    await page.click("#pcRescan");
    check("...and when the list can be read again it says the PC is online", !!(await lineIs("#pcDevice", "QA PC is online.")), await innerText(page, "#pcDevice"));

    /* a start the server can answer: the real answer has to pass the page's own look at it */
    await startNow();
    check("Start session with the real server still works, and the badge shows the session", !!(await badgeIs(/^Look only · \d+ min left$/)), await innerText(page, "#pcBadge"));
    const held = await stored();
    check("...the window holds what the server made: its id, its key and its level", !!held && typeof held.session_id === "string" && !!held.session_token && held.mode === "read_only", JSON.stringify(held && Object.keys(held)));
    check("...the server lists that session as open", !!held && (await openSessions()).includes(held.session_id));
    check("...Start session is hidden and End session is shown", (await page.$eval("#pcStart", (e) => e.hidden)) === true && (await page.$eval("#pcEnd", (e) => e.hidden)) === false);

    /* the picture */
    answer["POST /v1/remote/invoke"] = "page";
    await page.click("#screenButton");
    check("Show my screen, when the PC's answer is a page that is not JSON, says it cannot tell what happened", !!(await lineIs("#screenInfo", WHAT)), await innerText(page, "#screenInfo"));
    const screenNow = await saidOn("screen");
    check("...it never said \"The PC sent no picture.\", no computer message, and no picture is shown", !screenNow.some((x) => /sent no picture/.test(x)) && !computer(screenNow) && (await page.$eval("#screenImg", (e) => e.hidden)) === true, JSON.stringify(screenNow));
    answer["POST /v1/remote/invoke"] = () => ({ ok: true, result: { base64: PICTURE, mime: "image/png", source_width: 1920, source_height: 1080 } });
    await page.click("#screenButton");
    check("...and an answer that can be read shows the picture, as before", !!(await until(() => page.$eval("#screenImg", (e) => !e.hidden && e.src.startsWith("data:image/png;base64,")), 15000, 150)) && /^Updated /.test(await innerText(page, "#screenInfo")), await innerText(page, "#screenInfo"));

    /* an action that only looks */
    answer["POST /v1/remote/invoke"] = "page";
    await typeAction("system_info");
    await page.click("#runDirect");
    check("Run, for an action that only looks, with a page for the answer, says it cannot tell what happened", !!(await lineIs("#directOut", "Error: " + WHAT)), await innerText(page, "#directOut"));
    const directNow = await saidOn("direct");
    check("...it never printed an empty answer, and no computer message", !directNow.some((x) => x === "{}") && !computer(directNow), JSON.stringify(directNow));

    /* End session with the real server, then a Control session for an action that may change something */
    delete answer["POST /v1/remote/invoke"];
    await page.click("#pcEnd");
    check("End session with the real server still says Session ended., and the server really ended it", !!(await until(async () => (await toasts(page)).includes("Session ended."), 10000, 150)) && !(await openSessions()).includes(held.session_id));
    await page.click('#pcModes input[value="control"]');
    await startNow();
    check("a Control session starts with the real server", !!(await badgeIs(/^Control · \d+ min left$/)), await innerText(page, "#pcBadge"));
    answer["POST /v1/remote/invoke"] = "page";
    await typeAction("open_app");
    await page.click("#runDirect");
    check("Run, for an action that may change something, with a page for the answer, says to look at the PC before running it again", !!(await lineIs("#directOut", "Error: " + WHAT + CAREFUL)), await innerText(page, "#directOut"));
    delete answer["POST /v1/remote/invoke"];

    /* End session, when the answer is a page: the server never got it, and the page says it cannot tell */
    const controlId = (await stored()).session_id;
    answer["DELETE /v1/remote/sessions/*"] = "page";
    const toastsBefore = (await toasts(page)).length;
    await page.click("#pcEnd");
    check("End session, when the answer is a page that is not JSON, says the session is gone from this window and that it cannot tell if the server ended it", !!(await until(async () => (await toasts(page)).includes(NOT_ENDED), 10000, 150)), JSON.stringify((await toasts(page)).slice(toastsBefore)));
    check("...it never said \"Session ended.\"", !(await toasts(page)).slice(toastsBefore).includes("Session ended."), JSON.stringify((await toasts(page)).slice(toastsBefore)));
    check("...the window let go of the session, as before", (await stored()) === null && (await innerText(page, "#pcBadge")) === "No session");
    check("...and it was right to say it cannot tell: the server still has the session open, because the page never reached it", (await openSessions()).includes(controlId));
    delete answer["DELETE /v1/remote/sessions/*"];
    await endAll();

    /* Start session, when the answer is a page */
    answer["POST /v1/remote/sessions"] = "page";
    await page.click('#pcModes input[value="read_only"]');
    const openBefore = (await openSessions()).length, postsBefore = count("POST /v1/remote/sessions");
    await startNow();
    check("Start session, when the answer is a page that is not JSON, says it cannot tell if a session started", !!(await lineIs("#pcHint", notStarted("30 minutes"))), await innerText(page, "#pcHint"));
    const hintNow = await saidOn("hint");
    check("...and shows no computer message, not even for a moment", !computer(hintNow), JSON.stringify(hintNow));
    check("...the window holds no session, and shows Start session again", (await stored()) === null && (await innerText(page, "#pcBadge")) === "No session" && (await page.$eval("#pcStart", (e) => !e.hidden)));
    check("...and the server really has no new session, because the page never reached it", (await openSessions()).length === openBefore);
    await startNow();
    check("...the button works again: the second press is sent too, and says the same", !!(await until(() => count("POST /v1/remote/sessions") === postsBefore + 2, 10000, 150)) && !!(await lineIs("#pcHint", notStarted("30 minutes"))));

    /* a session the window already holds is not thrown away by a start that cannot be read (Attach Master Session starts a new one) */
    delete answer["POST /v1/remote/sessions"];
    await startNow();
    check("a Look only session starts again, with the real server", !!(await badgeIs(/^Look only · \d+ min left$/)), await innerText(page, "#pcBadge"));
    const old = await stored();
    answer["GET /v1/remote/policy"] = () => ({ cap: "CRITICAL", modes: { read_only: true, control: true, full: true }, actions: [] });   // the test server's own limit is Control, and a Master session is Full
    answer["POST /v1/remote/invoke"] = (r) => ({ ok: true, result: JSON.parse(r.postData()).action === "system_info" ? { user: "qa" } : { text: JSON.stringify({ enabled: true, persistent: true, allow_shell: false, allow_power: false, autonomous: false }) } });
    await go(page, "home");
    await go(page, "pc");   // coming back asks for the server's limit again
    answer["POST /v1/remote/sessions"] = "page";
    const endedBefore = ended();
    await page.click("#masterEnable");
    await okQuestion();
    check("Attach Master Session, when the new session's answer is a page, says it cannot tell if a session started", !!(await lineIs("#masterOut", "Master error: " + notStarted("30 minutes"))), await innerText(page, "#masterOut"));
    const still = await stored();
    check("...the session the window already held is still held (it is not forgotten, so it can still be ended)", !!still && !!old && still.session_id === old.session_id && /^Look only/.test(await innerText(page, "#pcBadge")) && (await page.$eval("#pcEnd", (e) => !e.hidden)), JSON.stringify(still && still.session_id));
    check("...and nothing was ended on the server", ended() === endedBefore && !!old && (await openSessions()).includes(old.session_id));
    delete answer["POST /v1/remote/sessions"]; delete answer["POST /v1/remote/invoke"]; delete answer["GET /v1/remote/policy"];
    await page.click("#pcEnd");
    // the window lets go of the session first and asks the server after that (on purpose), so the badge can say "No session" a moment before the server has ended it: wait for the server
    check("...and it can still be ended, with the real server", !!(await badgeIs(/^No session$/)) && !!old && !!(await until(async () => !(await openSessions()).includes(old.session_id), 10000, 150)));

    /* every long sentence at once, on a small phone */
    await pair();
    await go(page, "home");
    await go(page, "pc");   // the page was given a made-up limit above, and keeps it until it asks again
    answer["POST /v1/remote/sessions"] = "page";
    const invokesBefore = count("POST /v1/remote/invoke");
    await page.click("#pcStart"); await okQuestion();
    await lineIs("#pcHint", notStarted("30 minutes"));
    await page.click("#screenButton"); await okQuestion();
    const screenSaid = await lineIs("#screenInfo", notStarted("30 minutes"));
    await typeAction("open_app");
    await page.click("#runDirect"); await okQuestion();
    const directSaid = await lineIs("#directOut", "Error: " + notStarted("30 minutes"));
    await page.click("#masterRefresh");
    const masterSaid = await lineIs("#masterOut", "Master status error: " + notStarted("5 minutes"));
    answer["GET /v1/devices"] = "page";
    await page.click("#pcRescan");
    const deviceSaid = await lineIs("#pcDevice", WHICH_PC);
    check("the buttons that start a session for you (Show my screen, Run, Check the PC) say the same words, and nothing was sent to the PC", !!screenSaid && !!directSaid && !!masterSaid && count("POST /v1/remote/invoke") === invokesBefore && !(await saidOn("screen")).some((x) => /Cannot read properties|undefined/.test(x)));
    await shot(page, "pc-not-json-desktop");
    await axeRun(page, "Your PC: the sentences for pages that are not JSON (desktop)");
    await page.setViewport({ width: 360, height: 740, deviceScaleFactor: 1, isMobile: false, hasTouch: false });   // not "mobile": switching that makes Chrome reload the page
    await sleep(400);
    const fit = await page.evaluate(() => {
      const box = (id) => { const r = document.getElementById(id).getBoundingClientRect(); return { id, left: Math.round(r.left), right: Math.round(r.right) }; };
      return { boxes: ["pcHint", "screenInfo", "directOut", "masterOut", "pcDevice"].map(box), width: window.innerWidth, page: document.documentElement.scrollWidth };
    });
    check("on a 360 px phone the long sentences fit inside the screen, and the page does not scroll sideways", fit.boxes.every((b) => b.left >= 0 && b.right <= fit.width + 1) && fit.page <= fit.width + 1, JSON.stringify(fit));
    await shot(page, "pc-not-json-phone");
    await axeRun(page, "Your PC: the sentences for pages that are not JSON (360 px phone)");
    await page.setViewport({ width: DESKTOP.width, height: DESKTOP.height, deviceScaleFactor: 1, isMobile: false, hasTouch: false });
    for (const k of Object.keys(answer)) delete answer[k];
    await endAll();
    await ctx.close();
  });

  /* ------------------------------------------------------------------ Check everything: the two questions about forgetting */
  await section("Check everything: what is left behind and what Forget completely would delete", async () => {
    /* Update 12. Check everything has two lines that only ask: "Left behind" (GET /v1/identity/leftovers) and "Forget completely"
       (GET /v1/identity/people, then GET .../forget-preview for each person, ten at most). The real page asks the real server code, so
       every number is the server's own, and the test also looks at what is NOT changed afterwards: nothing. An older server, a server
       that cannot, a failing server and a person forgotten while the question is open are acted by this test: it answers those two
       questions itself (404, 503, 500) and leaves every other request alone. */
    const leftNow = () => api("GET", "/v1/identity/leftovers");
    const peopleNow = async () => (await api("GET", "/v1/identity/people")).people;
    const previewOf = (id) => api("GET", "/v1/identity/people/" + encodeURIComponent(id) + "/forget-preview");
    const start = await leftNow();
    if (!start.nothing) await api("POST", "/v1/identity/leftovers/clean", { confirm: true, check: start.check });   // a clean start, whatever the sections before left

    /* what the lines should say, written here from the plain words of the checklist (not from the script) */
    const n1 = (n, one, many) => n + " " + (n === 1 ? one : many);
    const joined = (xs) => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]);
    const addUp = async (ids) => {
      const t = { faces: 0, voices: 0, memories: 0, facts: 0, calendars: 0, reminders: 0, waiting: 0, fromCalendars: 0, styles: 0 };
      for (const id of ids) {
        const v = await previewOf(id);
        t.faces += v.faces; t.voices += v.voices; t.memories += v.memories; t.facts += v.facts; t.calendars += v.calendars;
        t.reminders += v.reminders; t.waiting += v.reminders_waiting; t.fromCalendars += v.calendar_reminders; t.styles += v.style ? 1 : 0;
      }
      return { t, asked: ids.length };
    };
    const forgetSay = ({ t, asked }, everyone) => {
      const items = [];
      if (t.faces) items.push(n1(t.faces, "face picture", "face pictures"));
      if (t.voices) items.push(n1(t.voices, "voice recording", "voice recordings"));
      if (t.memories) items.push(n1(t.memories, "memory", "memories"));
      if (t.facts) items.push(n1(t.facts, "fact", "facts"));
      if (t.calendars) items.push(n1(t.calendars, "calendar", "calendars"));
      if (t.reminders) items.push(n1(t.reminders, "reminder", "reminders") + (t.waiting ? " (" + t.waiting + (t.waiting === 1 ? " has" : " have") + " not gone off yet)" : ""));
      if (t.fromCalendars) items.push(n1(t.fromCalendars, "reminder", "reminders") + " that calendars made");
      if (t.styles) items.push("how she talks to " + n1(t.styles, "person", "people"));
      return "Asked about " + n1(asked, "person", "people") + (everyone > 10 ? " (the first 10 of " + everyone + ")" : "") + ". The server answered each time. " +
        "Forget completely would delete, all together: " + (joined(items) || "nothing but their names") + ". Nothing was deleted.";
    };
    const TOO_OLD = "Push the new version to GitHub and let Render redeploy. Then check again.";
    const LINE_IDS = ["server", "token", "ai", "database", "voice", "face", "voiceid", "leftbehind", "forgetq", "calendar", "rightnow", "pc", "mic", "cam", "listen"];
    const finished = (page) => until(() => page.evaluate(() => { const b = document.getElementById("checkRun"); return !!b && !b.disabled && document.querySelectorAll("#checkList .check-row").length === 15 && !document.querySelector('#checkList [data-state="wait"]'); }), 120000, 300);
    const lineOf = (page, id) => page.$eval('#checkList [data-check="' + id + '"]', (e) => ({ state: e.dataset.state, say: e.querySelector(".check-say").textContent, fix: (e.querySelector(".check-fix") || { textContent: "" }).textContent.replace(/^What to do: /, "") }));
    const runAgain = async (page) => { await page.evaluate(() => IRAS.check.run()); await finished(page); };
    const watch = (page) => { const seen = []; page.on("request", (r) => { const u = new URL(r.url()); if (u.origin === new URL(BASE).origin) seen.push({ method: r.method(), path: u.pathname }); }); return seen; };
    const previews = (seen) => seen.filter((r) => /^\/v1\/identity\/people\/[^/]+\/forget-preview$/.test(r.path)).map((r) => r.path);
    const world = async () => JSON.stringify({
      memories: (await mems("")).map((m) => m.memory_id).sort(), jobs: (await jobs()).map((j) => j.job_id).sort(), feeds: (await feeds()).map((f) => f.feed_id).sort(),
      people: (await peopleNow()).map((p) => p.person_id).sort(), facts: (await api("GET", "/qa/fact-keys")).keys.slice().sort(), left: await leftNow(),
    });
    const inTwoHours = new Date(Date.now() + 2 * 3600 * 1000).toISOString().replace(/\.\d{3}Z$/, "+00:00");
    const giveThings = async (who, tag) => {
      await makeMemory("QA " + tag + " secret memory one", "person:" + who.person_id);
      await makeMemory("QA " + tag + " secret memory two", "person:" + who.person_id);
      await api("POST", "/qa/teach-fact", { person_id: who.person_id, key: "pet", value: "QA " + tag + " secret fact" });
      await api("POST", "/v1/v5/schedules", { name: "Reminder: QA " + tag + " waiting", prompt: "[reminder:" + who.person_id + "] QA " + tag + " secret reminder", next_run: inTwoHours });
      await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-" + tag.toLowerCase() + "-secret-link.ics", name: "QA " + tag + " calendar", owner: who.person_id });
      await api("POST", "/qa/teach-style", { person_id: who.person_id, text: "make it short and simple", times: 4 });   // how she talks to this person
    };
    const LEAK = /QA (Alice|Bob|Dora|Rita|Filler)|secret (memory|fact|reminder)|qa-[a-z]+-secret-link|example\.com|per_[0-9a-f]|https?:\/\//i;

    /* ---- 1. nobody was forgotten the old way; Alice, Bob and Dora are on the list, Dora with things of her own ---- */
    const before = await addUp((await peopleNow()).map((p) => p.person_id));
    const dora = await makePerson("QA Dora");
    await giveThings(dora, "Dora");
    const ids = (await peopleNow()).map((p) => p.person_id);
    const withDora = await addUp(ids);
    check("the server's own numbers grow by exactly what Dora was given: 2 memories, 1 fact, 1 calendar, 1 reminder waiting, the reminders her calendar made, and how she talks to her",
      ids.length === 3 && withDora.t.styles === before.t.styles + 1 && withDora.t.memories === before.t.memories + 2 && withDora.t.facts === before.t.facts + 1 && withDora.t.calendars === before.t.calendars + 1 &&
      withDora.t.reminders === before.t.reminders + 1 && withDora.t.waiting === before.t.waiting + 1 && withDora.t.fromCalendars > before.t.fromCalendars, JSON.stringify({ before, withDora }));

    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "settings");
    const worldBefore = await world();
    const seen = watch(page);
    await tap(page, "#checkRun");   // the real button, pressed like a person presses it
    await finished(page);
    const order = await page.$$eval("#checkList .check-row", (els) => els.map((e) => e.dataset.check));
    check("on the screen there are fifteen lines, and the two new ones come after Voice ID and before Calendar", JSON.stringify(order) === JSON.stringify(LINE_IDS), JSON.stringify(order));
    const left0 = await lineOf(page, "leftbehind"), forget0 = await lineOf(page, "forgetq");
    check("Left behind says OK: Nothing is left behind, and has nothing to tell you to do", left0.state === "ok" && left0.say === "Nothing is left behind. Everything private she keeps belongs to someone on her list." && left0.fix === "", JSON.stringify(left0));
    check("Forget completely says OK and adds up, in plain words, what the server says it would delete for every person on her list", forget0.state === "ok" && forget0.fix === "" && forget0.say === forgetSay(withDora, ids.length), JSON.stringify({ got: forget0, want: forgetSay(withDora, ids.length) }));
    check("that sum includes Dora's own things, not only Alice's and Bob's", forget0.say.includes(n1(withDora.t.memories, "memory", "memories")) && withDora.t.memories >= 2, forget0.say);
    check("pressing Run checks changed nothing: not one memory, reminder, calendar, fact or person, and what is left behind is the same", (await world()) === worldBefore);
    const reads = seen.filter((r) => /^\/v1\/identity\//.test(r.path) && r.path !== "/v1/identity/status");
    const wantReads = ["/v1/identity/leftovers", "/v1/identity/people"].concat(ids.map((id) => "/v1/identity/people/" + id + "/forget-preview")).sort();
    check("the page asked exactly those questions, each one a plain GET: not one request that deletes was sent", reads.every((r) => r.method === "GET") && JSON.stringify(reads.map((r) => r.path).sort()) === JSON.stringify(wantReads), JSON.stringify(reads));
    check("the only request that was not a plain read is the one tiny speech request that Check everything always made", seen.filter((r) => r.method !== "GET").map((r) => r.method + " " + r.path).join() === "POST /v1/tts", JSON.stringify(seen.filter((r) => r.method !== "GET")));
    const report = await page.evaluate(() => IRAS.check.report());
    const cardText = await innerText(page, "#checkCard");
    check("the card on Settings says what the two new lines ask, and that they only ask and never delete", cardText.includes("what people she forgot before left behind") && cardText.includes("what Forget completely would delete") && cardText.includes("only ask, they never delete"), cardText.slice(0, 400));
    check("the report has both lines, and holds no name, no id, no secret text, no address and no token", /\n\[OK\] Left behind: /.test(report) && /\n\[OK\] Forget completely: /.test(report) && !LEAK.test(report) && !report.includes(TOKEN), report.slice(0, 500));
    await page.$eval('#checkList [data-check="leftbehind"]', (e) => e.scrollIntoView({ block: "center" }));   // so the picture shows the two new lines
    await sleep(300);
    await shot(page, "check-everything-forget-lines-desktop");
    await axeRun(page, "Settings: Check everything with the two new lines (desktop)");

    /* ---- 2. somebody was forgotten the old way: Left behind says to look, with the same numbers as the card, and deletes nothing ---- */
    const rita = await makePerson("QA Rita");
    await giveThings(rita, "Rita");
    await api("DELETE", "/v1/identity/people/" + encodeURIComponent(rita.person_id));   // the old way: she goes from the list, her things stay
    made.people = made.people.filter((id) => id !== rita.person_id);
    const one = await leftNow(), worldB = await world();
    seen.length = 0;
    await runAgain(page);
    const left1 = await lineOf(page, "leftbehind"), cal = one.calendar_reminders;
    const leftSay = (o) => {
      const items = [];
      if (o.memories) items.push(n1(o.memories, "memory", "memories"));
      if (o.facts) items.push(n1(o.facts, "fact", "facts"));
      if (o.calendars) items.push(n1(o.calendars, "calendar", "calendars"));
      if (o.reminders) items.push(n1(o.reminders, "reminder", "reminders") + (o.reminders_waiting ? " (" + o.reminders_waiting + (o.reminders_waiting === 1 ? " has" : " have") + " not gone off yet)" : ""));
      if (o.calendar_reminders) items.push(n1(o.calendar_reminders, "old reminder", "old reminders") + " that a calendar made");
      if (o.phone_messages) items.push(n1(o.phone_messages, "phone message", "phone messages"));
      if (o.notices) items.push(n1(o.notices, "old reminder notice", "old reminder notices"));
      if (o.styles) items.push("how she talked to " + n1(o.styles, "person", "people"));
      return (o.people ? "She still keeps things for " + n1(o.people, "person who is", "people who are") + " not on her list any more: " : "Only old reminder notices are left: ") + joined(items) + ".";
    };
    const wantLeft = leftSay(one);
    check("the server counts what Rita left as the test made it: 1 person, 2 memories, 1 fact, 1 calendar, 1 reminder waiting", one.people === 1 && one.memories === 2 && one.facts === 1 && one.calendars === 1 && one.reminders === 1 && one.reminders_waiting === 1 && cal >= 1, JSON.stringify(one));
    check("Left behind now says to look at this, with those numbers and nothing else", left1.state === "warn" && left1.say === wantLeft, JSON.stringify({ got: left1.say, want: wantLeft }));
    check("it says where to clean up, and to leave it alone if the numbers surprise you", left1.fix === "Open Identity, look at the card \"Left behind by people she forgot before\", and press Clean up if the numbers are what you expect. If they surprise you, do not press it, and tell me.", left1.fix);
    check("Forget completely does not count Rita, because she is not on the list", (await lineOf(page, "forgetq")).say === forgetSay(withDora, ids.length));
    check("nothing was deleted by asking: Rita's memories, fact, reminder and calendar are all still there, and the question says the same", (await world()) === worldB);
    check("no request that deletes was sent this time either", seen.every((r) => r.method === "GET" || (r.method === "POST" && r.path === "/v1/tts")) && !seen.some((r) => /leftovers\/clean|forget-everything/.test(r.path)), JSON.stringify(seen.filter((r) => r.method !== "GET")));
    await go(page, "identity");
    const cardRows = await until(async () => { const r = await page.$$eval("#leftList .left-row", (els) => els.map((e) => e.textContent.replace(/\s+/g, " ").trim())); return /^She still keeps things for 1 person/.test(r[0] || "") ? r : false; }, 8000, 100);
    const same = ["2 memories", "1 fact", "1 reminder (1 has not gone off yet)"];
    check("the card on Identity shows the same numbers as the line", !!cardRows && same.every((s) => cardRows.includes(s) && left1.say.includes(s)), JSON.stringify(cardRows));
    await go(page, "settings");

    /* the longest lines (numbers, and what to do) on the narrowest phone */
    const phone = await openPage(browser, PHONES[0]);
    await go(phone.page, "settings");
    await tap(phone.page, "#checkRun");
    await finished(phone.page);
    await phone.page.$eval('#checkList [data-check="leftbehind"]', (e) => e.scrollIntoView({ block: "center" }));
    await sleep(400);
    const fit = await phone.page.evaluate(() => {
      const rowsOf = ["leftbehind", "forgetq"].map((id) => document.querySelector('#checkList [data-check="' + id + '"]'));
      return {
        rows: rowsOf.length, inside: rowsOf.every((r) => { const b = r.getBoundingClientRect(); return b.left >= 0 && b.right <= window.innerWidth + 1; }),
        notCut: rowsOf.every((r) => r.scrollWidth <= r.clientWidth + 1), noSideways: document.documentElement.scrollWidth <= window.innerWidth + 1,
        warn: rowsOf[0].dataset.state,
      };
    });
    check("on a 360 px phone the two lines, one with numbers and what to do, fit the screen: nothing sticks out and nothing is cut off", fit.rows === 2 && fit.inside && fit.notCut && fit.noSideways && fit.warn === "warn", JSON.stringify(fit));
    await shot(phone.page, "check-everything-forget-lines-phone");
    await phone.ctx.close();

    await api("POST", "/v1/identity/leftovers/clean", { confirm: true, check: one.check });
    await runAgain(page);
    const left2 = await lineOf(page, "leftbehind");
    check("after Clean up, the line says Nothing is left behind again", left2.state === "ok" && /^Nothing is left behind\./.test(left2.say), JSON.stringify(left2));

    /* ---- 3. more than ten people: only the first ten are asked, in order, and the line says so ---- */
    for (let i = 1; i <= 9; i++) await makePerson("QA Filler " + i);
    const many = (await peopleNow()).map((p) => p.person_id);
    seen.length = 0;
    await runAgain(page);
    const forgetMany = await lineOf(page, "forgetq");
    const wantMany = forgetSay(await addUp(many.slice(0, 10)), many.length);
    check("with " + many.length + " people, Forget completely says OK and that it asked about the first 10 of them", many.length >= 12 && forgetMany.state === "ok" && forgetMany.say === wantMany && /^Asked about 10 people \(the first 10 of \d+\)\./.test(forgetMany.say), JSON.stringify({ got: forgetMany.say, want: wantMany }));
    check("exactly ten questions were asked, for the first ten people, one after the other", JSON.stringify(previews(seen)) === JSON.stringify(many.slice(0, 10).map((id) => "/v1/identity/people/" + id + "/forget-preview")), JSON.stringify(previews(seen)));
    await ctx.close();

    /* ---- 4. a server that is older, one that cannot, one that fails, and a person forgotten while it asks ---- */
    const lies = await openPage(browser, DESKTOP);
    await go(lies.page, "settings");
    let mode = "old", goneId = "";
    const asked = [];
    await lies.page.setRequestInterception(true);
    lies.page.on("request", (r) => {
      const u = new URL(r.url());
      const isLeft = r.method() === "GET" && u.pathname === "/v1/identity/leftovers";
      const isPreview = r.method() === "GET" && /^\/v1\/identity\/people\/[^/]+\/forget-preview$/.test(u.pathname);
      if (mode === "nobody" && r.method() === "GET" && u.pathname === "/v1/identity/people") return r.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ people: [] }) });
      if (mode === "refused" && r.method() === "GET" && u.pathname === "/v1/providers/status") return r.respond({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Unauthorized" }) });   // the token check is the one that is refused
      if (!isLeft && !isPreview) return r.continue();
      asked.push(u.pathname);
      const say = (status, body, type = "application/json") => r.respond({ status, contentType: type, body: type === "application/json" ? JSON.stringify(body) : body });
      if (mode === "old") return say(404, { detail: "Not Found" });
      if (mode === "cannot") return say(503, { detail: isLeft ? "This server cannot clean up what forgotten people left behind." : "This server cannot forget everything about a person." });
      if (mode === "broken") return say(500, "oops", "text/plain");
      if (mode === "blank") return say(200, "<html><body>Service is waking up</body></html>", "text/html");   // answers, but not with JSON
      if (mode === "gone" && isPreview && !goneId) { goneId = u.pathname.split("/")[4]; return say(404, { detail: "I do not know that person." }); }
      return r.continue();
    });
    const tryMode = async (m) => { mode = m; goneId = ""; asked.length = 0; await runAgain(lies.page); return { left: await lineOf(lies.page, "leftbehind"), forget: await lineOf(lies.page, "forgetq") }; };
    const countPreviews = () => asked.filter((p) => /forget-preview$/.test(p)).length;

    for (const m of ["old", "cannot"]) {
      const r = await tryMode(m);
      check("a server that " + (m === "old" ? "does not have the questions yet (404)" : "cannot answer them (503)") + ": both lines say so, in words, and what to do",
        r.left.state === "warn" && r.left.say === "The server cannot say yet what people she forgot before left behind." && r.left.fix === TOO_OLD &&
        r.forget.state === "warn" && r.forget.say === "The server cannot say yet what Forget completely would delete." && r.forget.fix === TOO_OLD, JSON.stringify(r));
      check("... and it did not keep asking: one question about one person was enough", countPreviews() === 1, JSON.stringify(asked));
    }
    const broken = await tryMode("broken");
    check("a server that fails (500): both lines are a problem, and say to look at the Render logs",
      broken.left.state === "fail" && broken.left.say === "The server answered 500." && broken.left.fix === "Look at the Render logs, then check again." &&
      broken.forget.state === "fail" && broken.forget.say === "The server could not say what Forget completely would delete for a person on her list. The server answered 500." &&
      broken.forget.fix === "Look at the Render logs. Until this works, the button Forget completely cannot ask its question, so it deletes nothing.", JSON.stringify(broken));
    check("... and it stopped at the first problem instead of asking everybody", countPreviews() === 1, JSON.stringify(asked));

    /* the promise in that last line, tried for real: while its question fails, the button Forget completely deletes nothing */
    const worldC = await world();
    const dialogs = [];
    lies.page.on("dialog", async (d) => { dialogs.push(d.message()); await d.dismiss(); });
    await go(lies.page, "identity");
    await until(() => lies.page.$("[data-forget-all='" + dora.person_id + "']"), 8000, 100);
    await tap(lies.page, "[data-forget-all='" + dora.person_id + "']");
    const refused = await until(async () => /Could not check what she knows about QA Dora\. Nothing was deleted\./.test(await innerText(lies.page, "#ownHint")), 8000, 100);
    check("while its question fails, the button Forget completely shows no question, says nothing was deleted, and deletes nothing", !!refused && dialogs.length === 0 && (await world()) === worldC, JSON.stringify({ hint: await innerText(lies.page, "#ownHint"), dialogs }));
    await go(lies.page, "settings");

    const blank = await tryMode("blank");
    check("a server that answers with a page and not with JSON (200): both lines are a problem, not a good line",
      blank.left.state === "fail" && blank.left.say === "The server answered, but not in a way I can read." && blank.forget.state === "fail" && blank.forget.say === "The server answered, but not in a way I can read.", JSON.stringify(blank));

    const gone = await tryMode("gone");
    const rest = many.slice(0, 10).filter((id) => id !== goneId);   // the first ten are asked; the one that is gone adds nothing
    check("a person forgotten while it asks (the server then says it does not know them) is not a problem: the line asks about the rest",
      !!goneId && gone.forget.state === "ok" && gone.forget.say === forgetSay(await addUp(rest), many.length) && gone.left.state === "ok", JSON.stringify({ goneId, forget: gone.forget }));

    /* nobody on her list: nothing was tested, so the line says Skipped and not OK, and no question is sent */
    const nobody = await tryMode("nobody");
    check("with nobody on her list, Forget completely says Skipped (not OK, because nothing was tested), and asks nothing",
      nobody.forget.state === "skip" && nobody.forget.say === "Skipped: nobody is on her list yet, so there is nothing to ask about. Teach her a face or a voice in Identity, then check again." && countPreviews() === 0, JSON.stringify({ forget: nobody.forget, asked }));

    /* a token the server refuses: both lines wait for it, so they are skipped and nothing is asked */
    const refusedRun = await tryMode("refused");
    check("when the server refuses the token, both lines are skipped with the reason, and the two questions are not even sent",
      refusedRun.left.state === "skip" && refusedRun.left.say === "Skipped: fix the access token first." && refusedRun.forget.state === "skip" && refusedRun.forget.say === "Skipped: fix the access token first." && asked.length === 0, JSON.stringify({ refusedRun, asked }));
    await lies.ctx.close();

    /* ---- 5. in the dark, the same lines are readable ---- */
    const dark = await openPage(browser, DESKTOP, "dark");
    await go(dark.page, "settings");
    await tap(dark.page, "#checkRun");
    await finished(dark.page);
    await axeRun(dark.page, "Settings: Check everything with the two new lines (dark)");
    await dark.ctx.close();

    /* ---- tidy up: update 10's own way, so the next sections see only Alice and Bob ---- */
    for (const id of many.filter((x) => x !== alice.person_id && x !== bob.person_id)) await api("POST", "/v1/identity/people/" + encodeURIComponent(id) + "/forget-everything", { confirm: true });
    made.people = made.people.filter((id) => many.indexOf(id) < 0 || id === alice.person_id || id === bob.person_id);
    const end = await leftNow();
    check("this section left nothing behind, and only Alice and Bob are on the list again", end.nothing === true && (await peopleNow()).map((p) => p.person_id).sort().join() === [alice.person_id, bob.person_id].sort().join(), JSON.stringify(end));
  });

  /* ------------------------------------------------------------------ Check everything: Calendar and Your PC, pages that are not JSON */
  await section("Check everything: Calendar and Your PC when the server answers pages that are not JSON", async () => {
    /* Update 18. IRAS.api gives back null for a page that is not JSON (a wrong address, a sign-in page, a proxy that is waking the server up).
       The Calendar line read s.available of that null and showed the computer's message "Cannot read properties of null (reading 'available')",
       and the Your PC line took the page for "no PC" and said "No paired PC is online." although the PC may be on. Now both lines say they
       cannot tell, in words, and are a Problem. The real test server answers every question that is not made into a page, so the lines read
       real answers when they can. The pages (and one made-up list of calendar links, so that the events question gets asked) are put in by
       this test, one place at a time. The PC is a pretend one: it is paired (and online for 65 seconds after that), so pair again before a run. */
    const SAID = "The server answered, but not in a way I can read.";
    const LOGS = "Look at the Render logs, then check again.";
    const CALENDAR = "I cannot tell if your calendar works. " + SAID;
    const WHICH_PC = "I cannot tell which PC is online. " + SAID;
    const NO_PC = "No paired PC is online.";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1></body></html>" };   // OK, but not JSON
    const asJson = (body) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const LINE_IDS = ["server", "token", "ai", "database", "voice", "face", "voiceid", "leftbehind", "forgetq", "calendar", "rightnow", "pc", "mic", "cam", "listen"];
    const finished = (page) => until(() => page.evaluate(() => { const b = document.getElementById("checkRun"); return !!b && !b.disabled && document.querySelectorAll("#checkList .check-row").length === 15 && !document.querySelector('#checkList [data-state="wait"]'); }), 120000, 300);
    const lineOf = (page, id) => page.$eval('#checkList [data-check="' + id + '"]', (e) => ({ state: e.dataset.state, say: e.querySelector(".check-say").textContent, fix: (e.querySelector(".check-fix") || { textContent: "" }).textContent.replace(/^What to do: /, "") }));
    const allLines = async (page) => { const out = {}; for (const id of LINE_IDS) out[id] = await lineOf(page, id); return out; };
    const pair = () => api("POST", "/v1/devices/pair", { device_id: "qa-pc-00000001", display_name: "QA PC", platform: "windows", capabilities: ["screen_preview"], app_version: "qa", remote_protocol: 1 });
    const computer = (x) => /Cannot read propert|undefined|\[object|is not valid JSON/.test(x);
    const problemsIn = (t) => { const m = /(\d+) problems?/.exec(t); return m ? Number(m[1]) : 0; };

    await pair();
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "settings");
    await page.setRequestInterception(true);
    const answer = {};   // "METHOD /path" -> "page" (OK, but not JSON) or a function that makes the JSON. Anything else goes on to the real test server.
    const sent = [];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname, key = r.method() + " " + u;
      if (u.startsWith("/v1/calendar/") || u === "/v1/devices" || u.startsWith("/v1/remote/")) sent.push(key);
      const a = answer[key];
      if (a === "page") r.respond(aPage);
      else if (typeof a === "function") r.respond(asJson(a(r)));
      else r.continue();
    });
    const runAgain = async () => { await pair(); await page.evaluate(() => IRAS.check.run()); await finished(page); };
    const reportNow = () => page.evaluate(() => IRAS.check.report());

    /* ---- 1. nothing is changed: what the two lines say about the real server (the real button, pressed like a person presses it) ---- */
    await tap(page, "#checkRun");
    await finished(page);
    const first = await allLines(page);
    const firstSummary = await innerText(page, "#checkSummary");
    check("with real answers, Calendar says something real (not the new sentence, no computer message)", first.calendar.say !== CALENDAR && !computer(first.calendar.say) && !computer(first.calendar.fix), JSON.stringify(first.calendar));
    check("...and Your PC finds the pretend PC online, with the limit the server allows", first.pc.state === "ok" && /QA PC/.test(first.pc.say) && / Your server allows sessions up to (Look only|Control|Full)\.$/.test(first.pc.say), JSON.stringify(first.pc));

    /* ---- 2. J: the Calendar line ---- */
    answer["GET /v1/calendar/status"] = "page";
    await runAgain();
    const c1 = await lineOf(page, "calendar");
    check("Calendar, when its first answer is a page that is not JSON, says it cannot tell if the calendar works, and is a Problem", c1.state === "fail" && c1.say === CALENDAR && c1.fix === LOGS, JSON.stringify(c1));
    check("...no computer message, in the line or in the report that Copy report gives", !computer(c1.say) && !computer(c1.fix) && !computer(await reportNow()), c1.say);

    answer["GET /v1/calendar/status"] = () => ({ available: true, feeds: [{ feed_id: "feed_qa", name: "QA calendar" }] });   // a link is there, so the events question is asked
    answer["GET /v1/calendar/events"] = "page";
    sent.length = 0;
    await runAgain();
    const c2 = await lineOf(page, "calendar");
    check("Calendar, when only the events come as a page that is not JSON, says the same", c2.state === "fail" && c2.say === CALENDAR && c2.fix === LOGS && sent.includes("GET /v1/calendar/events"), JSON.stringify({ c2, sent }));
    check("...no computer message there either", !computer(c2.say) && !computer(await reportNow()), c2.say);
    delete answer["GET /v1/calendar/status"]; delete answer["GET /v1/calendar/events"];

    /* ---- 3. K: the Your PC line ---- */
    answer["GET /v1/devices"] = "page";
    await runAgain();
    const p1 = await lineOf(page, "pc");
    const realList = (await api("GET", "/v1/devices")).devices || [];
    check("Your PC, when the list is a page that is not JSON, says it cannot tell which PC is online, and is a Problem", p1.state === "fail" && p1.say === WHICH_PC && p1.fix === LOGS, JSON.stringify(p1));
    check("...it never says \"" + NO_PC + "\": the server really has the PC online, the page only hid it", !p1.say.includes("No paired PC") && !(await reportNow()).includes("No paired PC") && realList.some((d) => d.display_name === "QA PC" && d.online), JSON.stringify(realList.map((d) => [d.display_name, d.online])));
    check("...and no computer message", !computer(p1.say) && !computer(await reportNow()), p1.say);

    answer["GET /v1/devices"] = () => ({ devices: [] });   // a list that can be read, and is empty: that one is true
    await runAgain();
    const p2 = await lineOf(page, "pc");
    check("Your PC, when the list can be read and is empty, still says \"" + NO_PC + "\" (that one is true), as a thing to look at", p2.state === "warn" && p2.say.startsWith(NO_PC) && p2.fix === "Turn the PC on and open the IRAS Windows app. Then check again.", JSON.stringify(p2));

    delete answer["GET /v1/devices"];
    answer["GET /v1/remote/policy"] = "page";   // the list is real and the limit is a page: only the limit is left out
    await runAgain();
    const p3 = await lineOf(page, "pc");
    check("Your PC, when only the limit comes as a page, still says the PC is online, with no limit sentence and no computer message", p3.state === "ok" && /QA PC/.test(p3.say) && !/allows sessions/.test(p3.say) && !computer(p3.say), JSON.stringify(p3));
    delete answer["GET /v1/remote/policy"];

    /* ---- 4. both at once: the other lines do not change, the summary and the report count the two problems ---- */
    answer["GET /v1/calendar/status"] = "page";
    answer["GET /v1/devices"] = "page";
    sent.length = 0;
    await runAgain();
    const both = await allLines(page);
    const bothSummary = await innerText(page, "#checkSummary");
    const others = LINE_IDS.filter((id) => id !== "calendar" && id !== "pc");
    check("the 13 other lines keep their state when the two lines get pages", others.every((id) => both[id].state === first[id].state), JSON.stringify(others.filter((id) => both[id].state !== first[id].state)));
    const fails = LINE_IDS.filter((id) => both[id].state === "fail").length;
    check("the summary counts the two new problems, and every problem in it is a line that says Problem", both.calendar.state === "fail" && both.pc.state === "fail" && problemsIn(bothSummary) === fails && fails >= problemsIn(firstSummary) + 2 - Number(first.calendar.state === "fail") - Number(first.pc.state === "fail"), firstSummary + " -> " + bothSummary);
    const report = await reportNow();
    check("the report has the two sentences, no computer message, and no token or address", report.includes("[FAIL] Calendar: " + CALENDAR + "  -> " + LOGS) && report.includes("[FAIL] Your PC: " + WHICH_PC + "  -> " + LOGS) && !computer(report) && !report.includes(TOKEN) && !/https?:\/\//.test(report), report.split("\n").filter((x) => /Calendar|Your PC/.test(x)).join(" | "));
    check("the two lines only asked: nothing was sent that changes anything", sent.length > 0 && sent.every((k) => k.startsWith("GET ")), JSON.stringify(sent));
    await shot(page, "check-lines-not-json-desktop");
    await axeRun(page, "Settings: Check everything with the two new sentences (desktop)");
    await page.setViewport({ width: 360, height: 740, deviceScaleFactor: 1, isMobile: false, hasTouch: false });   // not "mobile": switching that makes Chrome reload the page
    await sleep(400);
    const fit = await page.evaluate(() => {
      const box = (id) => { const r = document.querySelector('#checkList [data-check="' + id + '"]').getBoundingClientRect(); return { id, left: Math.round(r.left), right: Math.round(r.right) }; };
      return { boxes: ["calendar", "pc"].map(box), width: window.innerWidth, page: document.documentElement.scrollWidth };
    });
    check("on a 360 px phone the two long sentences fit inside the screen, and the page does not scroll sideways", fit.boxes.every((b) => b.left >= 0 && b.right <= fit.width + 1) && fit.page <= fit.width + 1, JSON.stringify(fit));
    await shot(page, "check-lines-not-json-phone");
    await axeRun(page, "Settings: Check everything with the two new sentences (360 px phone)");
    await page.setViewport({ width: DESKTOP.width, height: DESKTOP.height, deviceScaleFactor: 1, isMobile: false, hasTouch: false });

    /* ---- 5. when the pages stop, both lines go back to what they said at the start ---- */
    for (const k of Object.keys(answer)) delete answer[k];
    await runAgain();
    const back = await allLines(page);
    check("when the pages stop, Calendar and Your PC say again what they said before, word for word", JSON.stringify([back.calendar, back.pc]) === JSON.stringify([first.calendar, first.pc]), JSON.stringify([back.calendar, back.pc]));
    await ctx.close();
  });

  await section("Check everything: five lines that said something false for pages that are not JSON", async () => {
    /* Update 19. Update 18 did the Calendar and Your PC lines. A run of the whole of Check everything with a page for every question
       showed five more lines that said something false or good for a page that is not JSON (IRAS.api gives back null for it):
       Server said "IRAS Cloud  is running." and Access token said "The server accepted your token." (a wrong address looked fine at the
       top of the list), Forget completely said "Skipped: nobody is on her list yet" (a grey line, so it hid the problem), Right now
       blamed the time zone, and Her voice said "A voice answered (3 KB)" for a page of 3 KB. Now each says that it cannot tell, in words,
       and is a Problem. The real test server answers every question that is not made into a page, so the lines read real answers when
       they can. The pages (and a made-up sound, because this test server cannot make speech without the internet) are put in by this
       test, one place at a time. Her list has one real person on it ("QA Check lines"), so a page that hides the list can be shown to hide it. */
    const SAID = "The server answered, but not in a way I can read.";
    const LOGS = "Look at the Render logs, then check again.";
    const SERVER = "I cannot tell if the server is running. " + SAID;
    const TOKEN_SAYS = "I cannot tell if the server accepted your token. " + SAID;   // (TOKEN, without the _SAYS, is the real access token of this test)
    const VOICE = "I cannot tell if she can speak. " + SAID;
    const LIST = "I cannot tell if anybody is on her list. " + SAID;
    const RIGHT = "I cannot tell if Right now works. " + SAID;
    const ADDRESS = "Check the address in Connection above. A sleeping service takes about a minute to wake, so wait a minute and check again. If it stays, look at the Render logs.";
    const NOBODY = "Skipped: nobody is on her list yet, so there is nothing to ask about. Teach her a face or a voice in Identity, then check again.";
    const TIME_ZONE = "The server could not read this device's time zone, so she has no time of day.";
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1>" + "<p>This page is not data.</p>".repeat(40) + "</body></html>" };   // OK, but not JSON (and bigger than a tiny answer)
    const asJson = (body) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const aSound = { respond: { status: 200, contentType: "audio/mpeg", headers: { "X-IRAS-Voice": "gemini:Kore" }, body: Buffer.alloc(4096, 1) } };   // a Gemini voice, because this page asks for one: another voice would be the older "Gemini did not answer" warning
    const LINE_IDS = ["server", "token", "ai", "database", "voice", "face", "voiceid", "leftbehind", "forgetq", "calendar", "rightnow", "pc", "mic", "cam", "listen"];
    const finished = (page) => until(() => page.evaluate(() => { const b = document.getElementById("checkRun"); return !!b && !b.disabled && document.querySelectorAll("#checkList .check-row").length === 15 && !document.querySelector('#checkList [data-state="wait"]'); }), 120000, 300);
    const lineOf = (page, id) => page.$eval('#checkList [data-check="' + id + '"]', (e) => ({ state: e.dataset.state, say: e.querySelector(".check-say").textContent, fix: (e.querySelector(".check-fix") || { textContent: "" }).textContent.replace(/^What to do: /, "") }));
    const allLines = async (page) => { const out = {}; for (const id of LINE_IDS) out[id] = await lineOf(page, id); return out; };
    const computer = (x) => /Cannot read propert|undefined|\[object|is not valid JSON/.test(x);
    const problemsIn = (t) => { const m = /(\d+) problems?/.exec(t); return m ? Number(m[1]) : 0; };
    const SAYS = { server: SERVER, token: TOKEN_SAYS, voice: VOICE, forgetq: LIST, rightnow: RIGHT };

    const person = await makePerson("QA Check lines");
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "settings");
    await page.setRequestInterception(true);
    const answer = {};   // "METHOD /path" -> "page" (OK, but not JSON), a function that makes the JSON, or { respond: {...} } (the exact answer). Anything else goes on to the real test server.
    const sent = [];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname, key = r.method() + " " + u;
      if (u === "/health" || u === "/v1/tts" || u === "/v1/providers/status" || u === "/v1/right-now" || u.startsWith("/v1/identity/")) sent.push(key);
      const a = answer[key];
      if (a === "page") r.respond(aPage);
      else if (typeof a === "function") r.respond(asJson(a(r)));
      else if (a && a.respond) r.respond(a.respond);
      else r.continue();
    });
    const runAgain = async () => { await page.evaluate(() => IRAS.check.run()); await finished(page); };
    const reportNow = () => page.evaluate(() => IRAS.check.report());
    const clear = () => { for (const k of Object.keys(answer)) delete answer[k]; };
    const realPeople = async () => (await api("GET", "/v1/identity/people")).people || [];

    /* ---- 1. nothing is changed: what the five lines say about the real server (the real button, pressed like a person presses it) ---- */
    await tap(page, "#checkRun");
    await finished(page);
    const first = await allLines(page);
    const firstSummary = await innerText(page, "#checkSummary");
    check("with real answers, Server says the real server is running, and Access token says it accepted the token", first.server.state === "ok" && /^IRAS Cloud \S+ is running, up .+\.$/.test(first.server.say) && first.token.state === "ok" && first.token.say === "The server accepted your token.", JSON.stringify([first.server, first.token]));
    check("...Forget completely asks about the people on her list, and Right now works", first.forgetq.state === "ok" && /^Asked about \d+ (person|people)\./.test(first.forgetq.say) && first.rightnow.state === "ok" && /^Works, as /.test(first.rightnow.say), JSON.stringify([first.forgetq, first.rightnow]));
    check("...and none of the five says the new sentences, or a computer message", Object.keys(SAYS).every((id) => !first[id].say.includes("I cannot tell") && !computer(first[id].say) && !computer(first[id].fix)), JSON.stringify(first));

    /* ---- 2. four lines at once, each with its own page: Server, Her voice, Forget completely and Right now ---- */
    answer["GET /health"] = "page"; answer["POST /v1/tts"] = "page"; answer["GET /v1/identity/people"] = "page"; answer["GET /v1/right-now"] = "page";
    await runAgain();
    const a = await allLines(page);
    const realHealth = await api("GET", "/health");
    const there = (await realPeople()).some((x) => x.person_id === person.person_id);
    check("Server, when /health is a page that is not JSON, says it cannot tell if the server is running, says what to do, and is a Problem", a.server.state === "fail" && a.server.say === SERVER && a.server.fix === ADDRESS, JSON.stringify(a.server));
    check("...it never says \"IRAS Cloud ... is running\": the real server was running, the page only hid it", !/IRAS Cloud/.test(a.server.say) && realHealth && realHealth.ok === true && realHealth.service === "IRAS Cloud", JSON.stringify(realHealth));
    check("...the lines after it are still asked (a page does not mark the server as down), and the token line has its own answer", a.token.state === "ok" && a.database.state !== "skip" && !LINE_IDS.some((id) => /could not be reached/.test(a[id].say)), JSON.stringify([a.token, a.database]));
    check("Her voice, when the speech answer is a page of 1 KB or more, says it cannot tell if she can speak, and is a Problem", a.voice.state === "fail" && a.voice.say === VOICE && a.voice.fix === LOGS && !/A voice answered|KB/.test(a.voice.say), JSON.stringify(a.voice));
    check("Forget completely, when her list of people is a page, says it cannot tell if anybody is on her list, and is a Problem (not a grey \"Skipped\")", a.forgetq.state === "fail" && a.forgetq.say === LIST && a.forgetq.fix === LOGS, JSON.stringify(a.forgetq));
    check("...it never says \"nobody is on her list\": the real server has the person on her list, the page only hid it", !/nobody/i.test(a.forgetq.say) && there, JSON.stringify({ said: a.forgetq.say, there }));
    check("Right now, when its answer is a page, says it cannot tell if Right now works, and does not blame the time zone", a.rightnow.state === "fail" && a.rightnow.say === RIGHT && a.rightnow.fix === LOGS && !/time zone|time of day/.test(a.rightnow.say), JSON.stringify(a.rightnow));
    check("...no computer message in the five lines, or in the report that Copy report gives", Object.keys(SAYS).every((id) => !computer(a[id].say) && !computer(a[id].fix)) && !computer(await reportNow()), await reportNow());

    /* ---- 3. Access token: the answer of the providers question is a page ---- */
    clear();
    answer["GET /v1/providers/status"] = "page";
    sent.length = 0;
    await runAgain();
    const b = await allLines(page);
    const realProviders = await api("GET", "/v1/providers/status");
    check("Access token, when the providers answer is a page, says it cannot tell if the server accepted the token, and is a Problem", b.token.state === "fail" && b.token.say === TOKEN_SAYS && b.token.fix === LOGS, JSON.stringify(b.token));
    check("...it never says the token was accepted: the real server did answer the token, the page only hid it", !b.token.say.startsWith("The server accepted") && realProviders && Array.isArray(realProviders.providers), JSON.stringify(Object.keys(realProviders || {})));
    check("...the token is not marked as bad (that is not known), so no line says \"fix the access token first\" and the lines after it are asked", !LINE_IDS.some((id) => /fix the access token first/.test(b[id].say)) && b.calendar.state !== "skip" && b.pc.state !== "skip" && sent.includes("GET /v1/identity/people"), JSON.stringify({ calendar: b.calendar.state, pc: b.pc.state, sent }));

    answer["GET /v1/providers/status"] = { respond: { status: 401, contentType: "application/json", body: "{}" } };   // a token that is refused: that one is known
    await runAgain();
    const c = await allLines(page);
    check("a refused token is still said as before: refused, with what to do, and the lines that need it are skipped", c.token.state === "fail" && c.token.say === "The server refused the access token." && /IRAS_API_TOKEN/.test(c.token.fix) && c.forgetq.state === "skip" && c.forgetq.say === "Skipped: fix the access token first." && c.voice.say === "Skipped: fix the access token first.", JSON.stringify([c.token, c.forgetq, c.voice]));

    /* ---- 4. answers that can be read, but are not an object (or say they are not sound): they count the same ---- */
    clear();
    answer["GET /health"] = () => [];                        // JSON, but a list: the page cannot read it either
    answer["GET /v1/identity/people"] = () => ({});          // an object without a list of people
    answer["GET /v1/right-now"] = () => [];
    answer["POST /v1/tts"] = { respond: { status: 200, contentType: "application/json", body: "{}" } };   // an answer that says it is not sound
    await runAgain();
    const d = await allLines(page);
    check("Server, Her voice, Forget completely and Right now say the same when the answer is a list, an object with no list, or says it is not sound", d.server.say === SERVER && d.voice.say === VOICE && d.forgetq.say === LIST && d.rightnow.say === RIGHT && ["server", "voice", "forgetq", "rightnow"].every((id) => d[id].state === "fail"), JSON.stringify([d.server, d.voice, d.forgetq, d.rightnow]));

    /* ---- 5. answers that can be read and are true: what they said before ---- */
    clear();
    answer["GET /health"] = () => ({ ok: true, service: "IRAS Cloud", version: "qa-1", uptime_seconds: 125 });
    answer["GET /v1/identity/people"] = () => ({ people: [] });      // a list that can be read, and is empty: that one is true
    answer["GET /v1/right-now"] = () => ({ clock: null, who: { kind: "shared" } });   // no clock: the time zone is the problem (a bare {} is in 7b of the next section)
    answer["POST /v1/tts"] = aSound;                                 // a made-up sound: audio/mpeg, 4 KB, with the voice's name
    await runAgain();
    const e = await allLines(page);
    check("Server says what it said before for an answer that can be read", e.server.state === "ok" && e.server.say === "IRAS Cloud qa-1 is running, up 2 min.", JSON.stringify(e.server));
    check("Her voice says what it said before for a sound: the voice's name, the size, and what to press", e.voice.state === "ok" && e.voice.say === "gemini:Kore answered (4 KB). Press \"Test her voice\" above to listen.", JSON.stringify(e.voice));
    check("Forget completely still says it was skipped when the list can be read and is empty (that one is true), and asks nobody", e.forgetq.state === "skip" && e.forgetq.say === NOBODY, JSON.stringify(e.forgetq));
    check("Right now still blames the time zone when it can read an answer that has no clock (that one is true), as a thing to look at", e.rightnow.state === "warn" && e.rightnow.say === TIME_ZONE && e.rightnow.fix === "Reload the page and check again.", JSON.stringify(e.rightnow));

    /* ---- 6. a person's own question is a page: the words of update 12 stay ---- */
    clear();
    answer["GET /v1/identity/people/" + person.person_id + "/forget-preview"] = "page";
    await runAgain();
    const f = await lineOf(page, "forgetq");
    check("Forget completely, when the question about one person is a page, says what it said in update 12", f.state === "fail" && f.say === SAID && f.fix === LOGS, JSON.stringify(f));

    /* ---- 7. all five at once: the other lines do not change, the summary and the report count them ---- */
    clear();
    answer["GET /health"] = "page"; answer["GET /v1/providers/status"] = "page"; answer["POST /v1/tts"] = "page"; answer["GET /v1/identity/people"] = "page"; answer["GET /v1/right-now"] = "page";
    sent.length = 0;
    await runAgain();
    const g = await allLines(page);
    const gSummary = await innerText(page, "#checkSummary");
    const others = LINE_IDS.filter((id) => !Object.keys(SAYS).includes(id) && id !== "ai" && id !== "pc");   // not the AI line (it reads the same answer as Access token, so it changes too), and not Your PC (the pretend PC of the section before this one is online for only 65 seconds, so that line changes by itself)
    check("the other lines keep their state when the five lines get pages", others.every((id) => g[id].state === first[id].state), JSON.stringify(others.filter((id) => g[id].state !== first[id].state)));
    const fails = LINE_IDS.filter((id) => g[id].state === "fail").length;
    check("the five lines are Problems, and the summary counts every Problem and starts with the Server line", Object.keys(SAYS).every((id) => g[id].state === "fail" && g[id].say === SAYS[id]) && problemsIn(gSummary) === fails && /Start with: Server\./.test(gSummary), firstSummary + " -> " + gSummary);
    const report = await reportNow();
    const onlyAI = !computer(report);   // update 20 did the lines that still showed the computer's message (AI, Face ID, Voice ID, Database): none is left
    check("the report has the five sentences, no token and no address, and no computer message at all", report.includes("[FAIL] Server: " + SERVER + "  -> " + ADDRESS) && report.includes("[FAIL] Access token: " + TOKEN_SAYS + "  -> " + LOGS) && report.includes("[FAIL] Her voice: " + VOICE + "  -> " + LOGS) && report.includes("[FAIL] Forget completely: " + LIST + "  -> " + LOGS) && report.includes("[FAIL] Right now: " + RIGHT + "  -> " + LOGS) && !report.includes(TOKEN) && !/https?:\/\//.test(report) && onlyAI, report.split("\n").filter((x) => /Server|Access|voice|Forget|Right now/.test(x)).join(" | "));
    check("the five lines only asked: the only thing sent is the tiny speech request", sent.length > 0 && sent.filter((k) => !k.startsWith("GET ")).every((k) => k === "POST /v1/tts"), JSON.stringify(sent));
    await shot(page, "check-five-lines-not-json-desktop");
    await axeRun(page, "Settings: Check everything with the five new sentences (desktop)");
    await page.setViewport({ width: 360, height: 740, deviceScaleFactor: 1, isMobile: false, hasTouch: false });   // not "mobile": switching that makes Chrome reload the page
    await sleep(400);
    const fit = await page.evaluate((ids) => {
      const box = (id) => { const r = document.querySelector('#checkList [data-check="' + id + '"]').getBoundingClientRect(); return { id, left: Math.round(r.left), right: Math.round(r.right) }; };
      return { boxes: ids.map(box), width: window.innerWidth, page: document.documentElement.scrollWidth };
    }, Object.keys(SAYS));
    check("on a 360 px phone the five lines (the Server line has the longest help) fit inside the screen, and the page does not scroll sideways", fit.boxes.every((x) => x.left >= 0 && x.right <= fit.width + 1) && fit.page <= fit.width + 1, JSON.stringify(fit));
    await shot(page, "check-five-lines-not-json-phone");
    await axeRun(page, "Settings: Check everything with the five new sentences (360 px phone)");
    await page.setViewport({ width: DESKTOP.width, height: DESKTOP.height, deviceScaleFactor: 1, isMobile: false, hasTouch: false });

    /* ---- 8. when the pages stop, the five lines go back to what they said at the start ---- */
    clear();
    await runAgain();
    const back = await allLines(page);
    check("when the pages stop, the five lines say again what they said before (the Server line only changes its uptime)", Object.keys(SAYS).every((id) => back[id].state === first[id].state) && /^IRAS Cloud \S+ is running, up .+\.$/.test(back.server.say) && back.token.say === first.token.say && back.forgetq.say === first.forgetq.say && back.rightnow.say === first.rightnow.say, JSON.stringify(back));
    check("nothing was changed on the real server: the person is still on her list", (await realPeople()).some((x) => x.person_id === person.person_id));
    await ctx.close();
  });

  await section("Check everything: four lines that showed the computer's message for pages that are not JSON", async () => {
    /* Update 20. Updates 18 and 19 did the Calendar, Your PC, Server, Access token, Her voice, Forget completely and Right now lines.
       Four lines were left that read their answer without looking at it. For a page that is not JSON (IRAS.api gives back null for it)
       AI, Face ID and Voice ID showed the computer's own message ("Cannot read properties of null (reading 'providers')") and Database showed
       "Unexpected token '<' ... is not valid JSON". For a JSON list they said a cause nobody had checked ("No AI provider has a key.",
       "Not available.", "No database is set", "The server does not know Voice ID yet."). The same list also got past the old "is it an
       object?" check of Left behind ("Only old reminder notices are left: .") and of a person's own "what would Forget completely delete?"
       question, which gave an OK: "nothing but their names". Now every line says that it cannot tell, in words, and is a Problem. The real
       test server answers every question that is not made into a page or a list. A person is on her list, so a page that hides the list
       or the person's own question can be shown to hide it. */
    const SAID = "The server answered, but not in a way I can read.";
    const LOGS = "Look at the Render logs, then check again.";
    const SERVER = "I cannot tell if the server is running. " + SAID;
    const TOKEN_SAYS = "I cannot tell if the server accepted your token. " + SAID;   // (TOKEN, without the _SAYS, is the real access token of this test)
    const AI = "I cannot tell if an AI is ready. " + SAID;
    const DATABASE = "I cannot tell if the database is connected. " + SAID;
    const VOICE = "I cannot tell if she can speak. " + SAID;
    const FACE = "I cannot tell if Face ID works. " + SAID;
    const VOICE_ID = "I cannot tell if Voice ID works. " + SAID;
    const LIST = "I cannot tell if anybody is on her list. " + SAID;
    const CALENDAR = "I cannot tell if your calendar works. " + SAID;
    const RIGHT = "I cannot tell if Right now works. " + SAID;
    const WHICH_PC = "I cannot tell which PC is online. " + SAID;
    const aPage = { status: 200, contentType: "text/html; charset=utf-8", body: "<!doctype html><html><body><h1>Please wait, the server is waking up</h1>" + "<p>This page is not data.</p>".repeat(40) + "</body></html>" };   // OK, but not JSON
    const asJson = (body) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    const LINE_IDS = ["server", "token", "ai", "database", "voice", "face", "voiceid", "leftbehind", "forgetq", "calendar", "rightnow", "pc", "mic", "cam", "listen"];
    const FOUR = { ai: AI, database: DATABASE, face: FACE, voiceid: VOICE_ID };
    const finished = (page) => until(() => page.evaluate(() => { const b = document.getElementById("checkRun"); return !!b && !b.disabled && document.querySelectorAll("#checkList .check-row").length === 15 && !document.querySelector('#checkList [data-state="wait"]'); }), 120000, 300);
    const lineOf = (page, id) => page.$eval('#checkList [data-check="' + id + '"]', (e) => ({ state: e.dataset.state, say: e.querySelector(".check-say").textContent, fix: (e.querySelector(".check-fix") || { textContent: "" }).textContent.replace(/^What to do: /, "") }));
    const allLines = async (page) => { const out = {}; for (const id of LINE_IDS) out[id] = await lineOf(page, id); return out; };
    const computer = (x) => /Cannot read propert|undefined|\[object|is not valid JSON|Unexpected token/.test(x);
    const problemsIn = (t) => { const m = /(\d+) problems?/.exec(t); return m ? Number(m[1]) : 0; };

    const person = await makePerson("QA Check lines two");
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "settings");
    await page.setRequestInterception(true);
    const answer = {};   // "METHOD /path" -> "page" (OK, but not JSON), a function that makes the JSON, or { respond: {...} } (the exact answer). Anything else goes on to the real test server.
    const sent = [];
    const WATCHED = ["/health", "/ready", "/v1/tts", "/v1/providers/", "/v1/right-now", "/v1/identity/", "/v1/calendar/", "/v1/devices", "/v1/remote/"];
    page.on("request", (r) => {
      const u = new URL(r.url()).pathname, key = r.method() + " " + u;
      if (WATCHED.some((w) => u === w || u.startsWith(w))) sent.push(key);
      const a = answer[key];
      if (a === "page") r.respond(aPage);
      else if (typeof a === "function") r.respond(asJson(a(r)));
      else if (a && a.respond) r.respond(a.respond);
      else r.continue();
    });
    const runAgain = async () => { await page.evaluate(() => IRAS.check.run()); await finished(page); };
    const reportNow = () => page.evaluate(() => IRAS.check.report());
    const clear = () => { for (const k of Object.keys(answer)) delete answer[k]; };
    const PREVIEW = "GET /v1/identity/people/" + person.person_id + "/forget-preview";

    /* ---- 1. nothing is changed: what the lines say about the real server (the real button, pressed like a person presses it) ---- */
    await tap(page, "#checkRun");
    await finished(page);
    const first = await allLines(page);
    check("with real answers, AI, Database, Face ID, Voice ID, Left behind and Forget completely do not say \"I cannot tell\" and show no computer message", ["ai", "database", "face", "voiceid", "leftbehind", "forgetq"].every((id) => !first[id].say.includes("I cannot tell") && first[id].say !== SAID && !computer(first[id].say) && !computer(first[id].fix)) && first.forgetq.state === "ok" && /^Asked about \d+ (person|people)\./.test(first.forgetq.say), JSON.stringify(first));

    /* ---- 2. P. AI: the answer of the providers question is a page (Access token reads the same answer, and says its own sentence) ---- */
    answer["GET /v1/providers/status"] = "page";
    await runAgain();
    const a = await allLines(page);
    const realProviders = await api("GET", "/v1/providers/status");
    check("AI, when the providers answer is a page, says it cannot tell if an AI is ready, says what to do, and is a Problem", a.ai.state === "fail" && a.ai.say === AI && a.ai.fix === LOGS, JSON.stringify(a.ai));
    check("...it shows no computer message (before: \"Cannot read properties of null (reading 'providers')\") and no cause nobody checked", !computer(a.ai.say) && !computer(a.ai.fix) && !/No AI provider has a key/.test(a.ai.say), JSON.stringify(a.ai));
    check("...Access token reads the same answer and says its own sentence; the real server did answer, the page only hid it", a.token.say === TOKEN_SAYS && realProviders && Array.isArray(realProviders.providers), JSON.stringify([a.token, Object.keys(realProviders || {})]));

    /* ---- 3. Q. Database: the answer of /ready is a page ---- */
    clear();
    answer["GET /ready"] = "page";
    await runAgain();
    const b = await allLines(page);
    const realReady = await api("GET", "/ready");
    check("Database, when /ready is a page, says it cannot tell if the database is connected, says what to do, and is a Problem", b.database.state === "fail" && b.database.say === DATABASE && b.database.fix === LOGS, JSON.stringify(b.database));
    check("...it shows no computer message (before: \"Unexpected token '<' ... is not valid JSON\"), and the real server did answer: the page only hid it", !computer(b.database.say) && !computer(b.database.fix) && realReady && typeof realReady.database === "string", JSON.stringify([b.database, Object.keys(realReady || {})]));

    /* ---- 4. P. Face ID and Voice ID: the identity answer is a page ---- */
    clear();
    answer["GET /v1/identity/status"] = "page";
    await runAgain();
    const c = await allLines(page);
    const realIdentity = await api("GET", "/v1/identity/status");
    check("Face ID and Voice ID, when the identity answer is a page, each say they cannot tell, say what to do, and are Problems", c.face.state === "fail" && c.face.say === FACE && c.face.fix === LOGS && c.voiceid.state === "fail" && c.voiceid.say === VOICE_ID && c.voiceid.fix === LOGS, JSON.stringify([c.face, c.voiceid]));
    check("...no computer message (before: \"reading 'available'\" and \"reading 'voice'\"), no \"Not available.\", and the real server did answer", ![c.face, c.voiceid].some((x) => computer(x.say) || computer(x.fix) || /Not available|does not know Voice ID/.test(x.say)) && realIdentity && typeof realIdentity.available === "boolean", JSON.stringify([c.face, c.voiceid, Object.keys(realIdentity || {})]));
    check("...Left behind and Forget completely have their own questions, and are not touched", c.leftbehind.state === first.leftbehind.state && c.forgetq.state === first.forgetq.state, JSON.stringify([c.leftbehind, c.forgetq]));

    /* ---- 5. JSON that is a list, not an object (a list passed the old check): the same sentences, and the made-up causes are gone ---- */
    clear();
    answer["GET /v1/providers/status"] = () => [];
    answer["GET /ready"] = () => [];
    answer["GET /v1/identity/status"] = () => [];
    answer["GET /v1/identity/leftovers"] = () => [];
    answer[PREVIEW] = () => [];
    await runAgain();
    const d = await allLines(page);
    const dReport = await reportNow();
    check("AI, Database, Face ID and Voice ID say the same when each answer is a list", Object.keys(FOUR).every((id) => d[id].state === "fail" && d[id].say === FOUR[id] && d[id].fix === LOGS), JSON.stringify(Object.keys(FOUR).map((id) => d[id])));
    check("...and none of the made-up causes is said (\"No AI provider has a key\", \"No database is set\", \"Not available.\", \"does not know Voice ID yet\")", !/No AI provider has a key|No database is set|Not available\.|does not know Voice ID yet/.test(dReport), dReport);
    check("Left behind says the bare sentence for a list (before: \"Only old reminder notices are left: .\")", d.leftbehind.state === "fail" && d.leftbehind.say === SAID && d.leftbehind.fix === LOGS && !/Only old reminder/.test(dReport), JSON.stringify(d.leftbehind));
    check("a person's own answer that is a list is a Problem and is never an OK (before: \"would delete, all together: nothing but their names\")", d.forgetq.state === "fail" && d.forgetq.say === SAID && d.forgetq.fix === LOGS && !/nothing but their names/.test(dReport), JSON.stringify(d.forgetq));
    check("...no computer message anywhere in the report", !computer(dReport), dReport);

    /* ---- 6. answers that can be read, and are true: what they said before ---- */
    clear();
    answer["GET /v1/providers/status"] = () => ({ providers: [{ name: "Gemini", ready: true }], configured_count: 1, available_count: 1, active_model: "qa-model" });
    answer["GET /ready"] = () => ({ database: "postgres", database_ok: true });
    answer["GET /v1/identity/status"] = () => ({ available: true, models_ready: true, people: 3, voice: { available: true, models_ready: true } });
    answer["GET /v1/identity/leftovers"] = () => ({ nothing: true });
    await runAgain();
    const e = await allLines(page);
    check("AI says what it said before for an answer that can be read: the provider and the model", e.ai.state === "ok" && e.ai.say === "Gemini is ready (qa-model).", JSON.stringify(e.ai));
    check("Database, Face ID and Voice ID say what they said before for answers that can be read", e.database.state === "ok" && e.database.say === "Your database (Postgres, for example Supabase) is connected." && e.face.state === "ok" && e.face.say === "Ready. 3 people are known." && e.voiceid.state === "ok" && /^Ready\./.test(e.voiceid.say), JSON.stringify([e.database, e.face, e.voiceid]));
    check("Left behind says what it said before when nothing is left", e.leftbehind.state === "ok" && e.leftbehind.say === "Nothing is left behind. Everything private she keeps belongs to someone on her list.", JSON.stringify(e.leftbehind));

    /* ---- 7. bad news that can be read is still said: the server says it, so it is true ---- */
    clear();
    answer["GET /v1/providers/status"] = () => ({ providers: [], configured_count: 0, available_count: 0 });
    answer["GET /ready"] = () => ({ database: "sqlite-fallback", database_help: "The password was refused." });
    answer["GET /v1/identity/status"] = () => ({ available: false, reason: "numpy is missing" });
    await runAgain();
    const f = await allLines(page);
    check("AI says that no provider has a key, when the server says so", f.ai.state === "fail" && f.ai.say === "No AI provider has a key.", JSON.stringify(f.ai));
    check("Database says that it is using temporary storage, and what the server said about it, when the server says so", f.database.state === "fail" && f.database.say === "The server could not reach your database, so it is using temporary storage." && /The password was refused\./.test(f.database.fix), JSON.stringify(f.database));
    check("Face ID says that it is not available, and why, and Voice ID says that the server does not know it yet, when the answer says so", f.face.state === "fail" && f.face.say === "Not available. numpy is missing" && f.voiceid.state === "warn" && f.voiceid.say === "The server does not know Voice ID yet.", JSON.stringify([f.face, f.voiceid]));

    /* ---- 7b. update 25: {} for every question. The server never sends this, and no line may sound sure about it ---- */
    clear();
    for (const k of ["GET /health", "GET /v1/providers/status", "GET /ready", "GET /v1/identity/status", "GET /v1/identity/leftovers", "GET /v1/calendar/status", "GET /v1/right-now", "GET /v1/devices", PREVIEW]) answer[k] = () => ({});
    answer["POST /v1/tts"] = () => ({});
    answer["GET /v1/identity/people"] = () => ({ people: [{ person_id: person.person_id, name: "QA Check lines two", faces: 0, voices: 0 }] });
    await runAgain();
    const z = await allLines(page);
    const EMPTY = Object.assign({ server: SERVER, token: TOKEN_SAYS, voice: VOICE, leftbehind: "I cannot tell what is left behind. " + SAID,
      forgetq: "I cannot tell what Forget completely would delete. " + SAID, calendar: CALENDAR, rightnow: RIGHT, pc: WHICH_PC }, FOUR);
    const unsure = (id) => z[id].state === "fail" && z[id].say === EMPTY[id];
    check("with {} for every question, every line of the server says that it cannot tell, and is a Problem", Object.keys(EMPTY).every(unsure), JSON.stringify(Object.keys(EMPTY).filter((id) => !unsure(id)).map((id) => [id, z[id].say])));
    answer["GET /v1/calendar/status"] = () => ({ available: true, feeds: [{ feed_id: "f1", name: "QA" }] });
    answer["GET /v1/calendar/events"] = () => ({});
    await runAgain();
    const zc = (await allLines(page)).calendar;
    check("a {} list of events is not read as: 0 events", zc.state === "fail" && zc.say === CALENDAR, JSON.stringify(zc));

    /* ---- 8. a page for EVERY question: a wrong address, or Render waking up ---- */
    clear();
    for (const k of ["GET /health", "GET /v1/providers/status", "GET /ready", "GET /v1/identity/status", "POST /v1/tts", "GET /v1/identity/leftovers", "GET /v1/identity/people", "GET /v1/calendar/status", "GET /v1/devices", "GET /v1/right-now"]) answer[k] = "page";
    sent.length = 0;
    await runAgain();
    const g = await allLines(page);
    const gSummary = await innerText(page, "#checkSummary");
    const gReport = await reportNow();
    const EVERY = Object.assign({ server: SERVER, token: TOKEN_SAYS, voice: VOICE, forgetq: LIST, calendar: CALENDAR, rightnow: RIGHT, pc: WHICH_PC }, FOUR);
    check("with a page for every question, all twelve lines of the server say that they cannot tell, with their own words, and are Problems", Object.keys(EVERY).every((id) => g[id].state === "fail" && g[id].say === EVERY[id]) && g.leftbehind.state === "fail" && g.leftbehind.say === SAID, JSON.stringify(g));
    check("...the browser's own lines stay good (Microphone, Camera, Listening), and the summary counts twelve Problems and starts with the Server line", ["mic", "cam", "listen"].every((id) => g[id].state === first[id].state) && problemsIn(gSummary) === 12 && /Start with: Server\./.test(gSummary), gSummary);
    check("...the report that Copy report gives has no computer message at all, no token and no address", !computer(gReport) && !gReport.includes(TOKEN) && !/https?:\/\//.test(gReport), gReport);
    check("...the lines only asked: the only thing sent is the tiny speech request", sent.length > 0 && sent.filter((k) => !k.startsWith("GET ")).every((k) => k === "POST /v1/tts"), JSON.stringify(sent));
    await shot(page, "check-four-lines-not-json-desktop");
    await axeRun(page, "Settings: Check everything with a page for every question (desktop)");
    await page.setViewport({ width: 360, height: 740, deviceScaleFactor: 1, isMobile: false, hasTouch: false });   // not "mobile": switching that makes Chrome reload the page
    await sleep(400);
    const fit = await page.evaluate((ids) => {
      const box = (id) => { const r = document.querySelector('#checkList [data-check="' + id + '"]').getBoundingClientRect(); return { id, left: Math.round(r.left), right: Math.round(r.right) }; };
      return { boxes: ids.map(box), width: window.innerWidth, page: document.documentElement.scrollWidth };
    }, LINE_IDS);
    check("on a 360 px phone all fifteen lines fit inside the screen, and the page does not scroll sideways", fit.boxes.every((x) => x.left >= 0 && x.right <= fit.width + 1) && fit.page <= fit.width + 1, JSON.stringify(fit));
    await shot(page, "check-four-lines-not-json-phone");
    await axeRun(page, "Settings: Check everything with a page for every question (360 px phone)");
    await page.setViewport({ width: DESKTOP.width, height: DESKTOP.height, deviceScaleFactor: 1, isMobile: false, hasTouch: false });

    /* ---- 9. when the pages stop, every line goes back to what it said at the start ---- */
    clear();
    await runAgain();
    const back = await allLines(page);
    const same = LINE_IDS.filter((id) => id !== "pc" && id !== "server" && back[id].state !== first[id].state);   // (Your PC: the pretend PC of another section is online for only 65 seconds; Server: only its uptime changes)
    check("when the pages stop, every line says again what it said at the start (the Server line only changes its uptime)", same.length === 0 && back.server.state === first.server.state && FOUR && Object.keys(FOUR).every((id) => back[id].say === first[id].say && back[id].fix === first[id].fix), JSON.stringify({ different: same }));
    check("nothing was changed on the real server: the person is still on her list", ((await api("GET", "/v1/identity/people")).people || []).some((x) => x.person_id === person.person_id));
    await ctx.close();
  });

  /* ------------------------------------------------------------------ Agents */
  await section("Agents screen: reminders and calendars", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    await setWho(page, alice);
    await go(page, "agents");

    /* a reminder */
    await page.click("#addReminder");
    await page.waitForSelector("#remindDlg[open]", { timeout: 8000 });
    check("the Remind me form opens with the cursor in the first box", (await page.evaluate(() => document.activeElement.id)) === "remindWhat");
    check('the choice is labelled "For"', (await page.$eval("label[for=remindFor]", (e) => e.textContent.trim())) === "For");
    const forOptions = await options(page, "#remindFor");
    check("For has Everyone, then each person", forOptions.length === 3 && forOptions[0].label === "Everyone" && forOptions[0].value === "", JSON.stringify(forOptions));
    check("For starts on the person who is here", (await valueOf(page, "#remindFor")) === alice.person_id, await valueOf(page, "#remindFor"));
    await page.click("#remindForm button[type=submit]");
    check("an empty reminder is refused inside the form", /Write what/.test(await innerText(page, "#remindError")) && (await page.$("#remindDlg[open]")) !== null);
    await page.type("#remindWhat", "QA remind Bob to call the dentist");
    await page.$eval("#remindWhen", (e) => { e.value = "someday maybe"; });
    await page.click("#remindForm button[type=submit]");
    check("a time she cannot read is refused inside the form", /could not understand that time/.test(await innerText(page, "#remindError")));
    await page.$eval("#remindWhen", (e) => { e.value = "in 10 minutes"; });
    await page.select("#remindFor", bob.person_id);
    await page.click("#remindForm button[type=submit]");
    const bobJob = await until(async () => (await jobs()).find((j) => String(j.prompt).startsWith("[reminder:" + bob.person_id + "] QA remind Bob")));
    check('a reminder for Bob is saved as "[reminder:<Bob id>] text"', !!bobJob, JSON.stringify((await jobs()).map((j) => j.prompt)));
    check("the form closes and the message names Bob", await until(async () => (await page.$("#remindDlg[open]")) === null && (await toasts(page)).some((t) => /remind QA Bob/.test(t)), 6000), JSON.stringify(await toasts(page)));
    await page.click("#addReminder");
    await page.waitForSelector("#remindDlg[open]");
    await page.type("#remindWhat", "QA remind everyone about the bins");
    await page.select("#remindFor", "");
    await page.click("#remindForm button[type=submit]");
    check('a reminder for Everyone stays "[reminder] text"', !!(await until(async () => (await jobs()).find((j) => j.prompt === "[reminder] QA remind everyone about the bins"))));
    await until(() => page.evaluate(() => /For QA Bob/.test(document.querySelector("#routineList").innerText) && /For everyone/.test(document.querySelector("#routineList").innerText)));
    const rl = await innerText(page, "#routineList");
    check('the list shows "For QA Bob" and "For everyone", and never the raw marker', /For QA Bob/.test(rl) && /For everyone/.test(rl) && !/\[reminder/.test(rl), rl.slice(0, 300));

    /* a calendar */
    await page.click("#addCalendar");
    await page.waitForSelector("#calDlg[open]", { timeout: 8000 });
    check('the calendar choice is labelled "Whose calendar?"', (await page.$eval("label[for=calWhose]", (e) => e.textContent.trim())) === "Whose calendar?");
    const calOptions = await options(page, "#calWhose");
    check("Whose calendar? has Everyone's (shared), then each person", calOptions.length === 3 && calOptions[0].value === "", JSON.stringify(calOptions));
    check("it starts on the person who is here", (await valueOf(page, "#calWhose")) === alice.person_id);
    await page.click("#calForm button[type=submit]");
    check("an empty link is refused inside the form", /Paste your calendar/.test(await innerText(page, "#calError")));
    await page.type("#calUrl", "https://calendar.example.invalid/private/qa-secret-link-0451.ics");
    await page.click("#calForm button[type=submit]");
    const aliceFeed = await until(async () => (await feeds()).find((f) => f.owner === alice.person_id));
    check("the calendar is saved as Alice's", !!aliceFeed, JSON.stringify(await feeds()));
    await until(() => page.evaluate(() => document.querySelector("[data-cal-owner]") !== null));
    check("the form closes when the calendar is added", await until(() => page.evaluate(() => !document.querySelector("#calDlg").open), 8000));
    check("the link box is empty after closing (the link is a secret)", (await valueOf(page, "#calUrl")) === "");
    check("each calendar has a Whose calendar? choice set to Alice", (await valueOf(page, "[data-cal-owner]")) === alice.person_id);
    const cl = await innerText(page, "#calendarList");
    check("the events say whose they are", /QA Alice/.test(cl) && /QA Dentist/.test(cl), cl.slice(0, 300));

    await page.select("[data-cal-owner]", bob.person_id);
    check("changing it in the list makes it Bob's", !!(await until(async () => (await feeds()).find((f) => f.owner === bob.person_id))));
    await sleep(600);
    await page.select("[data-cal-owner]", "");
    check("changing it to Everyone makes it shared", !!(await until(async () => (await feeds()).every((f) => f.owner === ""))));
    await until(() => page.evaluate(() => document.querySelector("[data-cal-owner]").value === ""));
    await sleep(2500);   // let the page finish drawing the new state before we start watching it

    /* the lists are not redrawn while you use them (they refresh every 5 seconds) */
    await page.evaluate(() => { const s = document.querySelector("[data-cal-owner]"); s.__qa = 1; s.focus(); });
    await sleep(7000);
    check("a choice in the list is not wiped out by the 5-second refresh", await page.evaluate(() => { const s = document.querySelector("[data-cal-owner]"); return !!s && s.__qa === 1 && document.activeElement === s; }));

    const everywhere = await page.evaluate(() => document.documentElement.outerHTML + " " + document.body.innerText + " " + JSON.stringify(localStorage) + " " + JSON.stringify(sessionStorage));
    check("the secret calendar link is not left anywhere in the page", !/qa-secret-link-0451/.test(everywhere));

    await shot(page, "agents-desktop");
    await axeRun(page, "Agents (desktop)");
    await page.click("#addReminder");
    await page.waitForSelector("#remindDlg[open]");
    await axeRun(page, "Remind me form (desktop)");
    await page.keyboard.press("Escape");
    await sleep(300);
    check("Escape closes the form", (await page.$("#remindDlg[open]")) === null);
    await page.click("#addCalendar");
    await page.waitForSelector("#calDlg[open]");
    await axeRun(page, "Add a calendar form (desktop)");
    await page.keyboard.press("Escape");
    await ctx.close();
  });

  /* ----------------------------------------------------------------- Notices */
  await section("Private reminder notices", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "home");
    const due = (who, secret) => api("POST", "/v1/v5/schedules", { name: "Reminder: QA notice", prompt: (who ? "[reminder:" + who.person_id + "] " : "[reminder] ") + secret, next_run: new Date(Date.now() + 1500).toISOString().replace(/\.\d{3}Z$/, "+00:00") });
    const arrived = (title, secret) => until(async () => ((await api("GET", "/v1/v5/notifications")).notifications || []).some((n) => n.title === title && String(n.body).includes(secret)), 20000, 500);
    const leaksIn = async (pg, secret) => {
      const all = await pg.evaluate(() => document.documentElement.outerHTML + " " + document.body.innerText + " " + JSON.stringify(localStorage) + " " + JSON.stringify(sessionStorage));
      return all.includes(secret) || (await toasts(pg)).join(" ").includes(secret) || (await spoken(pg)).join(" ").includes(secret);
    };
    const leaks = (secret) => leaksIn(page, secret);
    const wait = async (re) => until(async () => (await toasts(page)).some((t) => re.test(t)), 9000, 150);

    /* Bob is here; the reminder is Alice's */
    await setWho(page, bob);
    await due(alice, "QA-SECRET-ALICE-1111 parcel at the door");
    check("the server made a notice titled Reminder for QA Alice", await arrived("Reminder for QA Alice", "QA-SECRET-ALICE-1111"));
    await setWho(page, bob);                        // a change of Who is here makes the page look again
    check('Bob sees only "A private reminder for QA Alice is due"', await wait(/^A private reminder for QA Alice is due$/), JSON.stringify(await toasts(page)));
    await sleep(1500);
    check("the reminder text is nowhere on the screen, in storage, or spoken", !(await leaks("QA-SECRET-ALICE-1111")));
    check("nothing is spoken for a private reminder that is not yours", (await spoken(page)).length === 0, JSON.stringify(await spoken(page)));
    await go(page, "activity");
    check("Activity shows the private line, not the text", !/QA-SECRET-ALICE-1111/.test(await page.evaluate(() => document.body.innerText)) && /private reminder for QA Alice/i.test(await page.evaluate(() => document.body.innerText)));

    /* a guest */
    const count = async () => (await toasts(page)).filter((t) => /private reminder for QA Alice/.test(t)).length;
    const was = await count();
    await guestOn(page);
    await sleep(1800);
    check("a guest still does not get the text, and the line is not repeated", !(await leaks("QA-SECRET-ALICE-1111")) && (await count()) === was, "lines: " + (await count()));

    /* Alice arrives: she gets it in full, shown and spoken */
    await setWho(page, alice);
    check("when Alice is here the full reminder is shown", await wait(/Reminder for QA Alice: QA-SECRET-ALICE-1111 parcel at the door/), JSON.stringify(await toasts(page)));
    check("and spoken", (await spoken(page)).some((t) => /QA-SECRET-ALICE-1111/.test(t)), JSON.stringify(await spoken(page)));

    /* Bob's reminder, Alice here: held back, then shown when Bob comes */
    await due(bob, "QA-SECRET-BOB-2222 call the plumber");
    check("the server made a notice titled Reminder for QA Bob", await arrived("Reminder for QA Bob", "QA-SECRET-BOB-2222"));
    await setWho(page, alice);
    check("Alice sees only that a private reminder for Bob is due", await wait(/^A private reminder for QA Bob is due$/));
    check("Bob's text is not on the screen or spoken while Alice is here", !(await leaks("QA-SECRET-BOB-2222")));
    await setWho(page, bob);
    check("it is not lost: Bob gets it in full when he is here", await wait(/Reminder for QA Bob: QA-SECRET-BOB-2222 call the plumber/));

    /* a reminder for everyone reaches a guest; with nobody set, a private one shows in full */
    await guestOn(page);
    await due(null, "QA-EVERYONE-3333 the bins go out");
    await arrived("Reminder", "QA-EVERYONE-3333");
    await guestOn(page);                            // a change of Who is here makes the page look again
    check("a reminder for everyone is shown to a guest", await wait(/QA-EVERYONE-3333/), JSON.stringify(await toasts(page)));
    await nobody(page);
    await due(alice, "QA-SECRET-ALICE-4444 pay the water bill");
    await arrived("Reminder for QA Alice", "QA-SECRET-ALICE-4444");
    await nobody(page);
    check("with nobody set, a private reminder is shown in full", await wait(/QA-SECRET-ALICE-4444/));
    await ctx.close();

    /* many notices waiting: the first look shows at most 3 messages, full and private together */
    for (let i = 1; i <= 3; i++) { await due(alice, "QA-SECRET-FLOOD-ALICE-" + i); await due(bob, "QA-FLOOD-BOB-" + i); }
    check("six more reminders were made", await arrived("Reminder for QA Alice", "QA-SECRET-FLOOD-ALICE-3") && await arrived("Reminder for QA Bob", "QA-FLOOD-BOB-3"));
    const flood = await openPage(browser, DESKTOP, "light", bob);
    await sleep(4500);
    const shown = (await toasts(flood.page)).filter((t) => /reminder/i.test(t));
    check("a first look shows at most 3 notices in total, however many wait", shown.length >= 1 && shown.length <= 3, shown.length + ": " + JSON.stringify(shown.map((t) => t.slice(0, 50))));
    check("and none of Alice's reminder text is among them", !shown.join(" ").includes("QA-SECRET"), JSON.stringify(shown));
    await flood.ctx.close();

    /* crafted notices: the page is given a list, so each rule is checked exactly */
    const crafted = await openPage(browser, DESKTOP, "light", bob, true);
    await sleep(1500);                                  // the first look finds nothing
    const note = (id, title, body) => ({ notification_id: id, title, body, severity: "info", read: false });
    crafted.fake.list = [
      note("c7", "Reminder for QA Alice", "QA-CRAFT-ALICE-3 text"), note("c6", "Reminder for QA Alice", "QA-CRAFT-ALICE-2 text"),
      note("c5", "Reminder for QA Alice", "QA-CRAFT-ALICE-1 text"), note("c4", "Reminder for QA Bob", "QA-CRAFT-BOB call"),
      note("c3", "Reminder for someone", "QA-CRAFT-UNKNOWN text"), note("c2", "Garden check", "QA-CRAFT-PLAIN all fine"),
    ];
    await setWho(crafted.page, bob);
    await until(async () => (await toasts(crafted.page)).some((t) => /QA-CRAFT-PLAIN/.test(t)), 6000);
    const t1 = await toasts(crafted.page);
    check("several private reminders for one person are one line", t1.filter((t) => /private reminders? for QA Alice/.test(t)).length === 1 && t1.includes("3 private reminders for QA Alice are due"), JSON.stringify(t1));
    check("Bob's own reminder is shown in full, and spoken", t1.some((t) => /Reminder for QA Bob: QA-CRAFT-BOB call/.test(t)) && (await spoken(crafted.page)).some((t) => /QA-CRAFT-BOB call/.test(t)), JSON.stringify(await spoken(crafted.page)));
    check("a reminder for an owner she cannot name stays private unless nobody is set", t1.includes("A private reminder for someone is due") && !t1.join(" ").includes("QA-CRAFT-UNKNOWN"), JSON.stringify(t1));
    check("an ordinary notice is shown to Bob as usual", t1.some((t) => /Garden check/.test(t)));
    check("the held text is nowhere: not on the screen, in storage, or spoken", !(await leaksIn(crafted.page, "QA-CRAFT-ALICE")) && !(await leaksIn(crafted.page, "QA-CRAFT-UNKNOWN")));
    await nobody(crafted.page);
    await until(async () => (await toasts(crafted.page)).some((t) => /QA-CRAFT-UNKNOWN/.test(t)), 6000);
    const t2 = await toasts(crafted.page);
    check("with nobody set, the held reminders are shown in full, once each", [1, 2, 3].every((i) => t2.filter((t) => t.includes("QA-CRAFT-ALICE-" + i)).length === 1) && t2.filter((t) => t.includes("QA-CRAFT-UNKNOWN")).length === 1, JSON.stringify(t2));
    await crafted.ctx.close();
  });

  /* ------------------------------------------------------- Fake microphone */
  await section("Fake microphone and Voice ID", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP);
    const level = await page.evaluate(async () => {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ac = new AudioContext(), an = ac.createAnalyser();
      an.fftSize = 2048; ac.createMediaStreamSource(stream).connect(an);
      const buf = new Float32Array(an.fftSize); let peak = 0; const t0 = performance.now();
      while (performance.now() - t0 < 1500) { an.getFloatTimeDomainData(buf); for (const v of buf) peak = Math.max(peak, Math.abs(v)); await new Promise((r) => setTimeout(r, 50)); }
      stream.getTracks().forEach((t) => t.stop()); await ac.close();
      return peak;
    });
    check("the page hears the fake microphone file", level > 0.004, "peak " + level);

    await go(page, "identity");
    await page.click("#voiceCheck");
    const said = await until(async () => {
      const t = await innerText(page, "#voicePrompt");
      return t && !/^Say anything|^Checking|^Opening|^Starting/.test(t) ? t : false;
    }, 90000, 500);
    console.log("     (Voice ID said: " + String(said).slice(0, 140) + ")");
    const noSound = /heard no sound/i.test(said || "");
    const modelProblem = /download|model|network|connect|offline|reach/i.test(said || "");
    if (said && modelProblem && !noSound) console.log("SKIP Voice ID answer from the server needs the voice model, which could not be loaded here: " + String(said).slice(0, 160));
    else check("Voice ID: the recording is sent and the server answers (not 'no sound')", !!said && !noSound, said);
    await ctx.close();
  });

  /* --------------------------------------------- Voice check while she listens */
  await section("Voice check while she listens", async () => {
    carol = carol || (await makePerson("QA Carol"));
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]);
    const kit = await watchVoice(page, voicePeople());
    const state = () => page.evaluate(() => IRAS.autoid.state());
    const idle = () => until(async () => !(await state()).asking, 12000, 100);
    const said = () => toasts(page);

    const s0 = await state();
    check("the voice check is on by itself on a computer, and it can work here", s0.enabled === true && s0.available.ok === true, JSON.stringify(s0.available));

    /* a clear match */
    await nobody(page);
    let t = await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.83) });
    const wav = parseWav(t.verify && t.verify.audio);
    check("she asks the server while you talk, and the chat is not held up for long", !!t.sent && t.asked === 1 && t.waited < 2500, JSON.stringify({ sent: !!t.sent, asked: t.asked, waited: t.waited }));
    check("the recording is a small 16 kHz mono WAV with real sound in it", !!wav && wav.ch === 1 && wav.rate === 16000 && wav.bits === 16 && wav.seconds >= 1.8 && wav.seconds < 4.5 && wav.peak > 0.05, JSON.stringify(wav));
    check("it is sent with the access token", !!t.verify && t.verify._auth === true);
    await until(async () => ((await whoNow(page)) || {}).id === alice.person_id, 4000);
    let w = await whoNow(page);
    check("a clear match sets Who is here to that person, by voice", !!w && w.kind === "person" && w.id === alice.person_id && w.via === "voice", JSON.stringify(w));
    check("the chat that followed already carried that person and the score", !!t.chat && !!t.chat.speaker && t.chat.speaker.person_id === alice.person_id && t.chat.speaker.via === "voice" && t.chat.speaker.score === 0.83, JSON.stringify(t.chat && t.chat.speaker));
    check("a message says she knows the voice", (await said()).some((x) => /I know your voice, QA Alice/.test(x)));
    check("the pill shows the name and the word voice", /QA Alice\s*voice/.test(await page.$eval("[data-who] .who-pill", (e) => e.innerText.replace(/\s+/g, " ").trim())));
    check("the microphone is let go and the header chip is back", await page.evaluate(() => window.__streams.length === 1 && window.__streams.every((s) => s.getTracks().every((x) => x.readyState === "ended")) && (typeof S === "undefined" || S.mic === "off")));
    check("Activity has a line that says what she heard", await page.evaluate(() => { const r = IRAS.audit.items.find((i) => i.title === "Checked who is speaking"); return !!r && /QA Alice/.test(r.detail) && /83%/.test(r.detail); }));

    /* a long talk: she asks before you stop */
    t = await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.8), talkMs: 4800 });
    check("in a longer talk she asks once while you are still talking, and not again at the end", t.whileTalking === 1 && t.asked === 1, JSON.stringify({ whileTalking: t.whileTalking, asked: t.asked }));
    check("when the answer is already there, the chat goes out at once", !!t.sent && t.waited < 1200, t.waited);

    /* another person */
    t = await voiceTurn(page, kit, { answer: answerFor("match", bob, 0.77) });
    w = await whoNow(page);
    check("another person's voice switches Who is here before the reply is made", !!w && w.id === bob.person_id && w.via === "voice" && !!t.chat.speaker && t.chat.speaker.person_id === bob.person_id, JSON.stringify({ w, speaker: t.chat && t.chat.speaker }));
    check("and she says so", (await said()).some((x) => /I hear QA Bob now, not QA Alice/.test(x)));

    /* "nobody I know" */
    t = await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    w = await whoNow(page);
    let st = await state();
    check("one \"nobody I know\" changes nothing (someone else may just be talking)", !!w && w.id === bob.person_id && st.strikes === 1 && !!t.chat.speaker && t.chat.speaker.person_id === bob.person_id, JSON.stringify({ w, strikes: st.strikes }));
    t = await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    w = await whoNow(page);
    check("two in a row make her stop using the name", w === null, JSON.stringify(w));
    check("...before the reply is made: that chat goes out with no name", !!t.sent && t.chat.speaker === undefined, JSON.stringify(t.chat && t.chat.speaker));
    check("...and she says why", (await said()).some((x) => /did not sound like QA Bob, twice in a row/.test(x)));

    await setWho(page, carol);   // her face is known, her voice is not
    await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    w = await whoNow(page);
    check("a person whose voice she never learned is not dropped because of a strange voice", !!w && w.id === carol.person_id, JSON.stringify(w));

    await setWho(page, alice);
    await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.8) });
    await voiceTurn(page, kit, { answer: answerFor("other", bob) });
    w = await whoNow(page);
    st = await state();
    check("a match in between starts the count again", !!w && w.id === alice.person_id && st.strikes === 1, JSON.stringify({ w, strikes: st.strikes }));

    await voiceTurn(page, kit, { answer: answerFor("unsure", alice) });
    await voiceTurn(page, kit, { answer: answerFor("unheard") });
    w = await whoNow(page);
    check("\"not sure\" and \"too little speech\" change nothing", !!w && w.id === alice.person_id, JSON.stringify(w));

    const older = answerFor("match", bob, 0.7); delete older.verdict;   // an older server does not say the word
    await voiceTurn(page, kit, { answer: older });
    w = await whoNow(page);
    check("an answer from an older server (no verdict word) still works", !!w && w.id === bob.person_id, JSON.stringify(w));

    await setWho(page, alice);
    t = await voiceTurn(page, kit, { talkMs: 4800, answers: [{ body: answerFor("unheard") }, { body: answerFor("match", bob, 0.7) }] });
    w = await whoNow(page);
    check("if the early clip had too little speech, she asks once more at the end", t.whileTalking === 1 && t.asked === 2 && !!w && w.id === bob.person_id, JSON.stringify({ whileTalking: t.whileTalking, asked: t.asked, w }));

    /* guest mode */
    await guestOn(page);
    t = await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.9) });
    w = await whoNow(page);
    check("in guest mode she does not even record, and a voice never ends guest mode", !!t.sent && t.asked === 0 && t.gum === 0 && !!w && w.kind === "guest", JSON.stringify({ asked: t.asked, gum: t.gum, w }));
    await nobody(page);

    /* a slow server */
    t = await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.8), delay: 5000 });
    w = await whoNow(page);
    check("a slow server holds her up for about 2 seconds at most", !!t.sent && t.waited >= 1500 && t.waited < 2900, t.waited);
    check("the chat that went out did not wait for the answer", w === null && t.chat.speaker === undefined, JSON.stringify({ w, speaker: t.chat && t.chat.speaker }));
    check("when the slow answer comes, it is used for the next turn", !!(await until(async () => ((await whoNow(page)) || {}).id === alice.person_id, 9000)));

    await idle();
    await nobody(page);
    await voiceTurn(page, kit, { answer: answerFor("match", bob, 0.8), delay: 4000 });
    await setWho(page, carol);   // you pick someone while the check is still out
    await idle();
    w = await whoNow(page);
    check("if you pick a person while the check is out, your choice is kept", !!w && w.id === carol.person_id && w.via === "chosen", JSON.stringify(w));

    /* Stop while she is checking */
    kit.plan.verify.length = 0; kit.plan.verify.push({ body: answerFor("match", alice, 0.8), delay: 4000 });
    await settleUi(page);
    const before = kit.seen.chat.length;
    await page.evaluate(() => IRAS.voice.toggle());
    await sleep(2600);
    await page.evaluate(() => { window.__sr.last.say("stop this one"); window.__sr.last.stop(); });
    await sleep(300);
    await page.evaluate(() => IRAS.stopAll());
    await sleep(3000);
    check("if you press Stop while she is checking, nothing is sent", kit.seen.chat.length === before, kit.seen.chat.length - before);
    await idle();

    check("no microphone is left open at the end", await page.evaluate(() => window.__streams.every((s) => s.getTracks().every((x) => x.readyState === "ended")) && !IRAS.autoid.state().recording));
    await ctx.close();
  });

  await section("Voice check: the switch in Settings", async () => {
    carol = carol || (await makePerson("QA Carol"));
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]);
    const kit = await watchVoice(page, voicePeople());
    await go(page, "settings");
    const row = await page.$eval("#setAutoWho", (e) => ({ checked: e.checked, hint: document.querySelector("#autoWhoHint").textContent }));
    check("Settings has the switch, on, with a plain sentence", row.checked === true && /While you talk to her, she checks whose voice it is/.test(row.hint), JSON.stringify(row));
    await axeRun(page, "Settings (desktop)");
    await page.evaluate(() => document.querySelector("#setAutoWho").click());
    const off = await page.evaluate(() => ({ v: IRAS.settings.autoWho, hint: document.querySelector("#autoWhoHint").textContent, checked: document.querySelector("#setAutoWho").checked }));
    check("turning it off is saved and the sentence says so", off.v === false && off.checked === false && /^Off\./.test(off.hint), JSON.stringify(off));
    const t = await voiceTurn(page, kit, { answer: answerFor("match", alice) });
    check("with the switch off she does not record or ask", !!t.sent && t.asked === 0 && t.gum === 0, JSON.stringify({ asked: t.asked, gum: t.gum }));
    await page.evaluate(() => document.querySelector("#setAutoWho").click());
    const on = await page.evaluate(() => ({ v: IRAS.settings.autoWho, hint: document.querySelector("#autoWhoHint").textContent }));
    check("turning it on again works", on.v === true && /^On\./.test(on.hint), JSON.stringify(on));
    await ctx.close();
  });

  await section("Voice check: nobody has a taught voice", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]);
    const kit = await watchVoice(page, [{ person_id: alice.person_id, name: alice.name, faces: 1, voices: 0 }]);
    const t = await voiceTurn(page, kit, { answer: answerFor("match", alice) });
    check("with no taught voice she does not record, and the chat is not held up", !!t.sent && t.asked === 0 && t.gum === 0 && t.waited < 1000, JSON.stringify({ asked: t.asked, gum: t.gum, waited: t.waited }));
    check("the sentence says to teach a voice first", /Teach her a voice/.test(await page.evaluate(() => IRAS.autoid.hint())));
    await ctx.close();
  });

  await section("Voice check: a microphone that cannot be shared", async () => {
    carol = carol || (await makePerson("QA Carol"));
    /* a microphone that gives no sound */
    let { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]);
    let kit = await watchVoice(page, voicePeople());
    await page.evaluate(() => { window.__mic = "silent"; });
    let t1 = await voiceTurn(page, kit, {}), t2 = await voiceTurn(page, kit, {});
    let st = await page.evaluate(() => IRAS.autoid.state());
    check("a microphone that gives no sound twice in a row turns the check off, and she says so", !!t1.sent && !!t2.sent && !!st.off && (await toasts(page)).some((x) => /turned the voice check off/.test(x)), JSON.stringify({ off: st.off }));
    check("...and voice chat itself is not held up", t1.waited < 1000 && t2.waited < 1000, JSON.stringify([t1.waited, t2.waited]));
    const t3 = await voiceTurn(page, kit, {});
    check("...and she stops trying", t3.gum === 0, t3.gum);
    check("the sentence in Settings says it cannot work now", /cannot work now/.test(await page.evaluate(() => IRAS.autoid.hint())));
    await ctx.close();

    /* a microphone that speech recognition holds alone */
    ({ page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]));
    kit = await watchVoice(page, voicePeople());
    await page.evaluate(() => { window.__mic = "busy"; });
    t1 = await voiceTurn(page, kit, {}); t2 = await voiceTurn(page, kit, {});
    st = await page.evaluate(() => IRAS.autoid.state());
    check("a microphone that cannot be shared turns the check off after two tries", !!t1.sent && !!t2.sent && /cannot be shared with speech recognition/.test(st.off), JSON.stringify({ off: st.off }));
    check("...and voice chat itself is not held up", t1.waited < 1000 && t2.waited < 1000, JSON.stringify([t1.waited, t2.waited]));
    await ctx.close();

    /* listening stops while the check records */
    ({ page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]));
    kit = await watchVoice(page, voicePeople());
    await page.evaluate(() => IRAS.voice.toggle());
    await until(async () => (await page.evaluate(() => IRAS.autoid.state())).streaming, 8000);
    await page.evaluate(() => window.__sr.last.onerror({ error: "audio-capture" }));
    st = await page.evaluate(() => IRAS.autoid.state());
    check("if listening fails while the check records, the check turns itself off and lets go of the microphone", !!st.off && st.recording === false && await page.evaluate(() => window.__streams.every((s) => s.getTracks().every((x) => x.readyState === "ended"))), JSON.stringify({ off: st.off, recording: st.recording }));
    await page.evaluate(() => window.__sr.last.stop());
    await settleUi(page);
    await ctx.close();
  });

  await section("Voice check: the Android app", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech, androidApp]);
    const a = await page.evaluate(() => IRAS.autoid.available());
    check("inside the Android app the check says it cannot work, and why", a.ok === false && /Android app/.test(a.why) && /phone's own speech recognizer/.test(a.why), JSON.stringify(a));
    await page.evaluate(() => IRAS.voice.toggle());   // the app's own listening starts; the page records nothing
    await sleep(800);
    check("the page opens no microphone of its own in the app", (await page.evaluate(() => window.__gum)) === 0);
    check("the sentence in Settings says so", /cannot work now/.test(await page.evaluate(() => IRAS.autoid.hint())));
    await ctx.close();
  });

  await section("Voice check: a phone browser", async () => {
    const { page, ctx } = await openPage(browser, PHONES[0], "light", null, false, [watchedMic, fakeSpeech, phoneBrowser]);
    const s = await page.evaluate(() => ({ on: IRAS.autoid.enabled(), setting: IRAS.settings.autoWho, hint: IRAS.autoid.hint() }));
    check("in a phone's browser the check starts off (on some phones listening and recording together do not work)", s.on === false && s.setting === null && /^Off\./.test(s.hint), JSON.stringify(s));
    await go(page, "settings");
    await page.$eval("#setAutoWho", (e) => e.scrollIntoView({ block: "center" }));
    check("360 px Settings: nothing sticks out sideways", await noSideways(page));
    check("360 px Settings: the switch is inside the screen and shows off", await page.$eval("#setAutoWho", (e) => { const r = e.closest(".switch").getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1 && !e.checked; }));
    await axeRun(page, "Settings (360px)");
    await page.evaluate(() => document.querySelector("#setAutoWho").click());
    check("a person can switch it on", await page.evaluate(() => IRAS.autoid.enabled() === true && IRAS.settings.autoWho === true));
    await ctx.close();
  });

  /* ------------------ Voice check and Who is here: two places that said something false for pages that are not JSON (update 21) */
  await section("Voice check and Who is here: two places that said something false for pages that are not JSON", async () => {
    carol = carol || (await makePerson("QA Carol"));
    const SAID = "The server answered, but not in a way I can read.";
    const CANNOT_TELL = "I cannot tell whose voice it was. " + SAID;
    const CANNOT_LIST = "I cannot tell who she knows. " + SAID + " Try again.";
    const COMPUTER = /Cannot read properties|reading '|Cannot use 'in'|is not valid JSON|Unexpected token|\[object|undefined|null/;
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [watchedMic, fakeSpeech]);
    const kit = await watchVoice(page, voicePeople());
    const state = () => page.evaluate(() => IRAS.autoid.state());
    const hint = () => page.evaluate(() => IRAS.autoid.hint());
    const activity = () => page.evaluate(() => IRAS.audit.items.filter((i) => /who is speaking/.test(i.title)).map((i) => ({ status: i.status, title: i.title, detail: i.detail })));
    /* The switch in Settings (off, then on) ends the two minutes of waiting, so one page can try one answer after the other. */
    const waitNoMore = async () => {
      await go(page, "settings");
      await page.evaluate(() => { const c = document.querySelector("#setAutoWho"); c.click(); c.click(); });
      await go(page, "home");
      await until(async () => (await state()).available.ok === true, 4000, 100);
    };

    /* ---- H. the voice check gets a web page ---- */
    await nobody(page);
    let t = await voiceTurn(page, kit, { answers: [{ page: true }] });
    let lines = await activity();
    check("a web page for the voice check: Activity gets one Problem line that says she cannot tell", lines.length === 1 && lines[0].status === "failed" && lines[0].title === "Could not check who is speaking" && lines[0].detail === CANNOT_TELL, JSON.stringify(lines));
    check("it does not say \"Too little speech to tell\", and it shows no computer message", !lines.some((x) => /Too little speech/.test(x.detail) || COMPUTER.test(x.detail)), JSON.stringify(lines));
    check("she asked the server once, and the chat was not held up for long", !!t.sent && t.asked === 1 && t.waited < 2500, JSON.stringify({ sent: !!t.sent, asked: t.asked, waited: t.waited }));
    const who1 = await whoNow(page);
    check("nothing changed: nobody was picked, and the chat went out with no name", who1 === null && !!t.chat && !t.chat.speaker, JSON.stringify({ who: who1, speaker: t.chat && t.chat.speaker }));
    let st = await state();
    check("nothing is kept as \"found\"", st.last === null, JSON.stringify(st.last));
    check("she waits like after any other server problem, and Settings says why", st.available.ok === false && st.available.why.includes(SAID) && (await hint()).includes(SAID), JSON.stringify(st.available));
    t = await voiceTurn(page, kit, { answers: [{ page: true }] });
    check("while she waits she does not record and does not ask again, and the chat is not held up", !!t.sent && t.asked === 0 && t.gum === 0 && (await activity()).length === 1, JSON.stringify({ asked: t.asked, gum: t.gum }));

    await waitNoMore();
    t = await voiceTurn(page, kit, { answers: [{ page: true }], talkMs: 4800 });
    lines = await activity();
    check("a web page while you are still talking: she asks once, and not again at the end (before update 21 she asked twice)", !!t.sent && t.whileTalking === 1 && t.asked === 1 && lines.length === 2 && lines.every((x) => x.status === "failed" && x.detail === CANNOT_TELL), JSON.stringify({ whileTalking: t.whileTalking, asked: t.asked, lines }));

    for (const [label, body] of [["a JSON list", []], ["a JSON object with none of the fields", {}]]) {
      await waitNoMore();
      const before = (await activity()).length;
      t = await voiceTurn(page, kit, { answers: [{ body }] });
      lines = await activity();
      check(label + " for the voice check says the same, in one line", !!t.sent && t.asked === 1 && lines.length === before + 1 && lines.every((x) => x.status === "failed" && x.detail === CANNOT_TELL), JSON.stringify({ asked: t.asked, lines }));
    }

    await waitNoMore();
    t = await voiceTurn(page, kit, { answer: answerFor("match", alice, 0.83) });
    await until(async () => ((await whoNow(page)) || {}).id === alice.person_id, 4000);
    const who2 = await whoNow(page);
    lines = await activity();
    check("when the waiting is over, an answer she can read works as before: Alice, by voice, and the line says what she heard", !!who2 && who2.id === alice.person_id && who2.via === "voice" && lines.some((x) => x.status === "done" && x.detail === "It sounded like QA Alice (83% sure)."), JSON.stringify({ who: who2, lines }));
    check("she is ready again, and no microphone is left open", (await state()).available.ok === true && (await page.evaluate(() => window.__streams.every((s) => s.getTracks().every((x) => x.readyState === "ended")) && !IRAS.autoid.state().recording)));
    await nobody(page);

    /* ---- N. the "Who are you?" window gets a web page for the people she knows ---- */
    await go(page, "home");
    const openWho = async () => {
      await page.evaluate(() => document.querySelector("[data-who] .who-pill").click());
      await until(() => page.evaluate(() => document.querySelector("#whoDlg").open === true), 4000);
      await until(() => page.evaluate(() => !/^Looking for/.test(document.querySelector("#whoNote").textContent)), 6000, 100);
    };
    const closeWho = async () => {
      await page.evaluate(() => document.querySelector("#whoClose").click());
      await until(() => page.evaluate(() => !document.querySelector("#whoDlg").open), 4000);
    };
    const whoWindow = () => page.evaluate(() => ({
      note: document.querySelector("#whoNote").textContent.trim(),
      names: Array.from(document.querySelectorAll("#whoPeople li")).map((l) => l.innerText.replace(/\s+/g, " ").trim()),
    }));

    kit.now.people = "page";
    await openWho();
    let d = await whoWindow();
    check("a web page for the people she knows: the window says that it cannot tell", d.note === CANNOT_LIST, JSON.stringify(d));
    check("it does not say that she knows nobody, it lists no names, and it shows no computer message", !/does not know anyone/.test(d.note) && d.names.length === 0 && !COMPUTER.test(d.note), JSON.stringify(d));
    check("the fixed buttons are still there (a guest, nobody in particular, check my face or voice)", await page.evaluate(() => ["#whoGuest", "#whoDlg [data-clear]", "#whoDlg [data-recognise]"].every((s) => { const b = document.querySelector(s); return !!b && !b.disabled; })));
    await shot(page, "who-window-not-json");
    await axeRun(page, "the Who window when the list of people is a web page");
    for (const [shape, label] of [["array", "a JSON list (this one even holds people)"], ["object", "a JSON object with none of the fields"]]) {
      await closeWho();
      kit.now.people = shape;
      await openWho();
      d = await whoWindow();
      check(label + " for the people she knows says the same, with no names", d.note === CANNOT_LIST && d.names.length === 0, JSON.stringify(d));
    }
    await closeWho();
    kit.now.people = "empty";
    await openWho();
    d = await whoWindow();
    check("a list that was read and is empty still says that she does not know anyone yet (that is true)", d.note === "She does not know anyone yet. Teach her a face or a voice on the Identity screen." && d.names.length === 0, JSON.stringify(d));
    await closeWho();
    kit.now.people = "list";
    await openWho();
    d = await whoWindow();
    const all = d.names.join(" | ");
    check("the next good answer brings the names back, and the note is empty", d.note === "" && d.names.length === 3 && /QA Alice/.test(all) && /QA Bob/.test(all) && /QA Carol/.test(all), JSON.stringify(d));
    await closeWho();
    await ctx.close();
  });

  /* ------------------ Agents screen: the lists and the runs said something false for pages that are not JSON (update 22) */
  await section("Agents screen: the lists and the runs when the server answers pages that are not JSON", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const CANNOT = {
      runs: "I cannot tell what she is working on. " + SAID,
      routines: "I cannot tell which routines she has. " + SAID,
      goals: "I cannot tell which goals she has. " + SAID,
      watching: "I cannot tell what she is watching. " + SAID,
      calendar: "I cannot tell what is in your calendar. " + SAID,
    };
    const KINDS = Object.keys(CANNOT);
    const COMPUTER = /Cannot read properties|reading '|Cannot use 'in'|is not valid JSON|Unexpected token|\[object|undefined|null/;
    const FALSE_NOTHING = /No runs yet|Nothing yet\.|No goals yet|Nothing watched yet|No calendar yet|Cannot reach your server/;
    const { page, ctx } = await openPage(browser, DESKTOP);
    const kit = await watchAgents(page);
    /* Something real for the real server to hand over at the end (the final clean-up also removes anything named QA). */
    await api("POST", "/v1/v5/schedules", { name: "QA list check routine", prompt: "QA say hello", interval_seconds: 3600 });
    const realFeed = await api("POST", "/v1/calendar/feeds", { url: "https://calendar.example.invalid/private/qa-lists-0452.ics" });
    const lists = () => page.evaluate(() => {
      const t = (s) => document.querySelector(s).innerText.replace(/\s+/g, " ").trim();
      return { runs: t("#runList"), routines: t("#routineList"), goals: t("#goalList"), watching: t("#monitorList"), calendar: t("#calendarList"), stats: t("#agentStats") };
    });
    const allSay = (l) => KINDS.every((k) => l[k] === CANNOT[k]);
    const nothingFalse = (l) => !KINDS.some((k) => FALSE_NOTHING.test(l[k]) || COMPUTER.test(l[k])) && !COMPUTER.test(l.stats);
    const isGood = (l) => /QA tidy the notes/.test(l.runs) && /QA morning mail/.test(l.routines) && /QA learn Urdu/.test(l.goals) && /qa\.example\.org/.test(l.watching) && /QA standup/.test(l.calendar);
    /* Coming back to the screen makes her ask all six questions again. Wait until she has asked them with the new answers, then let her draw. */
    const show = async (mode, only) => {
      kit.now.mode = mode; kit.now.only = only || {};
      const n = kit.asked.length;
      await go(page, "home");
      await go(page, "agents");
      await until(() => Object.keys(AGENT_KEYS).every((p) => kit.asked.slice(n).includes(p)), 8000, 100);
      await sleep(500);
      return lists();
    };

    /* ---- good answers: nothing changes ---- */
    let l = await show("scripted", {});
    check("with good answers every list shows what it was given, as before", isGood(l), JSON.stringify(l).slice(0, 400));
    check("and the two numbers count them: one routine on of one, one site watched of one", /Routines on 1 of 1 set up/.test(l.stats) && /Watching 1 of 1 sites/.test(l.stats), l.stats);

    /* ---- L and M: a web page for all six answers ---- */
    l = await show("page", {});
    check("a web page for all six answers: the runs card and the four lists each say what she cannot tell", allSay(l), JSON.stringify(l).slice(0, 700));
    check("no list says \"nothing yet\", the runs do not say \"Cannot reach your server\", and no computer message shows", nothingFalse(l), JSON.stringify(l).slice(0, 700));
    check("the two numbers that come from the lists say \"?\" and not 0 of 0, and the other two numbers are as before", /Routines on \? I cannot tell/.test(l.stats) && /Watching \? I cannot tell/.test(l.stats) && /Actions today \d+/.test(l.stats) && /Waiting for you \d+/.test(l.stats), l.stats);
    check("the lists from before are not shown while she cannot tell (they may be out of date)", !/QA tidy the notes|QA morning mail|QA learn Urdu|qa\.example\.org|QA standup/.test(JSON.stringify(l)), JSON.stringify(l).slice(0, 300));
    check("the buttons are still there and can be pressed", await page.evaluate(() => ["#newTask", "#addRoutine", "#addReminder", "#addCalendar", "#addGoal", "#addMonitor"].every((s) => { const b = document.querySelector(s); return !!b && !b.disabled; })));
    await shot(page, "agents-not-json");
    await axeRun(page, "the Agents screen when the server answers a web page");

    /* ---- the same for a JSON list and for {} ---- */
    for (const [mode, label] of [["array", "a JSON list (these even hold the items)"], ["object", "a JSON object with none of the fields"]]) {
      l = await show(mode, {});
      check(label + " for all six answers says the same, and nothing false", allSay(l) && nothingFalse(l) && /Routines on \? /.test(l.stats) && /Watching \? /.test(l.stats), JSON.stringify(l).slice(0, 500));
    }

    /* ---- lists that were read and are empty still say so: that is true ---- */
    l = await show("empty", {});
    check("answers that can be read and hold nothing still say \"nothing yet\", with the numbers 0 of 0 (that is true)",
      /No runs yet/.test(l.runs) && /Nothing yet\./.test(l.routines) && /No goals yet/.test(l.goals) && /Nothing watched yet/.test(l.watching) && /No calendar yet/.test(l.calendar)
      && /Routines on 0 of 0 set up/.test(l.stats) && /Watching 0 of 0 sites/.test(l.stats) && !/I cannot tell/.test(JSON.stringify(l)), JSON.stringify(l).slice(0, 500));

    /* ---- one list at a time: the others still show what they were given (each step starts from nothing, so a list kept from before would show) ---- */
    l = await show("scripted", { "/v1/v5/schedules": "page" });
    check("when only the routines answer a web page, only the routines say that she cannot tell; the runs, goals, sites and calendar show what they were given",
      l.routines === CANNOT.routines && /QA tidy the notes/.test(l.runs) && /QA learn Urdu/.test(l.goals) && /qa\.example\.org/.test(l.watching) && /QA standup/.test(l.calendar), JSON.stringify(l).slice(0, 500));
    check("and then only the routines' number says \"?\": the number of watched sites is still counted", /Routines on \? I cannot tell/.test(l.stats) && /Watching 1 of 1 sites/.test(l.stats), l.stats);
    await show("empty", {});
    l = await show("scripted", { "/v1/calendar/status": "page" });
    check("when only the calendar's status is a web page, only the calendar says that she cannot tell", l.calendar === CANNOT.calendar && /QA morning mail/.test(l.routines) && /QA tidy the notes/.test(l.runs), JSON.stringify(l).slice(0, 500));
    await show("empty", {});
    l = await show("scripted", { "/v1/calendar/events": "object" });
    check("when only the calendar's events are {}, the calendar says it too", l.calendar === CANNOT.calendar && /QA learn Urdu/.test(l.goals), l.calendar);

    /* ---- a real error still says what it said before update 22 ---- */
    l = await show("scripted", { "/v1/orchestration/runs": "error" });
    check("an error from the server for the runs still says \"Cannot reach your server\" and what the server answered, as before", /Cannot reach your server/.test(l.runs) && /The server answered 503\./.test(l.runs) && !/I cannot tell/.test(l.runs), l.runs);
    l = await show("scripted", { "/v1/v5/schedules": "error" });
    check("an error for the routines keeps what the lists showed, as before: no \"cannot tell\" and no \"nothing yet\"", isGood(l) && !/I cannot tell/.test(JSON.stringify(l)), JSON.stringify(l).slice(0, 500));

    /* ---- the way back ---- */
    l = await show("scripted", {});
    l = await show("page", {});
    check("a web page after good answers says that she cannot tell, and does not keep the old lists", allSay(l) && !isGood(l), JSON.stringify(l).slice(0, 300));
    l = await show("scripted", {});
    check("the next good answers, with the same runs as before, draw everything again", isGood(l) && /Routines on 1 of 1 set up/.test(l.stats) && /Watching 1 of 1 sites/.test(l.stats), JSON.stringify(l).slice(0, 500));

    /* ---- the screen stays open: she asks again by herself every 5 seconds, which is what happens while a server wakes up ---- */
    await show("scripted", {});
    kit.now.mode = "page";
    check("with the screen left open, a web page that arrives later is said by itself (the 5-second refresh), and nothing false is shown", !!(await until(async () => allSay(await lists()), 20000, 300)) && nothingFalse(await lists()), JSON.stringify(await lists()).slice(0, 400));
    kit.now.mode = "scripted";
    check("and when the server answers well again the lists come back by themselves, with the same runs as before", !!(await until(async () => isGood(await lists()), 20000, 300)) && /Routines on 1 of 1 set up/.test((await lists()).stats), JSON.stringify(await lists()).slice(0, 400));

    /* ---- the real server: its real answers pass the stricter reading ---- */
    l = await show("real", {});
    check("with the real server (nothing is scripted) no list says that she cannot tell, so its real answers are read", !/I cannot tell/.test(JSON.stringify(l)) && !COMPUTER.test(JSON.stringify(l)), JSON.stringify(l).slice(0, 600));
    check("the real routine and the real calendar are listed", /QA list check routine/.test(l.routines) && /calendar\.example\.invalid/.test(l.calendar), JSON.stringify(l).slice(0, 600));
    check("and the two numbers come from the real answers", /Routines on \d+ of [1-9]\d* set up/.test(l.stats) && /Watching \d+ of \d+ sites/.test(l.stats), l.stats);

    /* ---- a small phone ---- */
    const small = await openPage(browser, PHONES[0]);
    const kit2 = await watchAgents(small.page);
    kit2.now.mode = "page";
    await go(small.page, "agents");
    await until(() => small.page.evaluate(() => /I cannot tell/.test(document.querySelector("#runList").innerText) && /I cannot tell/.test(document.querySelector("#calendarList").innerText)), 8000, 150);
    check("on a 360 px phone the screen says the same and does not scroll sideways", (await small.page.evaluate(() => /I cannot tell what she is working on/.test(document.querySelector("#runList").innerText) && /I cannot tell which routines she has/.test(document.querySelector("#routineList").innerText))) && (await noSideways(small.page)));
    await shot(small.page, "agents-not-json-phone");
    await small.ctx.close();

    /* ---- clean up what this section made ---- */
    try { for (const j of await jobs()) if (j.name === "QA list check routine") await api("DELETE", "/v1/v5/schedules/" + encodeURIComponent(j.job_id)); } catch (e) { /* the final clean-up removes it */ }
    try { await api("DELETE", "/v1/calendar/feeds/" + encodeURIComponent(realFeed.feed.feed_id)); } catch (e) { /* the final clean-up removes it */ }
    await ctx.close();
  });

  /* ------------------ the shared list of people: an answer that cannot be read forgot the names (update 23) */
  await section("The people list: an answer that cannot be read keeps the names", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const pip = await makePerson("QA Pip");
    const { page, ctx } = await openPage(browser, DESKTOP);
    let mode = "real";
    await page.setRequestInterception(true);
    page.on("request", (r) => {
      if (r.method() !== "GET" || new URL(r.url()).pathname !== "/v1/identity/people" || mode === "real") return r.continue();
      if (mode === "page") return r.respond(A_WEB_PAGE);
      return r.respond({ status: 200, contentType: "application/json", body: mode === "list" ? "[]" : "{}" });
    });
    await go(page, "identity");
    await until(() => page.evaluate((id) => IRAS.people.name(id) === "QA Pip", pip.person_id));
    check("a good answer: she has the name", await page.evaluate((id) => IRAS.people.name(id) === "QA Pip", pip.person_id));
    for (const [m, label] of [["page", "a web page"], ["list", "a JSON list"], ["object", "{}"]]) {
      mode = m;
      const after = await page.evaluate(async (id) => { await IRAS.people.load(true); return IRAS.people.name(id); }, pip.person_id);
      check(label + " for the list of people: the name is kept", after === "QA Pip", after);
      await go(page, "home");
      await go(page, "identity");
      await until(async () => (await innerText(page, "#ownHint")).includes(SAID));
      const hintText = await innerText(page, "#ownHint");
      const kept = await page.evaluate((id) => IRAS.people.name(id), pip.person_id);
      check(label + " on the Identity screen: it says it cannot read the answer, not that she knows nobody, and the name is kept",
        hintText === SAID && kept === "QA Pip", JSON.stringify({ hintText, kept }));
    }
    await ctx.close();
  });

  /* ------------------ the first list of people could not be read, and she acted as if she knew nobody (update 25) */
  await section("The people list: when the first list cannot be read, she says she cannot tell", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const noor = await makePerson("QA Noor");
    await api("POST", "/v1/v5/schedules", { name: "QA Noor reminder", prompt: "[reminder:" + noor.person_id + "] QA water the plants", next_run: new Date(Date.now() + 2 * 3600e3).toISOString() });
    await makeMemory("QA Noor likes green tea", "person:" + noor.person_id);
    // The list of people is broken from the very first question, until the test sets window.__people to "real".
    const breakPeople = () => {
      window.__people = window.__people || "page";
      const real = window.fetch.bind(window);
      window.fetch = (u, o) => {
        const url = new URL(String((u && u.url) || u), location.href);
        if (url.pathname !== "/v1/identity/people" || window.__people === "real") return real(u, o);
        return Promise.resolve(window.__people === "error"
          ? new Response("{}", { status: 503, headers: { "Content-Type": "application/json" } })
          : new Response("<!doctype html><html><body>Your service is waking up</body></html>", { status: 200, headers: { "Content-Type": "text/html" } }));
      };
    };
    const errorInstead = () => { window.__people = "error"; };
    const sub = (p) => p.evaluate(() => { const e = document.querySelector("#rnBody .is-who .rn-sub"); return e ? e.textContent : ""; });
    const hint = (p) => p.evaluate(() => IRAS.autoid.hint());
    const options = (p, sel) => p.$$eval(sel + " option", (all) => all.map((o) => (o.disabled ? "(off) " : "") + o.textContent));

    const { page, ctx } = await openPage(browser, DESKTOP, "light", null, false, [breakPeople]);
    await go(page, "home");
    await until(async () => (await sub(page)) === "I cannot tell who she knows", 12000);
    check("Right now: she cannot tell who she knows (not: Tap to say who is here)", (await sub(page)) === "I cannot tell who she knows", await sub(page));
    await shot(page, "people-first-unread-home");
    await go(page, "settings");
    check("the voice check sentence says she cannot tell (not: teach her a voice first)",
      (await hint(page)) === "On. I cannot tell if she has learned a voice. " + SAID && (await innerText(page, "#autoWhoHint")) === (await hint(page)), await hint(page));
    await go(page, "agents");
    await until(async () => /QA water the plants/.test(await innerText(page, "#routineList")), 12000);
    let list = await innerText(page, "#routineList");
    check("Agents: a reminder for somebody says she cannot tell who (not: someone she no longer knows)", /For Someone \(I cannot tell who\)/.test(list) && !/no longer knows/.test(list), list.slice(0, 250));
    await page.click("#addReminder");
    await page.waitForSelector("#remindDlg[open]");
    await until(async () => (await options(page, "#remindFor")).length > 1, 5000);
    const choices = await options(page, "#remindFor");
    check("the Remind me box says it cannot tell who she knows, instead of offering only Everyone", choices.join(" | ") === "Everyone | (off) I cannot tell who she knows", choices.join(" | "));
    await axeRun(page, "Remind me box when the list of people cannot be read");
    await page.$eval("#remindCancel", (e) => e.click());
    await go(page, "memory");
    await until(async () => /QA Noor likes green tea/.test(await innerText(page, "#memList")), 12000);
    list = await innerText(page, "#memList");
    check("Memory: her memory says she cannot tell whose it is (not: someone she no longer knows)", /Someone \(I cannot tell who\)/.test(list) && !/no longer knows/.test(list), list.slice(0, 250));

    /* ---- the list comes through: the Who window reads it, and every screen knows at once ---- */
    await go(page, "home");
    await page.evaluate(() => { window.__people = "real"; });
    await page.$eval("#rnBody [data-who-open]", (e) => e.click());
    await until(async () => /QA Noor/.test(await innerText(page, "#whoDlg")), 8000);
    await page.keyboard.press("Escape");
    await until(async () => (await sub(page)) === "Showing what is shared with everyone", 8000);
    check("when the list comes through, Right now says what is true again", (await sub(page)) === "Showing what is shared with everyone", await sub(page));
    check("and the voice check sentence no longer says it cannot tell", !(await hint(page)).includes("cannot tell"), await hint(page));
    await go(page, "agents");
    await until(async () => /For QA Noor/.test(await innerText(page, "#routineList")), 8000);
    check("and Agents has the name", /For QA Noor/.test(await innerText(page, "#routineList")) && !/cannot tell who/.test(await innerText(page, "#routineList")));
    await go(page, "memory");
    await until(async () => /QA Noor/.test(await innerText(page, "#memList")), 8000);
    check("and Memory has the name", !/cannot tell who/.test(await innerText(page, "#memList")));
    await ctx.close();

    /* ---- an error instead of a page ---- */
    const second = await openPage(browser, DESKTOP, "light", null, false, [errorInstead, breakPeople]);
    await go(second.page, "home");
    await until(async () => (await sub(second.page)) === "I cannot tell who she knows", 12000);
    check("an error for the first list: Right now says the same", (await sub(second.page)) === "I cannot tell who she knows", await sub(second.page));
    check("and the voice check sentence says it could not get the list", (await hint(second.page)) === "On. I cannot tell if she has learned a voice. I could not get the list of people.", await hint(second.page));
    await second.ctx.close();
    const phone = await openPage(browser, PHONES[0], "light", null, false, [breakPeople]);
    await go(phone.page, "home");
    await until(async () => (await sub(phone.page)) === "I cannot tell who she knows", 12000);
    check("on a 360 px phone (voice check off, so only Right now asks for the list): the same, and no sideways scroll", (await sub(phone.page)) === "I cannot tell who she knows" && (await noSideways(phone.page)), await sub(phone.page));
    await phone.ctx.close();
    try { for (const j of await jobs()) if (j.name === "QA Noor reminder") await api("DELETE", "/v1/v5/schedules/" + encodeURIComponent(j.job_id)); } catch (e) { /* the final clean-up removes it */ }
  });

  /* ------------------ Agents screen: buttons, switches and forms said "done" for pages that are not JSON (update 24) */
  await section("Agents screen: the buttons, the switches and the two forms when the server answers pages that are not JSON", async () => {
    const SAID = "The server answered, but not in a way I can read.";
    const cannot = (what) => "I cannot tell " + what + ". " + SAID + " Look at the list. Try again.";
    const owner = await makePerson("QA Owen");
    const job = await api("POST", "/v1/v5/schedules", { name: "QA switch routine", prompt: "QA say hello", interval_seconds: 3600 });
    const mon = await api("POST", "/v1/v5/monitors", { name: "QA site", kind: "website", config: { url: "https://qa.example.invalid" } });
    const feed = (await api("POST", "/v1/calendar/feeds", { url: "https://calendar.example.invalid/private/qa-actions.ics" })).feed;
    const added = [feed.feed_id];
    const { page, ctx } = await openPage(browser, DESKTOP);
    let bad = true;
    await page.setRequestInterception(true);
    page.on("request", (r) => (bad && r.method() === "POST" && /^\/v1\/(orchestration|v5\/(schedules|goals|monitors)|calendar\/feeds)/.test(new URL(r.url()).pathname) ? r.respond(A_WEB_PAGE) : r.continue()));
    await go(page, "agents");
    const press = async (sel) => { await page.evaluate(() => { window.__toasts.length = 0; }); await until(() => page.$(sel)); await page.$eval(sel, (e) => e.click()); };
    const said = (text) => until(async () => (await toasts(page)).some((t) => t.includes(text)), 8000, 100);
    const answerPrompt = (text) => page.evaluate((t) => { window.prompt = () => t; }, text);

    for (const [sel, text, what, false_] of [["#newTask", "QA do a thing", "if the task was started", "Started."], ["#addRoutine", "QA check mail", "if the routine was added", "Routine added."],
      ["#addGoal", "QA learn", "if the goal was added", "Goal added."], ["#addMonitor", "https://qa2.example.invalid", "if she is watching it now", "Now watching it."]]) {
      await answerPrompt(text);
      await press(sel);
      const ok = await said(cannot(what));
      const t = (await toasts(page)).join(" | ");
      check("a web page for " + sel + ": she says she cannot tell, and does not claim it", !!ok && !t.includes(false_), t);
    }
    const sw = '[data-job="' + job.job_id + '"]';
    await press(sw);
    check("a web page for the routine switch: she cannot tell, and the switch goes back", !!(await said(cannot("if the routine is paused"))) && (await page.$eval(sw, (e) => e.checked)));
    await press('[data-check-mon="' + mon.monitor_id + '"]');
    check("a web page for Check now: she cannot tell", !!(await said(cannot("if she checked it"))) && !(await toasts(page)).join(" ").includes("Checked."));
    const pick = '[data-cal-owner="' + feed.feed_id + '"]';
    await until(() => page.$(pick + ' option[value="' + owner.person_id + '"]'));
    await page.evaluate(() => { window.__toasts.length = 0; });
    await page.select(pick, owner.person_id);
    check("a web page for Whose calendar: she cannot tell, and the picker goes back", !!(await said(cannot("whose calendar it is now"))) && (await valueOf(page, pick)) === "");

    const remind = async () => {
      await press("#addReminder");
      await until(() => page.evaluate(() => document.querySelector("#remindDlg").open));
      await page.$eval("#remindWhat", (e) => { e.value = "QA bins"; });
      await page.$eval("#remindForm button[type=submit]", (e) => e.click());
    };
    await remind();
    await until(async () => (await innerText(page, "#remindError")) !== "");
    check("a web page for the reminder: the box stays open and says she cannot tell", (await innerText(page, "#remindError")) === cannot("if the reminder was set") && (await page.$eval("#remindDlg", (e) => e.open)) && !(await toasts(page)).join(" ").includes("Okay. I will remind"));
    await page.$eval("#remindCancel", (e) => e.click());
    const LINK = "https://calendar.example.invalid/private/qa-actions-2.ics";
    const addCal = async () => {
      await press("#addCalendar");
      await until(() => page.evaluate(() => document.querySelector("#calDlg").open));
      await page.$eval("#calUrl", (e, v) => { e.value = v; }, LINK);
      await page.$eval("#calForm button[type=submit]", (e) => e.click());
    };
    await addCal();
    await until(async () => (await innerText(page, "#calError")) !== "");
    check("a web page for Add calendar: the box stays open, says she cannot tell, and keeps the link in its box",
      (await innerText(page, "#calError")) === cannot("if the calendar was added") && (await page.$eval("#calDlg", (e) => e.open)) && (await valueOf(page, "#calUrl")) === LINK);
    await shot(page, "agents-actions-not-json");
    await axeRun(page, "the calendar box when the server answers a web page");
    await page.$eval("#calCancel", (e) => e.click());

    /* ---- the real server's answers are still read ---- */
    bad = false;
    for (const [sel, text, ok] of [["#addRoutine", "QA real routine", "Routine added."], ["#addGoal", "QA real goal", "Goal added."]]) {
      await answerPrompt(text);
      await press(sel);
      check("the real server's answer for " + sel + " still says " + ok, !!(await said(ok)), (await toasts(page)).join(" | "));
    }
    await press(sw);
    check("the real server's answer for the routine switch is still read", !!(await said("Routine is paused.")), (await toasts(page)).join(" | "));
    await until(() => page.$(pick + ' option[value="' + owner.person_id + '"]'));
    await page.evaluate(() => { window.__toasts.length = 0; });
    await page.select(pick, owner.person_id);
    check("the real server's answer for Whose calendar is still read", !!(await said("calendar.")), (await toasts(page)).join(" | "));
    await remind();
    check("the real server's answer for a reminder is still read", !!(await said("Okay. I will remind")), (await toasts(page)).join(" | "));
    await addCal();
    check("the real server's answer for Add calendar is still read", !!(await said("Calendar added:")), (await toasts(page)).join(" | "));
    try { for (const f of await feeds()) if (f.feed_id === feed.feed_id || /example\.invalid/.test(f.host)) await api("DELETE", "/v1/calendar/feeds/" + encodeURIComponent(f.feed_id)); } catch (e) { /* best effort */ }
    await ctx.close();
  });

  /* ------------------------------------------------ a website that is down still said "healthy" (update 25) */
  await section("Agents screen: a website that cannot be reached, answers with an error, and comes back", async () => {
    const setSite = (host, mode) => api("POST", "/qa/site", { host, mode });   // a pretend website of the test server
    const mine = [];
    const add = async (name, host) => { const m = await api("POST", "/v1/v5/monitors", { name, kind: "website", config: { url: "https://" + host + "/" } }); mine.push(m.monitor_id); return m.monitor_id; };
    await setSite("qa-shop.iras-test", "up");
    const shop = await add("QA shop", "qa-shop.iras-test");
    const { page, ctx } = await openPage(browser, DESKTOP);
    await go(page, "agents");
    const rowText = (p, id) => p.evaluate((x) => { const b = document.querySelector('[data-check-mon="' + x + '"]'); return b ? b.closest(".routine").innerText.replace(/\s+/g, " ").trim() : ""; }, id);
    const rowSays = (id, what, ms = 12000) => until(async () => (await rowText(page, id)).includes(what), ms, 150);
    const answerOf = async () => (await toasts(page)).filter((t) => /^(Checked|Could not|I cannot tell)/.test(t)).join(" | ");   // not the notices, which are toasts too
    const checkNow = async (id) => { await page.evaluate(() => { window.__toasts.length = 0; }); await page.$eval('[data-check-mon="' + id + '"]', (e) => e.click()); await until(answerOf, 10000); return answerOf(); };

    check("an automatic check of a site that is up: the list says healthy", !!(await rowSays(shop, "website, healthy", 20000)), await rowText(page, shop));
    await setSite("qa-shop.iras-test", "down");
    let said = await checkNow(shop);
    check("Check now on a site that cannot be reached: she says so, not Could not do that", said === "Checked. The site cannot be reached.", said);
    check("and the list says that it cannot be reached, not healthy", !!(await rowSays(shop, "problem: cannot be reached")) && !(await rowText(page, shop)).includes("healthy"), await rowText(page, shop));
    await shot(page, "watch-cannot-be-reached");
    await setSite("qa-shop.iras-test", "up");
    said = await checkNow(shop);
    check("when it comes back, Check now says it is healthy now", said === "Checked. It is healthy now.", said);
    check("and the list says healthy again", !!(await rowSays(shop, "website, healthy")), await rowText(page, shop));
    said = await checkNow(shop);
    check("a healthy site checked again just says Checked", said === "Checked.", said);
    await setSite("qa-shop.iras-test", "500");
    said = await checkNow(shop);
    check("an error code: Check now says which code it answered with", said === "Checked. Problem: it answered with code 500", said);
    check("and the list says the same, not no answer", !!(await rowSays(shop, "problem: it answered with code 500")), await rowText(page, shop));

    /* ---- by herself, without any button ---- */
    await setSite("qa-gone.iras-test", "down");
    const gone = await add("QA gone", "qa-gone.iras-test");
    check("an automatic check of a site that cannot be reached: the list says so, not: not checked yet", !!(await rowSays(gone, "problem: cannot be reached", 20000)), await rowText(page, gone));
    const noticed = (title, start) => until(() => page.evaluate((t, s) => IRAS.audit.items.some((i) => i.title === t && String(i.detail).startsWith(s)), title, start), 30000, 300);
    check("and she tells you in plain words", !!(await noticed("Monitor error: QA gone", "The site cannot be reached.")));
    await setSite("qa-gone.iras-test", "up");
    await api("POST", "/v1/v5/monitors/" + gone + "/pause");
    await api("POST", "/v1/v5/monitors/" + gone + "/resume");   // its turn comes at once
    check("when it comes back, an automatic check says healthy in the list", !!(await rowSays(gone, "website, healthy", 20000)), await rowText(page, gone));
    check("and she tells you that it is healthy now", !!(await noticed("Monitor changed: QA gone", "It is healthy now.")));
    await axeRun(page, "Agents screen with watched websites");

    await setSite("qa-shop.iras-test", "down");
    await api("POST", "/v1/v5/monitors/" + shop + "/check");
    const small = await openPage(browser, PHONES[0]);
    await go(small.page, "agents");
    await until(async () => (await rowText(small.page, shop)).includes("cannot be reached"), 8000, 150);
    check("on a 360 px phone it says the same and does not scroll sideways", (await rowText(small.page, shop)).includes("problem: cannot be reached") && (await noSideways(small.page)), await rowText(small.page, shop));
    await small.ctx.close();
    await ctx.close();
    for (const id of mine) { try { await api("DELETE", "/v1/v5/monitors/" + id); } catch (e) { /* best effort */ } }
  });

  /* ------------------------------------------------------------ Right now */
  await section("Right now: the card, the switch and what she is given", async () => {
    /* The first checks need a server with no calendar and no reminder at all (earlier sections leave some behind). */
    for (const f of await feeds()) if (/^QA/.test(f.name)) await api("DELETE", "/v1/calendar/feeds/" + encodeURIComponent(f.feed_id));
    for (const j of await jobs()) if (/QA/.test(j.name + " " + j.prompt)) await api("DELETE", "/v1/v5/schedules/" + encodeURIComponent(j.job_id));
    const at = (min) => new Date(Date.now() + min * 60000).toISOString().replace(/\.\d{3}Z$/, "+00:00");
    const remind = (prefix, text, min) => api("POST", "/v1/v5/schedules", { name: "Reminder: QA " + text, prompt: prefix + " QA " + text, next_run: at(min) });
    const { page, ctx } = await openPage(browser, DESKTOP, "light", null);
    const sent = await watchChat(page);
    const row = async (k) => (await cardRows(page))[k] || "";
    const shows = (k, re) => until(async () => re.test(await row(k)), 12000, 150);

    /* nothing is set up yet */
    check("the card is on Home, with its heading", await page.$eval("#rightNow", (e) => e.offsetParent !== null && /^Right now/.test(e.innerText)));
    // The card is drawn before the list of people has come, so on a slow computer it was read too early. Wait for the list first.
    await until(() => page.evaluate(() => IRAS.people.all().length > 0), 20000, 150);
    const t0 = await cardRows(page);
    check("it always has the time of day and the clock", /(Morning|Afternoon|Evening|Night) · \d{1,2}:\d{2}/.test(t0.time || ""), t0.time);
    check("with nobody picked it says so and says what it shows", /No one picked/.test(t0.who || "") && /shared with everyone/.test(t0.who || ""), t0.who);
    await shows("event", /No calendar yet/);
    check("no calendar at all: it says so and offers to add one", /No calendar yet/.test(await row("event")) && (await page.$eval("#rnBody .rn-row.is-event a", (a) => a.getAttribute("href"))) === "#/agents" && (await feeds()).length === 0, await row("event"));
    check("no reminders: it says so", /Nothing due in the next 4 hours/.test(await row("reminders")), await row("reminders"));

    /* each person's own things */
    await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-rightnow-shared.ics", name: "QA Right now shared" });
    await api("POST", "/v1/calendar/feeds", { url: "https://example.com/qa-rightnow-alice.ics", name: "QA Right now Alice", owner: alice.person_id });
    await remind("[reminder]", "RN bins", 50);
    await remind("[reminder:" + alice.person_id + "]", "RN call mum", 45);
    await remind("[reminder:" + bob.person_id + "]", "RN surprise", 55);
    await page.evaluate(() => IRAS.rightNow.refresh(true));
    await shows("event", /QA Dentist/);
    let r = await row("reminders");
    check("nobody picked: only the shared reminder, not Alice's or Bob's", /QA RN bins/.test(r) && !/RN call mum/.test(r) && !/RN surprise/.test(r), r);
    check("the next event shows when it starts", /QA Dentist.* in \d+ h \d+ min/.test(await row("event")), await row("event"));

    await setWho(page, alice);
    await shows("reminders", /RN call mum/);
    r = await row("reminders");
    check("Alice: her own reminder first, then the shared one, never Bob's", /QA RN call mum.*QA RN bins/.test(r) && !/RN surprise/.test(r), r);
    check("the shared one says it is for everyone (people are taught here)", /QA RN bins.*for everyone/.test(r) && !/RN call mum[^Q]*for everyone/.test(r), r);
    check("she is named, with how she was known", /QA Alice/.test(await row("who")) && /picked by hand/.test(await row("who")), await row("who"));

    /* the card never shows one person's things for another person, not even for a moment */
    const gap = await page.evaluate((b) => {
      IRAS.who.set(b, "chosen");   // the card is redrawn right away; the answer for Bob has not come yet
      return document.querySelector("#rnBody").innerText.replace(/\s+/g, " ");
    }, { person_id: bob.person_id, name: bob.name });
    check("after the person changes, the old person's things are gone at once", !/RN call mum/.test(gap) && !/QA Dentist/.test(gap) && /Checking/.test(gap), gap);
    await shows("reminders", /RN surprise/);
    r = await row("reminders");
    check("Bob: his own reminder and the shared one, not Alice's", /QA RN surprise/.test(r) && /QA RN bins/.test(r) && !/RN call mum/.test(r), r);

    const guestGap = await page.evaluate(() => { IRAS.who.guest(); return document.querySelector("#rnBody").innerText.replace(/\s+/g, " "); });
    check("a guest: only the time. The private rows are hidden, in the same moment", /A guest/.test(guestGap) && (guestGap.match(/Hidden for a guest/g) || []).length === 2 && !/RN surprise|RN bins|QA Dentist/.test(guestGap), guestGap);
    await sleep(1500);
    check("...and they stay hidden after the server has answered", !/RN surprise|RN bins|QA Dentist/.test(await page.$eval("#rightNow", (e) => e.innerText)));
    await shot(page, "right-now-guest");
    await nobody(page);
    await shows("reminders", /RN bins/);
    check("nobody again: shared things only", !/RN call mum|RN surprise/.test(await row("reminders")));

    /* her thinking gets the same request, and only while the switch is on */
    await setWho(page, alice);
    await shows("reminders", /RN call mum/);
    await shot(page, "right-now-alice");
    await axeRun(page, "Home with Right now (Alice)");
    await page.evaluate(() => IRAS.run("QA hello"));
    await until(() => sent.length === 1, 6000);
    const m1 = sent[0] || {};
    check("the chat carries the time zone and the clock offset, and who is here", !!m1.right_now && typeof m1.right_now.tz === "string" && m1.right_now.tz.length > 2 && Number.isInteger(m1.right_now.offset) && !!m1.speaker && m1.speaker.person_id === alice.person_id, JSON.stringify({ right_now: m1.right_now, speaker: m1.speaker && m1.speaker.person_id }));
    check("it sends no event or reminder text (the server reads those itself)", !/RN call mum|QA Dentist/.test(JSON.stringify(m1)), JSON.stringify(m1).slice(0, 200));
    await sleep(700);

    await go(page, "settings");
    check("Settings has a Right now switch, with a name, and it is on by itself", await page.$eval("#setRightNow", (e) => e.checked === true && e.getAttribute("role") === "switch" && !!document.querySelector("label[for='setRightNow']") && /Tell her what is going on around her/.test(document.querySelector("label[for='setRightNow']").innerText)));
    await page.evaluate(() => IRAS.check.run());
    await until(() => page.$eval('#checkList [data-check="rightnow"]', (e) => e.dataset.state !== "wait"), 40000, 300);
    const rc = await page.$eval('#checkList [data-check="rightnow"]', (e) => ({ state: e.dataset.state, text: e.innerText.replace(/\s+/g, " ") }));
    check("Check everything has a Right now line: it works, and it names no event or reminder", rc.state === "ok" && /Right now.*Works, as the person who is here/.test(rc.text) && /reminders are due soon/.test(rc.text) && !/QA Dentist|RN call mum|RN bins/.test(rc.text), JSON.stringify(rc));
    await page.evaluate(() => document.querySelector("#setRightNow").click());
    await sleep(400);
    check("switched off: the setting is saved, and she says what it means", await page.evaluate(() => IRAS.settings.rightNow === false && IRAS.rightNow.enabled() === false && IRAS.rightNow.forChat() === undefined) && /Right now is off/.test((await toasts(page)).join(" ")), JSON.stringify(await toasts(page)));
    await go(page, "home");
    check("switched off: the card is gone from Home", await page.$eval("#rightNow", (e) => e.offsetParent === null));
    await page.evaluate(() => IRAS.check.run());
    await until(() => page.$eval('#checkList [data-check="rightnow"]', (e) => e.dataset.state !== "wait"), 40000, 300);
    check("switched off: the Right now line says so and is skipped", await page.$eval('#checkList [data-check="rightnow"]', (e) => e.dataset.state === "skip" && /switched off in Settings/.test(e.innerText)));
    await go(page, "home");
    await page.evaluate(() => IRAS.run("QA hello again"));
    await until(() => sent.length === 2, 6000);
    check("switched off: the chat goes out with no Right now request at all", !!sent[1] && sent[1].right_now === undefined && !!sent[1].speaker, JSON.stringify(sent[1] && sent[1].right_now));
    await sleep(700);
    await go(page, "settings");
    await page.evaluate(() => document.querySelector("#setRightNow").click());
    await sleep(300);
    await go(page, "home");
    await shows("reminders", /RN call mum/);
    check("switched on again: the card is back with Alice's things", await page.$eval("#rightNow", (e) => e.offsetParent !== null));
    await page.evaluate(() => IRAS.run("QA hello a third time"));
    await until(() => sent.length === 3, 6000);
    check("switched on again: the chat carries the request again", !!sent[2] && !!sent[2].right_now && typeof sent[2].right_now.tz === "string", JSON.stringify(sent[2] && sent[2].right_now));
    await ctx.close();
  });

  /* ------------------------------------------------------------ Phone widths */
  for (const size of PHONES) {
    await section("Phone " + size.width + " px wide", async () => {
      const { page, ctx } = await openPage(browser, size);
      await setWho(page, alice);
      const tag = size.width + "px";

      await go(page, "memory");
      await page.evaluate(() => document.querySelector("input[name='memView'][value='list']").click());
      await sleep(400);
      check(tag + " Memory: nothing sticks out sideways", await noSideways(page));
      check(tag + " Memory: the Show choice is inside the screen", await insideScreen(page, "#memFilter").catch(() => false) || await page.$eval("#memFilter", (e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1; }));
      await page.$eval("#memNew", (e) => e.scrollIntoView({ block: "center" }));
      check(tag + " Memory: Whose memory? is inside the screen", await page.$eval("#memWhose", (e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1; }));
      await shot(page, "memory-" + tag);
      await axeRun(page, "Memory list (" + tag + ")");

      await go(page, "identity");
      await until(() => page.$$eval("#ownList .own-row", (e) => e.length >= 2));
      await until(() => page.$$eval("#styleList .style-row", (e) => e.length >= 3));
      check(tag + " Identity: nothing sticks out sideways", await noSideways(page));
      check(tag + " Identity: every Start over button is inside the screen", await page.$$eval("#styleList button", (bs) => bs.length > 0 && bs.every((b) => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1; })));
      check(tag + " Identity: all the buttons of every person are inside the screen", await page.$$eval("#ownList button", (bs) => bs.every((b) => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1; })));
      await page.$eval("#ownCard", (e) => e.scrollIntoView({ block: "start" }));
      await shot(page, "identity-" + tag);
      await page.$eval("#styleCard", (e) => e.scrollIntoView({ block: "start" }));
      await shot(page, "identity-styles-" + tag);
      await axeRun(page, "Identity (" + tag + ")");

      await go(page, "agents");
      await until(() => page.evaluate(() => document.querySelector("[data-cal-owner]") !== null || true));
      check(tag + " Agents: nothing sticks out sideways", await noSideways(page));
      await tap(page, "#addReminder");
      await page.waitForSelector("#remindDlg[open]");
      check(tag + " Remind me form fits the screen", await insideScreen(page, "#remindDlg"));
      await shot(page, "remind-" + tag);
      await axeRun(page, "Remind me form (" + tag + ")");
      await page.keyboard.press("Escape");
      await tap(page, "#addCalendar");
      await page.waitForSelector("#calDlg[open]");
      check(tag + " Add a calendar form fits the screen", await insideScreen(page, "#calDlg"));
      await shot(page, "calendar-" + tag);
      await page.keyboard.press("Escape");
      await sleep(200);
      await axeRun(page, "Agents (" + tag + ")");

      /* Home: a tall phone has the one-line card, a short phone has a clock button in the Live activity row instead */
      await go(page, "home");
      await until(() => page.evaluate(() => /RN call mum/.test(document.querySelector("#rnBody").textContent)), 12000);
      check(tag + " Home: nothing sticks out sideways", await noSideways(page));
      const tall = size.height >= 800;
      const shown = (sel) => page.$eval(sel, (e) => e.offsetParent !== null || getComputedStyle(e).position === "fixed");
      if (tall) {
        check(tag + " Home: the card is one line, inside the screen, and shows Alice's next reminder", (await shown("#rightNow")) && (await insideScreen(page, "#rightNow")) && /QA RN call mum/.test(await innerText(page, "#rnSummary")), await innerText(page, "#rnSummary"));
        check(tag + " Home: the clock button is not needed here", !(await shown("#rnOpen")));
        await tap(page, "#rnToggle");
      } else {
        check(tag + " Home: the card row is hidden (no height to spare), and a clock button is inside the screen", !(await shown("#rightNow")) && (await shown("#rnOpen")) && (await insideScreen(page, "#rnOpen")));
        await tap(page, "#rnOpen");
      }
      await page.waitForSelector("#rightNow.is-open");
      await sleep(200);
      check(tag + " Home: the opened card is inside the screen and shows all four rows", (await insideScreen(page, "#rightNow")) && (await page.$$eval("#rnBody .rn-row", (l) => l.length)) === 4 && /QA Dentist/.test(await innerText(page, "#rnBody")));
      check(tag + " Home: opening it is told to screen readers", await page.$eval(tall ? "#rnToggle" : "#rnOpen", (e) => e.getAttribute("aria-expanded") === "true"));
      await shot(page, "right-now-open-" + tag);
      await axeRun(page, "Home with Right now open (" + tag + ")");
      await page.keyboard.press("Escape");
      await sleep(200);
      check(tag + " Home: Escape closes it and puts focus back on the button that opened it", await page.evaluate((id) => !document.querySelector("#rightNow").classList.contains("is-open") && document.activeElement && document.activeElement.id === id, tall ? "rnToggle" : "rnOpen"));
      await ctx.close();
    });
  }

  /* ----------------------------------------------- the other look: dark ---- */
  await section("Dark look", async () => {
    const { page, ctx } = await openPage(browser, DESKTOP, "dark");
    await go(page, "memory");
    await page.evaluate(() => document.querySelector("input[name='memView'][value='list']").click());
    await sleep(500);
    await axeRun(page, "Memory list (dark)");
    await go(page, "identity");
    await until(() => page.$$eval("#ownList .own-row", (e) => e.length >= 2));
    await until(() => page.$$eval("#styleList .style-row", (e) => e.length >= 3));
    await axeRun(page, "Identity (dark)");
    await page.$eval("#styleCard", (e) => e.scrollIntoView({ block: "start" }));
    await shot(page, "identity-styles-dark");
    await go(page, "agents");
    await page.click("#addReminder");
    await page.waitForSelector("#remindDlg[open]");
    await axeRun(page, "Remind me form (dark)");
    await shot(page, "remind-dark");
    await page.keyboard.press("Escape");
    await go(page, "home");
    await setWho(page, alice);
    await until(() => page.evaluate(() => /RN call mum/.test(document.querySelector("#rnBody").textContent)), 12000);
    await shot(page, "right-now-dark");
    await axeRun(page, "Home with Right now (dark)");
    await ctx.close();
  });

  /* ---------------------------------------------------------------- the end */
  await cleanup();
  await browser.close();

  const errors = pageProblems.filter((p, i, a) => a.indexOf(p) === i);
  const real = errors.filter((p) => /^page error/.test(p));
  check("no uncaught errors in the page", real.length === 0, real.join(" | "));
  if (errors.length) console.log("\nConsole messages from the page (" + errors.length + "):\n  " + errors.slice(0, 12).map((e) => e.slice(0, 200)).join("\n  "));

  const failed = results.filter((r) => !r.ok);
  console.log("\n" + (results.length - failed.length) + " of " + results.length + " checks passed." + (failed.length ? " FAILED: " + failed.map((f) => f.name).join("; ") : ""));
  process.exit(failed.length ? 1 : 0);
})().catch(async (e) => { console.error("The test could not run: " + (e && e.message || e)); try { await cleanup(); } catch (x) { /* ignore */ } process.exit(2); });
