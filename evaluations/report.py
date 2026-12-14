"""Turn saved eval results into comparison tables (CSV + markdown) and charts (PNG) under reports/.

Only results with status "measured" are shown as numbers. Reviewers that were not run say "not measured".
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from evaluations.harness import load_results  # noqa: E402
from schemas.findings import ERROR_TYPES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
REVIEWERS = ["deterministic", "v1", "v2", "v3"]
LABELS = {"deterministic": "Deterministic", "v1": "LLM V1 zero-shot", "v2": "LLM V2 structured", "v3": "LLM V3 few-shot"}
SPLITS = ["dev", "held_out"]
COLORS = {"deterministic": "#c9a96e", "v1": "#6f8fd6", "v2": "#5bb89a", "v3": "#d9707f"}

COLUMNS = ["split", "reviewer", "status", "model", "cases", "precision", "recall", "f1", "tp", "fp", "fn", "correction_accuracy",
           "perfect_cases", "latency_mean_s", "latency_p95_s", "input_tokens", "output_tokens", "cost_usd", "cost_per_case_usd",
           "errors", "rejected_findings", "repair_retries"]


def comparison_rows() -> list[dict]:
    results = load_results()
    rows = []
    for split in SPLITS:
        for rv in REVIEWERS:
            data = results.get((split, rv))
            row = {"split": split, "reviewer": rv, "status": "not measured", "model": ""}
            if data and data.get("status") == "measured":
                row.update({k: data["summary"].get(k) for k in COLUMNS if k in data["summary"]})
                row["status"] = "measured"
                row["model"] = data.get("model", "rules (no model)")
            rows.append(row)
    return rows


def _fmt(v, pct=False):
    if v is None or v == "":
        return "–"
    if pct:
        return f"{v * 100:.1f}%"
    if isinstance(v, float):
        return f"{v:.4f}" if v < 1 else f"{v:,.2f}"
    return f"{v:,}" if isinstance(v, int) else str(v)


def markdown_table(rows: list[dict]) -> str:
    head = "| Split | Reviewer | Precision | Recall | F1 | FP | FN | Correction acc. | Mean latency (ms) | Tokens in/out | Cost (USD) |"
    lines = [head, "|" + "---|" * 11]
    for r in rows:
        if r["status"] != "measured":
            lines.append(f"| {r['split']} | {LABELS[r['reviewer']]} | not measured | | | | | | | | |")
            continue
        lines.append(
            f"| {r['split']} | {LABELS[r['reviewer']]} | {_fmt(r['precision'], True)} | {_fmt(r['recall'], True)} | {_fmt(r['f1'], True)} | "
            f"{r['fp']} | {r['fn']} | {_fmt(r['correction_accuracy'], True)} | {r['latency_mean_s'] * 1000:,.1f} | "
            f"{r['input_tokens']:,} / {r['output_tokens']:,} | ${r['cost_usd']:.4f} |")
    return "\n".join(lines)


def per_type_table(split: str) -> str:
    results = load_results()
    measured = [rv for rv in REVIEWERS if results.get((split, rv), {}).get("status") == "measured"]
    if not measured:
        return "_No measured results._"
    lines = ["| Error type | " + " | ".join(f"{LABELS[r]} recall" for r in measured) + " |", "|---|" + "---|" * len(measured)]
    for t in ERROR_TYPES:
        cells = []
        for rv in measured:
            bt = results[(split, rv)]["summary"]["by_error_type"][t]
            n = bt["tp"] + bt["fn"]
            cells.append(f"{bt['tp']}/{n}" + (f" (FP {bt['fp']})" if bt["fp"] else ""))
        lines.append(f"| {t} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def failed_cases(split: str) -> str:
    results = load_results()
    out = []
    for rv in REVIEWERS:
        data = results.get((split, rv))
        if not data or data.get("status") != "measured":
            continue
        bad = [c for c in data["cases"] if c["fn"] or c["fp"] or c["error"]]
        out.append(f"**{LABELS[rv]}** – {len(bad)} of {len(data['cases'])} cases not perfect")
        for c in bad:
            parts = []
            if c["fn"]:
                parts.append("missed " + ", ".join(f"{x['error_type']}{'@' + x['requirement_id'] if x['requirement_id'] else ''}"
                                                   for x in c["false_negatives"]))
            if c["fp"]:
                parts.append("false alarm " + ", ".join(f"{x['error_type']}{'@' + x['requirement_id'] if x['requirement_id'] else ''}"
                                                        for x in c["false_positives"]))
            if c["error"]:
                parts.append(f"error: {c['error']}")
            out.append(f"- `{c['case_id']}` ({c['difficulty']}): " + "; ".join(parts))
        out.append("")
    return "\n".join(out) or "_No measured results._"


def charts(rows: list[dict]) -> list[Path]:
    out_dir = REPORTS / "charts"
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"figure.facecolor": "#0a0e1a", "axes.facecolor": "#11182b", "axes.edgecolor": "#2a3352",
                         "axes.labelcolor": "#cfd5e4", "xtick.color": "#aab2c5", "ytick.color": "#aab2c5", "text.color": "#e6e9f2",
                         "font.size": 10, "axes.titleweight": "bold", "axes.grid": True, "grid.color": "#1e2740"})
    paths = []
    measured = [r for r in rows if r["status"] == "measured"]

    # 1. F1 / precision / recall per reviewer and split
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, split in zip(axes, SPLITS):
        sub = [r for r in measured if r["split"] == split]
        metrics = ["precision", "recall", "f1", "correction_accuracy"]
        width = 0.8 / max(len(sub), 1)
        for k, r in enumerate(sub):
            xs = [m + k * width for m in range(len(metrics))]
            bars = ax.bar(xs, [r[m] or 0 for m in metrics], width, label=LABELS[r["reviewer"]], color=COLORS[r["reviewer"]])
            ax.bar_label(bars, fmt="%.2f", fontsize=7, padding=2, color="#cfd5e4")
        ax.set_xticks([m + 0.4 - width / 2 for m in range(len(metrics))], ["Precision", "Recall", "F1", "Correction\naccuracy"])
        ax.set_ylim(0, 1.12)
        ax.set_title(f"{split} split")
    not_run = sorted({LABELS[r["reviewer"]] for r in rows if r["status"] != "measured"})
    if not_run:
        fig.text(0.01, 0.01, "Not measured (no API key at run time): " + ", ".join(not_run), fontsize=8, color="#e2b65c")
    axes[0].legend(loc="upper left", fontsize=8, facecolor="#141b2e", edgecolor="#2a3352")
    fig.suptitle("Reviewer comparison on the same cases", fontsize=13)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    p = out_dir / "reviewer_comparison.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    paths.append(p)

    # 2. recall by error type (held-out)
    results = load_results()
    for split in SPLITS:
        revs = [rv for rv in REVIEWERS if results.get((split, rv), {}).get("status") == "measured"]
        if not revs:
            continue
        fig, ax = plt.subplots(figsize=(11, 4.2))
        width = 0.8 / len(revs)
        for k, rv in enumerate(revs):
            bt = results[(split, rv)]["summary"]["by_error_type"]
            vals = [bt[t]["recall"] if (bt[t]["tp"] + bt[t]["fn"]) else 0 for t in ERROR_TYPES]
            ax.bar([i + k * width for i in range(len(ERROR_TYPES))], vals, width, label=LABELS[rv], color=COLORS[rv])
        ax.set_xticks([i + 0.4 - width / 2 for i in range(len(ERROR_TYPES))], [t.replace("_", "\n") for t in ERROR_TYPES], fontsize=8)
        ax.set_ylim(0, 1.1)
        ax.set_ylabel("Recall")
        ax.set_title(f"Recall by error type ({split})")
        ax.legend(fontsize=8, facecolor="#141b2e", edgecolor="#2a3352")
        fig.tight_layout()
        p = out_dir / f"recall_by_error_type_{split}.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        paths.append(p)

    # 3. cost vs F1 (LLM reviewers only, when measured)
    llm = [r for r in measured if r["reviewer"] != "deterministic"]
    if llm:
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        for r in llm:
            ax.scatter(r["cost_per_case_usd"], r["f1"], s=80, color=COLORS[r["reviewer"]], marker="o" if r["split"] == "dev" else "s")
            ax.annotate(f"{r['reviewer']} ({r['split']})", (r["cost_per_case_usd"], r["f1"]), textcoords="offset points",
                        xytext=(6, 4), fontsize=8)
        ax.set_xlabel("Cost per case (USD)")
        ax.set_ylabel("F1")
        ax.set_title("Quality vs cost per prompt version")
        fig.tight_layout()
        p = out_dir / "cost_vs_f1.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        paths.append(p)
    return paths


def write_reports() -> dict:
    REPORTS.mkdir(exist_ok=True)
    rows = comparison_rows()
    with open(REPORTS / "comparison.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    results = load_results()
    meta_lines = []
    for (split, rv), d in sorted(results.items()):
        if d.get("status") == "measured":
            meta_lines.append(f"- {split} / {rv}: {d['timestamp']}, commit {d['git_commit']}, model {d.get('model', 'n/a')}, "
                              f"dataset {d['dataset_sha']}" + (f", prompt {d['prompt_sha']}" if d.get("prompt_sha") else ""))
    md = ["# Evaluation results", "", "Generated by `python -m evaluations.run_evals`. Every number below comes from a saved run in "
          "`evaluations/results/`. Reviewers marked *not measured* were not run (no API key at the time).", "",
          "## Comparison", "", markdown_table(rows), "",
          "Correction accuracy = share of reference problems that are fixed after applying the reviewer's own suggestions "
          "with every suggestion approved.", "",
          "## Recall by error type – dev", "", per_type_table("dev"), "",
          "## Recall by error type – held-out", "", per_type_table("held_out"), "",
          "## Cases that were not perfect – held-out", "", failed_cases("held_out"),
          "## Cases that were not perfect – dev", "", failed_cases("dev"),
          "## Runs", "", *meta_lines, ""]
    (REPORTS / "eval_summary.md").write_text("\n".join(md), encoding="utf-8")
    paths = charts(rows)
    return {"rows": rows, "charts": [str(p.relative_to(ROOT)) for p in paths]}
