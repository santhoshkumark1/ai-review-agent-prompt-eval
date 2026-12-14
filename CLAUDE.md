# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is
A review agent that compares a source requirements document with a generated document (markdown or JSON),
detects 8 kinds of inconsistency, suggests targeted corrections, and measures a deterministic reviewer
against three prompt versions on synthetic dev and held-out datasets. All case content is synthetic.

## Commands
- Setup `make setup` · tests `make test` · lint `make lint`
- Free eval + regression gate: `make eval` · paid LLM eval: `make eval-llm` (ask the user first)
- Rebuild datasets: `make data` · API: `make api` · UI: `make app`

## Rules
- Every LLM finding goes through `schemas/findings.py` (Pydantic) and `reviewers/grounding.py` before use.
- The correction engine makes small edits only; deletions and ambiguous edits wait for human approval.
- Prompts are versioned files in `prompts/`. Add a new version instead of editing an old one.
- Never use `datasets/held_out/` content in prompts or for tuning.
- `evaluations/scoring.py` must not import reviewer code (it is the ground truth).
- Never invent scores or test counts. Unmeasured results are shown as "not measured".
- Keys come from env vars (`.env`, never committed). Do not read or print `.env`. Never log document text.
- Python 3.11, ruff, type hints on public functions, docstrings that explain why.

## Skills (.claude/skills)
`prompt-optimization`, `eval-dataset-generation`, `regression-testing`, `code-review`.
