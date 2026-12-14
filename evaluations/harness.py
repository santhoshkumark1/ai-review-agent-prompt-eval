"""Evaluation harness: run reviewers over a dataset split and compute metrics.

Same cases, same scoring, for the deterministic reviewer and every prompt version. LLM reviewers that cannot
run (no API key) are recorded as "not_measured"; nothing is estimated or filled in for them.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from correction_engine.engine import CorrectionError, apply_corrections
from evaluations.scoring import check_fix, match_findings, prf, source_order
from reviewers import deterministic, llm_reviewer
from reviewers.grounding import ground_findings
from reviewers.llm_client import LLMClient, get_client, llm_available
from reviewers.parsing import parse_generated, parse_source
from reviewers.prompts import get_prompt
from schemas.dataset import Case, ExpectedCase
from schemas.findings import ERROR_TYPES, ReviewResult

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "datasets"
RESULTS = ROOT / "evaluations" / "results"


def load_cases(split: str) -> list[Case]:
    if split not in ("dev", "held_out"):
        raise ValueError("split must be 'dev' or 'held_out'")
    cases = []
    for exp_path in sorted((DATASETS / split / "expected").glob("*.json")):
        expected = ExpectedCase.model_validate_json(exp_path.read_text(encoding="utf-8"))
        d = DATASETS / split / "cases" / expected.case_id
        gen = next(d.glob("generated.*"))
        cases.append(Case(case_id=expected.case_id, source=(d / "source.md").read_text(encoding="utf-8"),
                          generated=gen.read_text(encoding="utf-8"), expected=expected))
    return cases


def run_reviewer(name: str, case: Case, client: LLMClient | None) -> ReviewResult:
    if name == "deterministic":
        # Same path as the app: deterministic findings also pass the grounding check.
        result = deterministic.review(case.source, case.generated)
        result.findings, result.rejected = ground_findings(result.findings, parse_source(case.source), parse_generated(case.generated))
        return result
    return llm_reviewer.review(case.source, case.generated, client=client, version=name)


def score_case(case: Case, result: ReviewResult) -> dict:
    refs = case.expected.findings
    sc = match_findings(result.findings, refs)
    order = source_order(case.source)
    # Correction accuracy: apply this reviewer's findings with every suggestion approved, then test each
    # reference problem against the corrected document.
    try:
        corrected = apply_corrections(case.source, case.generated, result.findings,
                                      decisions={i: True for i in range(len(result.findings))}).corrected_text
        correction_error = None
    except (CorrectionError, ValueError) as e:
        corrected, correction_error = case.generated, str(e)
    fixed = [check_fix(r.check, corrected, order) for r in refs]
    return {
        "case_id": case.case_id, "difficulty": case.expected.difficulty, "format": case.expected.output_format,
        "tp": sc.tp, "fp": sc.fp, "fn": sc.fn,
        "false_positives": [{"error_type": result.findings[i].error_type.value, "requirement_id": result.findings[i].requirement_id,
                             "evidence": result.findings[i].generated_evidence[:160]} for i in sc.false_positives],
        "false_negatives": [{"error_type": refs[i].error_type.value, "requirement_id": refs[i].requirement_id} for i in sc.false_negatives],
        "matched_types": [refs[ri].error_type.value for ri, _ in sc.matched],
        "fixes_passed": sum(fixed), "fixes_total": len(fixed),
        "unfixed": [refs[i].error_type.value + (f":{refs[i].requirement_id}" if refs[i].requirement_id else "")
                    for i, ok in enumerate(fixed) if not ok],
        "clean_case_untouched": (corrected == case.generated) if not refs else None,
        "correction_error": correction_error,
        "rejected_findings": len(result.rejected),
        "rejected_reasons": [r.reason for r in result.rejected][:10],
        "latency_s": round(result.usage.latency_s, 4), "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens, "cost_usd": round(result.usage.cost_usd, 6),
        "llm_calls": result.usage.calls, "repair_retries": result.usage.retries, "error": result.error,
    }


def summarize(rows: list[dict]) -> dict:
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    p, r, f = prf(tp, fp, fn)
    by_type = {}
    for t in ERROR_TYPES:
        t_tp = sum(r["matched_types"].count(t) for r in rows)
        t_fn = sum(1 for r in rows for x in r["false_negatives"] if x["error_type"] == t)
        t_fp = sum(1 for r in rows for x in r["false_positives"] if x["error_type"] == t)
        tp_, rp_, f_ = prf(t_tp, t_fp, t_fn)
        by_type[t] = {"tp": t_tp, "fp": t_fp, "fn": t_fn, "precision": round(tp_, 4), "recall": round(rp_, 4), "f1": round(f_, 4)}
    by_diff = {}
    for d in ("simple", "complex", "clean"):
        sub = [x for x in rows if x["difficulty"] == d]
        if sub:
            dp, dr, df = prf(sum(x["tp"] for x in sub), sum(x["fp"] for x in sub), sum(x["fn"] for x in sub))
            by_diff[d] = {"cases": len(sub), "precision": round(dp, 4), "recall": round(dr, 4), "f1": round(df, 4),
                          "fp": sum(x["fp"] for x in sub)}
    lat = [x["latency_s"] for x in rows]
    fixes_total = sum(x["fixes_total"] for x in rows)
    return {
        "cases": len(rows), "tp": tp, "fp": fp, "fn": fn,
        "precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
        "correction_accuracy": round(sum(x["fixes_passed"] for x in rows) / fixes_total, 4) if fixes_total else None,
        "clean_cases_untouched": sum(1 for x in rows if x["clean_case_untouched"]),
        "clean_cases": sum(1 for x in rows if x["clean_case_untouched"] is not None),
        "perfect_cases": sum(1 for x in rows if x["fp"] == 0 and x["fn"] == 0),
        "latency_mean_s": round(statistics.mean(lat), 4) if lat else 0,
        "latency_p95_s": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)], 4) if lat else 0,
        "input_tokens": sum(x["input_tokens"] for x in rows), "output_tokens": sum(x["output_tokens"] for x in rows),
        "cost_usd": round(sum(x["cost_usd"] for x in rows), 4),
        "cost_per_case_usd": round(sum(x["cost_usd"] for x in rows) / len(rows), 6) if rows else 0,
        "errors": sum(1 for x in rows if x["error"]), "rejected_findings": sum(x["rejected_findings"] for x in rows),
        "repair_retries": sum(x["repair_retries"] for x in rows),
        "by_error_type": by_type, "by_difficulty": by_diff,
    }


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,  # noqa: S607
                              timeout=5).stdout.strip() or "uncommitted"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def evaluate(reviewer: str, split: str, client: LLMClient | None = None, workers: int = 4, save: bool = True) -> dict:
    cases = load_cases(split)
    meta = {"reviewer": reviewer, "split": split, "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
            "git_commit": _git_commit(), "dataset_sha": _sha("".join(c.source + c.generated for c in cases))}
    if reviewer != "deterministic":
        tmpl = get_prompt(reviewer)
        meta["prompt_sha"] = _sha(tmpl.path.read_text(encoding="utf-8"))
        if client is None:
            if not llm_available():
                out = {**meta, "status": "not_measured", "reason": "no LLM credentials in the environment", "summary": None, "cases": []}
                existing = RESULTS / split / f"{reviewer}.json"
                # Never overwrite real measured results just because this run has no key.
                if save and not (existing.exists() and json.loads(existing.read_text()).get("status") == "measured"):
                    _save(out)
                return out
            client = get_client()
        meta["provider"], meta["model"] = client.name, client.model
    t0 = time.perf_counter()
    if reviewer == "deterministic" or workers <= 1:
        results = [run_reviewer(reviewer, c, client) for c in cases]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda c: run_reviewer(reviewer, c, client), cases))
    rows = [score_case(c, r) for c, r in zip(cases, results)]
    out = {**meta, "status": "measured", "wall_time_s": round(time.perf_counter() - t0, 2), "summary": summarize(rows), "cases": rows}
    if getattr(client, "name", "") == "offline-fake":
        out["status"] = "offline_fake"  # never reported as a model score, never saved
    if save and out["status"] == "measured":
        _save(out)
    return out


def _save(out: dict) -> Path:
    path = RESULTS / out["split"] / f"{out['reviewer']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return path


def load_results() -> dict[tuple[str, str], dict]:
    """All saved results, keyed by (split, reviewer)."""
    found = {}
    for p in sorted(RESULTS.glob("*/*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        found[(data["split"], data["reviewer"])] = data
    return found


def failure_table(rows: list[dict]) -> dict[str, int]:
    misses = defaultdict(int)
    for r in rows:
        for x in r["false_negatives"]:
            misses[x["error_type"]] += 1
    return dict(misses)
