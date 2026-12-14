"""Turn both documents into comparable items.

Source requirement line:      REQ-01 | Category | Statement
Generated markdown item line: - **REQ-01** (Category): Statement
Generated JSON:               {"items": [{"id": "REQ-01", "category": "...", "statement": "..."}]}

Parsing is deliberately forgiving (a mangled ID such as "req 3" still parses) so the reviewer can report a
formatting problem instead of a missing requirement. Strict format checks live in `format_issues`.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

SOURCE_LINE = re.compile(r"^\s*(?P<id>REQ-\d{2})\s*\|\s*(?P<cat>[^|]+?)\s*\|\s*(?P<stmt>.+?)\s*$")
STRICT_MD_ITEM = re.compile(r"^- \*\*REQ-\d{2}\*\* \([^()]+\): \S.*$")
STRICT_ID = re.compile(r"^REQ-\d{2}$")
LOOSE_ID = re.compile(r"(?i)\b(?:REQ|R)[\s\-_]?0*(\d{1,3})\b")
ITEM_PREFIX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
JSON_KEYS = {"id", "category", "statement"}

MAX_DOC_CHARS = 50_000


class ParseError(ValueError):
    """Raised when an input cannot be parsed at all (empty, too large, broken JSON)."""


@dataclass
class SourceItem:
    index: int
    req_id: str
    category: str
    statement: str
    raw: str


@dataclass
class SourceDoc:
    title: str
    rules: list[str]
    items: list[SourceItem]
    text: str

    def by_id(self) -> dict[str, SourceItem]:
        return {i.req_id: i for i in self.items}


@dataclass
class GeneratedItem:
    index: int  # position among items
    line_no: int | None  # line in the markdown document (None for JSON)
    raw: str  # the full line (markdown) or compact JSON of the object
    req_id: str | None  # normalized REQ-xx or None
    id_raw: str
    category: str
    statement: str
    format_issues: list[str] = field(default_factory=list)


@dataclass
class GeneratedDoc:
    fmt: str  # "markdown" or "json"
    items: list[GeneratedItem]
    prose: list[tuple[int, str]]  # (line_no, text) of non-item, non-heading lines (markdown only)
    text: str
    title: str = ""


def norm_id(text: str | None) -> str | None:
    if not text:
        return None
    m = LOOSE_ID.search(text)
    return f"REQ-{int(m.group(1)):02d}" if m else None


def _check_size(text: str, name: str) -> None:
    if not text or not text.strip():
        raise ParseError(f"{name} is empty")
    if len(text) > MAX_DOC_CHARS:
        raise ParseError(f"{name} is longer than {MAX_DOC_CHARS} characters")


def parse_source(text: str) -> SourceDoc:
    _check_size(text, "source document")
    title, rules, items, section = "", [], [], ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            title = s[2:].strip()
        elif s.startswith("## "):
            section = s[3:].strip().lower()
        elif section.startswith("output rules") and s.startswith("- "):
            rules.append(s[2:].strip())
        else:
            m = SOURCE_LINE.match(line)
            if m:
                items.append(SourceItem(len(items), m["id"].upper(), m["cat"].strip(), m["stmt"].strip(), line.strip()))
    if not items:
        raise ParseError("source document has no requirement lines (expected 'REQ-01 | Category | Statement')")
    return SourceDoc(title=title, rules=rules, items=items, text=text)


def detect_format(text: str) -> str:
    return "json" if text.lstrip().startswith(("{", "[")) else "markdown"


def _parse_md_item(body: str) -> tuple[str, str, str]:
    """Return (id_raw, category, statement) from the text after the bullet marker."""
    head, sep, statement = body.partition(":")
    if not sep:  # no colon, e.g. "**REQ-02** [Scheduling] Statement": peel the ID and category off the front
        m = re.match(r"^\s*(\**\s*(?:REQ|R)[\s\-_]?\d{1,3}\s*\**)?\s*([(\[][^()\[\]]+[)\]])?\s*(.*)$", body, re.I)
        head, statement = (m.group(1) or "") + (m.group(2) or ""), m.group(3)
    id_match = LOOSE_ID.search(head) or LOOSE_ID.search(body[:20])
    id_raw = id_match.group(0) if id_match else ""
    cat_match = re.search(r"[(\[]([^()\[\]]+)[)\]]", head)
    category = cat_match.group(1).strip() if cat_match else ""
    return id_raw, category, statement.strip()


def parse_generated(text: str) -> GeneratedDoc:
    _check_size(text, "generated document")
    return _parse_json(text) if detect_format(text) == "json" else _parse_markdown(text)


def _parse_markdown(text: str) -> GeneratedDoc:
    items, prose, title = [], [], ""
    for n, line in enumerate(text.splitlines()):
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            title = title or s.lstrip("#").strip()
            continue
        if ITEM_PREFIX.match(line):
            body = ITEM_PREFIX.sub("", line, count=1).strip()
            id_raw, cat, stmt = _parse_md_item(body)
            issues = []
            if not STRICT_MD_ITEM.match(s):
                issues.append("line does not match '- **REQ-XX** (Category): Statement'")
            if id_raw and not STRICT_ID.match(id_raw.replace("*", "")):
                issues.append(f"ID '{id_raw}' should be written as REQ-XX")
            items.append(GeneratedItem(len(items), n, s, norm_id(id_raw), id_raw, cat, stmt, issues))
        else:
            prose.append((n, s))
    return GeneratedDoc("markdown", items, prose, text, title)


def _parse_json(text: str) -> GeneratedDoc:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ParseError(f"generated JSON is not valid: {e.msg} (line {e.lineno})") from e
    raw_items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        raise ParseError("generated JSON must be an object with an 'items' list")
    items = []
    for obj in raw_items:
        if not isinstance(obj, dict):
            raise ParseError("every entry in 'items' must be an object")
        id_raw = str(obj.get("id", ""))
        cat = str(obj.get("category", ""))
        stmt = str(obj.get("statement", obj.get("description", obj.get("text", ""))))
        issues = []
        keys = set(obj)
        if keys != JSON_KEYS:
            issues.append(f"keys should be exactly {sorted(JSON_KEYS)}, got {sorted(keys)}")
        if id_raw and not STRICT_ID.match(id_raw):
            issues.append(f"ID '{id_raw}' should be written as REQ-XX")
        raw = json.dumps(obj, ensure_ascii=False)
        items.append(GeneratedItem(len(items), None, raw, norm_id(id_raw), id_raw, cat, stmt, issues))
    title = str(data.get("title", "")) if isinstance(data, dict) else ""
    return GeneratedDoc("json", items, [], text, title)


def render_md_item(req_id: str, category: str, statement: str) -> str:
    return f"- **{req_id}** ({category}): {statement}"


def render_json_item(req_id: str, category: str, statement: str) -> str:
    return json.dumps({"id": req_id, "category": category, "statement": statement}, ensure_ascii=False)


# ---------- text helpers shared by the reviewers and the grounding check ----------

_WS = re.compile(r"\s+")
_WORD = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")
STOPWORDS = set(
    "a an the and or of to in on for with by at be is are must should shall will can may from as that this it its "
    "each every all any per into than then when where which who within before after during over under not no".split()
)


def squash(text: str) -> str:
    """Lowercase and collapse whitespace; also unescape JSON quotes so evidence quoted from JSON still matches."""
    return _WS.sub(" ", text.replace('\\"', '"')).strip().lower()


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in STOPWORDS and len(w) > 1}


def similarity(a: str, b: str) -> float:
    """Token overlap (Dice coefficient) on content words: cheap, explainable, good enough for matching."""
    wa, wb = content_words(a), content_words(b)
    if not wa or not wb:
        return 0.0
    return 2 * len(wa & wb) / (len(wa) + len(wb))
