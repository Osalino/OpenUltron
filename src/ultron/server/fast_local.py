"""Reomo edition: make a model running on this PC answer quickly.

Three things made a local model slow:
1. It was dropped from memory after five minutes, and loading it again can take longer
   than the reply timeout. Giving up cancels the load, so the next try starts over.
2. Every question carried the full tool list (about 50 tools), even "why is the sky blue?".
3. Nothing loaded it until the first question.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

KEEP = os.environ.get("ULTRON_KEEP_ALIVE", "30m")
# A cold load on a busy laptop can take minutes: waiting beats starting over.
LOAD_TIMEOUT = 240
_lock = threading.Lock()
_last = 0.0


def is_local(url: str) -> bool:
    """True when the brain's address is the Ollama on this PC."""
    from ultron.server.ultron_brain import LOCAL_URL

    def norm(u: str) -> str:
        return u.replace("://localhost", "://127.0.0.1")

    return norm(url).startswith(norm(LOCAL_URL) + "/")


def brain_is_local() -> bool:
    from ultron.server import ultron_brain as b

    return is_local(b._endpoint(b.BRAIN_MODEL)[0])


def warm(wait: bool = False) -> None:
    """Load the local brain (or reset its timer) without holding anyone up."""

    def load() -> None:
        global _last
        from ultron.server import ultron_brain as b

        if not _lock.acquire(blocking=False):
            return  # already loading
        try:
            if time.monotonic() - _last < 30 and _last:
                return
            t = time.monotonic()
            payload = b._local_payload([], stream=False)
            httpx.post(
                f"{b.LOCAL_URL}/api/chat",
                json={
                    "model": payload["model"],
                    "messages": [],
                    "keep_alive": KEEP,
                    # the same size as real questions, or Ollama loads it twice
                    "options": {"num_ctx": payload["options"]["num_ctx"]},
                },
                timeout=httpx.Timeout(LOAD_TIMEOUT, connect=2.0),
            ).raise_for_status()
            _last = time.monotonic()
            logger.info("Local brain ready in %.1f s", _last - t)
        except httpx.HTTPError as exc:
            logger.warning("Couldn't warm the local brain: %s", type(exc).__name__)
        finally:
            _lock.release()

    if wait:
        load()
    else:
        threading.Thread(target=load, name="ultron-warm-brain", daemon=True).start()


# -- which questions need tools ----------------------------------------------------

# Each group: words that suggest it, and the tools it unlocks.
_GROUPS: list[tuple[re.Pattern[str], tuple[str, ...]]] = [
    (re.compile(p, re.I), tools)
    for p, tools in (
        (r"\b(e-?mails?|inbox|gmail)\b", ("check_email", "draft_email")),
        (r"\b(weather|temperature|forecast|rain\w*|humidity)\b", ("get_weather",)),
        (
            r"\b(news|latest|current\w*|today|tonight|tomorrow|now|price|cost|score|won"
            r"|look up|search|google|online|internet|web|who is|who's)\b",
            ("web_search", "open_website"),
        ),
        (
            r"\b(calendar|meetings?|appointments?|events?|schedule\w*|busy|free on)\b",
            ("calendar_events", "add_calendar_event"),
        ),
        (
            r"\b(remind\w*|alarm|timer)\b",
            ("set_reminder", "list_reminders", "cancel_reminder"),
        ),
        (
            r"\b(remember|forget|recall|did i (say|tell)|my name|about me)\b",
            ("remember", "forget", "recall"),
        ),
        (r"\b(brief|my day)\b", ("morning_brief",)),
        (
            r"\b(screen|looking at|seeing)\b",
            ("read_screen", "desktop_elements"),
        ),
        (
            r"\b(files?|folder|document|pdf|download\w*|photos?|clipboard|copied)\b",
            ("find_files", "open_file", "move_file", "read_clipboard"),
        ),
        (
            r"\b(volume|mute|unmute|play|pause|song|track|music|brightness)\b",
            ("media_control", "set_brightness", "open_website"),
        ),
        (
            r"\b(open|launch|start|close|quit|switch)\b",
            ("open_app", "open_website", "close_app"),
        ),
        (
            r"\b(click|tap|press|scroll|type|select|drag|tab|page|button|sort|like|follow"
            r"|go back|go to|next|previous|skip|minimi[sz]e|maximi[sz]e)\b",
            (
                "desktop_elements",
                "desktop_click",
                "desktop_point",
                "desktop_scroll",
                "desktop_drag",
                "desktop_type",
                "desktop_keys",
                "open_website",
            ),
        ),
        (
            r"\b(pc|computer|laptop|battery|cpu|memory|ram|disk|storage|slow|temp files"
            r"|startup|apps?|usage|lock|shut ?down|restart|sleep)\b",
            (
                "system_status",
                "app_usage",
                "clean_temp_files",
                "startup_apps",
                "set_startup_app",
                "lock_pc",
                "power",
            ),
        ),
    )
]
# Names of features the groups above leave to the full list.
_RARE = re.compile(
    r"\b(bug ?bounty|recon|scope|findings?|yourself|your own|sentinel|humanoid|hologram"
    r"|devtools|browser)\b",
    re.I,
)
# "it", "that one", "do it again": the earlier turns say what is meant.
_POINTS_BACK = re.compile(
    r"\b(it|that|this|them|those|again|same|first one|second one)\b", re.I
)


def wanted_tools(said: str, recent: str = "") -> set[str] | None:
    """Tools worth sending for this request: a set (empty = plain chat), or None for all."""
    text = f"{recent} {said}" if _POINTS_BACK.search(said) else said
    if _RARE.search(text):
        return None
    found: set[str] = set()
    for pattern, tools in _GROUPS:
        if pattern.search(text):
            found.update(tools)
    return found


def pick_tools(
    tools: list[dict[str, Any]], messages: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The tools for the user's last message, from what is switched on."""
    users = [
        m["content"]
        for m in messages
        if m.get("role") == "user" and isinstance(m.get("content"), str)
    ]
    if not users:
        return tools
    # The weather or the search results are already in the chat: just say them.
    if any(
        m.get("role") == "system"
        and str(m.get("content")).startswith("Live data fetched just now")
        and "page open in the user's" not in str(m.get("content"))
        for m in messages
    ):
        return []
    want = wanted_tools(users[-1], " ".join(users[-3:-1]))
    if want is None:
        return tools
    return [t for t in tools if t["function"]["name"] in want]


# How the two long system notes in reply_events start; a plain question needs neither.
_TOOL_NOTES = ("The user's request now:",)


def plain_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The chat without the tool instructions, which a small model reads slowly and
    then tries to follow. What the user asked to be remembered stays."""
    from ultron.server.ultron_brain import _guard_prompt

    guard, out = _guard_prompt(), []
    for m in messages:
        text = m.get("content") or ""
        if m.get("role") == "system" and isinstance(text, str):
            if text.startswith(_TOOL_NOTES):
                continue
            if text.startswith(guard):
                rest = text[len(guard) :].strip()
                m = {
                    "role": "system",
                    "content": (
                        "Answer straight away from what you know, out loud, in one or "
                        "two short, factual sentences. You know science, history, "
                        "people, places and jokes: never say you lack a knowledge base. "
                        "No tool is available for this one, so never claim you did "
                        "something on the PC. " + rest
                    ),
                }
        out.append(m)
    return out
