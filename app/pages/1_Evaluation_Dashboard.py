"""Evaluation dashboard: compare the deterministic reviewer and each prompt version on the same cases."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from ui import PLOT_LAYOUT, REVIEWER_COLORS, kpi_cards, page_header, section

from evaluations.harness import load_results
from evaluations.regression import check_thresholds
from evaluations.report import LABELS, REVIEWERS, comparison_rows
from schemas.findings import ERROR_TYPES

page_header("Evaluation Dashboard", "Precision, recall, F1, corrections, latency, tokens and cost for every reviewer on the same cases.",
            pills=[("20 dev + 20 held-out synthetic cases", "ok"), ("Only measured runs are shown as numbers", "ok")])

rows = comparison_rows()
results = load_results()
split = st.segmented_control("Split", ["held_out", "dev"], default="held_out",
                             format_func=lambda s: "Held-out (headline)" if s == "held_out" else "Dev (used for prompt work)")
split = split or "held_out"
sub = [r for r in rows if r["split"] == split]
measured = [r for r in sub if r["status"] == "measured"]
missing = [LABELS[r["reviewer"]] for r in sub if r["status"] != "measured"]
if missing:
    st.info("Not measured yet: " + ", ".join(missing) + ". Add an API key and run `python -m evaluations.run_evals` to measure them. "
            "No numbers are estimated for them.")

if measured:
    best = max(measured, key=lambda r: r["f1"])
    det = next((r for r in measured if r["reviewer"] == "deterministic"), None)
    kpi_cards([
        {"label": "Best F1", "value": f"{best['f1'] * 100:.1f}%", "sub": LABELS[best["reviewer"]]},
        {"label": "Deterministic F1", "value": f"{det['f1'] * 100:.1f}%" if det else "–", "sub": "rules baseline", "color": "#c9a96e"},
        {"label": "Reviewers measured", "value": f"{len(measured)} / {len(sub)}", "sub": f"{split} split", "color": "#9fb4d9"},
        {"label": "Regression gate", "value": "pass" if not check_thresholds() else "fail", "sub": "evaluations/thresholds.yaml",
         "color": "#5bb89a" if not check_thresholds() else "#d9707f"},
    ])

section("Comparison table", "same cases, same scoring")
table = pd.DataFrame([{
    "Reviewer": LABELS[r["reviewer"]], "Status": r["status"],
    "Precision": r.get("precision"), "Recall": r.get("recall"), "F1": r.get("f1"), "FP": r.get("fp"), "FN": r.get("fn"),
    "Correction acc.": r.get("correction_accuracy"), "Mean latency (s)": r.get("latency_mean_s"),
    "Input tokens": r.get("input_tokens"), "Output tokens": r.get("output_tokens"), "Cost (USD)": r.get("cost_usd"),
} for r in measured])
st.dataframe(table, use_container_width=True, hide_index=True, column_config={
    c: st.column_config.ProgressColumn(c, min_value=0, max_value=1, format="percent") for c in ["Precision", "Recall", "F1", "Correction acc."]
} | {"Cost (USD)": st.column_config.NumberColumn(format="$%.4f")})

if measured:
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure()
        for r in measured:
            fig.add_bar(name=LABELS[r["reviewer"]], x=["Precision", "Recall", "F1", "Correction acc."],
                        y=[r["precision"], r["recall"], r["f1"], r["correction_accuracy"]], marker_color=REVIEWER_COLORS[r["reviewer"]],
                        text=[f"{v:.2f}" for v in [r["precision"], r["recall"], r["f1"], r["correction_accuracy"]]], textposition="outside")
        fig.update_layout(**PLOT_LAYOUT, title="Detection and correction quality", barmode="group", height=380)
        fig.update_yaxes(range=[0, 1.12])
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        fig = go.Figure()
        for r in measured:
            bt = results[(split, r["reviewer"])]["summary"]["by_error_type"]
            fig.add_bar(name=LABELS[r["reviewer"]], y=[t.replace("_", " ") for t in ERROR_TYPES], orientation="h",
                        x=[bt[t]["recall"] for t in ERROR_TYPES], marker_color=REVIEWER_COLORS[r["reviewer"]])
        fig.update_layout(**PLOT_LAYOUT, title="Recall by error type", barmode="group", height=380)
        fig.update_xaxes(range=[0, 1.05])
        st.plotly_chart(fig, use_container_width=True)

    section("Results by difficulty")
    diff_rows = []
    for r in measured:
        for d, v in results[(split, r["reviewer"])]["summary"]["by_difficulty"].items():
            clean = d == "clean"  # no planted problems, so only false positives are meaningful
            diff_rows.append({"Reviewer": LABELS[r["reviewer"]], "Difficulty": d, "Cases": v["cases"],
                              "Precision": "n/a (no errors)" if clean else f"{v['precision']:.3f}",
                              "Recall": "n/a (no errors)" if clean else f"{v['recall']:.3f}",
                              "F1": "n/a (no errors)" if clean else f"{v['f1']:.3f}", "False positives": v["fp"]})
    st.dataframe(pd.DataFrame(diff_rows), use_container_width=True, hide_index=True)

    section("Failed cases", "every case that was not perfect, with what was missed or wrongly flagged")
    rv = st.selectbox("Reviewer", [r["reviewer"] for r in measured], format_func=lambda k: LABELS[k])
    cases = results[(split, rv)]["cases"]
    bad = [c for c in cases if c["fp"] or c["fn"] or c["error"] or c["unfixed"]]
    st.dataframe(pd.DataFrame([{
        "Case": c["case_id"], "Difficulty": c["difficulty"],
        "Missed": ", ".join(f"{x['error_type']}@{x['requirement_id'] or '-'}" for x in c["false_negatives"]),
        "False alarms": ", ".join(f"{x['error_type']}@{x['requirement_id'] or '-'}" for x in c["false_positives"]),
        "Not fixed after corrections": ", ".join(c["unfixed"]), "Error": c["error"] or "",
    } for c in bad]), use_container_width=True, hide_index=True)
    st.caption(f"{len(cases) - len(bad)} of {len(cases)} cases were detected and fixed perfectly by {LABELS[rv]}.")

section("Run details")
st.dataframe(pd.DataFrame([{"Split": s, "Reviewer": LABELS.get(r, r), "Status": d.get("status"), "When": d.get("timestamp"),
                            "Commit": d.get("git_commit"), "Prompt hash": d.get("prompt_sha", "")}
                           for (s, r), d in sorted(results.items()) if r in REVIEWERS]), use_container_width=True, hide_index=True)
