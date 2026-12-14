"""Shared review/correction logic used by both the API and the Streamlit app."""
from __future__ import annotations

import logging

from correction_engine.engine import CorrectionResult, apply_corrections
from reviewers import deterministic, llm_reviewer
from reviewers.grounding import detect_injection, ground_findings
from reviewers.llm_client import LLMClient, get_client, llm_available
from reviewers.parsing import ParseError, parse_generated, parse_source
from schemas.findings import Finding, ReviewResult

log = logging.getLogger("ai_review_agent.service")


def run_review(source: str, generated: str, reviewer: str = "deterministic", prompt_version: str = "v2",
               client: LLMClient | None = None) -> tuple[ReviewResult, list[str]]:
    """Return the review and any prompt-injection warnings. Raises ParseError for unusable input."""
    src, gen = parse_source(source), parse_generated(generated)
    warnings = detect_injection(generated) + detect_injection(source)
    if reviewer == "deterministic":
        result = deterministic.review(source, generated)
        # The deterministic findings go through the same grounding check as LLM findings.
        result.findings, result.rejected = ground_findings(result.findings, src, gen)
    elif reviewer == "llm":
        if client is None:
            if not llm_available():
                return ReviewResult(reviewer=f"llm:{prompt_version}", error="LLM reviewer unavailable: no API key configured"), warnings
            client = get_client()
        result = llm_reviewer.review(source, generated, client=client, version=prompt_version)
    else:
        raise ValueError("reviewer must be 'deterministic' or 'llm'")
    log.info("review reviewer=%s source_chars=%d generated_chars=%d findings=%d rejected=%d error=%s", result.reviewer,
             len(source), len(generated), len(result.findings), len(result.rejected), bool(result.error))
    return result, warnings


def run_corrections(source: str, generated: str, findings: list[Finding], decisions: dict[int, bool] | None = None) -> CorrectionResult:
    res = apply_corrections(source, generated, findings, decisions)
    log.info("corrections applied=%d pending=%d", len(res.applied), len(res.pending))
    return res


__all__ = ["ParseError", "run_corrections", "run_review"]
