# Implementation plan

Written before any code, on 2026-12-14. It records the design choices made up front; `docs/DESIGN_DECISIONS.md`
records what changed while building.

## 1. The problem in one sentence

An LLM turned a requirements document into a derived document (a checklist, a spec, a JSON export). Before
anyone trusts it, we want to know where it drifted from the source, fix only those spots, and measure which
reviewing approach catches the most real problems with the fewest false alarms.

## 2. Document model

Both inputs are parsed into a list of **items** so the reviewers can compare like with like.

* **Source requirements document** (markdown). Requirements are lines of the form
  `REQ-01 | Category | Statement`, in a `## Requirements` section. An optional `## Output rules` section
  states the format the generated document must follow.
* **Generated document** in one of two formats:
  * markdown: `- **REQ-01** (Category): Statement`
  * JSON: `{"items": [{"id": "REQ-01", "category": "...", "statement": "..."}]}`

Generated items are matched to source items by ID first, then by text similarity (so items whose ID was
dropped or mangled can still be matched).

## 3. Error types and how the deterministic reviewer detects them

| Error type | Deterministic rule |
|---|---|
| missing_requirement | a source item with no matched generated item |
| invented_content | a generated item that matches no source item |
| incorrect_ordering | matched items not in the longest in-order run of source positions |
| duplicate_information | two generated items matched to the same source item |
| inconsistent_value | normalized numbers / dates / money / percentages differ |
| incorrect_categorization | matched item's category differs from the source category |
| formatting_difference | same normalized value but different surface form, or item line/ID breaks the format rules |
| unsupported_claim | a sentence in a matched item that the source statement does not support |

## 4. Components (build order)

1. `schemas/` – Pydantic models: `ErrorType`, `Finding`, `Correction`, `ReviewResult`, dataset case models.
2. `reviewers/parsing.py`, `reviewers/deterministic.py` – parsing, matching, the 8 rules.
3. `reviewers/llm_client.py`, `reviewers/llm_reviewer.py` – provider client interface, retries with backoff,
   JSON extraction, Pydantic validation, one repair retry on malformed output.
4. `reviewers/grounding.py` – rejects findings whose evidence is not in the inputs, whose requirement ID does
   not exist, or whose correction is not supported by the source.
5. `correction_engine/` – surgical edits per finding (replace a value, fix a category, move, insert one
   item, delete). Deletions, low-confidence and multi-candidate edits wait for human approval. A guard
   refuses any result that equals the source text.
6. `prompts/v1_zero_shot.md`, `v2_structured.md`, `v3_few_shot.md` + `prompts/registry.yaml`.
7. `datasets/dev/` and `datasets/held_out/` – 20+ cases each; inputs in `cases/`, expectations in
   `expected/` (separate files). Few-shot examples in V3 come only from dev cases.
8. `evaluations/` – harness (precision, recall, F1, FP, FN, correction accuracy, latency, tokens, cost),
   comparison tables (CSV + markdown), charts (PNG), regression thresholds (`evaluations/thresholds.yaml`)
   checked in CI.
9. `backend/` – FastAPI: `/review`, `/correct`, `/evaluations/run`, `/evaluations/latest`, `/health`.
10. `app/` – Streamlit: compare documents, choose reviewer + prompt version, highlighted findings,
    approve/reject, downloads, eval dashboard. Reuses the "Signal" theme from the previous project.
11. Tests, docs, `.claude/skills/`, CI, Dockerfile, screenshots.

## 5. Honesty rules

* No LLM score is reported unless it came from real API calls; otherwise it is shown as "not measured".
* The offline fake client exists only for tests and is labelled as such everywhere it appears.
* Held-out cases are never read while writing or tuning prompts.
* Test counts and eval numbers in the README are copied from real runs.
