"""Pydantic validation of findings: the contract every LLM reply must meet."""
import pytest
from pydantic import ValidationError

from schemas.findings import Finding, LLMReviewOutput
from tests.conftest import finding_dict


def test_valid_finding_parses_and_normalizes_id():
    f = Finding.model_validate(finding_dict(requirement_id=" req-03 "))
    assert f.requirement_id == "REQ-03"
    assert f.suggested_correction.action == "replace"


@pytest.mark.parametrize("bad", [
    {"confidence": 1.5},
    {"error_type": "spelling_mistake"},
    {"source_evidence": ""},  # inconsistent_value must quote the source
    {"suggested_correction": {"action": "delete", "find": "14 days"}},  # wrong action for this error type
    {"unexpected_field": "x"},
])
def test_invalid_findings_are_rejected(bad):
    with pytest.raises(ValidationError):
        Finding.model_validate(finding_dict(**bad))


def test_evidence_rules_depend_on_error_type():
    missing = finding_dict(error_type="missing_requirement", generated_evidence="",
                           suggested_correction={"action": "insert", "replace_with": "- **REQ-03** (Data Retention): x"})
    assert Finding.model_validate(missing).generated_evidence == ""
    invented = finding_dict(error_type="invented_content", requirement_id=None, source_evidence="",
                            suggested_correction={"action": "delete", "find": "x"})
    assert Finding.model_validate(invented).source_evidence == ""


def test_output_wrapper_forbids_extra_keys():
    with pytest.raises(ValidationError):
        LLMReviewOutput.model_validate({"findings": [], "notes": "hi"})
