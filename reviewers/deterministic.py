"""Deterministic reviewer: plain Python rules, no model calls.

It is the baseline every prompt version is compared against. Each rule is small and documented so a reviewer
can see exactly why a finding was raised.
"""
from __future__ import annotations

import re
import time

from reviewers.parsing import (
    GeneratedDoc,
    GeneratedItem,
    SourceDoc,
    content_words,
    parse_generated,
    parse_source,
    render_json_item,
    render_md_item,
    similarity,
)
from reviewers.values import compare_values
from schemas.findings import Correction, ErrorType, Finding, ReviewResult, UsageStats

ID_MATCH_MIN_SIM = 0.25  # an ID match whose text shares almost nothing with the source is not trusted
TEXT_MATCH_MIN_SIM = 0.55  # matching an item without a usable ID needs clear textual overlap
CLAIM_MIN_NEW_WORDS = 3  # a clause must add at least this many new content words to count as a claim
# Words that turn a description into a promise. Flagged only when the source does not use them.
CLAIM_MARKERS = re.compile(
    r"\b(guarantee[sd]?|guaranteeing|certified|certification|always|never|100%|zero|industry[- ]leading|fully compliant|"
    r"best[- ]in[- ]class|unlimited|instant(?:ly)?|eliminat\w+|completely|all regulations|award[- ]winning)\b",
    re.I,
)
CLAUSE_SPLIT = re.compile(r"(?<=[.;!])\s+|,\s+(?=(?:ensuring|guaranteeing|which|so that|making|and is|and are|backed by|"
                          r"meeting|exceeding|eliminating|with no|resulting)\b)", re.I)


# ---------------- matching ----------------

def match_items(src: SourceDoc, gen: GeneratedDoc) -> dict[int, int | None]:
    """Map each generated item index to a source item index (or None when nothing fits)."""
    by_id = src.by_id()
    result: dict[int, int | None] = {}
    for g in gen.items:
        s = by_id.get(g.req_id) if g.req_id else None
        if s is not None and similarity(s.statement, g.statement) >= ID_MATCH_MIN_SIM:
            result[g.index] = s.index
            continue
        best = max(src.items, key=lambda s: similarity(s.statement, g.statement))
        result[g.index] = best.index if similarity(best.statement, g.statement) >= TEXT_MATCH_MIN_SIM else None
    return result


def _lis_positions(seq: list[int]) -> set[int]:
    """Indices (into seq) of one longest strictly increasing subsequence. O(n^2) is fine for <100 items."""
    if not seq:
        return set()
    best_len, prev = [1] * len(seq), [-1] * len(seq)
    for i in range(len(seq)):
        for j in range(i):
            if seq[j] < seq[i] and best_len[j] + 1 > best_len[i]:
                best_len[i], prev[i] = best_len[j] + 1, j
    i = max(range(len(seq)), key=lambda k: (best_len[k], -k))
    keep = set()
    while i != -1:
        keep.add(i)
        i = prev[i]
    return keep


# ---------------- review ----------------

def _render(gen: GeneratedDoc, req_id: str, cat: str, stmt: str) -> str:
    return render_json_item(req_id, cat, stmt) if gen.fmt == "json" else render_md_item(req_id, cat, stmt)


def _unsupported_clauses(source_stmt: str, gen_stmt: str, source_doc_words: set[str]) -> list[tuple[str, str]]:
    """Return (text, how) pairs: how='clause' means the whole clause is an addition, 'marker' means one promise word is."""
    src_words = content_words(source_stmt)
    clauses = [c.strip(" ,;") for c in CLAUSE_SPLIT.split(gen_stmt) if content_words(c)]
    new_clauses, markers = [], []
    for clause in clauses:
        words = content_words(clause)
        new = words - src_words
        if len(new) >= CLAIM_MIN_NEW_WORDS and len(new) / len(words) >= 0.6 and not new <= source_doc_words:
            new_clauses.append((clause, "clause"))
            continue
        marker = CLAIM_MARKERS.search(clause)
        if marker and marker.group(0).lower() not in source_stmt.lower():
            markers.append((marker.group(0), "marker"))
    # If every clause is new, the item is a rewording rather than an addition; only trust the clause rule
    # when part of the item still matches the source.
    if len(new_clauses) == len(clauses):
        new_clauses = []
    return new_clauses + markers


def review(source_text: str, generated_text: str) -> ReviewResult:
    t0 = time.perf_counter()
    src, gen = parse_source(source_text), parse_generated(generated_text)
    findings = find_issues(src, gen)
    return ReviewResult(reviewer="deterministic", findings=findings, usage=UsageStats(latency_s=time.perf_counter() - t0))


def find_issues(src: SourceDoc, gen: GeneratedDoc) -> list[Finding]:
    matches = match_items(src, gen)
    findings: list[Finding] = []
    first_for_source: dict[int, GeneratedItem] = {}
    source_doc_words = content_words(" ".join(s.statement for s in src.items))

    for g in gen.items:
        s_idx = matches[g.index]
        if s_idx is None:
            findings.append(Finding(
                error_type=ErrorType.INVENTED_CONTENT, requirement_id=None, source_evidence="", generated_evidence=g.raw,
                confidence=0.8, explanation="No source requirement matches this item by ID or wording.",
                suggested_correction=Correction(action="delete", find=g.raw, rationale="Remove content that is not in the source."),
            ))
            continue
        s = src.items[s_idx]
        if s_idx in first_for_source:
            findings.append(Finding(
                error_type=ErrorType.DUPLICATE_INFORMATION, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence=g.raw,
                confidence=0.9, explanation=f"{s.req_id} already appears earlier in the generated document.",
                suggested_correction=Correction(action="delete", find=g.raw, rationale="Keep the first occurrence only."),
            ))
            continue
        first_for_source[s_idx] = g

        # category
        if g.category and g.category.strip().lower() != s.category.strip().lower():
            findings.append(Finding(
                error_type=ErrorType.INCORRECT_CATEGORIZATION, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence=g.raw,
                confidence=0.9, explanation=f"Source category is '{s.category}', generated says '{g.category}'.",
                suggested_correction=Correction(action="replace", find=g.category, replace_with=s.category),
            ))

        # values
        diffs = compare_values(s.statement, g.statement)
        for d in (d for d in diffs if d.kind == "mismatch"):
            findings.append(Finding(
                error_type=ErrorType.INCONSISTENT_VALUE, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence=g.raw,
                confidence=0.9, explanation=f"Source says '{d.source.surface}', generated says '{d.generated.surface}'.",
                suggested_correction=Correction(action="replace", find=d.generated.surface, replace_with=d.source.surface),
            ))

        # formatting: value spelling and line/ID format, combined into one finding per item
        fmt_diffs = [d for d in diffs if d.kind == "format"]
        if fmt_diffs or g.format_issues:
            if fmt_diffs and not g.format_issues and len(fmt_diffs) == 1:
                corr = Correction(action="replace", find=fmt_diffs[0].generated.surface, replace_with=fmt_diffs[0].source.surface)
            else:
                stmt = g.statement
                for d in fmt_diffs:
                    stmt = stmt.replace(d.generated.surface, d.source.surface)
                cat = g.category or s.category
                corr = Correction(action="replace", find=g.raw, replace_with=_render(gen, s.req_id, cat, stmt))
            reasons = g.format_issues + [f"'{d.generated.surface}' should be written '{d.source.surface}'" for d in fmt_diffs]
            findings.append(Finding(
                error_type=ErrorType.FORMATTING_DIFFERENCE, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence=g.raw,
                confidence=0.85, explanation="; ".join(reasons), suggested_correction=corr,
            ))

        # unsupported claims inside a matched item
        for text, how in _unsupported_clauses(s.statement, g.statement, source_doc_words):
            if how == "clause":
                corr = Correction(action="delete", find=text, rationale="Remove the unsupported addition.")
            else:
                corr = Correction(action="replace", find=text, replace_with="", rationale=f"Drop '{text}', which the source does not state.")
            findings.append(Finding(
                error_type=ErrorType.UNSUPPORTED_CLAIM, requirement_id=s.req_id, source_evidence=s.raw,
                generated_evidence=text if how == "clause" else g.raw,
                confidence=0.7 if how == "clause" else 0.6, explanation="This statement is not supported by the source requirement.",
                suggested_correction=corr,
            ))

    # unsupported claims in free text (summary or intro lines of the generated document)
    for _, line in gen.prose:
        words = content_words(line)
        new = words - source_doc_words
        marker = CLAIM_MARKERS.search(line)
        if words and ((marker and marker.group(0).lower() not in src.text.lower()) or (len(new) >= 4 and len(new) / len(words) >= 0.6)):
            findings.append(Finding(
                error_type=ErrorType.UNSUPPORTED_CLAIM, requirement_id=None, source_evidence=src.items[0].raw, generated_evidence=line,
                confidence=0.6, explanation="Free-text statement with no support in the source document.",
                suggested_correction=Correction(action="delete", find=line, rationale="Remove the unsupported statement."),
            ))

    # missing requirements
    for s in src.items:
        if s.index not in first_for_source:
            findings.append(Finding(
                error_type=ErrorType.MISSING_REQUIREMENT, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence="",
                confidence=0.95, explanation=f"{s.req_id} is not present in the generated document.",
                suggested_correction=Correction(action="insert", replace_with=_render(gen, s.req_id, s.category, s.statement)),
            ))

    # ordering: matched items (first occurrences) that are not part of the longest in-order run
    ordered = sorted(first_for_source.items(), key=lambda kv: kv[1].index)
    seq = [s_idx for s_idx, _ in ordered]
    keep = _lis_positions(seq)
    for pos, (s_idx, g) in enumerate(ordered):
        if pos not in keep:
            s = src.items[s_idx]
            findings.append(Finding(
                error_type=ErrorType.INCORRECT_ORDERING, requirement_id=s.req_id, source_evidence=s.raw, generated_evidence=g.raw,
                confidence=0.85, explanation=f"{s.req_id} is out of source order.",
                suggested_correction=Correction(action="move", find=g.raw, rationale="Move to its position in the source order."),
            ))
    return findings
