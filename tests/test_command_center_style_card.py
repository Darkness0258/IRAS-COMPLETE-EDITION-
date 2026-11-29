"""How she talks to each person (the page side, update 9).

The People (Identity) screen has a card that shows, for each person, how she talks to them in four plain
words, and a "Start over" button. The server makes the words (see src/iras/personality). These tests read
the sources and the built page, so a later change cannot quietly break the rules that matter: only the two
new addresses are used and only one of them changes anything, "Start over" asks first and names the person,
every word from the server is escaped, nothing is stored, and the numbers behind the words never reach the
screen. The real behaviour is tried in a real browser by clients/web/command-center/qa/browser-test.cjs
(the section "Identity screen: how she talks to each person", and the phone and dark checks).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CC = ROOT / "clients" / "web" / "command-center"
PAGE = ROOT / "clients" / "web" / "index.html"
SCRIPT = (CC / "src" / "js" / "75-identity.js").read_text(encoding="utf-8")
CSS = (CC / "src" / "css" / "identity.css").read_text(encoding="utf-8")
VIEW = (CC / "src" / "views" / "identity.html").read_text(encoding="utf-8")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


# just the part of the script that belongs to this card
START = SCRIPT.index("/* ---------- how she talks to each person ---------- */")
CARD = code_only(SCRIPT[START: SCRIPT.index("async function refresh()")])
STYLE_CSS = CSS[CSS.index(".style-list:empty"): CSS.index(".unlocks {")]


def test_the_card_and_its_script_are_in_the_built_page():
    page = PAGE.read_text(encoding="utf-8")
    for needle in ('id="styleCard"', 'id="styleList"', 'id="styleHint"', 'id="styleTitle"', "How she talks to each person",
                   "Start over", "Her own style", "Uses the shared style", "Everyone else", "/v1/personality/people"):
        assert needle in page, needle
    # it sits under "Each person's own memories" and above "What she does with it"
    assert VIEW.index('id="ownCard"') < VIEW.index('id="styleCard"') < VIEW.index('aria-labelledby="unlockTitle"')
    # a heading, a polite status line for what happened, and the same card look as the memories card
    assert '<h2 class="h3" id="styleTitle">' in VIEW and 'role="status" aria-live="polite"' in VIEW.split('id="styleHint"')[0][-80:] + VIEW.split('id="styleHint"')[1][:80]
    assert 'class="own-card style-card surface"' in VIEW


def test_it_uses_only_the_two_new_addresses_and_only_one_changes_anything():
    paths = set(re.findall(r'"(/v1/[^"?]*)', CARD))
    assert paths == {"/v1/personality/people", "/v1/personality/people/"}  # the list, and (the same plus a person and "/reset") the reset
    assert '"/reset"' in CARD
    assert "IRAS.api(" in CARD and "fetch(" not in CARD  # the same call and the same token handling as every screen
    assert CARD.count('method: "POST"') == 1 and "DELETE" not in CARD and "PUT" not in CARD


def test_start_over_asks_first_names_the_person_and_cannot_run_twice():
    start = CARD[CARD.index("async function startOver("):]
    assert start.index("window.confirm(") < start.index("IRAS.api(")  # the question comes before anything is sent
    asked = start[start.index("window.confirm("): start.index("IRAS.api(")]
    assert "who.name" in asked and "nobody else's style changes" in asked
    assert "if (!who || styleBusy) return;" in start  # an unknown person, or a second press while it works, does nothing
    assert "styleBusy = true" in start and "styleBusy = false" in start and "finally" in start
    assert "disabled" in CARD  # the buttons are off while it works


def test_only_a_person_with_their_own_style_gets_a_button_and_everyone_else_has_none():
    draw = CARD[CARD.index("function drawStyle()"): CARD.index("async function loadStyle()")]
    assert "x.own ?" in draw and "data-style-reset" in draw
    # the shared row has no button at all
    assert "data-style-reset" not in draw[draw.index("const shared"):]


def test_every_word_from_the_server_is_escaped():
    # every ${...} in the card that shows a name, an id or a word must be wrapped in esc(...)
    server_words = ("x.name", "x.person_id", "w.label", "w.value")
    shown = [e.strip() for e in re.findall(r"\$\{([^}]*)\}", CARD) if any(w in e for w in server_words)]
    assert len(shown) >= 5, shown
    assert all(e.startswith("esc(") and e.endswith(")") for e in shown), shown
    assert "wordsHtml(" in CARD  # the words go through the one function that escapes them


def test_nothing_is_stored_and_no_key_or_token_is_named():
    for bad in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "caches."):
        assert bad not in CARD, bad
    assert "OPENROUTER" not in CARD and "OPENROUTER" not in STYLE_CSS and "OPENROUTER" not in VIEW
    assert "Bearer" not in CARD and "iras-api-token" not in CARD


def test_the_numbers_behind_the_words_never_reach_the_screen():
    # the screen reads only { label, value } of each word, never a trait
    for trait in ("verbosity", "humor", "warmth", "formality", "directness", "teasing", "prank", "jealousy", "naturalness"):
        assert trait not in CARD, trait


def test_the_look_uses_only_the_accent_colour_and_does_not_move():
    for bad in ("--warn", "--crit", "amber", "red", "animation", "transition", "@keyframes"):
        assert bad not in STYLE_CSS, bad
    assert "overflow-wrap: anywhere" in STYLE_CSS  # a long name cannot push the card wider than a phone
    assert re.search(r"\.style-row\s*\{[^}]*flex-wrap: wrap", STYLE_CSS)  # the words and the button wrap on a narrow screen
