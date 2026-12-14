"""Scoring: match predicted findings to reference findings, and check corrections.

This module deliberately does not import the reviewers' parser. The fix checks use their own small regexes,
so a bug in the reviewer's parsing cannot also hide itself in the score.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from schemas.dataset import FixCheck, ReferenceFinding
from schemas.findings import Finding

_ID = re.compile(r"(?i)\b(?:REQ|R)[\s\-_]?0*(\d{1,3})\b")
_STRICT_MD = re.compile(r"^- \*\*(REQ-\d{2})\*\* \(([^()]+)\): \S")


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("*", "")).strip().lower()


def _overlaps(a: str, b: str) -> bool:
    a, b = _squash(a), _squash(b)
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    wa, wb = set(re.findall(r"[a-z0-9]+", a)), set(re.findall(r"[a-z0-9]+", b))
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def _has_token(text: str, value: str) -> bool:
    """True when `value` appears as a whole token ("5%" is not found inside "15%")."""
    return re.search(rf"(?<![\w.$]){re.escape(value)}(?![\w])", text) is not None


# ---------------- detection metrics ----------------

@dataclass
class CaseScore:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    matched: list[tuple[int, int]] = field(default_factory=list)  # (reference index, prediction index)
    false_positives: list[int] = field(default_factory=list)
    false_negatives: list[int] = field(default_factory=list)


def match_findings(preds: list[Finding], refs: list[ReferenceFinding]) -> CaseScore:
    score, used = CaseScore(), set()
    for ri, r in enumerate(refs):
        ok_ids = {r.requirement_id, *r.accept_ids} - {None}
        for pi, p in enumerate(preds):
            if pi in used or p.error_type != r.error_type:
                continue
            if ok_ids:
                hit = p.requirement_id in ok_ids
            else:
                evidence = " ".join([p.generated_evidence, p.suggested_correction.find])
                hit = _overlaps(evidence, r.generated_snippet or "")
            if hit:
                used.add(pi)
                score.matched.append((ri, pi))
                break
        else:
            score.false_negatives.append(ri)
    score.false_positives = [i for i in range(len(preds)) if i not in used]
    score.tp, score.fp, score.fn = len(score.matched), len(score.false_positives), len(score.false_negatives)
    return score


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


# ---------------- correction checks ----------------

@dataclass
class Item:
    req: str | None
    category: str
    text: str
    strict: bool


def read_items(doc: str) -> list[Item]:
    if doc.lstrip().startswith("{"):
        try:
            data = json.loads(doc)
        except json.JSONDecodeError:
            return []
        out = []
        for o in data.get("items", []):
            rid = str(o.get("id", ""))
            m = _ID.search(rid)
            strict = set(o) == {"id", "category", "statement"} and re.fullmatch(r"REQ-\d{2}", rid) is not None
            out.append(Item(f"REQ-{int(m.group(1)):02d}" if m else None, str(o.get("category", "")),
                            json.dumps(o, ensure_ascii=False), strict))
        return out
    out = []
    for line in doc.splitlines():
        s = line.strip()
        if not re.match(r"^(?:[-*+]|\d+[.)])\s+", s):
            continue
        head = s.split(":", 1)[0]
        m = _ID.search(head)
        cat = re.search(r"[(\[]([^()\[\]]+)[)\]]", head)
        out.append(Item(f"REQ-{int(m.group(1)):02d}" if m else None, cat.group(1).strip() if cat else "", s,
                        bool(_STRICT_MD.match(s))))
    return out


def check_fix(check: FixCheck, corrected: str, source_order: list[str]) -> bool:
    items = read_items(corrected)
    mine = [i for i in items if i.req == check.req]
    match check.type:
        case "present":
            return len(mine) >= 1
        case "absent_text":
            return _squash(check.text or "") not in _squash(corrected)
        case "id_count":
            return len(mine) == check.count
        case "item_contains":
            return any(check.text in i.text and (not check.absent or not _has_token(i.text, check.absent)) for i in mine)
        case "item_category":
            return any(i.category.strip().lower() == (check.category or "").lower() for i in mine)
        case "strict_format":
            return bool(mine) and all(i.strict for i in mine)
        case "in_order":
            seen, seq = set(), []
            for i in items:
                if i.req in source_order and i.req not in seen:
                    seen.add(i.req)
                    seq.append(source_order.index(i.req))
            return seq == sorted(seq)
    return False


def source_order(source_text: str) -> list[str]:
    return re.findall(r"^\s*(REQ-\d{2})\s*\|", source_text, re.M)
