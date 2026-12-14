"""Error detection by the deterministic reviewer, one test per error type plus false-positive guards."""
import pytest

from reviewers.deterministic import review
from reviewers.parsing import ParseError
from reviewers.values import compare_values
from tests.conftest import CLEAN


def types(result):
    return sorted((f.error_type.value, f.requirement_id) for f in result.findings)


def test_clean_document_has_no_findings(source, clean):
    assert review(source, clean).findings == []


def test_rewording_is_not_an_error(source):
    gen = CLEAN.replace("Send an SMS reminder 24 hours before each appointment.",
                        "Each appointment gets an SMS reminder 24 hours before it.")
    assert review(source, gen).findings == []


@pytest.mark.parametrize("edit, expected", [
    (lambda g: g.replace("after 30 days", "after 14 days"), ("inconsistent_value", "REQ-03")),
    (lambda g: g.replace("(Data Retention)", "(Security)"), ("incorrect_categorization", "REQ-03")),
    (lambda g: "\n".join(line for line in g.splitlines() if "REQ-02" not in line) + "\n", ("missing_requirement", "REQ-02")),
    (lambda g: g + "- **REQ-09** (Analytics): Show a weekly no-show dashboard per doctor.\n", ("invented_content", None)),
    (lambda g: g + "- **REQ-02** (Security): Store phone numbers encrypted with AES-256.\n", ("duplicate_information", "REQ-02")),
    (lambda g: g.replace("**REQ-04**", "REQ-4"), ("formatting_difference", "REQ-04")),
    (lambda g: g.replace("24 hours before each appointment.", "24 hours before each appointment, guaranteeing zero no-shows."),
     ("unsupported_claim", "REQ-01")),
])
def test_each_error_type_is_detected(source, clean, edit, expected):
    assert expected in types(review(source, edit(clean)))


def test_ordering_flags_only_the_moved_item(source, clean):
    lines = clean.splitlines()
    moved = [lines[0], lines[4], lines[1], lines[2], lines[3]]  # REQ-04 moved to the top
    result = review(source, "\n".join(moved) + "\n")
    assert types(result) == [("incorrect_ordering", "REQ-04")]


def test_invented_item_reusing_a_real_id_is_missing_plus_invented(source, clean):
    gen = clean.replace("Delete reminder logs after 30 days.", "Give patients a loyalty badge after 10 visits.")
    assert types(review(source, gen)) == [("invented_content", None), ("missing_requirement", "REQ-03")]


def test_value_normalization_separates_format_from_mismatch():
    kinds = {(d.kind, d.source.surface, d.generated.surface) for d in compare_values(
        "Launch on 2027-03-01 for $1,500 after 30 days.", "Launch on March 1, 2027 for $2,000 after 30 days.")}
    assert ("format", "2027-03-01", "March 1, 2027") in kinds
    assert ("mismatch", "$1,500", "$2,000") in kinds
    assert not any(s == "30 days" for _, s, _ in kinds)


def test_json_output_is_reviewed(source):
    gen = ('{"items": [{"id": "REQ-01", "category": "Notifications", "statement": "Send an SMS reminder 24 hours before each appointment."},'
           '{"id": "REQ-02", "category": "Security", "description": "Store phone numbers encrypted with AES-256."},'
           '{"id": "REQ-03", "category": "Data Retention", "statement": "Delete reminder logs after 30 days."},'
           '{"id": "REQ-04", "category": "Billing", "statement": "Charge clinics $1,500 per year for the premium plan."}]}')
    assert types(review(source, gen)) == [("formatting_difference", "REQ-02")]


def test_unusable_input_raises_parse_error(source):
    with pytest.raises(ParseError):
        review(source, '{"items": [broken')
    with pytest.raises(ParseError):
        review("no requirements here", CLEAN)
