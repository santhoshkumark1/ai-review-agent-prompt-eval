# How I built this with an AI coding assistant

I built this project using Claude Code as my coding assistant. I set the requirements, the safety rules and
the build order, reviewed the output at each step, and decided what to keep or change. The assistant
helped me write code, tests and docs faster.

## How I worked

1. **Spec first.** I wrote the full requirement list (inputs, 8 error types, two reviewers, three prompt
   strategies, correction rules, datasets, metrics, UI, API, tests) and a set of guardrails: never invent
   scores, never use held-out data for tuning, keys only from env vars, no real company content.
2. **Plan before code.** The first step was `docs/IMPLEMENTATION_PLAN.md`, then a fixed build order:
   schemas and deterministic rules → LLM reviewer → correction engine → prompts → datasets → eval
   harness → UI.
3. **Small steps, each one run.** After each component I ran it on a sample before moving on (for example,
   the deterministic reviewer on a hand-made document with 10 planted problems).
4. **Let the checks push back.** The regression gate caught a grounding bug with JSON quotes (see
   `DESIGN_DECISIONS.md` §2). The first deterministic scores looked too good, so I made the dataset harder
   before running any LLM evals (§5).
5. **Honest reporting.** Every number in the README comes from a saved run. Without an API key, LLM rows
   say "not measured".

## Project tooling for the assistant

- `CLAUDE.md` – the rules the assistant must follow in this repo (grounding, approvals, held-out data,
  no invented numbers, secrets).
- `.claude/settings.json` – allows the free test/eval commands, asks before paid LLM evals, blocks reading
  `.env` and `git push`.
- `.claude/skills/` – reusable workflows:
  - `prompt-optimization` – tune a prompt on dev only, add it as a new version, confirm once on held-out.
  - `eval-dataset-generation` – add cases through edit lists so expected answers stay independent.
  - `regression-testing` – lint, tests, eval gate; explain failures before touching thresholds.
  - `code-review` – checklist for grounding, corrections, secrets, eval honesty and tests.
