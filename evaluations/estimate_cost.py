"""Estimate what the LLM evaluation would cost, without calling any model.

Why this exists: the LLM runs cost real money, so before spending it we want a number to plan with.
This is an ESTIMATE, not a measurement. Two assumptions drive it, and both are printed in the report:

1. Input tokens are approximated as characters / 4 (a common rule of thumb; the real tokenizer can
   differ by roughly +/-25%). The characters are the real rendered prompts for every case.
2. Output tokens per call are not knowable without running the model (they include the model's hidden
   reasoning). We use three scenarios: low, typical and high.

Real token counts and cost are recorded by `run_evals` once a key is set; those replace this estimate.

Usage: python -m evaluations.estimate_cost
"""

from __future__ import annotations

import csv
import sys

from evaluations.harness import load_cases
from reviewers.llm_client import ANTHROPIC_PRICES
from reviewers.parsing import parse_generated
from reviewers.prompts import list_prompts

ROOT_REPORTS = "reports"
CHARS_PER_TOKEN = 4
# Output tokens per call (findings JSON plus reasoning at effort "low"). Assumptions, not measurements.
OUTPUT_SCENARIOS = {"low": 800, "typical": 2_000, "high": 4_000}
SPLITS = ("dev", "held_out")


def input_tokens_per_split() -> dict[tuple[str, str], int]:
    """Approximate input tokens for every (prompt version, split), using the real rendered prompts."""
    totals: dict[tuple[str, str], int] = {}
    for version, template in sorted(list_prompts().items()):
        for split in SPLITS:
            chars = 0
            for case in load_cases(split):
                system, user = template.render(source_document=case.source, generated_document=case.generated,
                                               output_format=parse_generated(case.generated).fmt)
                chars += len(system) + len(user)
            totals[(version, split)] = round(chars / CHARS_PER_TOKEN)
    return totals


def cost(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = ANTHROPIC_PRICES[model]
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def build_rows() -> list[dict]:
    rows = []
    for (version, split), tokens_in in input_tokens_per_split().items():
        calls = len(load_cases(split))
        for model in ANTHROPIC_PRICES:
            row = {"prompt": version, "split": split, "calls": calls, "input_tokens_est": tokens_in, "model": model}
            for name, per_call in OUTPUT_SCENARIOS.items():
                row[f"cost_{name}_usd"] = round(cost(model, tokens_in, per_call * calls), 4)
            rows.append(row)
    return rows


def write_report(rows: list[dict]) -> str:
    lines = [
        "# Estimated LLM evaluation cost (NOT measured)",
        "",
        "These are planning estimates. No model was called. Real token counts and cost are recorded by",
        "`python -m evaluations.run_evals` and replace these numbers once a key is set.",
        "",
        "**Assumptions**",
        "",
        f"- Input tokens = characters of the real rendered prompts / {CHARS_PER_TOKEN} (tokenizer may differ by about +/-25%).",
        "- Output tokens per call (findings JSON + hidden reasoning at effort `low`): "
        + ", ".join(f"{k} {v:,}" for k, v in OUTPUT_SCENARIOS.items()) + ".",
        "- One call per case, no repair retries (a retry adds roughly one more call for that case).",
        "- Prices per million tokens (input / output): "
        + ", ".join(f"`{m}` ${p[0]:.2f} / ${p[1]:.2f}" for m, p in ANTHROPIC_PRICES.items()) + ".",
        "",
        "## Full run: 3 prompt versions x 40 cases = 120 calls",
        "",
        "| Model | Input tokens (est.) | Low | Typical | High |",
        "|---|---|---|---|---|",
    ]
    for model in ANTHROPIC_PRICES:
        sel = [r for r in rows if r["model"] == model]
        tin = sum(r["input_tokens_est"] for r in sel)
        lo, ty, hi = (sum(r[f"cost_{k}_usd"] for r in sel) for k in OUTPUT_SCENARIOS)
        lines.append(f"| `{model}` | {tin:,} | ${lo:.2f} | ${ty:.2f} | ${hi:.2f} |")
    lines += ["", "## Per prompt version and split (typical scenario)", "",
              "| Prompt | Split | Calls | Input tokens (est.) | " + " | ".join(f"`{m}`" for m in ANTHROPIC_PRICES) + " |",
              "|---|---|---|---|" + "---|" * len(ANTHROPIC_PRICES)]
    keys = sorted({(r["prompt"], r["split"]) for r in rows})
    for version, split in keys:
        sel = {r["model"]: r for r in rows if (r["prompt"], r["split"]) == (version, split)}
        first = next(iter(sel.values()))
        lines.append(f"| {version} | {split} | {first['calls']} | {first['input_tokens_est']:,} | "
                     + " | ".join(f"${sel[m]['cost_typical_usd']:.3f}" for m in ANTHROPIC_PRICES) + " |")
    text = "\n".join(lines) + "\n"
    with open(f"{ROOT_REPORTS}/llm_cost_estimate.md", "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(f"{ROOT_REPORTS}/llm_cost_estimate.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return text


def main() -> int:
    print(write_report(build_rows()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
