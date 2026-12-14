"""Prompt versions: read the three templates and compare them side by side."""
from __future__ import annotations

import difflib
import hashlib

import pandas as pd
import streamlit as st
from ui import page_header, section

from reviewers.prompts import list_prompts

page_header("Prompt Versions", "The three prompt strategies are plain files in prompts/, versioned with git.",
            pills=[("V1 zero-shot · V2 structured · V3 few-shot", "ok"), ("V3 examples come only from dev cases", "ok")])

prompts = list_prompts()
section("Overview")
st.dataframe(pd.DataFrame([{
    "Version": p.version, "Name": p.name, "File": f"prompts/{p.path.name}", "Characters": len(p.system) + len(p.user),
    "Approx. tokens (chars/4)": (len(p.system) + len(p.user)) // 4,
    "SHA-256": hashlib.sha256(p.path.read_bytes()).hexdigest()[:12], "Description": p.description,
} for p in prompts.values()]), use_container_width=True, hide_index=True)
st.caption("Token counts here are a rough size guide (characters ÷ 4). Measured token usage per run is on the Evaluation Dashboard.")

section("Read a template")
v = st.segmented_control("Version", list(prompts), default="v2") or "v2"
c1, c2 = st.columns(2)
with c1:
    st.markdown("**System**")
    st.code(prompts[v].system, language="markdown", wrap_lines=True)
with c2:
    st.markdown("**User**")
    st.code(prompts[v].user, language="markdown", wrap_lines=True, height=520)

section("Compare two versions", "unified diff of the user message")
a, b = st.columns(2)
left = a.selectbox("From", list(prompts), index=0)
right = b.selectbox("To", list(prompts), index=min(1, len(prompts) - 1))
diff = difflib.unified_diff(prompts[left].user.splitlines(), prompts[right].user.splitlines(), left, right, lineterm="")
st.code("\n".join(diff) or "(no differences)", language="diff", height=420)
