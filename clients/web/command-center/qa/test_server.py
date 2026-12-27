"""Test server for browser-test.cjs: the real IRAS server, on a throwaway data folder.

Every route the screens call is the real one. Only five things differ, and only here:
  - the data folder is new and empty (in the temp folder), so your own data is never touched,
    and no database from your .env is used
  - any https calendar link gives back one small fixed calendar, so nothing is downloaded
  - the model setting is a placeholder, because this test never talks to a model
  - a website whose name ends in .iras-test is a pretend one: /qa/site makes it "up", "down" or answer
    with an error code, and watched websites are looked at every 2 seconds when their turn has come
  - four helper routes under /qa/ (they need the same token). She learns how a person likes her to
    talk from chat messages, and this test never talks to a model, so /qa/teach-style teaches a
    style through the same code the chat uses. /qa/style-keys lists the saved style settings, to
    check that forgetting a person forgets their style. In the same way /qa/teach-fact saves a fact
    for one person (a model would do that with a tool) and /qa/fact-keys lists the keys of every
    saved fact, to check that forgetting a person completely forgets their facts and only theirs.
It serves clients/web, like the real server does.

    python clients/web/command-center/qa/test_server.py --port 8765 --token-file /tmp/iras-qa-token

The access token is made new each time and written only to the token file (never printed).
"""
from __future__ import annotations

import argparse
import atexit
import os
import pathlib
import secrets
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[4]


def fixed_calendar() -> bytes:
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    def stamp(moment: datetime) -> str:
        return moment.strftime("%Y%m%dT%H%M%SZ")

    events = [
        ("qa-dentist", "QA Dentist", now + timedelta(hours=3), "Clinic"),
        ("qa-lunch", "QA Team lunch", now + timedelta(days=1, hours=1), ""),
        ("qa-review", "QA Review", now + timedelta(days=2), "Room 4"),
    ]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//IRAS QA//EN", "X-WR-CALNAME:QA Calendar"]
    for uid, title, start, place in events:
        lines += ["BEGIN:VEVENT", f"UID:{uid}@iras.test", f"DTSTAMP:{stamp(now)}", f"DTSTART:{stamp(start)}",
                  f"DTEND:{stamp(start + timedelta(hours=1))}", f"SUMMARY:{title}"]
        if place:
            lines.append(f"LOCATION:{place}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token-file", required=True, help="where to write the access token for the test")
    args = parser.parse_args()

    scratch = pathlib.Path(tempfile.mkdtemp(prefix="iras-qa-"))
    atexit.register(shutil.rmtree, scratch, True)
    token = secrets.token_hex(16)
    out = pathlib.Path(args.token_file)
    out.write_text(token, encoding="utf-8")
    out.chmod(0o600)

    os.environ.update({
        "IRAS_API_TOKEN": token,
        "IRAS_DATA_DIR": str(scratch / "data"),
        "IRAS_LOG_DIR": str(scratch / "logs"),
        "IRAS_PROVIDER": "openrouter",
        "IRAS_API_KEY": "placeholder-not-a-real-key",
        "IRAS_V5_SCHEDULER_ENABLED": "true",
        "IRAS_V5_MONITOR_POLL_SECONDS": "2",
        "IRAS_CORS_ORIGINS": "*",
        # An empty value stops a database from your .env being used.
        "DATABASE_URL": "",
        "IRAS_SKILL_DATABASE_URL": "",
        "IRAS_DATABASE_REQUIRED": "false",
    })
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "src"))

    import uvicorn

    import iras.agenda.service as agenda
    from iras.cloud_api import app

    def check_link(url: str) -> str:
        text = str(url or "").strip()
        if not text.startswith("https://"):
            raise agenda.AgendaError("The calendar link must start with https:// (or webcal://).")
        return text

    original_init = agenda.AgendaService.__init__

    def init(self, db, scheduler, fetch=None, now=None):  # noqa: ANN001
        original_init(self, db, scheduler, fetch=lambda url: fixed_calendar(), now=now)

    agenda.clean_url = check_link
    agenda.AgendaService.__init__ = init

    import httpx

    sites: dict[str, str] = {}   # pretend website name -> "up", "down" or an error code
    real_get = httpx.get

    def get_or_pretend(url, *args, **kwargs):  # noqa: ANN001
        host = urlsplit(str(url)).hostname or ""
        if not host.endswith(".iras-test"):
            return real_get(url, *args, **kwargs)
        mode = sites.get(host, "up")
        if mode == "down":
            raise httpx.ConnectError("pretend site: no connection")
        return httpx.Response(200 if mode == "up" else int(mode), request=httpx.Request("GET", str(url)))

    httpx.get = get_or_pretend

    from fastapi import Header, HTTPException

    import iras.cloud_api as cloud
    from iras.identity import scope as people_scope

    def qa_only(authorization: str | None) -> None:
        if authorization != f"Bearer {token}":
            raise HTTPException(status_code=401, detail="The test token is needed.")

    @app.post("/qa/site")
    def set_site(body: dict, authorization: str | None = Header(default=None)):
        """body: { host, mode }. mode is "up", "down" or an error code such as "500"."""
        qa_only(authorization)
        sites[str(body["host"])] = str(body["mode"])
        return {"ok": True}

    @app.post("/qa/teach-style")
    def teach_style(body: dict, authorization: str | None = Header(default=None)):
        """body: { text, times, person_id | guest }. Teaches her a style the way a chat message does."""
        qa_only(authorization)
        if body.get("person_id"):
            who = people_scope.Scope("person", str(body["person_id"]))
        else:
            who = people_scope.Scope("guest") if body.get("guest") else people_scope.Scope()
        with people_scope.use(who):
            for _ in range(max(1, min(int(body.get("times", 1)), 20))):
                cloud.runtime.personality.observe_user(str(body.get("text", "")))
        return {"ok": True}

    @app.get("/qa/style-keys")
    def style_keys(authorization: str | None = Header(default=None)):
        qa_only(authorization)
        rows = cloud.runtime.memory.all_facts(500)
        return {"keys": sorted(str(r["key"]) for r in rows if str(r["key"]).startswith(people_scope.PERSON_STYLE_PREFIX))}

    @app.post("/qa/teach-fact")
    def teach_fact(body: dict, authorization: str | None = Header(default=None)):
        """body: { person_id, key, value }. Saves a fact for one person, the way her tool does."""
        qa_only(authorization)
        with people_scope.use(people_scope.Scope("person", str(body["person_id"]))):
            people_scope.remember_fact(cloud.runtime.memory, str(body["key"]), str(body["value"]))
        return {"ok": True}

    @app.get("/qa/fact-keys")
    def fact_keys(authorization: str | None = Header(default=None)):
        qa_only(authorization)
        return {"keys": sorted(str(r["key"]) for r in cloud.runtime.memory.all_facts(500))}

    print(f"test server ready on http://127.0.0.1:{args.port}  (data folder: {scratch})", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
