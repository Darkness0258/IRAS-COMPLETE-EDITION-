/* ==========================================================================
   Identity: real Face ID and real Voice ID.

     GET    /v1/identity/status                     is each one ready on the server
     GET    /v1/identity/people                     who she knows
     POST   /v1/identity/face/enroll    { name, image }   one picture of one person
     POST   /v1/identity/face/verify    { image, frames } who is this
     POST   /v1/identity/voice/enroll   { name, audio }   one recording of one person
     POST   /v1/identity/voice/verify   { audio }         who is speaking
     DELETE /v1/identity/people/{id}/face               forget a face
     DELETE /v1/identity/people/{id}/voice              forget a voice
     POST   /v1/identity/people/{id}/claim-memory       the old shared memories and facts become this person's
     POST   /v1/identity/people/{id}/share-memory       ALL of this person's memories and facts become shared
     GET    /v1/identity/leftovers                  what people she forgot before left behind (numbers only)
     POST   /v1/identity/leftovers/clean { confirm, check }   delete it (only with the check of the numbers on screen)

   The camera and the microphone are only on while you teach or check, and only
   while you are on this screen. Pictures and recordings go to your server for one
   check and are thrown away. Only numbers are kept. Neither one replaces an approval.
   ========================================================================== */
"use strict";

(function () {
  let stream = null, busy = false;       // camera, and "a teach or check is running"
  let ear = null, stopRecording = null;  // microphone, and a way to end a recording early
  let micBefore = null;                  // what the header "Mic" chip said before Voice ID turned it on
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const say = (t) => { $("#facePrompt").textContent = t; };
  const hear = (t) => { $("#voicePrompt").textContent = t; };
  const json = (body) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  /* IRAS.api gives back null, and does not fail, when the server says OK with a page that is not JSON (a wrong address, a
     sign-in page, a proxy that is waking the server up). The two read-only questions below (what "Forget completely" would
     delete, and what people she forgot before left behind) always get an object back, so anything else cannot be read. */
  const readable = (a) => !!a && typeof a === "object" && !Array.isArray(a);
  const UNREADABLE = "The server answered, but not in a way I can read.";
  /* The other half: the step that DELETES got an answer that is not JSON. The server may have deleted everything, a part,
     or nothing, and this page cannot know, so it says exactly that and sends the person to the list, which shows the truth. */
  const CANNOT_TELL = "I cannot tell if anything was deleted.";
  const LOOK = " Look at the list.";
  /* The list could not be read again after something was said. "Look at the list" is then no help (there is no list), so it goes. */
  const afterLook = (msg) => (msg ? String(msg).replace(LOOK, "") + " I could not look again. " + UNREADABLE : UNREADABLE);
  /* Update 15: the same for the two steps that CHANGE something without deleting it: Start over (her style for one person) and the
     two memory buttons. A web page does not say if it happened, so these say that, and where the truth can be seen. */
  const cannotStartOver = (name) => "I cannot tell if she started over with " + name + ".";   // + LOOK: the list on that card shows it
  const CANNOT_MOVE = "I cannot tell if the memories were moved. Look at the Memory screen.";   // the Memory screen says whose each memory is
  const UNREAD = new Error(UNREADABLE);   // thrown inside a load when its answer cannot be read, so its catch can tell it from a real failure
  /* Update 16: the same for the four buttons that use the camera and the microphone.
     A CHECK (Who is this? Who is speaking?) changes nothing, so a page that is not JSON only means there is no answer: it says so, and you try again.
     A TEACH (Teach her my face, Teach her my voice) answers { ok: true, ... } when the server kept it, and every failure is an error. So only that
     counts as taught. A page that is not JSON is not a "no" either: the server may have kept it. So it says it cannot tell, and the list on that
     card shows the truth. */
  const kept = (a) => readable(a) && a.ok === true;
  const cannotWho = (what) => "I cannot tell " + what + ". " + UNREADABLE + " Try again.";   // a check: there is no list to look at
  const cannotKeep = (what) => "I cannot tell if she kept your " + what + ".";                // a teach (+ LOOK: the list on that card shows it)
  const notKept = (what) => Object.assign(new Error("I cannot tell if she kept that " + what + "."), { unsure: true });   // thrown inside a teach, so its catch can count it
  /* A teach that could not be confirmed said "Look at the list", and the lists are read again (as after every teach). If they cannot be read
     either, there is no list to look at, so the sentence says that instead. Only if nothing newer was said on that card meanwhile. */
  async function lookAgain(said, now, put) {
    const why = await refresh();   // "" when the lists were read, else the sentence that tells why not
    if (said && why && now() === said) put(said.replace(LOOK, "") + " I could not look again. " + why);
  }
  const STEPS = ["Look straight at the camera.", "Turn a little to the left.", "Turn a little to the right.", "Look straight again.", "Tilt your head a little."];
  const LINES = [
    "Hello IRAS, it is me. Please remember my voice, so you know when I am the one talking.",
    "The quick brown fox jumps over the lazy dog, then runs along the river to the old bridge.",
    "Today is a good day to start something new. Tell me what is on my list, and what to do first.",
  ];
  const CLIP_MS = 8000, CHECK_MS = 6000;  // how long each recording lasts
  const QUIET = 0.004;                    // below this the microphone heard nothing (about -48 dB)

  /* the name field on each card: if one is empty, use what is written in the other */
  function nameFrom(own, other) {
    const a = $(own), b = $(other), v = a.value.trim() || b.value.trim();
    if (v && !a.value.trim()) a.value = v;
    return v;
  }

  /* ---------- Face ID ---------- */
  function setCam(on) { S.cam = on ? "on" : "off"; bus.emit("cam", { state: on ? "on" : "off" }); }

  async function startCam() {
    if (stream) return true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
    } catch (e) {
      say("I cannot use the camera. Allow it for this site, then try again.");
      return false;
    }
    const v = $("#faceVideo");
    v.srcObject = stream;
    await v.play().catch(() => {});
    setCam(true);
    $("#faceCam span").textContent = "Stop camera";
    say("Camera is on.");
    return true;
  }

  function stopCam() {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
    $("#faceVideo").srcObject = null;
    setCam(false);
    $("#faceCam span").textContent = "Start camera";
  }

  function snap() {
    const v = $("#faceVideo"), c = document.createElement("canvas");
    const w = Math.min(640, v.videoWidth || 640), h = Math.round((w * (v.videoHeight || 480)) / (v.videoWidth || 640));
    c.width = w; c.height = h;
    c.getContext("2d").drawImage(v, 0, 0, w, h);
    return c.toDataURL("image/jpeg", 0.85);
  }

  async function enroll() {
    const name = nameFrom("#faceName", "#voiceName");
    if (!name) { say("Write your name first."); $("#faceName").focus(); return; }
    if (busy) return;
    busy = true;
    let said = "";   // the sentence that sends you to the list, if there was one
    try {
      if (!(await startCam())) return;
      let good = 0, unsure = 0;
      for (let i = 0; i < STEPS.length; i++) {
        say(STEPS[i] + " (" + (i + 1) + " of " + STEPS.length + ")");
        await sleep(1500);
        try {
          const r = await IRAS.api("/v1/identity/face/enroll", json({ name, image: snap() }));
          if (!kept(r)) throw notKept("picture");   // OK, but not a yes: only a picture the server says it kept counts
          good++;
        } catch (e) { if (e && e.unsure) unsure++; say(e.message); await sleep(1500); }
      }
      if (good >= 3) {
        say("Done. I know your face now, " + name + ".");
        if (IRAS.voice) IRAS.voice.speak("Okay " + name + ". I will remember you.");
      } else if (unsure) say(said = cannotKeep("face") + LOOK);   // she may have kept some of them: not "I only got", and not "Done"
      else say("I only got " + good + " good pictures. Try again in better light.");
    } finally { busy = false; lookAgain(said, () => $("#facePrompt").textContent, say); }
  }

  async function check() {
    if (busy) return;
    busy = true;
    try {
      if (!(await startCam())) return;
      say("Turn your head slowly left and right.");
      const frames = [];
      for (let i = 0; i < 5; i++) { await sleep(500); frames.push(snap()); }
      const r = await IRAS.api("/v1/identity/face/verify", json({ image: frames[2], frames }));
      if (!readable(r)) { say(cannotWho("who this is")); return; }   // OK, but not with an object: not "Cannot read properties of null", and no guess
      const live = r.liveness && r.liveness.checked ? (r.liveness.passed ? " I saw you turn your head." : " I did not see you turn your head, so I cannot rule out a photo.") : "";
      if (!r.faces) say("I cannot see a face.");
      else if (r.match) {
        if (IRAS.who) IRAS.who.set(r.match, "face", r.match.score);
        say("It is " + r.match.name + " (" + Math.round(r.match.score * 100) + "% sure)." + live + " I will use your name in chat.");
        if (IRAS.voice) IRAS.voice.speak("Hey " + r.match.name + ". It is you.");
      } else say((r.message || "I do not know you.") + live);
    } catch (e) { say(e.message || "That did not work."); }
    finally { busy = false; }
  }

  /* ---------- Voice ID: recording ---------- */
  function level(v) { $("#voiceLevel").style.setProperty("--p", String(clamp(v * 7, 0, 1))); }
  function clock(t) { $("#voiceTime").textContent = t || "\u00a0"; }

  function drawLines(state) {
    $("#voiceLines").innerHTML = LINES.map((t, i) => {
      const s = state[i] || "";
      return `<li data-s="${s}">${icon(s === "done" ? "circle-check" : s === "now" ? "loader-circle" : "circle-dot", "i-sm")}<span>${esc(t)}</span></li>`;
    }).join("");
  }

  /* Opens the microphone. The sound context is made first, straight from your tap,
     because some phones only allow that. */
  async function openEar() {
    if (ear) return true;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      hear("This browser cannot record sound. Use Chrome, Edge or Safari.");
      return false;
    }
    const ctx = new AC();
    try { if (ctx.state === "suspended") await ctx.resume(); } catch (e) { /* the first recording tries again */ }
    try {
      const mic = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
      ear = { ctx, mic };
      micBefore = S.mic;  // the header chip tells the truth while she records
      S.mic = "on"; bus.emit("mic", { state: "on" });
      return true;
    } catch (e) {
      ctx.close().catch(() => {});
      hear(e && e.name === "NotReadableError"
        ? "The microphone is busy. Close whatever else is using it, then try again."
        : "I cannot use the microphone. Allow it for this site, then try again.");
      return false;
    }
  }

  function closeEar() {
    if (!ear) return;
    const { ctx, mic } = ear;
    ear = null;
    mic.getTracks().forEach((t) => t.stop());
    ctx.close().catch(() => {});
    level(0); clock("");
    if (micBefore !== null) {
      if (micBefore !== "on") { S.mic = micBefore; bus.emit("mic", { state: micBefore }); }  // if it was on already, leave it
      micBefore = null;
    }
  }

  function joinChunks(chunks) {
    let n = 0;
    for (const c of chunks) n += c.length;
    const out = new Float32Array(n);
    let at = 0;
    for (const c of chunks) { out.set(c, at); at += c.length; }
    return out;
  }

  /* Records for `ms` milliseconds. Resolves with { samples, rate, peak }.
     (A script processor is old but works in every browser and in the Android web view.) */
  async function recordClip(ms) {
    const { ctx, mic } = ear;
    if (ctx.state === "suspended") { try { await ctx.resume(); } catch (e) { /* try anyway */ } }
    return new Promise((resolve, reject) => {
      const chunks = [], src = ctx.createMediaStreamSource(mic), node = ctx.createScriptProcessor(4096, 1, 1), mute = ctx.createGain();
      mute.gain.value = 0;  // the processor only runs while connected to the output, and she must not play you back
      let peak = 0, over = false;
      const t0 = performance.now();
      const finish = (err) => {
        if (over) return;
        over = true;
        clearInterval(tick);
        node.onaudioprocess = null;
        try { src.disconnect(); node.disconnect(); mute.disconnect(); } catch (e) { /* already apart */ }
        stopRecording = null; level(0); clock("");
        if (err) reject(err); else resolve({ samples: joinChunks(chunks), rate: ctx.sampleRate, peak });
      };
      node.onaudioprocess = (e) => {
        const x = e.inputBuffer.getChannelData(0);
        chunks.push(new Float32Array(x));  // a copy: the browser reuses its buffer
        let sum = 0;
        for (let i = 0; i < x.length; i++) sum += x[i] * x[i];
        const rms = Math.sqrt(sum / x.length);
        if (rms > peak) peak = rms;
        level(rms);
      };
      const tick = setInterval(() => {
        const left = Math.max(0, ms - (performance.now() - t0));
        clock(Math.ceil(left / 1000) + " s");
        if (left <= 0) finish();
      }, 100);
      stopRecording = () => finish(Object.assign(new Error("stopped"), { stopped: true }));
      src.connect(node); node.connect(mute); mute.connect(ctx.destination);
    });
  }

  /* ---------- Voice ID: sending ---------- */
  /* 16-bit mono WAV, which is all the server needs to read. */
  function wavBlob(samples, rate) {
    const n = samples.length, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    const text = (at, s) => { for (let i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i)); };
    text(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); text(8, "WAVE"); text(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    text(36, "data"); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  function dataUrl(blob) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      r.onerror = () => reject(r.error || new Error("Could not prepare the recording."));
      r.readAsDataURL(blob);
    });
  }

  /* The model listens at 16 000 samples a second. The browser records at 44 100 or 48 000,
     so it is brought down here, which also makes the upload three times smaller.
     If the browser cannot do that, the server does it. */
  async function to16k(samples, rate) {
    if (rate === 16000) return samples;
    try {
      const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
      const job = new Offline(1, Math.max(1, Math.ceil((samples.length * 16000) / rate)), 16000);
      const buffer = job.createBuffer(1, samples.length, rate);
      buffer.getChannelData(0).set(samples);
      const source = job.createBufferSource();
      source.buffer = buffer; source.connect(job.destination); source.start();
      return (await job.startRendering()).getChannelData(0);
    } catch (e) { return null; }
  }

  async function pack(clip) {
    const small = await to16k(clip.samples, clip.rate);
    return dataUrl(wavBlob(small || clip.samples, small ? 16000 : clip.rate));
  }

  const NO_SOUND = "I heard no sound. Check that your microphone is on and not muted.";
  const failed = (e) => hear((e && e.message) || "That did not work.");

  /* ---------- Voice ID: teaching and checking ---------- */
  async function teachVoice() {
    const name = nameFrom("#voiceName", "#faceName");
    if (!name) { hear("Write your name first."); $("#voiceName").focus(); return; }
    if (busy) return;
    busy = true;
    const state = LINES.map(() => "");
    let said = "";   // the sentence that sends you to the list, if there was one
    try {
      if (!(await openEar())) return;
      let good = 0, unsure = 0;
      for (let i = 0; i < LINES.length; i++) {
        state[i] = "now"; drawLines(state);
        hear("Line " + (i + 1) + " of " + LINES.length + ": say it out loud. Keep talking until the time ends.");
        try {
          const clip = await recordClip(CLIP_MS);
          if (clip.peak < QUIET) throw new Error(NO_SOUND);
          hear("Checking…");
          const r = await IRAS.api("/v1/identity/voice/enroll", json({ name, audio: await pack(clip) }));
          if (!kept(r)) throw notKept("recording");   // OK, but not a yes: only a recording the server says it kept counts, and gets its tick
          good++; state[i] = "done";
        } catch (e) {
          state[i] = "";
          if (e && e.stopped) return;  // you left this screen
          if (e && e.unsure) unsure++;
          failed(e);
          drawLines(state);
          await sleep(2500);
        }
        drawLines(state);
      }
      closeEar();
      if (good >= 2) {
        hear("Done. I know your voice now, " + name + ".");
        if (IRAS.voice) IRAS.voice.speak("Okay " + name + ". I will remember your voice.");
      } else if (unsure) hear(said = cannotKeep("voice") + LOOK);   // she may have kept some of them: not "I only got", and not "Done"
      else hear("I only got " + good + " good recording" + (good === 1 ? "" : "s") + ". Try again in a quiet place, close to the microphone.");
    } finally { closeEar(); busy = false; lookAgain(said, () => $("#voicePrompt").textContent, hear); }
  }

  async function checkVoice() {
    if (busy) return;
    busy = true;
    try {
      if (!(await openEar())) return;
      hear("Say anything for a few seconds. Talk the way you normally do.");
      let r;
      try {
        const clip = await recordClip(CHECK_MS);
        closeEar();
        if (clip.peak < QUIET) throw new Error(NO_SOUND);
        hear("Checking…");
        r = await IRAS.api("/v1/identity/voice/verify", json({ audio: await pack(clip) }));
      } catch (e) {
        if (!(e && e.stopped)) failed(e);
        return;
      }
      if (!readable(r)) { hear(cannotWho("who is speaking")); return; }   // OK, but not with an object: not a prompt that stays on "Checking…"
      if (!r.heard) hear(r.message);
      else if (r.match) {
        if (IRAS.who) IRAS.who.set(r.match, "voice", r.match.score);
        hear("It is " + r.match.name + " (" + Math.round(r.match.score * 100) + "% sure). I will use your name in chat.");
        if (IRAS.voice) IRAS.voice.speak("Hey " + r.match.name + ". I know your voice.");
      } else {
        hear((r.message || "I do not know you.") + (r.closest ? " The closest voice I know is " + r.closest.name + " (" + Math.round(r.closest.score * 100) + "%)." : ""));
      }
    } finally { closeEar(); busy = false; }
  }

  /* ---------- who she knows ---------- */
  function badge(sel, count) {
    const b = $(sel);
    b.className = "badge" + (count ? " accent" : "");
    b.textContent = count ? count + (count === 1 ? " person" : " people") : "Not set up";
  }

  function row(x, count, noun, attr) {
    return `<li class="id-row"><span class="grow"><strong>${esc(x.name)}</strong> <span class="muted">${count} ${noun}${count === 1 ? "" : "s"}</span></span>` +
      `<button type="button" class="btn-icon sm" ${attr}="${esc(x.person_id)}" aria-label="Forget ${esc(x.name)}" title="Forget">${icon("trash-2", "i-sm")}</button></li>`;
  }

  /* ---------- each person's own memories ---------- */
  let known = [], moving = false, ownMsg = "";   // ownMsg: what the last move did, until you leave the screen
  const count = (n, one, many) => n + " " + (n === 1 ? one : many);

  function drawOwn() {
    $("#ownList").innerHTML = known.map((x) =>
      `<li class="own-row"><strong class="grow">${esc(x.name)}</strong>` +
      `<button type="button" class="btn sm" data-claim="${esc(x.person_id)}" aria-label="Make the old memories mine, for ${esc(x.name)}"${moving ? " disabled" : ""}>${icon("user", "i-sm")}<span>Make the old memories mine</span></button>` +
      `<button type="button" class="btn sm" data-share="${esc(x.person_id)}" aria-label="Share all of their memories, for ${esc(x.name)}"${moving ? " disabled" : ""}>${icon("users", "i-sm")}<span>Share all of their memories</span></button>` +
      `<button type="button" class="btn sm" data-forget-all="${esc(x.person_id)}" aria-label="Forget completely, for ${esc(x.name)}"${moving ? " disabled" : ""}>${icon("trash-2", "i-sm")}<span>Forget completely</span></button></li>`).join("");
  }

  /* Both buttons move many memories at once, so each one asks first and says exactly what moves. */
  async function moveMemories(id, action) {
    const who = known.find((x) => x.person_id === id);
    if (!who || moving) return;
    const claim = action === "claim";
    const ask = claim
      ? "Give the old memories and facts to " + who.name + "?\n\nThese are the ones saved without a person, before she knew who was talking. They will become " + who.name + "'s own. Other people, and guests, will no longer be able to use them. Her own settings stay as they are."
      : "Share ALL of " + who.name + "'s memories with everyone?\n\nThis moves EVERY memory and fact of " + who.name + ": the old ones, and every one that was saved only for " + who.name + ". Everyone she knows, and guests, will be able to use them.";
    if (!window.confirm(ask)) return;
    moving = true; ownMsg = ""; drawOwn();
    $("#ownHint").textContent = "Moving…";
    try {
      const r = await IRAS.api("/v1/identity/people/" + encodeURIComponent(id) + "/" + (claim ? "claim-memory" : "share-memory"), { method: "POST" });
      if (!readable(r)) {   // OK, but not with an object: they may have been moved or not. Do not say "nothing was shared" or "now has".
        ownMsg = CANNOT_MOVE;
        $("#ownHint").textContent = ownMsg;
        toast(ownMsg, { icon: "cloud-off", timeout: 9000 });
      } else {
        const m = Number(r.memories) || 0, f = Number(r.facts) || 0;
        const done = !m && !f
          ? (claim ? "There was nothing shared to give to " + who.name + "." : who.name + " had no memories of their own to share.")
          : claim ? who.name + " now has " + count(m, "memory", "memories") + " and " + count(f, "fact", "facts") + " of their own."
            : count(m, "memory", "memories") + " and " + count(f, "fact", "facts") + " of " + who.name + " are shared again.";
        ownMsg = done;
        $("#ownHint").textContent = done;
        toast(done, { icon: "check", timeout: 7000 });
      }
    } catch (e) {
      ownMsg = "Could not move the memories. " + (e.message || "");
      $("#ownHint").textContent = ownMsg;
      toast("Could not move the memories. " + (e.message || ""), { icon: "cloud-off", timeout: 7000 });
    } finally { moving = false; drawOwn(); }
  }

  /* ---------- forget a person completely ---------- */
  /* First the server counts what it would delete (it changes nothing). Then the question names the person and
     says exactly what goes, with those numbers. Only a Yes sends the one call that deletes. A second press while
     it works does nothing. The numbers are the only thing shown: never a memory, a fact or a reminder text. */
  const joined = (a) => (a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1]);

  function forgetQuestion(name, p) {
    const n = (k) => Number(p && p[k]) || 0;
    const body = [];
    if (n("faces")) body.push("their face (" + count(n("faces"), "picture", "pictures") + ")");
    if (n("voices")) body.push("their voice (" + count(n("voices"), "recording", "recordings") + ")");
    body.push("their name");
    const lines = [joined(body)];
    const mine = [];
    if (n("memories")) mine.push(count(n("memories"), "memory", "memories"));
    if (n("facts")) mine.push(count(n("facts"), "fact", "facts"));
    if (mine.length) lines.push(joined(mine) + " that only " + name + " can use");
    if (n("calendars")) lines.push(count(n("calendars"), "calendar", "calendars") + (n("calendars") === 1 ? " (its secret link goes too, and the reminders it made)" : " (their secret links go too, and the reminders they made)"));
    else if (n("calendar_reminders")) lines.push(count(n("calendar_reminders"), "old reminder", "old reminders") + " that a calendar made");
    if (n("reminders")) {
      const w = n("reminders_waiting");
      lines.push(count(n("reminders"), "reminder", "reminders") + (w ? " (" + w + (w === 1 ? " has" : " have") + " not gone off yet)" : ""));
    }
    if (p && p.style) lines.push("how she talks to " + name);
    return "Forget " + name + " completely?\n\nI will delete, for good:\n" + lines.map((l) => "\u2022 " + l).join("\n") +
      "\n\nShared memories, facts, calendars and reminders stay, and so does everyone else. Chats are not saved for one person, so they stay too." +
      (mine.length ? "\n\nTo keep their memories for everyone, press Cancel and use \"Share all of their memories\" first." : "") +
      "\n\nThis cannot be undone.";
  }

  /* The person is gone: if they were the one who is here, clear it, so the pill stops showing a name she forgot. */
  function dropWho(id) {
    const here = IRAS.who && IRAS.who.current();
    if (here && here.kind === "person" && here.person_id === id) IRAS.who.clear();
  }

  async function forgetCompletely(id) {
    const who = known.find((x) => x.person_id === id);
    if (!who || moving) return;
    const base = "/v1/identity/people/" + encodeURIComponent(id);
    moving = true; ownMsg = ""; drawOwn();
    $("#ownHint").textContent = "Checking what she knows about " + who.name + "…";
    let plan = null;
    try {
      plan = await IRAS.api(base + "/forget-preview");
      if (!readable(plan)) {   // OK, but not with an object: there is nothing to ask about, and this press changed nothing
        plan = null;
        ownMsg = UNREADABLE + " Nothing was deleted.";
        $("#ownHint").textContent = ownMsg;
      }
    }
    catch (e) {
      ownMsg = "Could not check what she knows about " + who.name + ". Nothing was deleted. " + (e.message || "");
      $("#ownHint").textContent = ownMsg;
    }
    if (!plan || !window.confirm(forgetQuestion(who.name, plan))) {
      if (plan) $("#ownHint").textContent = "";
      moving = false; drawOwn();
      return;
    }
    $("#ownHint").textContent = "Forgetting " + who.name + "…";
    let ok = false;
    try {
      const r = await IRAS.api(base + "/forget-everything", json({ confirm: true }));
      if (!readable(r)) {   // OK, but not with an object: it may have been done, in part or not at all. Do not say "Forgot".
        ownMsg = CANNOT_TELL + LOOK;
        toast(ownMsg, { icon: "cloud-off", timeout: 9000 });
      } else {
        const d = r.deleted || {}, parts = [];
        if (d.memories) parts.push(count(d.memories, "memory", "memories"));
        if (d.facts) parts.push(count(d.facts, "fact", "facts"));
        if (d.calendars) parts.push(count(d.calendars, "calendar", "calendars"));
        if (d.reminders) parts.push(count(d.reminders, "reminder", "reminders"));
        ownMsg = "Forgot " + who.name + " completely." + (parts.length ? " Deleted " + joined(parts) + " too." : "");
        ok = true;
        toast(ownMsg, { icon: "check", timeout: 7000 });
      }
    } catch (e) {
      ownMsg = "Could not forget " + who.name + " completely. " + (e.message || "");
      toast(ownMsg, { icon: "cloud-off", timeout: 9000 });
    } finally { moving = false; drawOwn(); }   // the buttons are back at once, also when it failed
    $("#ownHint").textContent = ownMsg;
    await refresh();   // the list without them (or with them, if something could not be forgotten, so you can press it again)
    if (ok) dropWho(id);
  }

  /* ---------- how she talks to each person ---------- */
  let styles = null, styleMsg = "", styleBusy = false;   // styles: the last answer of GET /v1/personality/people, or null

  const wordsHtml = (words) => `<ul class="style-words">` + (words || []).map((w) => `<li><span class="muted">${esc(w.label)}</span> <strong>${esc(w.value)}</strong></li>`).join("") + `</ul>`;

  function drawStyle() {
    const list = $("#styleList");
    if (!styles) { list.innerHTML = ""; return; }
    const people = (styles.people || []).map((x) =>
      `<li class="style-row" data-style-row="${esc(x.person_id)}"><div class="style-who"><strong>${esc(x.name)}</strong> ` +
      (x.own ? `<span class="badge accent">Her own style</span>` : `<span class="badge">Uses the shared style</span>`) + `</div>` +
      wordsHtml(x.words) +
      (x.own ? `<button type="button" class="btn sm" data-style-reset="${esc(x.person_id)}" aria-label="Start over for ${esc(x.name)}"${styleBusy ? " disabled" : ""}>${icon("rotate-ccw", "i-sm")}<span>Start over</span></button>` : "") +
      `</li>`);
    const shared = `<li class="style-row" data-style-row="shared"><div class="style-who"><strong>Everyone else</strong> <span class="muted">When no one is picked, and for guests</span></div>${wordsHtml((styles.shared || {}).words)}</li>`;
    list.innerHTML = people.join("") + shared;
  }

  async function loadStyle() {
    try {
      const r = await IRAS.api("/v1/personality/people");
      if (!readable(r)) {   // OK, but not with an object: show nothing, and say why (after a Start over, that is said first)
        styles = null;
        $("#styleHint").textContent = afterLook(styleMsg);
      } else {
        styles = r;
        $("#styleHint").textContent = (styles.people || []).length ? styleMsg : "She does not know anyone yet. Teach her a face or a voice above.";
      }
    } catch (e) {
      styles = null;
      $("#styleHint").textContent = "Could not load how she talks to each person. " + (e.message || "");
    }
    drawStyle();
  }

  async function startOver(id) {
    const who = ((styles && styles.people) || []).find((x) => x.person_id === id);
    if (!who || styleBusy) return;
    if (!window.confirm("Start over for " + who.name + "?\n\nShe forgets how " + who.name + " liked her to talk and goes back to how she starts out. Nothing else about " + who.name + " changes, and nobody else's style changes.")) return;
    styleBusy = true; styleMsg = ""; drawStyle();
    $("#styleHint").textContent = "Starting over…";
    try {
      const r = await IRAS.api("/v1/personality/people/" + encodeURIComponent(id) + "/reset", { method: "POST" });
      if (!readable(r)) {   // OK, but not with an object: it may have been done or not. Do not say "back to how she starts out".
        styleMsg = cannotStartOver(who.name) + LOOK;
        toast(styleMsg, { icon: "cloud-off", timeout: 9000 });
      } else {
        styleMsg = "She is back to how she starts out with " + who.name + ".";
        toast(styleMsg, { icon: "check", timeout: 7000 });
      }
    } catch (e) {
      styleMsg = "Could not start over. " + (e.message || "");
      toast(styleMsg, { icon: "cloud-off", timeout: 7000 });
    } finally { styleBusy = false; }
    await loadStyle();   // the new words, then the message
  }

  async function refresh() {
    if (!leftBusy) loadLeft();   // it needs neither the faces nor the voice, so it does not wait for them
    try {
      const [s, p] = await Promise.all([IRAS.api("/v1/identity/status"), IRAS.api("/v1/identity/people")]);
      if (!readable(s) || !readable(p)) throw UNREAD;   // OK, but not with objects: say so, not "Cannot read properties of null"
      if (!Array.isArray(p.people)) throw UNREAD;   // no list of people in it: do not say that she knows nobody
      const people = p.people, v = s.voice || {};
      const withFace = people.filter((x) => x.faces > 0), withVoice = people.filter((x) => x.voices > 0);
      badge("#faceBadge", withFace.length);
      badge("#voiceBadge", withVoice.length);
      $("#faceHint").textContent = !s.available ? s.reason : s.models_ready ? "" : "The first picture downloads the face models (15 MB). It can take a minute.";
      $("#voiceHint").textContent = v.available === false ? v.reason : v.models_ready === false ? "The first recording downloads the voice model (26 MB). It can take a minute." : "";
      known = people;
      IRAS.people.use(people);   // the other screens see a new or forgotten person at once
      if (!moving) {
        drawOwn();
        $("#ownHint").textContent = people.length ? ownMsg : "She does not know anyone yet. Teach her a face or a voice above.";
      }
      $("#faceList").innerHTML = withFace.map((x) => row(x, x.faces, "picture", "data-forget")).join("");
      $("#voiceList").innerHTML = withVoice.map((x) => row(x, x.voices, "recording", "data-forget-voice")).join("");
      if (!styleBusy) loadStyle();
      return "";
    } catch (e) {
      const unread = e === UNREAD, m = unread ? UNREADABLE : (e.message || "Cannot reach your server.");
      $("#faceHint").textContent = m;
      $("#voiceHint").textContent = m;
      known = []; drawOwn();
      $("#ownHint").textContent = unread && ownMsg ? afterLook(ownMsg) : m;   // what was just done is said first
      styles = null; drawStyle();
      $("#styleHint").textContent = unread && styleMsg ? afterLook(styleMsg) : m;
      if (!unread) { left = null; drawLeft(); $("#leftHint").textContent = m; }   // an unreadable answer: the Clean up card looked for itself and says it itself
      return m;   // update 16: a teach that could not be confirmed says "I could not look again" with this
    }
  }

  /* Forgetting the last face or voice of a person removes them from this screen. Their own memories, facts,
     calendars and reminders would stay on the server with nobody able to reach them. So the question says so. */
  function lastOne(id, what) {
    const x = known.find((p) => p.person_id === id);
    if (!x || (what === "face" ? x.voices : x.faces) > 0) return "";
    return "\n\nThis is the last thing she knows to recognise " + x.name + " by, so " + x.name + " will be gone from her list. " + x.name +
      "'s own memories, facts, calendars and reminders would stay on your server, where you could no longer reach them. " +
      "To remove those too, press Cancel and use \"Forget completely\" under \"Each person's own memories\".";
  }

  async function forget(id, what, ask) {
    if (!window.confirm(ask + lastOne(id, what))) return;
    let ok = false;
    try { await IRAS.api("/v1/identity/people/" + encodeURIComponent(id) + "/" + what, { method: "DELETE" }); toast("Forgotten.", { icon: "trash-2" }); ok = true; }
    catch (x) { toast("Could not forget them. " + (x.message || ""), { icon: "cloud-off", timeout: 7000 }); }
    await refresh();
    if (ok && !known.some((p) => p.person_id === id)) dropWho(id);   // the last face or voice went, so they are gone
  }

  /* ---------- what people she forgot before left behind ---------- */
  /* Before update 10 the bin buttons forgot only a face or a voice, and the rest of what she kept about that person
     stayed on the server. First the server counts it (that changes nothing) and the card shows the numbers. Only
     "Clean up" asks, with the same numbers, and only a Yes sends the one call that deletes. That call carries the
     check of the numbers on screen, so what is deleted is what was shown: if somebody else was forgotten meanwhile,
     the server deletes nothing and says so. The numbers are the only thing shown: never a memory, a fact or a reminder text. */
  let left = null, leftMsg = "", leftBusy = false;   // left: the last answer of GET /v1/identity/leftovers, or null

  function leftLines(p) {
    const n = (k) => Number(p && p[k]) || 0, lines = [];
    if (n("memories")) lines.push(count(n("memories"), "memory", "memories"));
    if (n("facts")) lines.push(count(n("facts"), "fact", "facts"));
    if (n("calendars")) lines.push(count(n("calendars"), "calendar", "calendars") + (n("calendars") === 1 ? " (its secret link goes too)" : " (their secret links go too)"));
    if (n("reminders")) {
      const w = n("reminders_waiting");
      lines.push(count(n("reminders"), "reminder", "reminders") + (w ? " (" + w + (w === 1 ? " has" : " have") + " not gone off yet)" : ""));
    }
    if (n("calendar_reminders")) lines.push(count(n("calendar_reminders"), "old reminder", "old reminders") + " that a calendar made");
    if (n("phone_messages")) lines.push(count(n("phone_messages"), "phone message", "phone messages") + " that their reminders sent");
    if (n("notices")) lines.push(count(n("notices"), "old reminder notice", "old reminder notices") + " for names that are not on her list");
    if (n("styles")) lines.push("how she talked to " + count(n("styles"), "person", "people"));
    return lines;
  }

  const leftWho = (p) => { const w = Number(p && p.people) || 0; return count(w, "person", "people") + " who " + (w === 1 ? "is" : "are") + " not on her list any more"; };

  function leftQuestion(p) {
    return "Clean up what people she forgot before left behind?\n\nI will delete, for good:\n" + leftLines(p).map((l) => "\u2022 " + l).join("\n") +
      (Number(p && p.people) ? "\n\nThey belong to " + leftWho(p) + ", so nobody can use them." : "") +
      "\n\nEverything of the people on her list stays, and so do shared memories, facts, calendars and reminders. Chats are not saved for one person, so they stay too." +
      "\n\nThis cannot be undone.";
  }

  function drawLeft() {
    const list = $("#leftList");
    $("#leftLook").disabled = leftBusy;
    $("#leftClean").disabled = leftBusy || !left || !!left.nothing;
    if (!left) { list.innerHTML = ""; return; }
    list.innerHTML = left.nothing
      ? `<li class="left-row muted">Nothing is left behind. Everything private she keeps belongs to someone on her list.</li>`
      : `<li class="left-row left-head">${esc(Number(left.people) ? "She still keeps things for " + leftWho(left) + ":" : "Only old reminder notices are left:")}</li>` +
        leftLines(left).map((l) => `<li class="left-row">${esc(l)}</li>`).join("");
  }

  async function loadLeft() {
    if (!left && !leftMsg) $("#leftHint").textContent = "Looking…";
    try {
      left = await IRAS.api("/v1/identity/leftovers");
      if (readable(left)) $("#leftHint").textContent = leftMsg;
      else {   // OK, but not with an object: list nothing, and say why. After a clean up something WAS deleted, so that is said first.
        left = null;
        $("#leftHint").textContent = leftMsg ? afterLook(leftMsg) : UNREADABLE + " Nothing was deleted.";
      }
    } catch (e) {
      left = null;
      $("#leftHint").textContent = "Could not look for what people she forgot before left behind. " + (e.message || "");
    }
    drawLeft();
  }

  async function cleanUp() {
    if (!left || left.nothing || leftBusy) return;
    const shown = left;   // the numbers the question is about, and the check that goes with them
    if (!window.confirm(leftQuestion(shown))) return;
    leftBusy = true; leftMsg = ""; drawLeft();
    $("#leftHint").textContent = "Cleaning up…";
    try {
      const r = await IRAS.api("/v1/identity/leftovers/clean", json({ confirm: true, check: shown.check }));
      if (!readable(r)) {   // OK, but not with an object: it may have been done, in part or not at all. Do not say "Cleaned up."
        leftMsg = CANNOT_TELL + LOOK;
        toast(leftMsg, { icon: "cloud-off", timeout: 9000 });
      } else {
        const d = r.deleted || {}, parts = [];
        if (d.memories) parts.push(count(d.memories, "memory", "memories"));
        if (d.facts) parts.push(count(d.facts, "fact", "facts"));
        if (d.calendars) parts.push(count(d.calendars, "calendar", "calendars"));
        if (d.reminders) parts.push(count(d.reminders, "reminder", "reminders"));
        leftMsg = "Cleaned up." + (parts.length ? " Deleted " + joined(parts) + ", and the rest that was left." : "");
        toast(leftMsg, { icon: "check", timeout: 7000 });
      }
    } catch (e) {
      leftMsg = e.message || "Could not clean up.";   // the server's own sentence: what is still there, or that nothing was deleted
      toast(leftMsg, { icon: "cloud-off", timeout: 9000 });
    } finally { leftBusy = false; }
    await loadLeft();   // the numbers as they are now: what is left to press again for, or nothing
  }

  IRAS.initIdentity = function () {
    drawLines(LINES.map(() => ""));
    $("#faceCam").addEventListener("click", () => { if (stream) stopCam(); else startCam(); });
    $("#faceEnroll").addEventListener("click", enroll);
    $("#faceCheck").addEventListener("click", check);
    $("#voiceEnroll").addEventListener("click", teachVoice);
    $("#voiceCheck").addEventListener("click", checkVoice);
    $("#ownList").addEventListener("click", (e) => {
      const c = e.target.closest("[data-claim]"), s = e.target.closest("[data-share]"), f = e.target.closest("[data-forget-all]");
      if (c) moveMemories(c.dataset.claim, "claim");
      else if (s) moveMemories(s.dataset.share, "share");
      else if (f) forgetCompletely(f.dataset.forgetAll);
    });
    $("#styleList").addEventListener("click", (e) => {
      const b = e.target.closest("[data-style-reset]");
      if (b) startOver(b.dataset.styleReset);
    });
    $("#leftLook").addEventListener("click", () => { if (leftBusy) return; leftMsg = ""; $("#leftHint").textContent = "Looking…"; loadLeft(); });
    $("#leftClean").addEventListener("click", cleanUp);
    $("#faceList").addEventListener("click", (e) => {
      const b = e.target.closest("[data-forget]");
      if (b) forget(b.dataset.forget, "face", "Forget this face? Every faceprint of them is deleted.");
    });
    $("#voiceList").addEventListener("click", (e) => {
      const b = e.target.closest("[data-forget-voice]");
      if (b) forget(b.dataset.forgetVoice, "voice", "Forget this voice? Every voiceprint of them is deleted.");
    });
    bus.on("view", (e) => {
      if (e.view === "identity") { ownMsg = ""; styleMsg = ""; leftMsg = ""; refresh(); return; }
      if (stream) stopCam();
      if (stopRecording) stopRecording();
    });
    bus.on("visibility", (e) => {
      if (!e.hidden) return;
      if (stream) stopCam();
      if (stopRecording) stopRecording();
    });
  };
})();
