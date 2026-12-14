"""Streamlit entry point: review a generated document against its source requirements.

    streamlit run app/Review.py
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd
import streamlit as st
from ui import diff_view, doc_view, finding_card, findings_donut, kpi_cards, page_header, pipeline, section, type_chips

from backend.service import ParseError, run_corrections, run_review
from correction_engine.engine import CorrectionError
from evaluations.harness import load_cases
from reviewers.llm_client import llm_available
from reviewers.prompts import list_prompts
from schemas.findings import Finding

LLM_READY = llm_available()
page_header(
    "Document Review",
    "Compare a generated document with its source requirements, review each finding, approve fixes and download a report.",
    pills=[("Synthetic demo documents", "warn"),
           ("LLM reviewer ready" if LLM_READY else "LLM reviewer off: no API key set", "ok" if LLM_READY else "warn"),
           ("Ambiguous fixes need your approval", "ok")],
)

# ---------------- inputs ----------------
st.sidebar.markdown("#### Input")
mode = st.sidebar.radio("Documents", ["Sample case", "Paste or upload"], label_visibility="collapsed")
source, generated, case_label = "", "", "custom"
if mode == "Sample case":
    # A link such as ?case=dev_20&run=1 opens a case directly (handy for sharing a review).
    qp_case = st.query_params.get("case", "")
    splits = ["dev", "held_out"]
    split = st.sidebar.selectbox("Dataset", splits, index=1 if qp_case.startswith("ho_") else 0,
                                 format_func=lambda s: "Dev" if s == "dev" else "Held-out")
    cases = {c.case_id: c for c in load_cases(split)}
    ids = list(cases)
    cid = st.sidebar.selectbox("Case", ids, index=ids.index(qp_case) if qp_case in ids else 0,
                               format_func=lambda k: f"{k} · {cases[k].expected.description}")
    source, generated, case_label = cases[cid].source, cases[cid].generated, cid
else:
    up_s = st.sidebar.file_uploader("Source requirements (.md/.txt)", type=["md", "txt"])
    up_g = st.sidebar.file_uploader("Generated document (.md/.json/.txt)", type=["md", "json", "txt"])
    source = up_s.read().decode("utf-8", "replace") if up_s else ""
    generated = up_g.read().decode("utf-8", "replace") if up_g else ""

st.sidebar.markdown("#### Reviewer")
reviewer_label = st.sidebar.radio("Reviewer", ["Deterministic rules", "LLM"], label_visibility="collapsed")
prompts = list_prompts()
version = "v2"
if reviewer_label == "LLM":
    version = st.sidebar.selectbox("Prompt version", list(prompts), index=1, format_func=lambda v: f"{v} · {prompts[v].name}")
    st.sidebar.caption(prompts[version].description)
    if not LLM_READY:
        st.sidebar.warning("Add an API key to .env (see .env.example) to use the LLM reviewer.")

if mode == "Paste or upload":
    c1, c2 = st.columns(2)
    source = c1.text_area("Source requirements document", source, height=260, placeholder="REQ-01 | Category | Statement")
    generated = c2.text_area("Generated document", generated, height=260, placeholder="- **REQ-01** (Category): Statement")

run = st.sidebar.button("Run review", type="primary", use_container_width=True,
                        disabled=reviewer_label == "LLM" and not LLM_READY)
key = (case_label, hash(source), hash(generated), reviewer_label, version)
if st.query_params.get("run") == "1" and "review" not in st.session_state and source and generated:
    run = True
if run:
    try:
        with st.spinner("Reviewing…"):
            result, warnings = run_review(source, generated, "llm" if reviewer_label == "LLM" else "deterministic", version)
        st.session_state.review = {"key": key, "result": result.model_dump(mode="json"), "warnings": warnings,
                                   "source": source, "generated": generated, "case": case_label}
        st.session_state.decisions = {}
    except ParseError as e:
        st.error(f"Could not read the input: {e}")

state = st.session_state.get("review")
if not state or state["key"] != key:
    section("Documents", "pick a case or paste two documents, then press Run review")
    c1, c2 = st.columns(2)
    with c1:
        doc_view("Source requirements", source, [])
    with c2:
        doc_view("Generated document", generated, [])
    st.stop()

result = state["result"]
findings = result["findings"]
if state["warnings"]:
    st.warning("Possible prompt-injection text found in the input: " + "; ".join(f"“{w}”" for w in state["warnings"])
               + ". It is treated as document content, never as an instruction.")
if result.get("error"):
    st.error(f"The reviewer could not finish: {result['error']}. No findings were produced.")

# ---------------- corrections (computed first so cards can show status) ----------------
decisions: dict[int, bool] = st.session_state.setdefault("decisions", {})
models = [Finding.model_validate(f) for f in findings]
corr = None
if models:
    try:
        corr = run_corrections(state["source"], state["generated"], models, decisions)
    except CorrectionError as e:
        st.error(f"Corrections stopped by a safety guard: {e}")
status_by_index = {r.finding_index: r.status for r in corr.records} if corr else {}

u = result["usage"]
latency = f"{u['latency_s'] * 1000:.1f} ms" if u["latency_s"] < 1 else f"{u['latency_s']:.2f} s"
n_applied, n_pending = (len(corr.applied), len(corr.pending)) if corr else (0, 0)
pipeline([
    ("Parse", "2 documents", "ok"),
    ("Review", f"{len(findings) + len(result['rejected'])} raw findings", "ok" if not result.get("error") else "bad"),
    ("Ground", f"{len(result['rejected'])} rejected", "ok"),
    ("Correct", f"{n_applied} applied", "ok"),
    ("Approve", f"{n_pending} waiting", "warn" if n_pending else "ok"),
])
kpi_cards([
    {"label": "Findings", "value": len(findings), "sub": f"{len(result['rejected'])} rejected by grounding check"},
    {"label": "Applied fixes", "value": n_applied, "sub": "safe edits applied automatically", "color": "#5bb89a"},
    {"label": "Waiting for you", "value": n_pending, "sub": "approve or reject in Findings", "color": "#e2b65c"},
    {"label": "Latency", "value": latency,
     "sub": f"{u['input_tokens']:,} in / {u['output_tokens']:,} out tokens · ${u['cost_usd']:.4f}" if u["calls"] else "rules only · no model calls",
     "color": "#9fb4d9"},
])
type_chips([f["error_type"] for f in findings])

tab_cmp, tab_find, tab_fix, tab_dl = st.tabs(["Document comparison", f"Findings ({len(findings)})", "Corrected document", "Report & downloads"])

with tab_cmp:
    marks = [(f["generated_evidence"] or f["suggested_correction"]["find"], f["error_type"]) for f in findings]
    src_marks = [(f["source_evidence"], f["error_type"]) for f in findings if f["error_type"] == "missing_requirement"]
    c1, c2 = st.columns(2)
    with c1:
        doc_view("Source requirements", state["source"], src_marks)
    with c2:
        doc_view("Generated document", state["generated"], marks)

with tab_find:
    if not findings:
        st.success("No inconsistencies found.")
    left, right = st.columns([3, 1])
    with right:
        if findings:
            st.plotly_chart(findings_donut([f["error_type"] for f in findings]), use_container_width=True)
        st.caption(f"Reviewer: {'rules' if result['reviewer'] == 'deterministic' else 'LLM · prompt ' + result['reviewer'].split(':')[-1]}")
    with left:
        for i, f in enumerate(findings):
            finding_card(i, f, status_by_index.get(i, ""))
            rec = next((r for r in corr.records if r.finding_index == i), None) if corr else None
            if rec and rec.needs_approval:
                cur = decisions.get(i)
                choice = st.segmented_control(f"Decision for #{i} ({rec.reason})", ["Approve", "Reject"],
                                              default=None if cur is None else ("Approve" if cur else "Reject"), key=f"dec_{i}")
                new = None if choice is None else choice == "Approve"
                if new != cur:
                    if new is None:
                        decisions.pop(i, None)
                    else:
                        decisions[i] = new
                    st.rerun()
        if result["rejected"]:
            with st.expander(f"{len(result['rejected'])} finding(s) rejected by the grounding check"):
                st.dataframe(pd.DataFrame([{"reason": r["reason"], "type": r["finding"].get("error_type"),
                                            "requirement": r["finding"].get("requirement_id")} for r in result["rejected"]]),
                             use_container_width=True, hide_index=True)

with tab_fix:
    if corr:
        c1, c2 = st.columns([3, 2])
        with c1:
            diff_view(state["generated"], corr.corrected_text)
        with c2:
            st.dataframe(pd.DataFrame([{"#": r.finding_index, "type": r.error_type.replace("_", " "), "action": r.action,
                                        "status": r.status.replace("_", " ")} for r in corr.records]),
                         use_container_width=True, hide_index=True)
    else:
        st.info("Nothing to correct.")

with tab_dl:
    if corr:
        report = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "case": state["case"], "reviewer": result["reviewer"],
                  "findings": findings, "rejected": result["rejected"], "usage": u,
                  "corrections": [r.__dict__ for r in corr.records], "decisions": {str(k): v for k, v in decisions.items()},
                  "corrected_document": corr.corrected_text}
        md = [f"# Review report – {state['case']}", "", f"Reviewer: {result['reviewer']}  ", f"Findings: {len(findings)}  ",
              f"Applied: {n_applied} · Pending approval: {n_pending}", "", "| # | Type | Requirement | Correction | Status |",
              "|---|---|---|---|---|"]
        for r in corr.records:
            f = findings[r.finding_index]
            c = f["suggested_correction"]
            md.append(f"| {r.finding_index} | {r.error_type} | {f['requirement_id'] or '–'} | {c['action']}: "
                      f"{(c['find'] or c['replace_with'])[:60].replace('|', '/')} | {r.status} |")
        md += ["", "## Corrected document", "", "```", corr.corrected_text, "```"]
        d1, d2, d3 = st.columns(3)
        d1.download_button("Download JSON report", json.dumps(report, indent=2), f"review_{state['case']}.json", "application/json",
                           use_container_width=True, type="primary")
        d2.download_button("Download markdown report", "\n".join(md), f"review_{state['case']}.md", "text/markdown", use_container_width=True)
        ext = "json" if corr.corrected_text.lstrip().startswith("{") else "md"
        d3.download_button("Download corrected document", corr.corrected_text, f"corrected_{state['case']}.{ext}", use_container_width=True)
        st.markdown("\n".join(md[:8 + len(corr.records)]))
    else:
        st.info("Run a review with findings to build a report.")
