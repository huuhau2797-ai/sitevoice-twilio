import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from sitevoice import Session, parse_number, readback


def test_parse_number():
    assert parse_number("4.2") == 4.2
    assert parse_number("four point two") == 4.2
    assert parse_number("one two") == 12
    assert parse_number("no idea") is None


def test_readback_digit_by_digit():
    assert readback(4.2, "metres") == "four point two metres"
    assert readback(42, "metres") == "four two metres"


def run(script):
    s = Session()
    out = [s.greeting()]
    for line in script:
        out.append(s.handle(line))
    return s, out


def test_full_item_confirmed_and_sourced():
    s, out = run([
        "ground floor wall", "four point two", "yes",
        "none", "two point seven", "yes", "one", "yes",
        "tape measure on site", "done",
    ])
    assert len(s.items) == 1
    item = s.items[0]
    assert item.quantity == 11.34 and item.quantity_unit == "m2"
    assert item.guessed is False
    assert "11.34" in out[-1]


def test_unconfirmed_number_never_enters():
    s, _ = run(["slab", "nine point nine", "no", "three", "yes"])
    assert s.current.length == 3


def test_guessed_flagged():
    s, out = run([
        "footing", "one point two", "yes", "one point two", "yes",
        "none", "two", "yes", "my own rough estimate", "done",
    ])
    assert s.items[0].guessed is True
    assert "GUESSED" in out[-1]
    assert "YES - not measured" in s.draft_markdown()
