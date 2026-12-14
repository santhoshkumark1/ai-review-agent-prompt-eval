"""Extract and normalize values (numbers with units, money, percentages, dates) from a sentence.

Two values are *the same value* when their normalized form matches ("24 hours" == "1 day", "$1,500" ==
"1500 USD", "2027-03-03" == "March 3, 2027"). Same value with a different spelling is a formatting
difference; a different normalized value is an inconsistent value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})

_MONTH_RX = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE_PATTERNS = [
    ("iso", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")),
    ("us", re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")),
    ("mdy", re.compile(rf"\b({_MONTH_RX})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.I)),
    ("dmy", re.compile(rf"\b(\d{{1,2}})\s+({_MONTH_RX})\s+(\d{{4}})\b", re.I)),
]
MONEY = re.compile(r"(?<![\w.])(?:\$\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:usd|dollars)\b)", re.I)
NUMBER = re.compile(r"(?<![\w\-.$/])(\d[\d,]*(?:\.\d+)?)(?:\s?(%|[a-zA-Z]+))?")

SECONDS = {"millisecond": 0.001, "second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}
UNIT_ALIASES = {
    "ms": "millisecond", "msec": "millisecond", "milliseconds": "millisecond",
    "s": "second", "sec": "second", "secs": "second", "seconds": "second",
    "min": "minute", "mins": "minute", "minutes": "minute",
    "h": "hour", "hr": "hour", "hrs": "hour", "hours": "hour",
    "days": "day", "weeks": "week", "wk": "week", "wks": "week",
    "months": "month", "years": "year", "yrs": "year",
    "%": "percent", "pct": "percent",
    "gb": "gb", "mb": "mb", "tb": "tb", "kb": "kb",
}
DATA = {"kb": 1, "mb": 1024, "gb": 1024**2, "tb": 1024**3}


@dataclass(frozen=True)
class Value:
    surface: str  # exactly as written
    kind: str  # duration | money | percent | date | data | count:<unit>
    amount: float | str  # normalized amount (seconds, dollars, ISO date ...)
    start: int

    @property
    def key(self) -> tuple[str, float | str]:
        return (self.kind, self.amount)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _date(kind: str, m: re.Match) -> str | None:
    try:
        if kind == "iso":
            d = date(int(m[1]), int(m[2]), int(m[3]))
        elif kind == "us":
            d = date(int(m[3]), int(m[1]), int(m[2]))
        elif kind == "mdy":
            d = date(int(m[3]), MONTHS[m[1].lower().rstrip(".")[:3]], int(m[2]))
        else:
            d = date(int(m[3]), MONTHS[m[2].lower().rstrip(".")[:3]], int(m[1]))
    except (ValueError, KeyError):
        return None
    return d.isoformat()


def extract_values(text: str) -> list[Value]:
    values: list[Value] = []
    taken: list[tuple[int, int]] = []

    def free(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in taken)

    for kind, rx in DATE_PATTERNS:
        for m in rx.finditer(text):
            iso = _date(kind, m)
            if iso and free(m.start(), m.end()):
                values.append(Value(m.group(0), "date", iso, m.start()))
                taken.append((m.start(), m.end()))
    for m in MONEY.finditer(text):
        if free(m.start(), m.end()):
            values.append(Value(m.group(0), "money", _num(m.group(1) or m.group(2)), m.start()))
            taken.append((m.start(), m.end()))
    for m in NUMBER.finditer(text):
        if not free(m.start(), m.end()):
            continue
        amount, unit_word = _num(m.group(1)), (m.group(2) or "")
        unit = UNIT_ALIASES.get(unit_word.lower(), unit_word.lower().rstrip("s") if len(unit_word) > 3 else unit_word.lower())
        if unit in SECONDS:
            values.append(Value(m.group(0), "duration", amount * SECONDS[unit], m.start()))
        elif unit == "percent":
            values.append(Value(m.group(0), "percent", amount, m.start()))
        elif unit in DATA:
            values.append(Value(m.group(0), "data", amount * DATA[unit], m.start()))
        else:
            # A plain count; keep its unit word so "12 characters" and "12 users" are not compared.
            surface = m.group(0) if unit else m.group(1)
            values.append(Value(surface, f"count:{unit}", amount, m.start()))
        taken.append((m.start(), m.end()))
    return sorted(values, key=lambda v: v.start)


@dataclass
class ValueDiff:
    kind: str  # "mismatch" or "format"
    source: Value
    generated: Value


def compare_values(source_text: str, generated_text: str) -> list[ValueDiff]:
    """Pair source values with generated values and report mismatches and spelling-only differences."""
    src, gen = extract_values(source_text), extract_values(generated_text)
    diffs: list[ValueDiff] = []
    unmatched_src, unmatched_gen = [], list(gen)
    for s in src:
        same = next((g for g in unmatched_gen if g.key == s.key), None)
        if same is None:
            unmatched_src.append(s)
            continue
        unmatched_gen.remove(same)
        if same.surface.strip() != s.surface.strip():
            diffs.append(ValueDiff("format", s, same))
    # Remaining values of the same kind, paired in order of appearance, disagree.
    for s in unmatched_src:
        g = next((g for g in unmatched_gen if g.kind == s.kind), None)
        if g is not None:
            unmatched_gen.remove(g)
            diffs.append(ValueDiff("mismatch", s, g))
    return diffs
