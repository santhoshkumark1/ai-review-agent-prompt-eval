"""Correction engine: targeted edits, human approval for ambiguous edits, and safety guards."""
import json

import pytest

from correction_engine.engine import CorrectionError, apply_corrections
from reviewers.deterministic import review
from schemas.findings import Finding
from tests.conftest import CLEAN, SOURCE, finding_dict


def test_value_fix_is_surgical_and_keeps_other_lines():
    gen = CLEAN.replace("after 30 days", "after 14 days").replace("Store phone numbers", "Keep phone numbers")
    res = apply_corrections(SOURCE, gen, [Finding.model_validate(finding_dict())])
    assert "after 30 days" in res.corrected_text
    assert "Keep phone numbers" in res.corrected_text  # unflagged wording is not "fixed" back to the source
    assert res.records[0].status == "applied"


def test_deletion_waits_for_approval_and_respects_rejection():
    gen = CLEAN + "- **REQ-09** (Analytics): Show a weekly dashboard.\n"
    findings = review(SOURCE, gen).findings
    pending = apply_corrections(SOURCE, gen, findings)
    assert pending.records[0].status == "pending_approval" and "REQ-09" in pending.corrected_text
    approved = apply_corrections(SOURCE, gen, findings, {0: True})
    assert "REQ-09" not in approved.corrected_text
    rejected = apply_corrections(SOURCE, gen, findings, {0: False})
    assert rejected.records[0].status == "rejected_by_user" and "REQ-09" in rejected.corrected_text


def test_missing_item_is_inserted_in_source_position():
    gen = "\n".join(line for line in CLEAN.splitlines() if "REQ-02" not in line) + "\n"
    res = apply_corrections(SOURCE, gen, review(SOURCE, gen).findings)
    ids = [line.split("**")[1] for line in res.corrected_text.splitlines() if line.startswith("- **")]
    assert ids == ["REQ-01", "REQ-02", "REQ-03", "REQ-04"]


def test_move_restores_source_order():
    lines = CLEAN.splitlines()
    gen = "\n".join([lines[0], lines[4], lines[1], lines[2], lines[3]]) + "\n"
    findings = review(SOURCE, gen).findings
    res = apply_corrections(SOURCE, gen, findings, {i: True for i in range(len(findings))})
    assert res.corrected_text == CLEAN


def test_json_key_fix_keeps_valid_json():
    gen = json.dumps({"items": [
        {"id": "REQ-01", "category": "Notifications", "statement": "Send an SMS reminder 24 hours before each appointment."},
        {"id": "REQ-02", "category": "Security", "description": "Store phone numbers encrypted with AES-256."},
        {"id": "REQ-03", "category": "Data Retention", "statement": "Delete reminder logs after 30 days."},
        {"id": "REQ-04", "category": "Billing", "statement": "Charge clinics $1,500 per year for the premium plan."}]}, indent=2)
    findings = review(SOURCE, gen).findings
    res = apply_corrections(SOURCE, gen, findings, {i: True for i in range(len(findings))})
    items = json.loads(res.corrected_text)["items"]
    assert all(set(i) == {"id", "category", "statement"} for i in items)


def test_refuses_to_return_a_copy_of_the_source():
    # A "generated" document that only differs from the source by its title must not be "corrected" into the source.
    gen = SOURCE.replace("# Requirements: Test Service", "# X")
    title_fix = Finding.model_validate(finding_dict(
        error_type="formatting_difference", generated_evidence="# X",
        suggested_correction={"action": "replace", "find": "# X", "replace_with": "# Requirements: Test Service"}))
    with pytest.raises(CorrectionError):
        apply_corrections(SOURCE, gen, [title_fix], {0: True})


def test_too_broad_correction_is_refused():
    broad = Finding.model_validate(finding_dict(
        error_type="formatting_difference",
        suggested_correction={"action": "replace", "find": CLEAN.strip(), "replace_with": "x"}))
    res = apply_corrections(SOURCE, CLEAN, [broad], {0: True})
    assert res.records[0].status == "skipped" and "too broad" in res.records[0].reason
    assert res.corrected_text == CLEAN
