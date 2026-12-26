"""SiteVoice core: structured quantity-takeoff interview over a phone call.

Deterministic on purpose. A number cannot enter the takeoff draft until the
caller confirms the digit-by-digit readback. Guessed numbers stay flagged.
No LLM is required for the checklist; speech-to-text and text-to-speech are
handled by Twilio ConversationRelay.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DIGITS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "oh": "0",
}
DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six",
               "seven", "eight", "nine"]
YES = ("yes", "correct", "right", "confirm", "ok", "okay", "exactly")
NO = ("no", "wrong", "incorrect", "not correct")
DONE = ("done", "finish", "that's all", "that is all", "no more")


def parse_number(text: str) -> float | None:
    """Parse '4.2', 'four point two', 'four metres twenty' style input."""
    t = text.lower().strip()
    m = re.search(r"\d+(?:[.,]\d+)?", t)
    if m:
        return float(m.group(0).replace(",", "."))
    # spoken digits: "four point two five" -> 4.25 ; "one two" -> 12
    tokens = re.findall(r"[a-z]+", t)
    if not tokens or not any(tok in DIGITS for tok in tokens):
        return None
    whole, frac, seen_point = "", "", False
    for tok in tokens:
        if tok == "point":
            seen_point = True
        elif tok in DIGITS:
            if seen_point:
                frac += DIGITS[tok]
            else:
                whole += DIGITS[tok]
        elif whole or frac:
            break
    if not whole and not frac:
        return None
    return float((whole or "0") + ("." + frac if frac else ""))


def readback(value: float, unit: str) -> str:
    """Digit-by-digit readback so 4.2 can never be heard as 42."""
    s = ("%.4f" % value).rstrip("0").rstrip(".")
    spoken = " point ".join(
        " ".join(DIGIT_WORDS[int(c)] for c in part) for part in s.split("."))
    return f"{spoken} {unit}"


@dataclass
class Item:
    element: str
    length: float | None = None
    width: float | None = None
    height: float | None = None
    count: float = 1
    unit: str = "metres"
    source: str = ""
    guessed: bool = False
    confirmed: bool = False

    @property
    def quantity(self) -> float | None:
        dims = [d for d in (self.length, self.width, self.height)
                if d is not None]
        if not dims:
            return None
        q = self.count
        for d in dims:
            q *= d
        return round(q, 4)

    @property
    def quantity_unit(self) -> str:
        n = sum(d is not None for d in
                (self.length, self.width, self.height))
        return {1: "m", 2: "m2", 3: "m3"}.get(n, "")


# (field, question) in interview order. Source and guessed flag are asked
# for every item: every figure in the draft carries where it came from.
QUESTIONS = [
    ("element", "What element are you measuring? For example, a wall, "
                "a slab, or a footing."),
    ("length", "What is the length, in metres? Say each digit, "
               "for example four point two."),
    ("width", "What is the width, in metres? Say none if there is no width."),
    ("height", "What is the height, in metres? Say none if there is no height."),
    ("count", "How many identical pieces? Say one if there is just one."),
    ("source", "Where does this number come from? A drawing sheet, "
               "a tape measure on site, or your own estimate?"),
]
NUMERIC = {"length", "width", "height", "count"}


@dataclass
class Session:
    items: list[Item] = field(default_factory=list)
    current: Item | None = None
    step: int = 0
    pending: tuple[str, float] | None = None  # awaiting readback confirmation

    def greeting(self) -> str:
        return ("SiteVoice. I take quantity notes hands free. "
                + QUESTIONS[0][1])

    def _ask(self) -> str:
        return QUESTIONS[self.step][1]

    def handle(self, text: str) -> str:
        t = text.lower().strip()
        if self.current is None:
            if any(d in t for d in DONE) and self.items:
                return self.summary()
            self.current = Item(element="")
            self.step = 0
        if self.pending is not None:
            return self._confirm(t)
        field_name = QUESTIONS[self.step][0]
        if field_name in NUMERIC:
            if "none" in t or "no width" in t or "no height" in t:
                return self._advance()
            value = parse_number(t)
            if value is None:
                return ("I did not catch a number. " + self._ask())
            unit = "pieces" if field_name == "count" else "metres"
            self.pending = (field_name, value)
            return (f"You said {field_name} {readback(value, unit)}. "
                    "Is that correct?")
        if field_name == "element":
            self.current.element = text.strip()
            return self._advance()
        if field_name == "source":
            self.current.source = text.strip()
            self.current.guessed = any(
                w in t for w in ("estimate", "guess", "rough", "about"))
            self.current.confirmed = True
            self.items.append(self.current)
            self.current = None
            return ("Saved. Say the next element, or say done to hear "
                    "the takeoff draft.")
        return self._ask()

    def _confirm(self, t: str) -> str:
        field_name, value = self.pending
        if any(t.startswith(n) or f" {n}" in t for n in NO):
            self.pending = None
            return "No problem. " + QUESTIONS[self.step][1]
        if any(y in t for y in YES):
            setattr(self.current, field_name, value)
            self.pending = None
            return self._advance()
        unit = "pieces" if field_name == "count" else "metres"
        return (f"Please say yes or no. {field_name} "
                f"{readback(value, unit)}. Correct?")

    def _advance(self) -> str:
        self.step += 1
        if self.step >= len(QUESTIONS):
            self.step = len(QUESTIONS) - 1
        return self._ask()

    def summary(self) -> str:
        lines = ["Takeoff draft."]
        for i, it in enumerate(self.items, 1):
            flag = " GUESSED, not measured." if it.guessed else ""
            lines.append(
                f"Item {i}: {it.element}, quantity {it.quantity} "
                f"{it.quantity_unit}, source: {it.source}.{flag}")
        lines.append("Every number was read back and confirmed. Goodbye.")
        return " ".join(lines)

    def draft_markdown(self) -> str:
        rows = ["| # | Element | L (m) | W (m) | H (m) | Count | "
                "Quantity | Source | Guessed? |",
                "|---|---------|-------|-------|-------|-------|"
                "----------|--------|----------|"]
        for i, it in enumerate(self.items, 1):
            rows.append(
                f"| {i} | {it.element} | {it.length or ''} | "
                f"{it.width or ''} | {it.height or ''} | {it.count} | "
                f"{it.quantity} {it.quantity_unit} | {it.source} | "
                f"{'YES - not measured' if it.guessed else 'no'} |")
        return "\n".join(rows)
