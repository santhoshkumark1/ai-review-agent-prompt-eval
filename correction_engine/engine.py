"""Correction engine: apply validated findings to the generated document as small, targeted edits.

Design rules
* Edit, never regenerate. Each correction touches one item (or one prose line). Everything not targeted by a
  correction is kept byte-for-byte, and the engine checks that before returning.
* Never copy the source over the generated document. Only a missing requirement may bring source text in,
  one item per finding. A result that equals the source document is refused.
* Ambiguous edits wait for a person. Deletions, low-confidence findings, whole-line rewrites and edits whose
  target cannot be pinned to one item are returned as `pending_approval` and applied only once approved.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal

from reviewers.parsing import ITEM_PREFIX, detect_format, norm_id, parse_source, squash
from schemas.findings import ErrorType, Finding

APPROVAL_CONFIDENCE = 0.7
Status = Literal["applied", "pending_approval", "rejected_by_user", "skipped"]


@dataclass
class Unit:
    """One editable piece of the generated document: a markdown line, or one JSON item."""

    kind: Literal["item", "prose", "other"]
    text: str  # markdown line, or compact JSON for an item
    original: str = ""
    deleted: bool = False

    @property
    def req_id(self) -> str | None:
        if self.kind != "item":
            return None
        if self.text.lstrip().startswith("{"):
            try:
                return norm_id(str(json.loads(self.text).get("id", "")))
            except json.JSONDecodeError:
                return None
        body = ITEM_PREFIX.sub("", self.text, count=1)
        return norm_id(body.partition(":")[0] or body[:20])


@dataclass
class CorrectionRecord:
    finding_index: int
    error_type: str
    requirement_id: str | None
    action: str
    status: Status
    reason: str
    before: str = ""
    after: str = ""
    needs_approval: bool = False


@dataclass
class CorrectionResult:
    corrected_text: str
    records: list[CorrectionRecord] = field(default_factory=list)

    @property
    def pending(self) -> list[CorrectionRecord]:
        return [r for r in self.records if r.status == "pending_approval"]

    @property
    def applied(self) -> list[CorrectionRecord]:
        return [r for r in self.records if r.status == "applied"]


class CorrectionError(RuntimeError):
    pass


# ---------------- document <-> units ----------------

def _to_units(text: str) -> tuple[str, list[Unit], dict]:
    fmt = detect_format(text)
    if fmt == "json":
        data = json.loads(text)
        items = data["items"] if isinstance(data, dict) else data
        units = [Unit("item", json.dumps(o, ensure_ascii=False)) for o in items]
        meta = {k: v for k, v in data.items() if k != "items"} if isinstance(data, dict) else {}
    else:
        units, meta = [], {}
        for line in text.splitlines():
            s = line.strip()
            kind = "other" if not s or s.startswith("#") else "item" if ITEM_PREFIX.match(line) else "prose"
            units.append(Unit(kind, line))
    for u in units:
        u.original = u.text
    return fmt, units, meta


def _from_units(fmt: str, units: list[Unit], meta: dict, trailing_newline: bool) -> str:
    live = [u for u in units if not u.deleted]
    if fmt == "json":
        return json.dumps({**meta, "items": [json.loads(u.text) for u in live]}, indent=2, ensure_ascii=False) + "\n"
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(u.text for u in live))
    return out + ("\n" if trailing_newline else "")


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    text = re.sub(r",\s*\.", ".", text)
    text = re.sub(r"([.;])\s*[.;]", r"\1", text)
    text = re.sub(r",\s*$", ".", text.rstrip())
    return text


def _replace_in_unit(u: Unit, find: str, new: str) -> bool:
    if u.text.lstrip().startswith("{"):
        obj = json.loads(u.text)
        if squash(find) == squash(u.text):  # whole-item rewrite (formatting)
            u.text = json.dumps(json.loads(new), ensure_ascii=False)
            return True
        changed = False
        for k, v in obj.items():
            if isinstance(v, str) and find in v:
                obj[k] = _tidy(v.replace(find, new, 1))
                changed = True
        if changed:
            u.text = json.dumps(obj, ensure_ascii=False)
            return True
        if find in u.text:  # e.g. a wrong key name: edit the JSON text itself, keep it only if it still parses
            candidate = u.text.replace(find, new, 1)
            try:
                u.text = json.dumps(json.loads(candidate), ensure_ascii=False)
            except json.JSONDecodeError:
                return False
            return True
        return False
    if find in u.text:
        u.text = _tidy(u.text.replace(find, new, 1)) if new == "" else u.text.replace(find, new, 1)
        return True
    return False


# ---------------- approval policy ----------------

def approval_reasons(f: Finding, n_targets: int) -> list[str]:
    reasons = []
    c = f.suggested_correction
    if c.action == "delete" or (c.action == "replace" and not c.replace_with):
        reasons.append("removes content")
    if f.confidence < APPROVAL_CONFIDENCE:
        reasons.append(f"confidence {f.confidence:.2f} < {APPROVAL_CONFIDENCE}")
    if n_targets > 1:
        reasons.append(f"text appears in {n_targets} places")
    if c.action == "replace" and c.find.strip().startswith(("-", "{")) and len(c.find) > 40:
        reasons.append("rewrites a whole line")
    return reasons


# ---------------- main entry ----------------

def _targets(units: list[Unit], f: Finding) -> list[int]:
    find = f.suggested_correction.find
    live = [i for i, u in enumerate(units) if not u.deleted]
    if find:
        hits = [i for i in live if find in units[i].text or squash(find) == squash(units[i].text)]
        if not hits and units and units[0].text.lstrip().startswith("{"):
            hits = [i for i in live if any(isinstance(v, str) and find in v for v in json.loads(units[i].text).values())]
        if len(hits) > 1 and f.requirement_id:
            by_req = [i for i in hits if units[i].req_id == f.requirement_id]
            if f.error_type == ErrorType.DUPLICATE_INFORMATION and len(by_req) > 1:
                return [by_req[-1]]  # delete the later copy
            if len(by_req) == 1:
                return by_req
        if hits or f.suggested_correction.action not in ("move", "delete") or not f.requirement_id:
            return hits
        # The line was already edited by an earlier correction (e.g. a value fix); fall back to its ID.
        by_req = [i for i in live if units[i].req_id == f.requirement_id]
        return by_req[-1:] if f.error_type == ErrorType.DUPLICATE_INFORMATION else by_req
    if f.requirement_id:
        return [i for i in live if units[i].req_id == f.requirement_id]
    return []


def _place_after(units: list[Unit], req_id: str, source_order: list[str], exclude: int | None = None) -> int:
    """Index to insert at so req_id lands after the closest earlier requirement already present."""
    pos = source_order.index(req_id)
    earlier = set(source_order[:pos])
    item_idx = [i for i, u in enumerate(units) if u.kind == "item" and not u.deleted and i != exclude]
    after = [i for i in item_idx if units[i].req_id in earlier]
    if after:
        return max(after) + 1
    return item_idx[0] if item_idx else len(units)


def apply_corrections(source_text: str, generated_text: str, findings: list[Finding],
                      decisions: dict[int, bool] | None = None) -> CorrectionResult:
    """Apply findings. `decisions` maps finding index -> True (approved) / False (rejected) for ambiguous ones."""
    decisions = decisions or {}
    src = parse_source(source_text)
    source_order = [s.req_id for s in src.items]
    fmt, units, meta = _to_units(generated_text)
    records: list[CorrectionRecord] = []

    # Edit in a fixed order so positions stay meaningful: in-place edits, deletions, insertions, then moves.
    # Whole-line format rewrites go first so later value/category fixes apply on top of the reformatted line.
    rank = {"replace": 0, "delete": 1, "insert": 2, "move": 3}

    def sort_key(i: int) -> tuple[int, int]:
        f = findings[i]
        first = f.error_type == ErrorType.FORMATTING_DIFFERENCE and squash(f.suggested_correction.find) == squash(f.generated_evidence)
        return (-1 if first else rank[f.suggested_correction.action], i)

    order = sorted(range(len(findings)), key=sort_key)
    for i in order:
        f = findings[i]
        c = f.suggested_correction
        rec = CorrectionRecord(i, f.error_type.value, f.requirement_id, c.action, "skipped", "")
        records.append(rec)

        if len(c.find) > 0.5 * len(generated_text) or len(c.replace_with) > 0.5 * max(len(generated_text), 1):
            rec.reason = "refused: correction is too broad (would rewrite most of the document)"
            continue
        targets = _targets(units, f) if c.action != "insert" else []
        if c.action != "insert" and not targets:
            rec.reason = "target text not found (may already be fixed by another correction)"
            continue

        reasons = approval_reasons(f, len(targets))
        rec.needs_approval = bool(reasons)
        if reasons and i not in decisions:
            rec.status, rec.reason = "pending_approval", "; ".join(reasons)
            continue
        if reasons and decisions.get(i) is False:
            rec.status, rec.reason = "rejected_by_user", "rejected by reviewer"
            continue
        t = targets[0] if targets else None

        if c.action == "replace":
            u = units[t]
            rec.before = u.text
            if not _replace_in_unit(u, c.find, c.replace_with):
                rec.reason = "replacement failed"
                continue
            rec.after = u.text
        elif c.action == "delete":
            u = units[t]
            rec.before = u.text
            whole = squash(c.find) == squash(u.text) or f.error_type in (ErrorType.INVENTED_CONTENT, ErrorType.DUPLICATE_INFORMATION) \
                or u.kind == "prose"
            if whole:
                u.deleted = True
            else:
                _replace_in_unit(u, c.find, "")
                rec.after = u.text
        elif c.action == "insert":
            req = f.requirement_id
            if req not in source_order or any(u.req_id == req and not u.deleted for u in units):
                rec.reason = "requirement already present or unknown"
                continue
            text = c.replace_with.strip()
            if fmt == "markdown" and not ITEM_PREFIX.match(text):
                rec.reason = "inserted text is not a list item"
                continue
            if fmt == "json":
                try:
                    json.loads(text)
                except json.JSONDecodeError:
                    rec.reason = "inserted text is not a JSON object"
                    continue
            new = Unit("item", text, original="")
            units.insert(_place_after(units, req, source_order), new)
            rec.after = text
        elif c.action == "move":
            u = units[t]
            req = u.req_id or f.requirement_id
            if req not in source_order:
                rec.reason = "cannot place item without a known requirement ID"
                continue
            moved = units.pop(t)
            units.insert(_place_after(units, req, source_order), moved)
            rec.before = rec.after = moved.text
        rec.status, rec.reason = "applied", rec.reason or "applied"

    corrected = _from_units(fmt, units, meta, generated_text.endswith("\n"))

    # Guards: untouched units must be unchanged, and the result must not simply be the source.
    touched = {r.before for r in records if r.status == "applied"}
    for u in units:
        if u.original and u.text != u.original and u.original not in touched:
            raise CorrectionError("an item that no correction targeted was changed")
    if squash(corrected) == squash(source_text):
        raise CorrectionError("refusing to return a copy of the source document")
    records.sort(key=lambda r: r.finding_index)
    return CorrectionResult(corrected_text=corrected, records=records)
