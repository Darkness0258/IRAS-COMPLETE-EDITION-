"""The People screen's card "How she talks to each person".

  GET  /v1/personality/people                      the shared style and each person's, in plain words
  POST /v1/personality/people/{person_id}/reset    she forgets how this person liked her to talk

The words come from the server (see iras.personality.adaptive.describe), so the screen
only shows them. The numbers behind them never leave the server.

Both routes work on a named person. They never read or change who is talking in a chat,
so they are safe while a chat is running.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import Header, HTTPException

from iras.identity.store import IdentityStore


def register_personality_routes(
    app,
    authorize: Callable[[str | None], Any],
    get_personality: Callable[[], Any],
    get_db: Callable[[], Any],
) -> None:
    @app.get("/v1/personality/people")
    def personality_people(authorization: str | None = Header(default=None)):
        authorize(authorization)
        personality = get_personality()
        people = IdentityStore(get_db()).people()
        return {
            "shared": personality.shared_view(),
            "people": [
                {
                    "person_id": p["person_id"],
                    "name": p["name"],
                    **personality.person_view(p["person_id"]),
                }
                for p in people
            ],
        }

    @app.post("/v1/personality/people/{person_id}/reset")
    def personality_person_reset(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        person = IdentityStore(get_db()).person(person_id)
        if person is None:
            raise HTTPException(status_code=404, detail="I do not know that person.")
        personality = get_personality()
        personality.reset_person(person_id)
        return {
            "person_id": person_id,
            "name": person["name"],
            **personality.person_view(person_id),
        }
