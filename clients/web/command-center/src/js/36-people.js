/* ==========================================================================
   People: the people she knows, for every screen that needs a name.

     GET /v1/identity/people     { people: [{ person_id, name, faces, voices }] }

     IRAS.people.load(force)   Promise of the list. It asks the server at most every 30 seconds.
     IRAS.people.use(rows)     a screen that just asked the server for the people hands the answer in, so the rest are up to date at once
     IRAS.people.all()         the list we have right now
     IRAS.people.unread()      "" once she has read a list. Until then an empty list does not mean "nobody":
                               "waiting" (no answer yet), "unreadable" (an answer she could not read) or "error"
     IRAS.people.name(id)      the name for a person id, or ""
     IRAS.people.known(id)     true when she knows that person
     IRAS.people.voices(id)    how many voice recordings she has of that person (0 when none)
     IRAS.people.withVoice()   how many people have a taught voice
     IRAS.people.here()        the id of the person who is here now (Who is here), or ""
     IRAS.people.options(o)    <option> tags for a select
                               o.first     [[value, label], ...] choices that come before the people
                               o.prefix    put in front of each person id to make the value
                               o.label     (person) => text   (default: the name)
                               o.selected  the value to mark as chosen
   Emits the bus event "people" when the list changes, and also for the first list she reads, even an empty one.
   Emits "peopleUnread" when she could not get a first list: the screens then say that they cannot tell.

   An answer that does not hold a list of people (a web page, which IRAS.api gives back as null, a JSON list,
   {} and so on) changes nothing: the names we had are kept, like on an error, and the next load asks again.
   ========================================================================== */
"use strict";

(function () {
  const TTL = 30000;
  let list = [], at = 0, pending = null, miss = "";   // miss: why she has never been able to read a list ("unreadable" or "error")

  const same = (a, b) => a.length === b.length && a.every((p, i) => p.person_id === b[i].person_id && p.name === b[i].name && p.voices === b[i].voices);

  function use(rows) {
    if (!Array.isArray(rows)) return list;   // not a list of people: that does not mean "nobody"
    const next = rows.map((p) => ({ person_id: String(p.person_id), name: String(p.name || ""), voices: Math.max(0, Number(p.voices) || 0) }));
    const first = !at;   // the first list she reads, even an empty one, is news to every screen
    at = Date.now(); miss = "";
    if (first || !same(list, next)) { list = next; bus.emit("people", { count: list.length }); }
    return list;
  }

  /* Only while she has no list at all. Names she read before are kept, so then there is nothing new to say. */
  function missed(why) {
    if (at || miss === why) return;
    miss = why;
    bus.emit("peopleUnread", { why });
  }

  function load(force) {
    if (pending) return pending;
    if (!force && at && Date.now() - at < TTL) return Promise.resolve(list);
    pending = IRAS.api("/v1/identity/people")
      .then((r) => { if (!Array.isArray(r && r.people)) missed("unreadable"); return use(r && r.people); })
      .catch(() => { missed("error"); return list; })   // an older server, or no connection: keep what we had
      .then((l) => { pending = null; return l; });
    return pending;
  }

  const find = (id) => list.find((p) => p.person_id === id) || null;

  function here() {
    const w = IRAS.who && IRAS.who.current();
    return w && w.kind === "person" ? String(w.person_id || "") : "";
  }

  function options(o = {}) {
    const label = o.label || ((p) => p.name);
    const rows = (o.first || []).concat(list.map((p) => [(o.prefix || "") + p.person_id, label(p)]));
    const names = rows.map(([v, t]) => `<option value="${esc(v)}"${v === o.selected ? " selected" : ""}>${esc(t)}</option>`).join("");
    return names + (miss ? '<option value="?" disabled>I cannot tell who she knows</option>' : "");   // no names is not "nobody"
  }

  IRAS.people = {
    load, use, all: () => list, unread: () => (at ? "" : miss || "waiting"), name: (id) => (find(id) || {}).name || "", known: (id) => !!find(id), here, options,
    voices: (id) => (find(id) || {}).voices || 0,
    withVoice: () => list.filter((p) => p.voices > 0).length,
  };
})();
