"""Face ID and Voice ID endpoints. Every one needs the normal IRAS access token.

  GET    /v1/identity/status
  GET    /v1/identity/people
  POST   /v1/identity/people                 { name }
  DELETE /v1/identity/people/{person_id}     forget a person: every faceprint and voiceprint
  DELETE /v1/identity/people/{person_id}/face    forget only the face
  DELETE /v1/identity/people/{person_id}/voice   forget only the voice
  POST   /v1/identity/face/enroll            { person_id | name, image }
  POST   /v1/identity/face/verify            { image, frames?: [image, ...], require_liveness? }
  POST   /v1/identity/voice/enroll           { person_id | name, audio }
  POST   /v1/identity/voice/verify           { audio }
  POST   /v1/identity/people/{person_id}/claim-memory   old shared memories become this person's
  POST   /v1/identity/people/{person_id}/share-memory   this person's memories become shared again
  GET    /v1/identity/people/{person_id}/forget-preview     what "forget completely" would delete (counts only, changes nothing)
  POST   /v1/identity/people/{person_id}/forget-everything  { confirm: true } forget a person completely (see identity/forget.py)
  GET    /v1/identity/leftovers                              what people she forgot before left behind (counts only, changes nothing)
  POST   /v1/identity/leftovers/clean                        { confirm: true, check } delete it (see identity/leftovers.py)

`/v1/identity/voice/verify` also answers `verdict`: match, other, unsure, nobody or unheard (see
store.classify_voice). The screen reads it while you talk to her; nothing else about the answer changed.

`image` is a JPEG or PNG as base64 or a data URL. `audio` is a short WAV (16 bit)
as base64 or a data URL. Pictures and recordings are looked at and thrown away.
Only the faceprint (512 numbers) or voiceprint (256 numbers) of an enrolled person
is stored. Neither one ever replaces an approval.
"""
from __future__ import annotations

import base64
from typing import Any, Callable

from fastapi import Header, HTTPException

from . import store as ids
from .face import FaceError, FaceUnavailable, engine
from .forget import ForgetFailed
from .leftovers import Changed as LeftoversChanged, CleanupFailed
from .voice import VERIFY_SPEECH, VoiceError, VoiceUnavailable
from .voice import engine as voice_engine


def _bytes(image: Any) -> bytes:
    text = str(image or "")
    if "," in text[:80]:
        text = text.split(",", 1)[1]
    try:
        return base64.b64decode(text, validate=False)
    except Exception as exc:
        raise FaceError("I could not read that picture.") from exc


def _audio(value: Any) -> bytes:
    text = str(value or "")
    if "," in text[:80]:
        text = text.split(",", 1)[1]
    try:
        return base64.b64decode(text, validate=False)
    except Exception as exc:
        raise VoiceError("I could not read that recording.") from exc


def register_identity_routes(app, authorize: Callable[[str | None], Any], get_db: Callable[[], Any], memory_ops: Any = None) -> None:
    holder: dict[str, Any] = {}

    def store() -> ids.IdentityStore:
        if "store" not in holder:
            holder["store"] = ids.IdentityStore(get_db())
        return holder["store"]

    def failure(exc: Exception):
        if isinstance(exc, (FaceUnavailable, VoiceUnavailable)):
            raise HTTPException(status_code=503, detail=str(exc))
        raise HTTPException(status_code=422, detail=str(exc))

    @app.get("/v1/identity/status")
    def identity_status(authorization: str | None = Header(default=None)):
        authorize(authorization)
        eng, ear = engine(), voice_engine()
        problem, voice_problem = eng.tools_missing(), ear.tools_missing()
        return {
            "available": not problem,
            "reason": problem,
            "models_ready": bool(not problem and eng.models_ready()),
            "threshold": ids.THRESHOLD,
            "people": len(store().people()),
            "voice": {
                "available": not voice_problem,
                "reason": voice_problem,
                "models_ready": bool(not voice_problem and ear.models_ready()),
                "threshold": ids.VOICE_THRESHOLD,
            },
        }

    @app.get("/v1/identity/people")
    def identity_people(authorization: str | None = Header(default=None)):
        authorize(authorization)
        return {"people": store().people()}

    @app.post("/v1/identity/people")
    def identity_add_person(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            return {"person": store().add_person(body.get("name"))}
        except ValueError as exc:
            failure(exc)

    def forget_style_if_gone(person_id: str) -> None:
        """When a person is gone (deleted, or their last face and voice were forgotten),
        what she learned about how they like her to talk goes too."""
        forget = getattr(memory_ops, "forget_style", None)
        if forget is not None and store().person(person_id) is None:
            forget(person_id)

    @app.delete("/v1/identity/people/{person_id}")
    def identity_delete_person(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        store().delete_person(person_id)
        forget_style_if_gone(person_id)
        return {"deleted": person_id}

    @app.delete("/v1/identity/people/{person_id}/face")
    def identity_forget_face(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        store().forget_face(person_id)
        forget_style_if_gone(person_id)
        return {"forgot": "face", "person_id": person_id}

    @app.delete("/v1/identity/people/{person_id}/voice")
    def identity_forget_voice(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        store().forget_voice(person_id)
        forget_style_if_gone(person_id)
        return {"forgot": "voice", "person_id": person_id}

    @app.post("/v1/identity/face/enroll")
    def identity_face_enroll(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            person = store().person(str(body.get("person_id") or "")) if body.get("person_id") else None
            if person is None and body.get("name"):
                person = store().find_by_name(body.get("name")) or store().add_person(body.get("name"))
            if person is None:
                raise ValueError("Say who this is first.")
            face, vector = engine().one_face(_bytes(body.get("image")))
            samples = store().add_face(person["person_id"], vector)
            return {"ok": True, "person": {"person_id": person["person_id"], "name": person["name"]}, "samples": samples,
                    "quality": {"score": round(face.score, 2), "width": int(face.width)}}
        except (FaceError, FaceUnavailable, ValueError) as exc:
            failure(exc)

    @app.post("/v1/identity/face/verify")
    def identity_face_verify(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            eng = engine()
            faces, vector = eng.analyze(_bytes(body.get("image")))
            if not faces:
                return {"faces": 0, "match": None, "closest": None, "liveness": None, "message": "I cannot see a face."}
            turns: list[float] = []
            for frame in (body.get("frames") or [])[:8]:
                try:
                    found, _ = eng.analyze(_bytes(frame))
                except FaceError:
                    continue
                if found:
                    turns.append(found[0].turn)
            live = ids.check_liveness(turns) if turns else None
            result = ids.decide(vector, store().samples(), store().names())
            message = ""
            if body.get("require_liveness") and not (live and live["passed"]):
                result["match"] = None
                message = "Turn your head slowly left and right, then try again."
            elif result["match"] is None:
                message = "I do not know you yet." if result["closest"] is None else "I am not sure who that is."
            return {"faces": len(faces), "match": result["match"], "closest": result["closest"], "liveness": live, "message": message}
        except (FaceError, FaceUnavailable) as exc:
            failure(exc)

    @app.post("/v1/identity/voice/enroll")
    def identity_voice_enroll(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            person = store().person(str(body.get("person_id") or "")) if body.get("person_id") else None
            if person is None and body.get("name"):
                person = store().find_by_name(body.get("name")) or store().add_person(body.get("name"))
            if person is None:
                raise ValueError("Say who this is first.")
            info, vector = voice_engine().one_voice(_audio(body.get("audio")))
            known = store().voices_of(person["person_id"])
            if len(known) >= 2 and ids.voice_score(vector, known) < ids.VOICE_SAME:
                raise VoiceError(
                    f"That does not sound like the voice I know for {person['name']}. "
                    "Try again alone in a quiet room, or forget the old voice first."
                )
            samples = store().add_voice(person["person_id"], vector)
            return {"ok": True, "person": {"person_id": person["person_id"], "name": person["name"]}, "samples": samples,
                    "quality": {"speech": info["speech"], "seconds": info["seconds"]}}
        except (VoiceError, VoiceUnavailable, ValueError) as exc:
            failure(exc)

    @app.post("/v1/identity/voice/verify")
    def identity_voice_verify(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            info, vector = voice_engine().analyze(_audio(body.get("audio")), VERIFY_SPEECH)
        except (VoiceError, VoiceUnavailable) as exc:
            failure(exc)
        heard = {"speech": info["speech"], "seconds": info["seconds"]}
        if vector is None:
            return {"heard": False, "match": None, "closest": None, **heard, "verdict": "unheard", "message": info["problem"]}
        result = ids.decide_voice(vector, store().voice_samples(), store().names())
        message = ""
        if result["match"] is None:
            message = "I do not know your voice yet." if result["closest"] is None else "I am not sure who that is."
        return {"heard": True, "match": result["match"], "closest": result["closest"], **heard,
                "verdict": ids.classify_voice(result, info["speech"]), "message": message}

    def move_memory(person_id: str, action: str):
        if memory_ops is None:
            raise HTTPException(status_code=503, detail="This server cannot move memories.")
        if store().person(person_id) is None:
            raise HTTPException(status_code=404, detail="I do not know that person.")
        return getattr(memory_ops, action)(person_id)

    def forget_part(person_id: str, action: str):
        """Both forget routes: this server must be able to, and the person must be known."""
        do = getattr(memory_ops, action, None)
        if do is None:
            raise HTTPException(status_code=503, detail="This server cannot forget everything about a person.")
        if store().person(person_id) is None:
            raise HTTPException(status_code=404, detail="I do not know that person.")
        try:
            return do(person_id)
        except ForgetFailed as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    @app.get("/v1/identity/people/{person_id}/forget-preview")
    def identity_forget_preview(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return forget_part(person_id, "forget_preview")

    @app.post("/v1/identity/people/{person_id}/forget-everything")
    def identity_forget_everything(person_id: str, body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        if body.get("confirm") is not True:  # it cannot be undone, so a call that does not say so plainly does nothing
            raise HTTPException(status_code=400, detail="This cannot be undone. Send confirm: true to go ahead.")
        return forget_part(person_id, "forget_everything")

    def leftovers_part(action: str, *args):
        """Both leftovers routes: this server must be able to. It is about nobody in particular, so there is no person to look up."""
        do = getattr(memory_ops, action, None)
        if do is None:
            raise HTTPException(status_code=503, detail="This server cannot clean up what forgotten people left behind.")
        try:
            return do(*args)
        except LeftoversChanged as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except CleanupFailed as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    @app.get("/v1/identity/leftovers")
    def identity_leftovers(authorization: str | None = Header(default=None)):
        authorize(authorization)
        return leftovers_part("leftovers_preview")

    @app.post("/v1/identity/leftovers/clean")
    def identity_leftovers_clean(body: dict, authorization: str | None = Header(default=None)):
        authorize(authorization)
        if body.get("confirm") is not True:  # it cannot be undone, so a call that does not say so plainly does nothing
            raise HTTPException(status_code=400, detail="This cannot be undone. Send confirm: true to go ahead.")
        check = body.get("check")
        if not isinstance(check, str) or not check:
            raise HTTPException(status_code=400, detail="Look at the list first, then send back its check.")
        return leftovers_part("leftovers_clean", check)

    @app.post("/v1/identity/people/{person_id}/claim-memory")
    def identity_claim_memory(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return move_memory(person_id, "claim")

    @app.post("/v1/identity/people/{person_id}/share-memory")
    def identity_share_memory(person_id: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return move_memory(person_id, "share")
