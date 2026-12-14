"""LLM reviewer: render a prompt version, call the model, validate the JSON, ground every finding.

Failure handling, in order:
1. Network / rate-limit / server errors are retried with backoff by the provider SDK (see llm_client).
2. If the reply is not valid JSON in the expected shape, we ask once more, telling the model what was wrong
   (up to MAX_REPAIR_ATTEMPTS extra calls).
3. Findings that fail the Pydantic schema are dropped individually and listed as rejected.
4. Findings that are not supported by the actual documents are rejected by the grounding check.
5. If the call still fails, the result carries an `error` and no findings, so callers never crash.
"""
from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from reviewers.grounding import ground_findings
from reviewers.llm_client import LLMClient, LLMError
from reviewers.parsing import ParseError, parse_generated, parse_source
from reviewers.prompts import PromptTemplate, get_prompt
from schemas.findings import Finding, RejectedFinding, ReviewResult, UsageStats

log = logging.getLogger("ai_review_agent.llm_reviewer")
MAX_REPAIR_ATTEMPTS = 1
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


class MalformedOutput(ValueError):
    pass


def extract_json(text: str) -> dict:
    """Pull the JSON object out of a reply that may be wrapped in prose or a code fence."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for c in candidates:
        c = c.strip()
        start, end = c.find("{"), c.rfind("}")
        if start == -1 or end <= start:
            continue
        try:
            data = json.loads(c[start:end + 1])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise MalformedOutput("reply did not contain a JSON object")


def parse_findings(data: dict) -> tuple[list[Finding], list[RejectedFinding]]:
    raw = data.get("findings")
    if not isinstance(raw, list):
        raise MalformedOutput("JSON must have a 'findings' list")
    good, bad = [], []
    for item in raw:
        try:
            good.append(Finding.model_validate(item))
        except ValidationError as e:
            first = e.errors()[0]
            where = ".".join(str(p) for p in first.get("loc", ()))
            bad.append(RejectedFinding(finding=item if isinstance(item, dict) else {"value": str(item)[:200]},
                                       reason=f"schema: {where} {first.get('msg', '')}".strip()))
    return good, bad


def review(source_text: str, generated_text: str, client: LLMClient, version: str = "v2",
           template: PromptTemplate | None = None) -> ReviewResult:
    template = template or get_prompt(version)
    name = f"llm:{template.version}"
    usage = UsageStats()
    try:
        src, gen = parse_source(source_text), parse_generated(generated_text)
    except ParseError as e:
        return ReviewResult(reviewer=name, error=f"input error: {e}", usage=usage)

    system, user = template.render(source_document=source_text, generated_document=generated_text,
                                   output_format=gen.fmt)
    attempt_user, last_problem = user, ""
    for attempt in range(MAX_REPAIR_ATTEMPTS + 1):
        try:
            resp = client.complete(system, attempt_user)
        except LLMError as e:
            log.warning("LLM call failed: %s", e)
            return ReviewResult(reviewer=name, error=str(e), usage=usage)
        usage.calls += 1
        usage.retries = attempt
        usage.input_tokens += resp.input_tokens
        usage.output_tokens += resp.output_tokens
        usage.latency_s += resp.latency_s
        usage.cost_usd += resp.cost_usd
        try:
            findings, schema_rejects = parse_findings(extract_json(resp.text))
        except MalformedOutput as e:
            last_problem = str(e)
            log.info("malformed reply (attempt %d): %s", attempt + 1, last_problem)
            attempt_user = (f"{user}\n\nYour previous reply could not be used: {last_problem}. "
                            "Reply with only the JSON object described above.")
            continue
        kept, grounding_rejects = ground_findings(findings, src, gen)
        return ReviewResult(reviewer=name, findings=kept, rejected=schema_rejects + grounding_rejects, usage=usage)
    return ReviewResult(reviewer=name, error=f"model output was malformed after {usage.calls} attempts: {last_problem}", usage=usage)
