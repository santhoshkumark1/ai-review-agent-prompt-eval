---
name: code-review
description: Review a change to this repository against its safety and honesty rules. Use when asked to review a diff or before committing.
---
# Code review checklist

Read the diff (`git diff` / `git diff --staged`), then check:

- **Grounding**: every LLM finding still passes `reviewers/grounding.py` before it reaches users. No new code
  path returns model output without validation through `schemas/findings.py`.
- **Corrections**: the correction engine edits items, never regenerates the document; deletions and
  low-confidence edits still need approval; the source-copy and untouched-line guards are intact.
- **Secrets and logs**: keys only from env vars; no document text, prompts or model replies in logs.
- **Evaluation honesty**: no hard-coded scores; "not measured" stays "not measured"; held-out data is not
  used in prompts; `evaluations/scoring.py` does not import reviewer code.
- **Tests**: new behaviour has a test; error paths (malformed JSON, API failure, bad input) are covered.
- **Readability**: an associate engineer can follow it; prefer a small function over a framework.

Output: a short list of problems ordered by severity, each with file:line and a suggested fix.
