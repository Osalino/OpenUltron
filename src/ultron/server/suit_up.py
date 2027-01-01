"""Reomo edition: "Suit up". One phrase starts a whole setup on the PC.

"Ultron, suit up" plays your music, opens your apps side by side and tells you about your
day. "Shut it down" closes what it opened. Game time, study mode and work mode work the
same way. Edit ~/.openjarvis/modes.json to change them or add your own; it is written with
the defaults the first time, and read again every time, so no restart is needed.

Only what is in that file is opened: app names from the Start menu, and http(s) links.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from ultron.core.paths import get_config_dir

logger = logging.getLogger(__name__)

_FILE = get_config_dir() / "modes.json"
DEFAULTS: dict[str, Any] = {
    "suit up": {
        "say": "Suiting up.",
        "music": "",
        "apps": ["edge", "notepad"],
        "links": [],
        "brief": True,
    },
    "work mode": {
        "say": "Work mode. Let's get it done.",
        "music": "",
        "apps": ["edge", "file explorer"],
        "links": ["https://calendar.google.com"],
        "brief": True,
    },
    "study mode": {
        "say": "Study mode. Phone away.",
        "music": "",
        "apps": ["edge", "notepad"],
        "links": [],
        "brief": False,
    },
    "game time": {
        "say": "Game time. Have fun.",
        "music": "",
        "apps": ["steam", "discord"],
        "links": [],
        "brief": False,
    },
}
MAX_ITEMS = 6
_LEAD = re.compile(
    r"^(please |let'?s |time to |start |activate |switch to |go )+", re.I
)
_OFF = re.compile(
    r"(shut (it|everything) down|suit down|power down the suit|stand down"
    r"|(end|stop|exit|leave) (the )?(mode|suit|(suit up|work|study|game)( mode| time)?))",
    re.I,
)
_NOT_A_NAME = set(
    "did does do dont don't didn't should can could would will what when why how who "
    "he she they i you we not never to a the".split()
)
_opened: dict[str, Any] = {"mode": "", "windows": []}


def modes() -> dict[str, Any]:
    try:
        found = json.loads(_FILE.read_text(encoding="utf-8"))
        return {
            str(k).lower().strip(): v for k, v in found.items() if isinstance(v, dict)
        }
    except FileNotFoundError:
        _FILE.parent.mkdir(parents=True, exist_ok=True)
        _FILE.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
        return dict(DEFAULTS)
    except (OSError, ValueError, AttributeError) as exc:
        logger.warning("modes.json can't be read (%s); using the defaults", exc)
        return dict(DEFAULTS)


def match(said: str) -> str | None:
    """The mode this sentence asks for, "off", or None. The whole sentence must be it:
    "what does suit up mean" is a question."""
    text = re.sub(r"[^\w\s']", "", said).strip().lower()
    text = re.sub(r"\s+(please|now|ultron|sir)$", "", text)
    if _OFF.fullmatch(text):
        return "off"
    # The wake word is often misheard ("Ultraman shot it down"), so a word or two before
    # the phrase is fine. Checked here so it can't be taken for "shut down the PC".
    if re.fullmatch(r"(\w+ ){0,2}(shut|shot|shirt|shop) (it|everything) down", text):
        return "off"
    if _opened["windows"] and re.fullmatch(r"(\w+ ){0,2}(shut down|stand down)", text):
        return "off"
    names = modes()
    for candidate in (text, _LEAD.sub("", text)):
        if candidate in names:
            return candidate
        if (
            (m := re.fullmatch(r"(\w+) (?:\w+ )?(suit up)", candidate))
            and m[2] in names
            and m[1] not in _NOT_A_NAME
        ):
            return m[2]
        # "suit up" is often heard as "suit-up", "suited up" or "soot up"
        if re.fullmatch(r"(suit|suited|soot|suits|sued)\s?up", candidate):
            return "suit up" if "suit up" in names else None
    return None


def _links(mode: dict[str, Any]) -> list[str]:
    urls = [mode.get("music") or "", *(mode.get("links") or [])]
    return [
        u
        for u in map(str, urls)
        if urlparse(u).scheme in ("http", "https") and urlparse(u).hostname
    ][:MAX_ITEMS]


def _windows() -> dict[int, str]:
    """Visible top-level windows with a title: {handle: title}."""
    import ctypes
    from ctypes import wintypes

    user32, out = ctypes.windll.user32, {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):  # noqa: ANN001, ANN202
        if user32.IsWindowVisible(hwnd) and (n := user32.GetWindowTextLengthW(hwnd)):
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            out[hwnd] = buf.value
        return True

    user32.EnumWindows(each, 0)
    return out


def layout(
    count: int, area: tuple[int, int, int, int]
) -> list[tuple[int, int, int, int]]:
    """Side by side up to three windows, then two rows. (x, y, width, height) each."""
    if count < 1:
        return []
    x, y, w, h = area
    rows = 1 if count <= 3 else 2
    per_row = -(-count // rows)
    spots = []
    for i in range(count):
        row, col = divmod(i, per_row)
        in_row = min(per_row, count - row * per_row)
        spots.append(
            (x + col * w // in_row, y + row * h // rows, w // in_row, h // rows)
        )
    return spots


def _arrange(handles: list[int]) -> None:
    import ctypes
    from ctypes import wintypes

    area = wintypes.RECT()
    user32 = ctypes.windll.user32
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)  # without the taskbar
    spots = layout(
        len(handles),
        (area.left, area.top, area.right - area.left, area.bottom - area.top),
    )
    for hwnd, (x, y, w, h) in zip(handles, spots):
        user32.ShowWindow(hwnd, 9)  # restore: a maximised window can't be placed
        user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0014)  # no focus or order change


def _open_all(name: str, mode: dict[str, Any]) -> None:
    from ultron.server import pc_control

    win = sys.platform == "win32"
    before = set(_windows()) if win else set()
    for url in _links(mode):
        try:
            pc_control.open_path(url)
        except Exception:
            logger.warning("Couldn't open a link of %s", name, exc_info=True)
    for app in [str(a) for a in mode.get("apps") or []][:MAX_ITEMS]:
        try:
            logger.info("%s: %s", name, pc_control.run("open_app", {"name": app}, ""))
        except Exception:
            logger.warning("Couldn't open %s", app, exc_info=True)
    if not win:
        return
    # New windows appear over a few seconds; place them once the count settles.
    new: list[int] = []
    steady = 0
    for _ in range(24):
        time.sleep(0.5)
        now = [h for h in _windows() if h not in before]
        steady = steady + 1 if now and len(now) == len(new) else 0
        new = now
        if steady >= 4:
            break
    _opened.update(mode=name, windows=new[:MAX_ITEMS])
    _arrange(new[:MAX_ITEMS])


def _brief() -> str:
    """The day in a sentence or two, straight from the calendar and reminders: no AI
    call, so it is instant and can't invent a meeting."""
    from ultron.server import assistant_tools

    now = datetime.now()
    hello = (
        "Good morning"
        if now.hour < 12
        else "Good afternoon"
        if now.hour < 18
        else "Good evening"
    )
    clock = now.strftime("%I:%M %p").lstrip("0")
    parts = [f"{hello}, sir. It's {clock} on {now:%A}."]
    try:
        events = assistant_tools.calendar_events("today")
        if events:
            first = events[0]
            count = len(events)
            parts.append(
                f"You have {count} thing{'s' if count != 1 else ''} on your calendar today, "
                f"starting with {first['title']}."
            )
        else:
            parts.append("Your calendar is clear today.")
    except Exception:  # no calendar connected
        pass
    return " ".join(parts)


def start(name: str) -> str:
    mode = modes().get(name) or {}
    threading.Thread(
        target=_open_all, args=(name, mode), name="ultron-suit-up", daemon=True
    ).start()
    from ultron.server import fast_local

    if fast_local.brain_is_local():
        fast_local.warm()
    said = str(mode.get("say") or f"{name.capitalize()}.")
    return f"{said} {_brief()}" if mode.get("brief") else said


def stop() -> str:
    """Ask the windows this opened to close, the way the X button does: an unsaved
    document still gets its "save?" question."""
    handles, _opened["windows"] = _opened["windows"], []
    _opened["mode"] = ""
    if not handles:
        return "Nothing to shut down, sir. I haven't opened anything."
    if sys.platform == "win32":
        import ctypes

        for hwnd in handles:
            if ctypes.windll.user32.IsWindow(hwnd):
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return "Shutting it down. Good work today, sir."


def handle(said: str) -> str | None:
    """The spoken reply when `said` starts or ends a mode, else None."""
    if not _opened["windows"] and re.fullmatch(
        r"(\w+ ){0,2}(shut|power) ?(down|off)",
        re.sub(r"[^\w\s]", "", said).lower().strip(),
    ):
        return "If you mean the PC, say: shut down the computer."
    found = match(said)
    if found is None:
        return None
    return stop() if found == "off" else start(found)
