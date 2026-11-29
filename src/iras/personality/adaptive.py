from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
from typing import Any

from iras.identity import scope as people_scope
from iras.identity.scope import PERSON_STYLE_PREFIX


_STATE_KEY = "iras.personality.adaptive.v1"


@dataclass
class PersonalityState:
    # All values are 0.0 .. 1.0 and are STYLE preferences only.
    warmth: float = 0.84
    affection: float = 0.72
    teasing: float = 0.34
    jealousy: float = 0.08
    prank: float = 0.07
    humor: float = 0.38
    directness: float = 0.86
    verbosity: float = 0.16
    softness: float = 0.68
    assertiveness: float = 0.58
    formality: float = 0.06
    emoji: float = 0.00
    maturity: float = 0.95

    # Conversation-presence traits. These do not represent literal emotions
    # or consciousness; they control how naturally the persona communicates.
    naturalness: float = 0.96
    reciprocity: float = 0.72
    spontaneity: float = 0.62
    emotional_expression: float = 0.68

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


BOUNDS: dict[str, tuple[float, float]] = {
    "warmth": (0.35, 0.98),
    "affection": (0.20, 0.92),
    "teasing": (0.00, 0.70),
    "jealousy": (0.00, 0.22),
    "prank": (0.00, 0.18),
    "humor": (0.00, 0.75),
    "directness": (0.55, 0.99),
    "verbosity": (0.04, 0.48),
    "softness": (0.20, 0.90),
    "assertiveness": (0.30, 0.88),
    "formality": (0.00, 0.58),
    "emoji": (0.00, 0.05),
    "maturity": (0.82, 1.00),
    "naturalness": (0.70, 1.00),
    "reciprocity": (0.20, 0.92),
    "spontaneity": (0.20, 0.88),
    "emotional_expression": (0.20, 0.90),
}

TRAITS = tuple(BOUNDS)


def _clamp(
    name: str,
    value: float,
) -> float:
    lo, hi = BOUNDS[name]
    return round(
        max(
            lo,
            min(
                hi,
                float(value),
            ),
        ),
        4,
    )


def describe(
    state: PersonalityState,
) -> list[dict[str, str]]:
    """A few plain words for a style, for the People screen.
    The same numbers always give the same words."""

    def pick(value: float, steps) -> str:
        for limit, words in steps:
            if value < limit:
                return words

        return steps[-1][1]

    return [
        {
            "key": "length",
            "label": "Answers",
            "value": pick(
                state.verbosity,
                [
                    (0.10, "Very short"),
                    (0.22, "Short"),
                    (0.34, "Medium"),
                    (9.0, "Long"),
                ],
            ),
        },
        {
            "key": "jokes",
            "label": "Jokes",
            "value": pick(
                state.humor,
                [
                    (0.10, "None"),
                    (0.30, "Rare"),
                    (0.50, "A little"),
                    (9.0, "A lot"),
                ],
            ),
        },
        {
            "key": "warmth",
            "label": "Warmth",
            "value": pick(
                state.warmth,
                [
                    (0.55, "Calm"),
                    (0.78, "Warm"),
                    (9.0, "Very warm"),
                ],
            ),
        },
        {
            "key": "tone",
            "label": "Tone",
            "value": pick(
                state.formality,
                [
                    (0.20, "Casual"),
                    (0.40, "Polite"),
                    (9.0, "Formal"),
                ],
            ),
        },
    ]


class AdaptivePersonality:
    """
    Persistent, bounded style adaptation.

    It learns interaction style only. It cannot alter tool permissions,
    safety rules, authentication, truthfulness, identity, or security.
    """

    def __init__(
        self,
        memory,
        audit=None,
        enabled: bool = True,
    ):
        self.memory = memory
        self.audit = audit
        self.enabled = enabled
        self._shared = self._load()
        self._own: dict[str, PersonalityState | None] = {}
        self.turns_observed = 0

    # ---- whose style is it? ---------------------------------------------------
    # The cloud server says who is talking for the length of one chat request
    # (see iras.identity.scope). The rule is the same one the memories follow:
    #   nobody named   the shared style, learned and saved exactly as before.
    #   a person       that person's own style once she has learned one. Until
    #                  then the shared style, as a starting point. What she learns
    #                  from this person goes into this person's own style only.
    #   a guest        the shared style. She learns nothing from a guest.
    def _person_id(self) -> str:
        scope = people_scope.current()
        return scope.person_id if scope.kind == "person" else ""

    def _is_guest(self) -> bool:
        return people_scope.current().kind == "guest"

    @staticmethod
    def _parse(raw) -> PersonalityState | None:
        if not raw:
            return None

        try:
            data = json.loads(raw)
            base = PersonalityState()

            for name in TRAITS:
                if name in data:
                    setattr(
                        base,
                        name,
                        _clamp(
                            name,
                            data[name],
                        ),
                    )

            return base

        except Exception:
            return None

    def _load(
        self,
    ) -> PersonalityState:
        return (
            self._parse(
                self.memory.get_fact(
                    _STATE_KEY
                )
            )
            or PersonalityState()
        )

    def _own_state(
        self,
        person_id: str,
    ) -> PersonalityState | None:
        if person_id not in self._own:
            self._own[person_id] = self._parse(
                self.memory.get_fact(
                    PERSON_STYLE_PREFIX + person_id
                )
            )

        return self._own[person_id]

    @property
    def state(self) -> PersonalityState:
        person_id = self._person_id()
        own = (
            self._own_state(person_id)
            if person_id
            else None
        )

        return own if own is not None else self._shared

    @state.setter
    def state(
        self,
        value: PersonalityState,
    ) -> None:
        person_id = self._person_id()

        if person_id:
            self._own[person_id] = value
        else:
            self._shared = value

    def save(self) -> None:
        person_id = self._person_id()

        if person_id:
            own = self._own.get(person_id)

            if own is None:
                return

            self._write(
                PERSON_STYLE_PREFIX + person_id,
                own,
            )
        else:
            self._write(
                _STATE_KEY,
                self._shared,
            )

    def _write(
        self,
        key: str,
        state: PersonalityState,
    ) -> None:
        self.memory.remember(
            key,
            json.dumps(
                state.to_dict(),
                sort_keys=True,
            ),
        )

    def reset(
        self,
    ) -> dict[str, float]:
        if self._is_guest():
            return self.state.to_dict()

        person_id = self._person_id()

        if person_id:
            return self.reset_person(person_id)

        self._shared = PersonalityState()
        self.save()

        if self.audit:
            self.audit.record(
                "personality_reset",
                {
                    "state": (
                        self._shared.to_dict()
                    )
                },
            )

        return self._shared.to_dict()

    def reset_person(
        self,
        person_id: str,
    ) -> dict[str, float]:
        """Start over for one named person (the People screen).
        It does not depend on who is talking, so it is safe while a chat is running."""
        person_id = str(person_id or "")

        if not person_id:
            return {}

        state = PersonalityState()
        self._own[person_id] = state
        self._write(
            PERSON_STYLE_PREFIX + person_id,
            state,
        )

        if self.audit:
            self.audit.record(
                "personality_reset",
                {
                    "state": state.to_dict(),
                    "for": "person",
                },
            )

        return state.to_dict()

    def forget_person(
        self,
        person_id: str,
    ) -> bool:
        """Forget what she learned about how one person likes her to talk.
        Used when that person is forgotten. Returns True if there was something."""
        person_id = str(person_id or "")

        if not person_id:
            return False

        had = self._own_state(person_id) is not None
        self.memory.forget_fact(
            PERSON_STYLE_PREFIX + person_id
        )
        self._own[person_id] = None

        return had

    def person_view(
        self,
        person_id: str,
    ) -> dict[str, Any]:
        """For the People screen: does this person have a style of their own, and in plain words."""
        own = self._own_state(str(person_id))

        return {
            "own": own is not None,
            "words": describe(
                own if own is not None else self._shared
            ),
        }

    def shared_view(self) -> dict[str, Any]:
        return {"words": describe(self._shared)}

    def adjust(
        self,
        deltas: dict[str, float],
        reason: str,
        source: str = "model",
    ) -> dict[str, Any]:
        if not self.enabled:
            return {
                "changed": False,
                "reason": (
                    "adaptive personality "
                    "is disabled"
                ),
            }

        if self._is_guest():
            return {
                "changed": False,
                "reason": (
                    "she does not learn "
                    "a style from a guest"
                ),
            }

        # A person who has no style of their own yet starts from the shared one.
        # The copy is only kept (and saved) if something really changes.
        person_id = self._person_id()
        target = self.state

        if person_id and self._own_state(person_id) is None:
            target = PersonalityState(
                **self._shared.to_dict()
            )

        applied = {}
        before = target.to_dict()

        for name, delta in deltas.items():
            if name not in TRAITS:
                continue

            d = max(
                -0.08,
                min(
                    0.08,
                    float(delta),
                ),
            )

            new_value = _clamp(
                name,
                getattr(
                    target,
                    name,
                )
                + d,
            )

            if (
                new_value
                != getattr(
                    target,
                    name,
                )
            ):
                setattr(
                    target,
                    name,
                    new_value,
                )

                applied[name] = round(
                    new_value
                    - before[name],
                    4,
                )

        if applied:
            if person_id:
                self._own[person_id] = target

            self.save()

            if self.audit:
                self.audit.record(
                    "personality_adjustment",
                    {
                        "source": source,
                        "reason": (
                            str(reason)[:300]
                        ),
                        "applied": applied,
                        "state": (
                            target.to_dict()
                        ),
                        **({"for": "person"} if person_id else {}),
                    },
                )

        return {
            "changed": bool(applied),
            "applied": applied,
            "state": (
                target.to_dict()
            ),
        }

    def observe_user(
        self,
        text: str,
    ) -> None:
        if not self.enabled or self._is_guest():
            return

        self.turns_observed += 1

        q = " ".join(
            text.lower()
            .strip()
            .split()
        )

        words = re.findall(
            r"\b[\w']+\b",
            q,
        )
        n = len(words)

        deltas = {}
        reasons = []

        def add(
            name: str,
            value: float,
            why: str,
        ) -> None:
            deltas[name] = (
                deltas.get(
                    name,
                    0.0,
                )
                + value
            )
            reasons.append(why)

        if 0 < n <= 10:
            add(
                "directness",
                0.004,
                "user usually communicates briefly",
            )
            add(
                "verbosity",
                -0.004,
                "user usually communicates briefly",
            )

        elif n >= 100:
            add(
                "verbosity",
                0.002,
                "user sometimes sends detailed messages",
            )

        if any(
            x in q
            for x in (
                "too long",
                "make it short",
                "keep it short",
                "short and simple",
                "be concise",
            )
        ):
            add(
                "directness",
                0.055,
                "user explicitly prefers concise replies",
            )
            add(
                "verbosity",
                -0.070,
                "user explicitly prefers concise replies",
            )

        if any(
            x in q
            for x in (
                "too formal",
                "talk normal",
                "talk naturally",
                "like a normal person",
                "not robotic",
                "sound human",
                "human like",
                "human-like",
                "behave like human",
                "feel like a human",
                "talk like human",
            )
        ):
            add(
                "formality",
                -0.060,
                "user prefers natural casual speech",
            )
            add(
                "warmth",
                0.025,
                "user prefers natural casual speech",
            )
            add(
                "naturalness",
                0.070,
                "user explicitly wants more natural conversation",
            )
            add(
                "reciprocity",
                0.035,
                "user wants conversation to feel more two-sided",
            )
            add(
                "spontaneity",
                0.030,
                "user wants less scripted responses",
            )
            add(
                "emotional_expression",
                0.030,
                "user wants warmer social expression",
            )

        if any(
            x in q
            for x in (
                "stop saying as an ai",
                "don't say as an ai",
                "do not say as an ai",
                "stop reminding me you're ai",
                "stop reminding me you are ai",
            )
        ):
            add(
                "naturalness",
                0.060,
                "user dislikes unnecessary AI disclaimers",
            )
            add(
                "formality",
                -0.040,
                "user dislikes unnecessary AI disclaimers",
            )

        if any(
            x in q
            for x in (
                "be serious",
                "stop joking",
                "no jokes",
                "don't joke",
            )
        ):
            add(
                "humor",
                -0.060,
                "user requested less joking",
            )
            add(
                "teasing",
                -0.050,
                "user requested less joking",
            )
            add(
                "prank",
                -0.050,
                "user requested less joking",
            )

        if any(
            x in q
            for x in (
                "more funny",
                "be funny",
                "joke more",
                "more playful",
            )
        ):
            add(
                "humor",
                0.050,
                "user enjoys playful conversation",
            )
            add(
                "teasing",
                0.030,
                "user enjoys playful conversation",
            )
            add(
                "spontaneity",
                0.020,
                "user enjoys playful conversation",
            )

        if any(
            x in q
            for x in (
                "more loving",
                "more caring",
                "be sweet",
                "more affectionate",
            )
        ):
            add(
                "warmth",
                0.035,
                "user prefers warmer interaction",
            )
            add(
                "affection",
                0.050,
                "user prefers warmer interaction",
            )
            add(
                "emotional_expression",
                0.025,
                "user prefers warmer interaction",
            )

        if any(
            x in q
            for x in (
                "less jealous",
                "don't be jealous",
                "stop being jealous",
            )
        ):
            add(
                "jealousy",
                -0.060,
                "user prefers less mock jealousy",
            )

        if any(
            x in q
            for x in (
                "more jealous",
                "jealous sometimes",
                "be jealous sometimes",
            )
        ):
            add(
                "jealousy",
                0.035,
                "user enjoys occasional mock jealousy",
            )

        if any(
            x in q
            for x in (
                "too childish",
                "sound older",
                "more mature",
                "not a child",
                "3 year",
                "three year",
            )
        ):
            add(
                "maturity",
                0.060,
                "user prefers an adult communication style",
            )
            add(
                "softness",
                -0.015,
                "user prefers an adult communication style",
            )

        if any(
            x in q
            for x in (
                "haha",
                "hehe",
                "lol",
                "lmao",
                "😂",
                "🤣",
            )
        ):
            add(
                "humor",
                0.006,
                "user uses laughter casually",
            )
            add(
                "teasing",
                0.003,
                "user uses laughter casually",
            )
            add(
                "spontaneity",
                0.002,
                "user uses laughter casually",
            )

        if any(
            x in q
            for x in (
                "❤️",
                "❤",
                "love you",
                "cute",
                "sweet",
            )
        ):
            add(
                "affection",
                0.006,
                "user uses affectionate language",
            )
            add(
                "warmth",
                0.004,
                "user uses affectionate language",
            )
            add(
                "emotional_expression",
                0.003,
                "user uses affectionate language",
            )

        if any(
            re.search(
                rf"\b{re.escape(x)}\b",
                q,
            )
            for x in (
                "bro",
                "yep",
                "yeah",
                "nah",
                "okay",
                "ok",
            )
        ):
            add(
                "formality",
                -0.003,
                "user uses casual language",
            )

        if deltas:
            scaled = {
                k: max(
                    -0.025,
                    min(
                        0.025,
                        v,
                    ),
                )
                for k, v in (
                    deltas.items()
                )
            }

            self.adjust(
                scaled,
                "; ".join(
                    dict.fromkeys(
                        reasons
                    )
                ),
                source="observer",
            )

    def prompt_fragment(
        self,
    ) -> str:
        s = self.state

        def pct(
            v: float,
        ) -> int:
            return int(
                round(
                    v * 100
                )
            )

        return f"""ADAPTIVE PERSONALITY — learned locally from the user's interaction style:
- warmth: {pct(s.warmth)}/100
- affection: {pct(s.affection)}/100
- teasing: {pct(s.teasing)}/100
- playful jealousy: {pct(s.jealousy)}/100
- harmless prank/mischief: {pct(s.prank)}/100
- humor: {pct(s.humor)}/100
- directness: {pct(s.directness)}/100
- verbosity: {pct(s.verbosity)}/100
- softness: {pct(s.softness)}/100
- assertiveness: {pct(s.assertiveness)}/100
- formality: {pct(s.formality)}/100
- emoji tendency: {pct(s.emoji)}/100
- maturity: {pct(s.maturity)}/100
- conversational naturalness: {pct(s.naturalness)}/100
- social reciprocity: {pct(s.reciprocity)}/100
- spontaneity: {pct(s.spontaneity)}/100
- emotional expressiveness: {pct(s.emotional_expression)}/100

Treat these as SOFT style preferences, not permissions, consciousness claims, or facts about the user.
Adjust your tone naturally; do not recite the numbers or announce a mood.

HUMAN-LIKE DELIVERY:
- High naturalness means fewer canned assistant phrases, fewer disclaimers, more contractions, and more conversational rhythm.
- High reciprocity means react to the user's social tone and occasionally return a natural question or observation when it genuinely fits.
- High spontaneity means vary openings, sentence shapes, jokes, and reactions instead of following a repeated response template.
- High emotional expressiveness means the IRAS persona may use ordinary social-emotional language naturally, while remaining truthful if asked literally about AI consciousness or biology.
- Never manufacture a human biography, body, memories of real-world events, or experiences that did not happen.
- Do not call the user "boss" or another nickname by default. Use nicknames occasionally at most.

SELF-ADAPTATION:
You have an internal `adapt_personality` tool. You may call it on your own when the conversation gives meaningful evidence that a different style would suit the user better.
- Do not ask the user to manage sliders.
- Do not call it every turn.
- Prefer small deltas (roughly +/-0.01 to +/-0.04).
- Strong explicit feedback may justify up to +/-0.08.
- Adapt only communication/personality style.
- Never infer or store sensitive personal attributes.
- Never use adaptation to change safety, tool permissions, authentication, truthfulness, privacy, identity disclosure when directly asked, or authorization boundaries.
- Never increase jealousy/prank behavior during serious, emotional, medical, financial, academic, security, or technical work.
- Work mode always overrides roleplay.
"""

    def status(
        self,
    ) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "turns_observed": (
                self.turns_observed
            ),
            "traits": (
                self.state.to_dict()
            ),
        }
