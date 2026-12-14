---
name: prompt-optimization
description: Improve a reviewer prompt in prompts/ using only dev cases, then confirm on held-out. Use when asked to tune, fix or add a prompt version.
---
# Prompt optimization

Goal: raise F1 on the **dev** split without hurting precision, then check once on held-out.

1. Read the current numbers: `reports/eval_summary.md` and `evaluations/results/dev/<version>.json`.
2. List the dev failures for the version (`false_negatives`, `false_positives`, `rejected_reasons`). Group them by
   error type. Pick the biggest group.
3. Write the smallest prompt change that targets that group (a clearer definition, a constraint, or one dev
   example). Never paste text from `datasets/held_out/` into a prompt. `tests/test_prompts.py` enforces this.
4. Save it as a **new** version file (`prompts/v4_<name>.md`) with front matter `version`, `name`, `description`.
   Do not edit an old version in place: old results must stay comparable.
5. Run dev only: `python -m evaluations.run_evals --reviewers v4 --split dev` (paid; ask first).
6. Keep the change only if dev F1 goes up and FP does not go up. Then run held-out once and report both.
7. Update `evaluations/thresholds.yaml` with a floor a little below the new held-out result.

Report: what changed, why, dev before/after, held-out result, cost of the runs.
