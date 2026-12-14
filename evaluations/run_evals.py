"""Run evaluations from the command line.

    python -m evaluations.run_evals                          # deterministic + all prompt versions, both splits
    python -m evaluations.run_evals --reviewers deterministic
    python -m evaluations.run_evals --reviewers v2,v3 --split held_out
    python -m evaluations.run_evals --check                  # also enforce evaluations/thresholds.yaml

LLM reviewers make paid API calls (about 20 calls per reviewer per split). Without credentials they are
recorded as "not measured".
"""
from __future__ import annotations

import argparse
import logging
import sys

from dotenv import load_dotenv

from evaluations.harness import evaluate
from evaluations.regression import check_thresholds
from evaluations.report import write_reports


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reviewers", default="deterministic,v1,v2,v3")
    ap.add_argument("--split", choices=["dev", "held_out", "all"], default="all")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="fail if results fall below evaluations/thresholds.yaml")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    splits = ["dev", "held_out"] if args.split == "all" else [args.split]
    for rv in [r.strip() for r in args.reviewers.split(",") if r.strip()]:
        for split in splits:
            out = evaluate(rv, split, workers=args.workers)
            if out["status"] == "measured":
                s = out["summary"]
                print(f"{split:9} {rv:13} P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f} FP={s['fp']} FN={s['fn']} "
                      f"corr={s['correction_accuracy']:.3f} lat={s['latency_mean_s']:.3f}s tokens={s['input_tokens']}/{s['output_tokens']} "
                      f"cost=${s['cost_usd']:.4f} errors={s['errors']}")
            else:
                print(f"{split:9} {rv:13} {out['status']}: {out.get('reason', '')}")
    rep = write_reports()
    print("wrote reports/eval_summary.md, reports/comparison.csv,", ", ".join(rep["charts"]))
    if args.check:
        problems = check_thresholds()
        for p in problems:
            print("THRESHOLD FAIL:", p)
        if problems:
            return 1
        print("All regression thresholds passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
