"""Models for evaluation cases. Inputs and expected answers live in separate files and separate models."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from schemas.findings import ErrorType


class FixCheck(BaseModel):
    """A test the corrected document must pass for a reference finding to count as fixed."""

    type: Literal["item_contains", "item_category", "present", "absent_text", "id_count", "in_order", "strict_format"]
    req: str | None = None
    text: str | None = None
    absent: str | None = None
    category: str | None = None
    count: int | None = None


class ReferenceFinding(BaseModel):
    error_type: ErrorType
    requirement_id: str | None = None
    accept_ids: list[str] = Field(default_factory=list)  # other IDs that also count (e.g. either item of a swap)
    generated_snippet: str | None = None  # how to recognise findings that have no requirement ID
    check: FixCheck


class ExpectedCase(BaseModel):
    case_id: str
    split: Literal["dev", "held_out"]
    domain: str
    difficulty: Literal["simple", "complex", "clean"]
    output_format: Literal["markdown", "json"]
    description: str
    error_types: list[ErrorType]
    findings: list[ReferenceFinding]


class Case(BaseModel):
    case_id: str
    source: str
    generated: str
    expected: ExpectedCase
