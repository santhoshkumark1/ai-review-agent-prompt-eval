# AI Review Agent – Prompt Engineering & Evaluation Platform

Checks an AI-generated document against the requirements it was generated from, finds where it drifted,
suggests small, safe corrections, and measures which reviewing approach works best: plain Python rules or
an LLM with three different prompt strategies.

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

All numbers come from `python -m evaluations.run_evals` on 2026-12-14 and are saved in
`evaluations/results/` (full tables in [`reports/eval_summary.md`](reports/eval_summary.md)).

| Split | Reviewer | Precision | Recall | F1 | FP | FN | Correction accuracy | Mean latency | Cost |
|---|---|---|---|---|---|---|---|---|---|
| dev (20 cases, 49 problems) | Deterministic | 100.0% | 87.8% | 93.5% | 0 | 6 | 85.7% | 0.2 ms | $0 |
| held-out (20 cases, 54 problems) | Deterministic | 100.0% | 85.2% | 92.0% | 0 | 8 | 83.3% | 0.2 ms | $0 |
| dev / held-out | LLM V1, V2, V3 | **not measured** | | | | | | | |

**LLM results are not measured yet:** no API key was available when these runs were made. The LLM
reviewer, its retries and its grounding are covered by tests with a clearly labelled offline fake client,
but no model scores are reported until real calls are made. To measure them, add a key to `.env` and run
`make eval-llm` (about 120 calls on `claude-opus-5-5` at low effort).

### Estimated LLM cost (assumption, not measured)

`make estimate` prices a full LLM run without calling any model. Input tokens come from the real rendered
prompts for all 40 cases (characters / 4, so about ±25%). Output tokens per call are an **assumption**
(low 800, typical 2,000, high 4,000, including hidden reasoning at effort `low`). Full table:
[`reports/llm_cost_estimate.md`](reports/llm_cost_estimate.md).

| Full run: 3 prompts x 40 cases = 120 calls | Input tokens (est.) | Low | Typical | High |
|---|---|---|---|---|
| `claude-opus-5-5` ($4 / $20 per M tokens) | ~205K | $2.74 | $5.62 | $10.42 |
| `claude-sonnet-5-5` ($2 / $10) | ~205K | $1.37 | $2.81 | $5.21 |
| `claude-haiku-5-5` ($0.10 / $0.50) | ~205K | $0.07 | $0.14 | $0.26 |

V3 (few-shot) sends about 6x the input of V1 (~64K vs ~10K tokens per split), but on Opus the output side
dominates, so V3 costs only about 25% more per run. These are planning numbers; the real token counts and
cost are recorded per run by `run_evals` and will replace them.

What the deterministic reviewer misses (held-out): meaning changes with no number ("before" → "after",
"hospitals" → "shopping centers", "only at marked docking stations" → "at any public bike rack"), values
written another way ("3 PM" for "15:00", "thirty days"), a savings claim with no comma or marker word, and a
free-text superlative ("the fastest in the industry"). Every failed case is listed in the report.

![Comparison charts](reports/charts/reviewer_comparison.png)
![Recall by error type](reports/charts/recall_by_error_type_held_out.png)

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

- **LLM results not measured yet** (no API key at run time). Only the *cost* is estimated (clearly labelled);
  no LLM precision, recall or F1 is estimated.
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
