---
name: eval-dataset-generation
description: Add or change synthetic evaluation cases through datasets/cases_spec.py. Use when asked to add test cases, cover a new error type, or make the dataset harder.
---
# Eval dataset generation

Cases are built from edit lists, so expected answers come from the edits, not from any reviewer.

1. Requirement sets live in `datasets/domains.py`. Dev and held-out use **different** fictional products.
   Write original content only: no real companies, employers or take-home material.
2. Add a case dict to `DEV_CASES` or `HELD_OUT_CASES` in `datasets/cases_spec.py`:
   `{"id", "domain", "difficulty": simple|complex|clean, "format": markdown|json, "description", "edits": [...]}`.
   Edit kinds are documented in `datasets/build_cases.py` (value, value_words, category, drop, invent, dup,
   move, format_id, format_line, claim, prose_claim, para).
3. Rebuild: `python -m datasets.build_cases`. Inputs go to `datasets/<split>/cases/`, expectations to
   `datasets/<split>/expected/` (separate files, never read by reviewers).
4. Open the generated files and read them like a reviewer would: is each planted problem real and
   unambiguous? Is the fix check (`check`) testing the right thing?
5. Run `pytest -q tests/test_metrics.py` and the deterministic eval. A held-out case must never be used to
   tune prompts; if you look at held-out failures, say so in `docs/DESIGN_DECISIONS.md`.
