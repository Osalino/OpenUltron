"""Reomo edition: hold a key, speak, let go.

Letting go of the key says "I'm done", so there is no wake word to check and no silence
to wait for. Windows only. It only reads whether the chosen keys are down right now: it
installs no keyboard hook and never sees what you type.

Keys: "hold_keys" in ~/.openjarvis/desktop.json, for example "ctrl+space" (the default),
"ctrl+alt" or "f9". "" switches it off.
"""

from __future__ import annotations

import sys

DEFAULT = "ctrl+space"
_VK = {
    "ctrl": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "space": 0x20,
    "capslock": 0x14,
    "insert": 0x2D,
    "pause": 0x13,
    **{f"f{n}": 0x6F + n for n in range(1, 25)},
}


def parse(keys: str) -> tuple[int, ...]:
    """ "ctrl+space" -> key codes; () when empty or a name isn't known."""
    names = [k.strip().lower() for k in (keys or "").split("+") if k.strip()]
    if any(n not in _VK for n in names):
        return ()
    return tuple(_VK[n] for n in names)


def held(codes: tuple[int, ...]) -> bool:
    if not codes or sys.platform != "win32":
        return False
    import ctypes

    down = ctypes.windll.user32.GetAsyncKeyState
    return all(down(c) & 0x8000 for c in codes)
