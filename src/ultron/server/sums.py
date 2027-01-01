"""Reomo edition: spoken sums, worked out exactly. A small model gets "12 times 9" wrong
now and then, and this takes no time at all."""

from __future__ import annotations

import re
from decimal import Decimal, DivisionByZero, InvalidOperation

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORDS = {w: n for n, w in enumerate(_ONES)} | {
    w: 20 + 10 * n for n, w in enumerate(_TENS)
}
_WORD = "|".join(_WORDS)
_NUM = (
    r"(?:\d[\d,]{0,14}(?:\.\d{1,6})?"
    rf"|(?:{_WORD})(?:[ -](?:{_WORD}))?|a hundred|one hundred)"
)
_OPS = {
    "plus": "+", "add": "+", "and": "+", "+": "+",
    "minus": "-", "take away": "-", "-": "-",
    "times": "*", "multiplied by": "*", "x": "*", "*": "*", "×": "*",
    "divided by": "/", "over": "/", "/": "/", "÷": "/",
    "percent of": "%", "% of": "%",
}  # fmt: skip
_OP = "|".join(re.escape(o) for o in sorted(_OPS, key=len, reverse=True) if o != "and")
_SUM = re.compile(
    rf"(?:(?:so |and )?(?:what(?:'s| is)|calculate|work out|how much is) )?"
    rf"(?P<a>{_NUM}) ?(?P<op>{_OP}) ?(?P<b>{_NUM})(?: equals?)?",
    re.I,
)


def _number(text: str) -> Decimal | None:
    text = text.lower().replace(",", "")
    if text.endswith("hundred"):
        return Decimal(100)
    if text[0].isdigit():
        return Decimal(text)
    parts = [_WORDS[w] for w in re.split(r"[ -]", text)]
    if len(parts) == 1:
        return Decimal(parts[0])
    if parts[0] >= 20 and 0 < parts[1] < 10:  # "twenty five"
        return Decimal(parts[0] + parts[1])
    return None  # "five twenty": a time or a code, not a number


def answer(said: str) -> str | None:
    """ "What's 12 times 9?" -> "108."; None when it isn't one plain sum."""
    m = _SUM.fullmatch(said.strip().strip("?!. ").strip())
    if not m:
        return None
    if m["op"] in "/-" and f" {m['op']} " not in said:
        return None  # "9/11", "7-11": a date or a name
    a, b, op = _number(m["a"]), _number(m["b"]), _OPS[m["op"].lower()]
    if a is None or b is None:
        return None
    try:
        out = {
            "+": lambda: a + b,
            "-": lambda: a - b,
            "*": lambda: a * b,
            "/": lambda: a / b,
            "%": lambda: a * b / 100,
        }[op]()
    except (DivisionByZero, InvalidOperation):
        return "You can't divide by zero, sir."
    exact = out == round(out, 4)
    text = f"{round(out, 4):,f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return f"{'' if exact else 'About '}{text}."
