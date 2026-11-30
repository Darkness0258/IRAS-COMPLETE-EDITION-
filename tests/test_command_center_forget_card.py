"""Forget a person completely (the page side, update 10).

The People (Identity) screen has, for each person under "Each person's own memories", a button "Forget completely".
It asks the server what that would delete (counts only), asks you with those numbers, and only a Yes sends the one
call that deletes. These tests read the sources and the built page, so a later change cannot quietly break the rules
that matter: the question always comes first, nothing is sent before a Yes, only counts are shown (never what she
knows), a second press does nothing, every name from the server is escaped, nothing is stored, and the pill "Who is
here" stops showing a person who was forgotten. The real behaviour is tried in a real browser by
clients/web/command-center/qa/browser-test.cjs (the section "Identity screen: forget a person completely").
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
VIEW = (CC / "src" / "views" / "identity.html").read_text(encoding="utf-8")


def code_only(text: str) -> str:
    """The script without its comments, so a rule is tested on what runs, not on what is explained."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


FORGET = code_only(SCRIPT[SCRIPT.index("/* ---------- forget a person completely ---------- */"): SCRIPT.index("/* ---------- how she talks to each person ---------- */")])
OWN = code_only(SCRIPT[SCRIPT.index("function drawOwn()"): SCRIPT.index("/* Both buttons move many memories at once")])
OLD_BINS = code_only(SCRIPT[SCRIPT.index("function lastOne("): SCRIPT.index("IRAS.initIdentity")])
CLICKS = code_only(SCRIPT[SCRIPT.index('$("#ownList").addEventListener'): SCRIPT.index('$("#styleList").addEventListener')])


def test_the_button_and_its_two_addresses_are_in_the_built_page():
    page = PAGE.read_text(encoding="utf-8")
    for needle in ("data-forget-all", "Forget completely", "/forget-preview", "/forget-everything", "forgetQuestion", "forget a person completely", "dropWho"):
        assert needle in page, needle


def test_every_person_gets_the_button_with_the_same_look_and_a_name_that_starts_with_the_words_you_see():
    assert 'data-forget-all="${esc(x.person_id)}"' in OWN
    assert "<span>Forget completely</span>" in OWN
    # a screen reader's name must START with the words on the button (WCAG 2.5.3), like the two buttons beside it
    assert 'aria-label="Forget completely, for ${esc(x.name)}"' in OWN
    assert 'aria-label="Share all of their memories, for ${esc(x.name)}"' in OWN
    assert '<button type="button" class="btn sm" data-forget-all=' in OWN   # the normal button, like the two beside it
    button = OWN[OWN.index('<button type="button" class="btn sm" data-forget-all='):]
    assert '${moving ? " disabled" : ""}' in button                        # off while something is running
    assert not re.search(r"crit|danger|red|amber", button, re.I)           # red and amber are only for approvals (DESIGN.md)
    assert CLICKS.count("forgetCompletely(f.dataset.forgetAll)") == 1


def test_the_question_always_comes_first_and_nothing_is_deleted_before_a_yes():
    preview = FORGET.index('"/forget-preview"')
    ask = FORGET.index("window.confirm(forgetQuestion(who.name, plan))")
    delete = FORGET.index('"/forget-everything"')
    assert preview < ask < delete
    assert "if (!plan || !window.confirm(forgetQuestion(who.name, plan)))" in FORGET   # no answer from the server: no question, no deleting
    assert FORGET.count("window.confirm(") == 1


def test_only_two_addresses_and_only_one_changes_anything():
    paths = re.findall(r'"(/forget-[a-z]+)"', FORGET)
    assert sorted(paths) == ["/forget-everything", "/forget-preview"]
    assert 'IRAS.api(base + "/forget-preview")' in FORGET            # a plain read: no method, no body
    assert FORGET.count("json(") == 1 and "json({ confirm: true })" in FORGET   # the one call that deletes says so plainly
    assert not re.search(r'method:\s*"(DELETE|PUT|PATCH)"', FORGET)


def test_a_second_press_does_nothing_and_the_buttons_always_come_back():
    body = FORGET[FORGET.index("async function forgetCompletely"):]
    assert "if (!who || moving) return;" in body
    assert body.count("moving = true") == 1
    assert "finally { moving = false; drawOwn(); }" in body       # also after a failure
    assert body.count("moving = false") >= 2                       # and when the question is answered with No, or could not be asked
    assert 'disabled' in OWN and "moving" in OWN


def test_only_counts_are_shown_never_what_she_knows():
    asked = set(re.findall(r'n\("(\w+)"\)', FORGET))
    assert asked == {"faces", "voices", "memories", "facts", "calendars", "calendar_reminders", "reminders", "reminders_waiting"}
    assert "p.style" in FORGET and "p && p.style" in FORGET        # whether she has a style of their own, nothing of what it says
    said = set(re.findall(r"\bd\.(\w+)", FORGET))
    assert said == {"memories", "facts", "calendars", "reminders"}
    assert not re.search(r"\.(text|title|body|url|prompt|value)\b", FORGET)    # no text of anything she kept is ever read
    assert "innerHTML" not in FORGET                                # what is written to the screen is only text


def test_every_value_put_into_the_buttons_is_escaped():
    row = OWN[OWN.index("data-forget-all") - 80:]
    for inside in re.findall(r"\$\{([^}]*)\}", row):
        assert re.fullmatch(r'esc\(x\.(person_id|name)\)|moving \? " disabled" : ""|icon\("[a-z0-9-]+", "i-sm"\)', inside.strip()), inside


def test_nothing_is_stored_in_the_browser():
    for part in (FORGET, OLD_BINS):
        assert not re.search(r"localStorage|sessionStorage|indexedDB|document\.cookie", part)


def test_the_pill_who_is_here_stops_showing_a_person_who_was_forgotten():
    drop = FORGET[FORGET.index("function dropWho"): FORGET.index("async function forgetCompletely")]
    assert 'here.kind === "person" && here.person_id === id' in drop and "IRAS.who.clear()" in drop   # only if it was them
    assert "if (ok) dropWho(id);" in FORGET                          # and only after it really worked
    assert "if (ok && !known.some((p) => p.person_id === id)) dropWho(id);" in OLD_BINS   # the old bins too, when the last face or voice went


def test_the_old_bin_buttons_warn_when_it_is_the_last_way_she_knows_someone():
    lines = OLD_BINS[OLD_BINS.index("function lastOne"): OLD_BINS.index("async function forget(")]
    assert '(what === "face" ? x.voices : x.faces) > 0' in lines     # they keep another way to be known: nothing extra
    for words in ("the last thing she knows to recognise", "will be gone from her list", "would stay on your server", 'use \\"Forget completely\\"', "Each person's own memories"):
        assert words in lines, words
    assert "window.confirm(ask + lastOne(id, what))" in OLD_BINS
    # the two questions themselves did not change
    assert '"Forget this face? Every faceprint of them is deleted."' in SCRIPT and '"Forget this voice? Every voiceprint of them is deleted."' in SCRIPT


def test_the_question_says_what_stays_and_that_it_cannot_be_undone():
    for words in ("I will delete, for good:", "Shared memories, facts, calendars and reminders stay, and so does everyone else.", "Chats are not saved for one person, so they stay too.",
                  "This cannot be undone.", 'press Cancel and use \\"Share all of their memories\\" first.'):
        assert words in FORGET, words


def test_the_card_text_and_the_what_she_does_with_it_list_mention_it():
    assert "You can also forget a person completely: their face, voice, name, own memories, facts, calendars and reminders." in VIEW
    assert "To forget everything she kept about someone, use Forget completely." in VIEW


# ---------- the wording, run for real ----------
def question_builder():
    """The three small pieces the question is made from, copied out of the script and run under Node."""
    count = re.search(r"const count = .*;\n", SCRIPT).group(0)
    joined = re.search(r"const joined = .*;\n", SCRIPT).group(0)
    start = SCRIPT.index("function forgetQuestion")
    end = SCRIPT.index("/* The person is gone")
    return count + joined + SCRIPT[start:end]


def run_node(cases):
    js = question_builder() + "\nconst cases = " + json.dumps(cases) + ";\nconsole.log(JSON.stringify(cases.map(([name, plan]) => forgetQuestion(name, plan))));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)  # utf-8: the bullet must not be misread on Windows
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


TAIL = ("\n\nShared memories, facts, calendars and reminders stay, and so does everyone else. "
        "Chats are not saved for one person, so they stay too.")
KEEP = '\n\nTo keep their memories for everyone, press Cancel and use "Share all of their memories" first.'
END = "\n\nThis cannot be undone."


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed here; the real browser test covers the same words")
def test_the_question_reads_right_for_one_and_for_many_and_for_nothing_at_all():
    rich = {"faces": 5, "voices": 3, "memories": 12, "facts": 4, "style": True, "calendars": 2, "reminders": 3, "reminders_waiting": 1, "calendar_reminders": 9}
    one = {"faces": 1, "voices": 1, "memories": 1, "facts": 1, "style": False, "calendars": 1, "reminders": 1, "reminders_waiting": 1, "calendar_reminders": 0}
    plain = {"faces": 0, "voices": 0, "memories": 0, "facts": 0, "style": False, "calendars": 0, "reminders": 0, "reminders_waiting": 0, "calendar_reminders": 0}
    left_over = dict(plain, calendar_reminders=4, reminders=2, reminders_waiting=0)
    only_face = dict(plain, faces=2)
    got = run_node([["Sara", rich], ["Sam", one], ["Quiet", plain], ["Lee", left_over], ["Pat", only_face], ["Sara", None]])
    assert got[0] == ("Forget Sara completely?\n\nI will delete, for good:\n"
                      "\u2022 their face (5 pictures), their voice (3 recordings) and their name\n"
                      "\u2022 12 memories and 4 facts that only Sara can use\n"
                      "\u2022 2 calendars (their secret links go too, and the reminders they made)\n"
                      "\u2022 3 reminders (1 has not gone off yet)\n"
                      "\u2022 how she talks to Sara" + TAIL + KEEP + END)
    assert got[1] == ("Forget Sam completely?\n\nI will delete, for good:\n"
                      "\u2022 their face (1 picture), their voice (1 recording) and their name\n"
                      "\u2022 1 memory and 1 fact that only Sam can use\n"
                      "\u2022 1 calendar (its secret link goes too, and the reminders it made)\n"
                      "\u2022 1 reminder (1 has not gone off yet)" + TAIL + KEEP + END)
    assert got[2] == "Forget Quiet completely?\n\nI will delete, for good:\n\u2022 their name" + TAIL + END   # no memory hint when there is nothing to keep
    assert got[3] == ("Forget Lee completely?\n\nI will delete, for good:\n\u2022 their name\n"
                      "\u2022 4 old reminders that a calendar made\n\u2022 2 reminders" + TAIL + END)   # the calendar is gone, its old reminders are not
    assert got[4] == "Forget Pat completely?\n\nI will delete, for good:\n\u2022 their face (2 pictures) and their name" + TAIL + END
    assert got[5] == got[2].replace("Quiet", "Sara")   # no answer at all reads as nothing private, and never breaks
