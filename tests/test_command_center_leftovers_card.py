"""What people she forgot before left behind (the page side, update 11).

The People (Identity) screen has a card "Left behind by people she forgot before". It asks the server what is left
(counts only) and shows the numbers. Only "Clean up" asks you, with the same numbers, and only a Yes sends the one call
that deletes, together with the check of the numbers on screen. These tests read the sources and the built page, so a
later change cannot quietly break the rules that matter: the question always comes first, nothing is sent before a Yes,
only numbers are shown (never what she knows), a second press does nothing, every value written to the screen is
escaped, nothing is stored, and the older cards are left exactly as they were. The real behaviour is tried in a real
browser by clients/web/command-center/qa/browser-test.cjs (the section "Identity screen: what people she forgot
before left behind").
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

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


LEFT_RAW = SCRIPT[SCRIPT.index("/* ---------- what people she forgot before left behind ---------- */"): SCRIPT.index("IRAS.initIdentity")]
LEFT = code_only(LEFT_RAW)
CLEAN = LEFT[LEFT.index("async function cleanUp()"):]
DRAW = LEFT[LEFT.index("function drawLeft()"): LEFT.index("async function loadLeft()")]
REFRESH = code_only(SCRIPT[SCRIPT.index("async function refresh()"): SCRIPT.index("function lastOne(")])
INIT = code_only(SCRIPT[SCRIPT.index("IRAS.initIdentity"):])


def test_the_card_and_its_two_addresses_are_in_the_built_page():
    page = PAGE.read_text(encoding="utf-8")
    for needle in ('id="leftCard"', 'id="leftList"', 'id="leftHint"', 'id="leftTitle"', 'id="leftLook"', 'id="leftClean"',
                   "Left behind by people she forgot before", "Look again", "Clean up", "/v1/identity/leftovers",
                   "/v1/identity/leftovers/clean", "leftQuestion", "what people she forgot before left behind"):
        assert needle in page, needle
    assert not re.search(r"OPENROUTER_[A-Z_]+", page)   # the key's name stays out of the web files


def test_the_card_sits_under_how_she_talks_and_above_what_she_does_with_it():
    assert VIEW.index('id="ownCard"') < VIEW.index('id="styleCard"') < VIEW.index('id="leftCard"') < VIEW.index('aria-labelledby="unlockTitle"')
    assert 'class="own-card left-card surface"' in VIEW                       # the same card look as the two cards above it
    assert '<h2 class="h3" id="leftTitle">Left behind by people she forgot before</h2>' in VIEW
    assert 'role="status" aria-live="polite"' in VIEW.split('id="leftHint"')[0][-80:] + VIEW.split('id="leftHint"')[1][:80]
    assert 'aria-label="What is left behind"' in VIEW                         # the list has a name for a screen reader
    assert '<button class="btn sm" id="leftClean" type="button" disabled>' in VIEW   # off until there is something to clean
    assert '<button class="btn sm" id="leftLook" type="button">' in VIEW
    assert "Nothing is deleted until you press Clean up and say yes." in VIEW
    card = VIEW[VIEW.index('id="leftCard"'): VIEW.index('aria-labelledby="unlockTitle"')]
    assert not re.search(r"crit|danger|red|amber", card, re.I)              # red and amber are only for approvals (DESIGN.md)


def test_the_look_comes_first_then_the_question_and_nothing_is_deleted_before_a_yes():
    ask = CLEAN.index("window.confirm(leftQuestion(shown))")
    delete = CLEAN.index('IRAS.api("/v1/identity/leftovers/clean"')
    assert ask < delete
    assert "if (!left || left.nothing || leftBusy) return;" in CLEAN        # nothing to clean, or already working: no question, no call
    assert "if (!window.confirm(leftQuestion(shown))) return;" in CLEAN     # a No (or no answer at all) sends nothing
    assert LEFT.count("window.confirm(") == 1
    assert "const shown = left;" in CLEAN                                    # the question and the check are about the same numbers


def test_only_two_addresses_and_only_one_changes_anything():
    paths = re.findall(r'"(/v1/identity/leftovers[a-z/]*)"', LEFT)
    assert sorted(paths) == ["/v1/identity/leftovers", "/v1/identity/leftovers/clean"]
    assert 'IRAS.api("/v1/identity/leftovers")' in LEFT                      # a plain read: no method, no body
    assert LEFT.count("json(") == 1 and "json({ confirm: true, check: shown.check })" in LEFT   # says so plainly, with what it saw
    assert not re.search(r'method:\s*"(DELETE|PUT|PATCH)"', LEFT) and "fetch(" not in LEFT


def test_a_second_press_does_nothing_and_the_buttons_always_come_back():
    assert CLEAN.count("leftBusy = true") == 1
    assert "finally { leftBusy = false; }" in CLEAN                          # also after a failure
    assert 'leftBusy = true; leftMsg = ""; drawLeft();' in CLEAN              # the buttons go off the moment it starts
    assert '$("#leftLook").disabled = leftBusy;' in DRAW and "leftBusy || !left || !!left.nothing" in DRAW
    assert "if (leftBusy) return;" in INIT                                   # Look again does nothing while it works


def test_after_a_clean_up_it_looks_again_so_what_is_left_is_on_screen():
    assert CLEAN.index("finally") < CLEAN.index("await loadLeft();")        # also after a 409 or a failure: the new numbers, and the server's sentence stays
    assert CLEAN.count("await loadLeft();") == 1


def test_only_numbers_are_shown_never_what_she_knows():
    asked = set(re.findall(r'n\("(\w+)"\)', LEFT))
    assert asked == {"memories", "facts", "calendars", "reminders", "reminders_waiting", "calendar_reminders", "phone_messages", "notices", "styles"}
    said = set(re.findall(r"\bd\.(\w+)", CLEAN))
    assert said == {"memories", "facts", "calendars", "reminders"}
    assert not re.search(r"\.(text|title|body|url|prompt|value|name|person_id)\b", LEFT)   # no text of anything she kept, and no id, is ever read
    assert "left.check" not in DRAW and "shown.check" in CLEAN               # the check is only ever sent back, never shown


def test_every_value_written_to_the_screen_is_escaped_and_made_of_words_and_numbers():
    for inside in re.findall(r"\$\{([^}]*)\}", DRAW):
        assert inside.strip().startswith("esc("), inside
    assert DRAW.count("innerHTML") == 2 and "leftLines(left)" in DRAW


def test_nothing_is_stored_in_the_browser():
    assert not re.search(r"localStorage|sessionStorage|indexedDB|document\.cookie", LEFT)


def test_the_screen_looks_for_what_is_left_with_everything_else_and_forgets_it_when_the_server_is_lost():
    assert "if (!leftBusy) loadLeft();" in REFRESH
    assert "left = null; drawLeft();" in REFRESH and '$("#leftHint").textContent = m;' in REFRESH
    assert 'leftMsg = ""' in INIT and '$("#leftClean").addEventListener("click", cleanUp);' in INIT
    assert INIT.count("cleanUp") == 1


def test_the_older_cards_are_wired_exactly_as_before():
    """Their click code must not have picked up anything of the new card, and the new clicks come after them."""
    own = code_only(SCRIPT[SCRIPT.index('$("#ownList").addEventListener'): SCRIPT.index('$("#styleList").addEventListener')])
    assert "left" not in own.lower().replace("claim", "")
    style = code_only(SCRIPT[SCRIPT.index("/* ---------- how she talks to each person ---------- */"): SCRIPT.index("async function refresh()")])
    assert "left" not in style.lower().replace("leftover", "")
    assert INIT.index('$("#styleList")') < INIT.index('$("#leftClean")')


def test_the_question_says_what_stays_and_that_it_cannot_be_undone():
    for words in ("I will delete, for good:", "Everything of the people on her list stays, and so do shared memories, facts, calendars and reminders.",
                  "Chats are not saved for one person, so they stay too.", "This cannot be undone.", "so nobody can use them."):
        assert words in LEFT, words


def test_the_styles_for_the_card_are_there_and_use_the_same_tokens_as_the_cards_above():
    block = CSS[CSS.index(".left-list {"): CSS.index(".unlocks {")]
    for rule in (".left-list", ".left-list:empty", ".left-row", ".left-head", ".left-actions"):
        assert rule in block, rule
    assert "var(--line)" in block and not re.search(r"#[0-9a-fA-F]{3,8}\b", block)   # theme colours only: it works in light and dark


# ---------- the wording, run for real ----------
def question_builder():
    """The small pieces the question is made from, copied out of the script and run under Node."""
    count = re.search(r"const count = .*;\n", SCRIPT).group(0)
    start = SCRIPT.index("function leftLines")
    end = SCRIPT.index("function drawLeft")
    return count + SCRIPT[start:end]


def run_node(cases):
    js = question_builder() + "\nconst cases = " + json.dumps(cases) + ";\nconsole.log(JSON.stringify(cases.map((p) => [leftQuestion(p), leftLines(p)])));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)  # utf-8: the bullet must not be misread on Windows
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


HEAD = "Clean up what people she forgot before left behind?\n\nI will delete, for good:\n"
TAIL = ("\n\nEverything of the people on her list stays, and so do shared memories, facts, calendars and reminders. "
        "Chats are not saved for one person, so they stay too.\n\nThis cannot be undone.")


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")
def test_the_question_reads_right_for_one_and_for_many_and_for_notices_only_and_for_nothing_at_all():
    rich = {"people": 2, "memories": 14, "facts": 5, "styles": 1, "calendars": 2, "reminders": 3, "reminders_waiting": 1,
            "calendar_reminders": 6, "phone_messages": 3, "notices": 7}
    one = {"people": 1, "memories": 1, "facts": 1, "styles": 0, "calendars": 1, "reminders": 1, "reminders_waiting": 0,
           "calendar_reminders": 0, "phone_messages": 1, "notices": 0}
    two_waiting = {"people": 3, "memories": 0, "facts": 0, "styles": 2, "calendars": 0, "reminders": 4, "reminders_waiting": 2,
                   "calendar_reminders": 0, "phone_messages": 0, "notices": 0}
    notices_only = {"people": 0, "notices": 2}
    got = run_node([rich, one, two_waiting, notices_only, None])
    assert got[0][0] == (HEAD +
                         "\u2022 14 memories\n\u2022 5 facts\n\u2022 2 calendars (their secret links go too)\n\u2022 3 reminders (1 has not gone off yet)\n"
                         "\u2022 6 old reminders that a calendar made\n\u2022 3 phone messages that their reminders sent\n"
                         "\u2022 7 old reminder notices for names that are not on her list\n\u2022 how she talked to 1 person"
                         "\n\nThey belong to 2 people who are not on her list any more, so nobody can use them." + TAIL)
    assert got[1][0] == (HEAD +
                         "\u2022 1 memory\n\u2022 1 fact\n\u2022 1 calendar (its secret link goes too)\n\u2022 1 reminder\n\u2022 1 phone message that their reminders sent"
                         "\n\nThey belong to 1 person who is not on her list any more, so nobody can use them." + TAIL)
    assert got[2][0] == (HEAD + "\u2022 4 reminders (2 have not gone off yet)\n\u2022 how she talked to 2 people"
                         "\n\nThey belong to 3 people who are not on her list any more, so nobody can use them." + TAIL)
    assert got[3][0] == HEAD + "\u2022 2 old reminder notices for names that are not on her list" + TAIL   # no person: nobody to say they belong to
    assert got[4][0] == HEAD + TAIL                                                                        # no answer at all reads as nothing, and never breaks
    assert got[0][1][0] == "14 memories" and got[3][1] == ["2 old reminder notices for names that are not on her list"] and got[4][1] == []
