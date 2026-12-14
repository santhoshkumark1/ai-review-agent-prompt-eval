"""Evaluation metrics, fix checks, dataset hygiene and the regression gate."""
import json

from evaluations.harness import evaluate, load_cases
from evaluations.regression import check_thresholds
from evaluations.scoring import check_fix, match_findings, prf
from schemas.dataset import FixCheck, ReferenceFinding
from schemas.findings import Finding
from tests.conftest import finding_dict


def test_precision_recall_f1_math():
    assert prf(3, 1, 2) == (0.75, 0.6, 2 * 0.75 * 0.6 / 1.35)
    assert prf(0, 0, 0) == (0.0, 0.0, 0.0)


def test_matching_counts_tp_fp_fn():
    refs = [ReferenceFinding(error_type="inconsistent_value", requirement_id="REQ-03", check=FixCheck(type="present", req="REQ-03")),
            ReferenceFinding(error_type="missing_requirement", requirement_id="REQ-02", check=FixCheck(type="present", req="REQ-02"))]
    preds = [Finding.model_validate(finding_dict()),  # correct
             Finding.model_validate(finding_dict(requirement_id="REQ-01"))]  # wrong requirement: false positive
    s = match_findings(preds, refs)
    assert (s.tp, s.fp, s.fn) == (1, 1, 1)


def test_value_check_uses_whole_tokens():
    doc = "- **REQ-06** (Battery): Warn when the battery falls below 15%."
    assert check_fix(FixCheck(type="item_contains", req="REQ-06", text="15%", absent="5%"), doc, ["REQ-06"])
    assert not check_fix(FixCheck(type="item_contains", req="REQ-06", text="15%", absent="15%"), doc, ["REQ-06"])


def test_order_check():
    doc = "- **REQ-02** (A): x\n- **REQ-01** (B): y\n"
    assert not check_fix(FixCheck(type="in_order"), doc, ["REQ-01", "REQ-02"])
    assert check_fix(FixCheck(type="in_order"), doc, ["REQ-02", "REQ-01"])


def test_datasets_have_20_cases_each_and_separate_expected_files():
    for split in ("dev", "held_out"):
        cases = load_cases(split)
        assert len(cases) >= 20
        assert {c.expected.difficulty for c in cases} >= {"simple", "complex", "clean"}
        for c in cases:
            assert "error_type" not in c.generated and "expected" not in c.source


def test_deterministic_eval_is_reproducible():
    a = evaluate("deterministic", "dev", save=False)["summary"]
    b = evaluate("deterministic", "dev", save=False)["summary"]
    for k in ("tp", "fp", "fn", "f1", "correction_accuracy"):
        assert a[k] == b[k]


def test_llm_eval_without_key_is_not_measured(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    out = evaluate("v2", "dev", save=False)
    assert out["status"] == "not_measured" and out["summary"] is None


def test_regression_gate(tmp_path):
    results = {("dev", "deterministic"): {"status": "measured", "summary": {"f1": 0.8, "fp": 3}}}
    cfg = tmp_path / "t.yaml"
    cfg.write_text(json.dumps({"thresholds": {"dev": {"deterministic": {"f1_min": 0.9, "fp_max": 5}, "v3": {"required": True}}}}))
    problems = check_thresholds(cfg, results)
    assert any("f1=0.8 is below 0.9" in p for p in problems)
    assert any("v3: no measured results" in p for p in problems)
    assert not any("fp=" in p for p in problems)


def test_cost_estimate_uses_real_prompts_and_prices():
    from evaluations.estimate_cost import OUTPUT_SCENARIOS, build_rows

    rows = build_rows()
    # 3 prompt versions x 2 splits x 3 models, 20 calls each, and cost grows with the output scenario.
    assert len(rows) == 18 and all(r["calls"] == 20 for r in rows)
    for r in rows:
        costs = [r[f"cost_{k}_usd"] for k in OUTPUT_SCENARIOS]
        assert r["input_tokens_est"] > 0 and costs == sorted(costs)
