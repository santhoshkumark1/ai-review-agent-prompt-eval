"""Check every finding against the real inputs before anyone sees it.

An LLM can invent an error ("REQ-07 is missing" when there is no REQ-07), quote text that is not in either
document, or propose a fix the source does not support. Each check below is a plain fact test on the parsed
documents. A finding that fails any check is moved to `rejected` with the reason, never shown as a finding.
"""
from __future__ import annotations

import re

from reviewers.deterministic import match_items
from reviewers.parsing import GeneratedDoc, SourceDoc, similarity, squash
from schemas.findings import ErrorType, Finding, RejectedFinding

_MD_NOISE = re.compile(r"[*`]")


def _norm(text: str) -> str:
    return squash(_MD_NOISE.sub("", text))


def _contains(doc: str, quote: str) -> bool:
    return bool(quote.strip()) and _norm(quote) in _norm(doc)


def check_finding(f: Finding, src: SourceDoc, gen: GeneratedDoc, matches: dict[int, int | None]) -> str | None:
    """Return a rejection reason, or None when the finding is grounded."""
    by_id = src.by_id()
    corr = f.suggested_correction
    # JSON items may be quoted in compact form ({"id": ...} on one line), so accept both layouts.
    gen_text = gen.text + "\n" + "\n".join(i.raw for i in gen.items) if gen.fmt == "json" else gen.text

    if f.source_evidence and not _contains(src.text, f.source_evidence):
        return "source_evidence is not a quote from the source document"
    if f.generated_evidence and not _contains(gen_text, f.generated_evidence):
        return "generated_evidence is not a quote from the generated document"
    if f.error_type != ErrorType.INVENTED_CONTENT:
        if f.requirement_id and f.requirement_id not in by_id:
            return f"requirement_id {f.requirement_id} does not exist in the source"
    if corr.action in ("replace", "delete", "move") and corr.find and not _contains(gen_text, corr.find):
        return "correction.find is not present in the generated document"

    matched_sources = [s for s in matches.values() if s is not None]
    req = by_id.get(f.requirement_id) if f.requirement_id else None

    match f.error_type:
        case ErrorType.MISSING_REQUIREMENT:
            if req is None:
                return "missing_requirement needs a valid requirement_id"
            if req.index in matched_sources:
                return f"{req.req_id} is present in the generated document"
            if similarity(corr.replace_with, req.statement) < 0.6:
                return "inserted text does not match the source requirement"
        case ErrorType.INVENTED_CONTENT:
            for g in gen.items:
                if _contains(g.raw, f.generated_evidence) or _contains(f.generated_evidence, g.statement):
                    if matches.get(g.index) is not None:
                        return "the quoted item matches a source requirement, so it is not invented"
        case ErrorType.DUPLICATE_INFORMATION:
            if req is None or matched_sources.count(req.index) < 2:
                return "the requirement does not appear more than once"
        case ErrorType.INCORRECT_ORDERING:
            seen, order = set(), []
            for g in gen.items:
                s = matches.get(g.index)
                if s is not None and s not in seen:
                    seen.add(s)
                    order.append(s)
            if order == sorted(order):
                return "generated items are already in source order"
        case ErrorType.INCONSISTENT_VALUE:
            if req is None:
                return "inconsistent_value needs a valid requirement_id"
            if not corr.replace_with or not _contains(req.statement, corr.replace_with):
                return "the corrected value does not appear in the source requirement"
            if _norm(corr.find) == _norm(corr.replace_with):
                return "correction does not change anything"
        case ErrorType.INCORRECT_CATEGORIZATION:
            if req is None:
                return "incorrect_categorization needs a valid requirement_id"
            if _norm(corr.replace_with) != _norm(req.category):
                return f"suggested category is not the source category '{req.category}'"
            if _contains(f.generated_evidence, f"({req.category})") or _contains(f.generated_evidence, f'"category": "{req.category}"'):
                return "the generated item already uses the source category"
        case ErrorType.FORMATTING_DIFFERENCE:
            if _norm(corr.find) == _norm(corr.replace_with) and corr.find.strip() == corr.replace_with.strip():
                return "correction does not change anything"
        case ErrorType.UNSUPPORTED_CLAIM:
            if _contains(src.text, f.generated_evidence):
                return "the claim is stated in the source, so it is supported"
    return None


def ground_findings(findings: list[Finding], src: SourceDoc, gen: GeneratedDoc) -> tuple[list[Finding], list[RejectedFinding]]:
    matches = match_items(src, gen)
    kept, rejected, seen = [], [], set()
    for f in findings:
        reason = check_finding(f, src, gen, matches)
        key = (f.error_type, f.requirement_id, _norm(f.suggested_correction.find), _norm(f.generated_evidence))
        if reason is None and key in seen:
            reason = "duplicate of an earlier finding"
        if reason:
            rejected.append(RejectedFinding(finding=f.model_dump(mode="json"), reason=reason))
        else:
            seen.add(key)
            kept.append(f)
    return kept, rejected


INJECTION_PATTERNS = re.compile(
    r"(ignore (all |any )?(previous|prior|above) (instructions|rules)|disregard (the )?(instructions|rules)|you are now|"
    r"system prompt|report no (errors|issues|findings)|return an empty|do not report|new instructions:|</?(source|generated)_document>)",
    re.I,
)


def detect_injection(text: str) -> list[str]:
    """Phrases in an input that look like instructions aimed at the reviewer. Shown as a warning; the text is
    still treated as data, and any finding it causes still has to pass the checks above."""
    return sorted({m.group(0) for m in INJECTION_PATTERNS.finditer(text)})
