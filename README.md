# AI Review Agent – Prompt Engineering & Evaluation Platform

Checks an AI-generated document against the requirements it was generated from, finds where it drifted,
suggests small, safe corrections, and measures which reviewing approach works best: plain Python rules or
an LLM with three different prompt strategies.

**Headline result (measured, held-out set, 20 cases):** the few-shot prompt (V3) reaches **95.4% F1**, against 92.0%
for hand-written rules and 28.1% for a zero-shot prompt on the same model. A full run of all three prompts costs about
$1 (OpenAI `gpt-6.2-sol`). Details in [Measured evaluation results](#measured-evaluation-results).

![Review overview](screenshots/01_review_overview.png)

## Business problem

Teams increasingly use LLMs to turn approved requirements into derived documents: build checklists, test
plans, JSON exports for other tools. The output usually looks right, but it can quietly drop a requirement,
change a number, add a promise nobody approved, or file an item under the wrong category. Reviewing by hand
is slow and inconsistent.

This project answers three practical questions:
1. **What is wrong?** Detect 8 kinds of inconsistency, with quotes from both documents as evidence.
2. **How do we fix it safely?** Apply small targeted edits; anything risky waits for a person.
3. **Which approach should we trust?** Measure rules vs. three prompt versions on the same cases, including
   held-out cases never used for prompt work, with precision, recall, correction accuracy, latency and cost.

## Features

- **Two inputs:** a source requirements document (`REQ-01 | Category | Statement`) and a generated document
  in markdown (`- **REQ-01** (Category): Statement`) or JSON.
- **8 error types:** missing requirement, invented content, incorrect ordering, duplicate information,
  inconsistent value, incorrect categorization, formatting difference, unsupported claim.
- **Two independent reviewers:** deterministic Python rules, and an LLM reviewer driven by versioned prompts.
- **Validated output:** every LLM finding is parsed with Pydantic (error type, source evidence, generated
  evidence, confidence, suggested correction) and then **grounded** against the real inputs. Invented errors,
  made-up quotes, unknown requirement IDs and unsupported corrections are rejected with a reason.
- **Correction engine:** surgical edits (replace a value, fix a category, move, insert one item, delete).
  Deletions, low-confidence and ambiguous edits need approval. Guards stop it from copying the source or
  touching lines no finding targeted.
- **Safe failure handling:** SDK retries with backoff for network/rate-limit errors, one repair retry for
  malformed JSON, and a clean `error` result instead of a crash.
- **Security:** prompt-injection detection and tests, input size limits, keys from env vars only, optional
  `X-API-Key` on the API, and logs that never contain document text and scrub anything key-like.
- **Evaluation harness:** 20 dev + 20 held-out synthetic cases, precision/recall/F1, false positives and
  negatives, correction accuracy, latency, tokens, cost, per-error-type and per-difficulty breakdowns,
  failed-case lists, CSV/markdown tables and PNG charts.
- **Prompt regression gate:** thresholds in `evaluations/thresholds.yaml`, enforced in CI.
- **Streamlit app** and **FastAPI service**.

## Architecture

```
            source.md ─┐                          ┌──────────── prompts/v1|v2|v3.md
                       ▼                          ▼
 generated.md/json ─► parsing ──► reviewer ──► Pydantic schema ──► grounding check ──► findings
                     (items)     rules │ LLM    (drop invalid)     (drop unsupported)      │
                                       │                                                   ▼
                                       │                         correction engine ◄── approvals
                                       │                         (targeted edits, guards)   │
                                       ▼                                                    ▼
                              evaluation harness ◄── datasets/{dev,held_out}/expected   corrected doc
                              (scoring.py is independent of reviewer code)               + reports
                                       │
                         reports/ tables + charts ──► regression gate (CI)
```

| Folder | What's inside |
|---|---|
| `schemas/` | Pydantic models: `Finding`, `Correction`, `ReviewResult`, dataset models |
| `reviewers/` | parsing, value normalization, deterministic rules, LLM client + reviewer, grounding, prompt loader |
| `correction_engine/` | targeted edits, approval policy, safety guards |
| `prompts/` | the three prompt versions as markdown files |
| `datasets/` | requirement sets, case edit lists, builder; built cases in `dev/` and `held_out/` |
| `evaluations/` | harness, independent scoring, report builder, regression gate, saved results |
| `backend/` | FastAPI app, shared service layer, redacting logging |
| `app/` | Streamlit UI (Review, Evaluation Dashboard, Prompt Versions) |
| `tests/` | pytest suite |
| `reports/` | generated tables and charts |
| `docs/` | plan, design decisions, AI-assisted process, screenshot script |
| `.claude/` | project rules and reusable Claude Code skills |

## The three prompt strategies

| Version | File | Strategy |
|---|---|---|
| V1 | `prompts/v1_zero_shot.md` | Basic zero-shot: one instruction, the error type names and the JSON field names. No definitions or rules. |
| V2 | `prompts/v2_structured.md` | Structured: role, a definition per error type, numbered rules (quote exactly, one finding per problem, minimal corrections), the exact output schema, documents in tags, injection warning. |
| V3 | `prompts/v3_few_shot.md` | Few-shot: V2's rules plus business context, explicit constraints (rewording is not an error, meaning flips count as value errors, an ID reused for unrelated content is missing + invented) and three worked examples taken **only from dev cases**. |

Pick a version in the app's sidebar, through the API (`prompt_version`), or with
`python -m evaluations.run_evals --reviewers v1,v2,v3`. The Prompt Versions page shows each template and a
diff between any two.

## Deterministic vs. AI reviewer

| | Deterministic rules | LLM reviewer |
|---|---|---|
| How | Parse items, match by ID then word overlap, compare normalized values, longest in-order run for ordering, clause rules for claims | Prompt + JSON output, validated and grounded |
| Strengths | Instant, free, repeatable, never invents a quote | Understands meaning: flips without numbers, values in words, subtle claims |
| Weaknesses | Misses meaning changes with no number, values written as words, claims without a comma or marker word | Costs money and seconds per document; can invent or mis-file findings (caught by grounding) |
| Output | Same `Finding` schema | Same `Finding` schema |

## Measured evaluation results

All numbers come from `python -m evaluations.run_evals` on 2026-12-14 and are saved in `evaluations/results/`
(full tables and every failed case in [`reports/eval_summary.md`](reports/eval_summary.md)). The LLM runs used
**OpenAI `gpt-6.2-sol`** (one call per case, default reasoning settings, list price $2 / $10 per million input / output tokens). The whole LLM
evaluation, 3 prompts × 40 cases = 120 calls, cost **$1.08** (measured token counts × list price).

| Split | Reviewer | Precision | Recall | F1 | FP | FN | Correction accuracy | Mean latency | Cost |
|---|---|---|---|---|---|---|---|---|---|
| dev (20 cases, 49 problems) | Deterministic rules | 100.0% | 87.8% | 93.5% | 0 | 6 | 85.7% | 0.2 ms | $0 |
|  | LLM V1 zero-shot | 83.3% | 20.4% | 32.8% | 2 | 39 | 24.5% | 8.8 s | $0.16 |
|  | LLM V2 structured | 96.0% | 98.0% | 97.0% | 2 | 1 | 98.0% | 6.5 s | $0.15 |
|  | LLM V3 few-shot | 96.0% | 98.0% | **97.0%** | 2 | 1 | 98.0% | 6.1 s | $0.22 |
| held-out (20 cases, 54 problems) | Deterministic rules | 100.0% | 85.2% | 92.0% | 0 | 8 | 83.3% | 0.2 ms | $0 |
|  | LLM V1 zero-shot | 90.0% | 16.7% | 28.1% | 1 | 45 | 18.5% | 9.5 s | $0.17 |
|  | LLM V2 structured | 92.7% | 94.4% | 93.6% | 4 | 3 | 92.6% | 6.6 s | $0.15 |
|  | LLM V3 few-shot | 94.5% | 96.3% | **95.4%** | 3 | 2 | 94.4% | 6.6 s | $0.23 |

**What the results show**
- **The prompt matters more than the model.** Same model, same cases: V1 (zero-shot, no schema) scores
  28.1% F1 on held-out, V2 (rules + schema) 93.6%, V3 (few-shot) 95.4%.
- **Why V1 fails: mostly format.** With no schema in the prompt, V1 invented its own labels and fields (error types
  that do not exist, edit actions that are not allowed for the type, confidence written as text). Pydantic validation
  rejected 139 V1 findings across both splits, against 0 for V2 and 3 for V3. The validation
  layer did its job: nothing malformed reached the correction engine.
- **V2 → V3:** few-shot examples lifted held-out recall from 94.4% to 96.3% and caught every value change
  (16/16, V2 13/16), for about 50% more cost per case ($0.0114 vs $0.0077). On dev, V2 and V3 tie.
- **LLM vs rules:** the best prompt beats the rules on recall (+11 points on held-out), but the rules
  never raise a false alarm and cost nothing. The LLM's remaining errors are mostly false "unsupported claim"
  findings: it flags a reworded sentence as a new claim.
- **Held-out vs dev:** V3 drops only 1.6 points of F1 on held-out; V3's examples came from dev cases only.

![Comparison charts](reports/charts/reviewer_comparison.png)
![Cost vs F1](reports/charts/cost_vs_f1.png)
![Recall by error type](reports/charts/recall_by_error_type_held_out.png)

What the deterministic reviewer misses (held-out): meaning changes with no number ("before" → "after",
"hospitals" → "shopping centers", "only at marked docking stations" → "at any public bike rack"), values
written another way ("3 PM" for "15:00", "thirty days"), a savings claim with no comma or marker word, and a
free-text superlative ("the fastest in the industry"). Every failed case is listed in the report.

## Measured test results

```
$ pytest -q
59 passed in 0.64s
```

59 tests (pytest counts each parametrized case) across error detection, Pydantic schemas, prompt handling
and prompt regression rules, LLM failure handling (malformed JSON, API errors, invented findings, prompt
injection), correction logic and guards, evaluation metrics, the regression gate and the cost estimate, and the API endpoints.
`ruff check .` passes.

## Screenshots

All screenshots are 1600×900, one section each (`python docs/take_screenshots.py`).

| | |
|---|---|
| ![Document comparison](screenshots/02_document_comparison.png) | ![Findings and approval](screenshots/03_findings_and_approval.png) |
| Highlighted findings in both documents | Finding cards with evidence, suggested fix and approve/reject |
| ![Corrected document](screenshots/04_corrected_document_diff.png) | ![Report](screenshots/05_report_downloads.png) |
| Line diff of the applied corrections | Downloadable JSON / markdown reports and corrected document |
| ![Eval dashboard](screenshots/06_eval_dashboard.png) | ![Eval charts](screenshots/07_eval_comparison_charts.png) |
| Evaluation dashboard | Comparison table and charts |
| ![Failed cases](screenshots/08_eval_failed_cases.png) | ![Prompt versions](screenshots/09_prompt_versions.png) |
| Every imperfect case, listed | The three prompt templates |

## Install and run

```bash
git clone https://github.com/santhoshkumark1/ai-review-agent.git
cd ai-review-agent
make setup                 # python3.11 venv + requirements-dev.txt
cp .env.example .env       # optional: add ANTHROPIC_API_KEY (or OpenAI settings) for the LLM reviewer
make test                  # pytest
make eval                  # free deterministic eval + regression gate
make app                   # Streamlit UI on http://localhost:8501
make api                   # FastAPI on http://localhost:8000 (docs at /docs)
```

Docker: `docker build -t ai-review-agent . && docker run -p 8000:8000 --env-file .env ai-review-agent`

## API examples

```bash
# Review (deterministic or llm + prompt_version)
curl -s localhost:8000/review -H 'Content-Type: application/json' -d '{
  "source": "## Requirements\nREQ-01 | Retention | Delete logs after 30 days.",
  "generated": "- **REQ-01** (Retention): Delete logs after 14 days.",
  "reviewer": "deterministic"}'
# -> {"review_id": "…", "result": {"findings": [{"error_type": "inconsistent_value", "requirement_id": "REQ-01",
#     "suggested_correction": {"action": "replace", "find": "14 days", "replace_with": "30 days"}, …}]}, …}

# Generate corrections from a stored review; approve finding 0 if it needs approval
curl -s localhost:8000/corrections -H 'Content-Type: application/json' -d '{
  "source": "…", "generated": "…", "review_id": "<id>", "decisions": {"0": true}}'

# Run evaluations in the background, then fetch results
curl -s localhost:8000/evaluations/run -H 'Content-Type: application/json' -d '{"reviewers": ["deterministic"], "splits": ["held_out"]}'
curl -s localhost:8000/evaluations/jobs/<job_id>
curl -s localhost:8000/evaluations/results
curl -s localhost:8000/evaluations/results/held_out/deterministic
```

Other endpoints: `GET /health`, `GET /prompts`, `GET /reviews/{id}`. If `REVIEW_API_KEY` is set, send
`X-API-Key` with every request except `/health`.

## Limitations

- **One LLM run, one model:** each prompt was run once per case on one OpenAI model. LLM output varies between
  runs, so differences of a point or two (for example V2 vs V3 on dev) are within noise. The Anthropic client is
  implemented and tested with a fake client but was not run for these results.
- **Small, synthetic dataset:** 40 cases and 103 reference problems, written by the same person who wrote
  the deterministic rules, so the rules' score is optimistic. Real generated documents will be messier.
- **Fixed input layout:** requirements must be `REQ-XX | Category | Statement` lines; free-form specs are
  out of scope.
- **Deterministic blind spots:** meaning changes without numbers, values written as words, and claims that
  are not split off by a comma or a marker word (see the failed-case lists).
- **Correction check is strict but narrow:** when a promise word sits inside a sentence, the rule-based fix
  removes just the word and can leave an awkward sentence; those cases count as not fixed.
- **Matching by requirement ID:** a correct finding filed under the wrong ID counts as one false positive and
  one false negative.
- **In-memory API state:** stored reviews and eval jobs live in process memory (fine for a demo, not for
  multiple workers).

## How it was built

I designed and built this project using Claude Code as my AI coding assistant: I wrote the requirements and
guardrails, set the build order, reviewed every step and made the design calls; the assistant sped up the
coding, tests and docs. Details, including the project rules and reusable skills in `.claude/`, are in
[`docs/AI_ASSISTED_PROCESS.md`](docs/AI_ASSISTED_PROCESS.md). Design choices and what changed along the way
are in [`docs/DESIGN_DECISIONS.md`](docs/DESIGN_DECISIONS.md).

All requirement sets and cases are original synthetic content about fictional products.
