---
name: regression-testing
description: Run the test suite and the eval regression gate, and explain any failure. Use before saying work is done, after any change to reviewers/, prompts/, correction_engine/ or datasets/.
---
# Regression testing

1. `.venv/bin/ruff check .`
2. `.venv/bin/python -m pytest -q` and report the exact pass count from the output.
3. `.venv/bin/python -m evaluations.run_evals --reviewers deterministic --check` (free).
4. If a prompt file changed and an API key is set, ask before running
   `python -m evaluations.run_evals --reviewers <version> --check` (paid).
5. On a threshold failure, open `evaluations/results/<split>/<reviewer>.json`, compare to the previous
   committed version with `git diff`, and find the cases that changed. Explain the cause before changing
   any threshold. Thresholds move down only with a written reason in `docs/DESIGN_DECISIONS.md`.

Never report numbers that did not come from a run in this session.
