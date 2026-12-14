"""Prompt/reviewer regression gate.

Reads evaluations/thresholds.yaml and the saved results in evaluations/results/. A reviewer whose results are
missing or "not measured" is skipped, unless its threshold block says `required: true`.

    python -m evaluations.regression          # exit code 1 on any failure (used in CI)
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

from evaluations.harness import load_results

THRESHOLDS = Path(__file__).resolve().parent / "thresholds.yaml"
HIGHER_IS_BETTER = {"precision", "recall", "f1", "correction_accuracy"}
LOWER_IS_BETTER = {"fp", "fn", "errors", "latency_mean_s", "cost_per_case_usd"}


def check_thresholds(path: Path = THRESHOLDS, results: dict | None = None) -> list[str]:
    config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    results = results if results is not None else load_results()
    problems = []
    for split, reviewers in config.get("thresholds", {}).items():
        for reviewer, limits in (reviewers or {}).items():
            limits = dict(limits or {})
            required = limits.pop("required", False)
            data = results.get((split, reviewer))
            if not data or data.get("status") != "measured":
                if required:
                    problems.append(f"{split}/{reviewer}: no measured results")
                continue
            s = data["summary"]
            for key, bound in limits.items():
                metric, _, kind = key.rpartition("_")
                if kind not in ("min", "max") or metric not in HIGHER_IS_BETTER | LOWER_IS_BETTER:
                    problems.append(f"{split}/{reviewer}: unknown threshold '{key}'")
                    continue
                value = s.get(metric)
                if value is None:
                    problems.append(f"{split}/{reviewer}: metric '{metric}' missing")
                elif kind == "min" and value < bound:
                    problems.append(f"{split}/{reviewer}: {metric}={value} is below {bound}")
                elif kind == "max" and value > bound:
                    problems.append(f"{split}/{reviewer}: {metric}={value} is above {bound}")
    return problems


if __name__ == "__main__":
    issues = check_thresholds()
    for i in issues:
        print("FAIL:", i)
    print("OK" if not issues else f"{len(issues)} threshold failure(s)")
    sys.exit(1 if issues else 0)
