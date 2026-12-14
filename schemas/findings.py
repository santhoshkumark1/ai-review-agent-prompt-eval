"""Pydantic models shared by both reviewers, the correction engine, the API and the eval harness.

Every finding an LLM returns is parsed into `Finding`. If it does not fit, it is rejected, never patched up
silently. That keeps the rest of the pipeline simple: anything past this point is well-formed.
"""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ErrorType(StrEnum):
    MISSING_REQUIREMENT = "missing_requirement"
    INVENTED_CONTENT = "invented_content"
    INCORRECT_ORDERING = "incorrect_ordering"
    DUPLICATE_INFORMATION = "duplicate_information"
    INCONSISTENT_VALUE = "inconsistent_value"
    INCORRECT_CATEGORIZATION = "incorrect_categorization"
    FORMATTING_DIFFERENCE = "formatting_difference"
    UNSUPPORTED_CLAIM = "unsupported_claim"


ERROR_TYPES = [e.value for e in ErrorType]

# Which correction action makes sense for each error type. The validator below enforces it, so an LLM cannot
# answer a "missing requirement" with a "delete".
ALLOWED_ACTIONS: dict[ErrorType, set[str]] = {
    ErrorType.MISSING_REQUIREMENT: {"insert"},
    ErrorType.INVENTED_CONTENT: {"delete"},
    ErrorType.INCORRECT_ORDERING: {"move"},
    ErrorType.DUPLICATE_INFORMATION: {"delete"},
    ErrorType.INCONSISTENT_VALUE: {"replace"},
    ErrorType.INCORRECT_CATEGORIZATION: {"replace"},
    ErrorType.FORMATTING_DIFFERENCE: {"replace"},
    ErrorType.UNSUPPORTED_CLAIM: {"delete", "replace"},
}

# Types where the source has nothing to quote (the problem is that the generated text has *extra* content).
SOURCE_EVIDENCE_OPTIONAL = {ErrorType.INVENTED_CONTENT}
# Types where the generated document has nothing to quote (the problem is that something is *absent*).
GENERATED_EVIDENCE_OPTIONAL = {ErrorType.MISSING_REQUIREMENT}


class Correction(BaseModel):
    """A targeted edit. `find` is the exact text to change in the generated document; `replace_with` is the new text."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["insert", "delete", "replace", "move"]
    find: str = Field(default="", max_length=2000, description="Exact text in the generated document to change or remove.")
    replace_with: str = Field(default="", max_length=2000, description="New text (replace/insert). Empty for delete/move.")
    rationale: str = Field(default="", max_length=500)


class Finding(BaseModel):
    """One detected inconsistency with evidence from both documents and a suggested correction."""

    model_config = ConfigDict(extra="forbid")

    error_type: ErrorType
    requirement_id: str | None = Field(default=None, max_length=20, description="Source requirement ID, e.g. REQ-03.")
    source_evidence: str = Field(default="", max_length=2000, description="Verbatim quote from the source document.")
    generated_evidence: str = Field(default="", max_length=2000, description="Verbatim quote from the generated document.")
    confidence: float = Field(ge=0.0, le=1.0)
    suggested_correction: Correction
    explanation: str = Field(default="", max_length=800)

    @field_validator("requirement_id")
    @classmethod
    def _normalize_req_id(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return v.strip().upper()

    @model_validator(mode="after")
    def _check_evidence_and_action(self) -> Finding:
        if self.error_type not in SOURCE_EVIDENCE_OPTIONAL and not self.source_evidence.strip():
            raise ValueError(f"{self.error_type.value} needs source_evidence")
        if self.error_type not in GENERATED_EVIDENCE_OPTIONAL and not self.generated_evidence.strip():
            raise ValueError(f"{self.error_type.value} needs generated_evidence")
        allowed = ALLOWED_ACTIONS[self.error_type]
        if self.suggested_correction.action not in allowed:
            raise ValueError(f"{self.error_type.value} cannot use action '{self.suggested_correction.action}' (allowed: {sorted(allowed)})")
        return self


class LLMReviewOutput(BaseModel):
    """The exact JSON shape every prompt version asks the model to return."""

    model_config = ConfigDict(extra="forbid")

    findings: list[Finding] = Field(default_factory=list, max_length=60)


class RejectedFinding(BaseModel):
    """A finding the grounding check threw out, kept for transparency in the UI and reports."""

    finding: dict
    reason: str


class UsageStats(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float = 0.0
    calls: int = 0
    retries: int = 0


class ReviewResult(BaseModel):
    reviewer: str  # "deterministic" or "llm:v1" / "llm:v2" / "llm:v3"
    findings: list[Finding] = Field(default_factory=list)
    rejected: list[RejectedFinding] = Field(default_factory=list)
    usage: UsageStats = Field(default_factory=UsageStats)
    error: str | None = None  # set when the reviewer failed safely (e.g. API down); findings is then empty
