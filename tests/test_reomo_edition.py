"""Reomo edition: quick local answers, hold to talk, and Suit up."""

from __future__ import annotations

import json

import pytest

from ultron import hold_to_talk
from ultron.server import fast_local, suit_up, sums
from ultron.server import ultron_brain as brain


@pytest.fixture(autouse=True)
def own_modes(tmp_path, monkeypatch):
    monkeypatch.setattr(suit_up, "_FILE", tmp_path / "modes.json")
    monkeypatch.setattr(suit_up, "_opened", {"mode": "", "windows": []})


@pytest.mark.parametrize(
    "said",
    ["Why is the sky blue?", "Tell me a joke.", "How do planes stay in the air?"],
)
def test_plain_questions_need_no_tools(said):
    assert fast_local.wanted_tools(said) == set()


@pytest.mark.parametrize(
    ("said", "tool"),
    [
        ("Any new emails?", "check_email"),
        ("Will it rain in Leeds?", "get_weather"),
        ("Remind me to call mum at 7", "set_reminder"),
        ("Click the first result", "desktop_click"),
        ("What's on my screen?", "read_screen"),
        ("Who won the match yesterday?", "web_search"),
        ("Close Spotify", "close_app"),
        ("Is my laptop slow?", "system_status"),
    ],
)
def test_requests_keep_the_tool_they_need(said, tool):
    assert tool in fast_local.wanted_tools(said)


def test_it_looks_back_and_rare_features_get_everything():
    assert "set_reminder" in fast_local.wanted_tools("cancel it", "remind me at 7")
    assert fast_local.wanted_tools("start a bug bounty recon") is None


def test_every_named_tool_exists():
    known = {t["function"]["name"] for t in brain._all_tools()}
    named = {name for _, tools in fast_local._GROUPS for name in tools}
    optional = {n for n in named if n.startswith("desktop_")}  # Windows only
    assert named - known <= optional


def test_plain_messages_drop_tool_notes_but_keep_memory():
    guard = brain._guard_prompt() + " Things the user asked you to remember: tea."
    out = fast_local.plain_messages(
        [
            {"role": "system", "content": guard},
            {"role": "user", "content": "hi"},
            {"role": "system", "content": "The user's request now: hi"},
        ]
    )
    assert len(out) == 2
    assert "tea" in out[0]["content"] and len(out[0]["content"]) < 400


def test_local_address_is_recognised(monkeypatch):
    monkeypatch.setattr(brain, "LOCAL_URL", "http://localhost:11434")
    assert fast_local.is_local("http://127.0.0.1:11434/v1/chat/completions")
    assert not fast_local.is_local("https://api.openai.com/v1/chat/completions")
    assert not fast_local.is_local("http://127.0.0.1:20128/v1/chat/completions")


def test_local_model_is_kept_loaded():
    assert brain._local_payload([], stream=True)["keep_alive"] == fast_local.KEEP


def test_hold_keys():
    assert hold_to_talk.parse("Ctrl + Space") == (0x11, 0x20)
    assert hold_to_talk.parse("f9") == (0x78,)
    assert hold_to_talk.parse("") == hold_to_talk.parse("ctrl+nonsense") == ()
    assert hold_to_talk.held(()) is False


@pytest.mark.parametrize(
    "said",
    ["Suit up", "suit up.", "Let's suit up!", "soot up", "Suit-up", "suit up please"],
)
def test_suit_up_is_heard(said):
    assert suit_up.match(said) == "suit up"


@pytest.mark.parametrize(
    "said",
    [
        "What does suit up mean?",
        "Buy a suit",
        "Is it game time yet or not?",
        "Shut down the computer",
        "Stop",
    ],
)
def test_other_sentences_are_left_alone(said):
    assert suit_up.match(said) is None


def test_shut_it_down_only_touches_what_it_opened():
    assert suit_up.match("Shut it down") == "off"
    assert "haven't opened" in suit_up.handle("shut it down")


def test_own_modes_and_broken_file():
    suit_up._FILE.write_text(json.dumps({"Movie Night": {"say": "Lights down."}}))
    assert suit_up.match("start movie night") == "movie night"
    assert suit_up.match("suit up") is None
    suit_up._FILE.write_text("{oops")
    assert suit_up.match("suit up") == "suit up"


def test_only_web_links_are_opened():
    mode = {
        "music": "file:///C:/x.exe",
        "links": ["https://a.example", "javascript:1", "C:\\x.exe"],
    }
    assert suit_up._links(mode) == ["https://a.example"]


def test_layout_fills_the_screen():
    assert suit_up.layout(0, (0, 0, 100, 100)) == []
    assert suit_up.layout(2, (0, 0, 100, 50)) == [(0, 0, 50, 50), (50, 0, 50, 50)]
    for n in range(1, 7):
        spots = suit_up.layout(n, (0, 0, 1200, 600))
        assert len(spots) == n and sum(w * h for *_, w, h in spots) == 1200 * 600


def test_suit_up_answers_without_the_model(monkeypatch):
    started = []
    monkeypatch.setattr(suit_up, "_open_all", lambda *a: started.append(a[0]))
    monkeypatch.setattr(fast_local, "warm", lambda *a, **k: None)
    monkeypatch.setattr(suit_up, "_brief", lambda: "Good morning, sir.")
    assert brain._instant("t", "Suit up") == "Suiting up. Good morning, sir."
    assert started == ["suit up"]


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        ("What is twelve times nine?", "108."),
        ("what's 12 x 9", "108."),
        ("12 plus 30", "42."),
        ("twenty five minus forty", "-15."),
        ("10 divided by 4", "2.5."),
        ("10 divided by 3?", "About 3.3333."),
        ("15% of 80", "12."),
        ("1,200 times 3", "3,600."),
        ("5 divided by 0", "You can't divide by zero, sir."),
    ],
)
def test_sums_are_exact(said, reply):
    assert sums.answer(said) == reply
    assert brain._instant("t", said) == reply


@pytest.mark.parametrize(
    "said",
    [
        "five twenty",
        "What is 9/11?",
        "what is 7-11",
        "two times I asked you",
        "call 5 minus",
    ],
)
def test_other_numbers_are_not_sums(said):
    assert sums.answer(said) is None


def test_fetched_facts_are_answered_without_tools():
    tools = brain._all_tools()
    ask = {"role": "user", "content": "What's the weather in Leeds?"}
    facts = {"role": "system", "content": "Live data fetched just now for ...: 4 C"}
    page = {
        "role": "system",
        "content": "Live data fetched just now ...: page open in the user's Edge now",
    }
    assert fast_local.pick_tools(tools, [ask])
    assert fast_local.pick_tools(tools, [ask, facts]) == []
    assert fast_local.pick_tools(tools, [ask, page])


@pytest.mark.parametrize(
    "said",
    [
        "Ultraman shot it down.",
        "Oh John, shut down.",
        "shut down",
        "I can't sleep",
        "Is the door locked?",
        "the computer is slow",
    ],
)
def test_misheard_words_never_lock_or_switch_off(said, monkeypatch):
    from ultron.server import assistant_tools as tools

    assert tools.run("lock_pc", {}, said).startswith("Not done")
    assert tools.run("power", {"action": "shut down"}, said).startswith("Not done")


@pytest.mark.parametrize(
    ("name", "said"),
    [
        ("lock_pc", "lock my computer"),
        ("power", "shut down the PC"),
        ("power", "turn off my laptop"),
        ("power", "restart windows please"),
    ],
)
def test_a_clear_request_still_works(name, said):
    from ultron.server import assistant_tools as tools

    assert tools.asks_for_power(name, said)


@pytest.mark.parametrize("said", ["Ultraman shot it down.", "Ultron, shut it down"])
def test_misheard_shut_it_down_ends_the_mode(said):
    assert suit_up.match(said) == "off"


def test_suit_up_after_a_misheard_name():
    assert suit_up.match("Ocean suit up.") == "suit up"
    assert suit_up.match("Should I suit up?") is None


def test_held_key_wins_over_the_windows_mic(monkeypatch):
    monkeypatch.setattr(brain, "hud_listening", lambda: True)
    monkeypatch.setattr(brain, "_HELD", {"at": 0.0})
    ask = [{"role": "user", "content": "12 times 9"}]
    assert "108." in list(brain.reply_events("desktop-hold", ask))
    assert list(brain.reply_events("voice", ask)) == []
    brain._HELD["at"] -= 10
    assert "108." in list(brain.reply_events("voice", ask))


def test_a_bare_shut_down_asks_for_the_whole_phrase():
    assert "shut down the computer" in suit_up.handle("Oh John, shut down.")
    assert suit_up.handle("shut down the computer") is None


def test_speech_starts_at_the_first_pause():
    from ultron.ultron_desktop import _FIRST_PAUSE

    m = _FIRST_PAUSE.match("The sky is blue because air scatters light, and blue")
    assert m[1] == "The sky is blue because air scatters light,"
    assert _FIRST_PAUSE.match("Sir, the sky is") is None
    assert _FIRST_PAUSE.match("It costs about one thousand 1,200 pounds") is None
