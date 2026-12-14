# Design decisions

Short notes on the choices that shape this project, and what changed while building it.

## 1. Two independent reviewers, one contract
Both reviewers return the same `Finding` model (`schemas/findings.py`). That makes them directly comparable
in the eval harness, and lets the correction engine and the UI ignore which reviewer produced a finding.

## 2. Validate twice: schema, then facts
An LLM reply has to pass two gates:
1. **Pydantic** – right fields, allowed error type, confidence in 0–1, an action that makes sense for the
   error type (a missing requirement cannot be fixed with a delete). Bad findings are dropped one by one,
   so one broken finding does not throw away the rest.
2. **Grounding** (`reviewers/grounding.py`) – quotes must exist in the documents, the requirement ID must
   exist, a "missing" requirement must really be missing, a corrected value must come from the source, and
   so on. This is what stops invented errors and unsupported corrections.

The deterministic findings go through the same grounding check. During the build this caught a real bug:
JSON items were quoted in compact form, which is not a literal substring of the pretty-printed document,
and the regression gate failed until the check accepted both layouts.

## 3. Edit, don't regenerate
The correction engine applies one small edit per finding and checks that every line no finding targeted is
byte-for-byte unchanged. It refuses a result that equals the source document, and refuses any single edit
that would rewrite most of the document. Only a missing requirement brings source text in, one item at a time.

Deletions, low-confidence findings (< 0.7), whole-line rewrites and edits whose target text appears in more
than one place wait for a person to approve them.

## 4. Prompt versions are files
`prompts/v1_zero_shot.md`, `v2_structured.md`, `v3_few_shot.md` are plain markdown with YAML front matter.
They are loaded at runtime, versioned with git, hashed into every eval result, and checked by tests
(`tests/test_prompts.py`). A new idea becomes a new file, so old results stay comparable.

V3's examples come only from dev cases (dev_14, dev_09, dev_13). A test fails if any held-out product title
or requirement text appears in a prompt.

## 5. Dataset built from edit lists
`datasets/build_cases.py` starts from a faithful copy of each requirement set and applies hand-written edits.
Each edit also writes the reference finding and a fix check, so expected answers never come from a reviewer.
Inputs and expectations are stored in separate folders.

**Change made after the first run:** the first version of the dataset only contained problems that the
deterministic rules were written to catch, and the rules scored very high. Before any LLM run, the complex
cases in both splits were made harder with realistic drift that has no number to compare: meaning flips
("no late fees" → "a $1 daily late fee", "before" → "after", "Monday" → "Friday"), and items with no ID.
The deterministic F1 dropped (dev 0.97 → 0.93, held-out 0.96 → 0.92), which is the more honest picture.

## 6. Scoring is independent
`evaluations/scoring.py` has its own small parser and does not import reviewer code. A predicted finding
matches a reference finding when the error type matches and the requirement ID matches (or, for findings
without an ID, the quoted text overlaps). Correction accuracy applies a reviewer's own suggestions with every
approval granted and then tests each reference problem on the corrected document.

## 7. Model and cost settings
Default provider is Anthropic with `claude-opus-5-5` at `effort=low` (reviewing a short document does not
need deep reasoning, and low effort keeps latency and cost down). OpenAI is supported through the same
interface; its model and prices are set in env vars rather than hard-coded. Network errors and rate limits
are retried by the provider SDK with backoff; malformed JSON gets one repair retry; anything still failing
returns an `error` instead of crashing.

## 8. "Not measured" is a real state
When no API key is set, LLM evals are saved as `not_measured` and every table and chart says so. A run
without a key never overwrites earlier measured results.

## Known limitations
- The dataset is small (40 cases, ~100 reference findings) and synthetic, and it was written by the same
  person who wrote the deterministic rules. The deterministic score is therefore optimistic.
- Requirements must follow the `REQ-XX | Category | Statement` layout. Free-form specs are out of scope.
- The deterministic reviewer cannot read meaning: it misses meaning flips without numbers, values written
  as words ("ten minutes"), and claims that are not split off by a comma or marker word.
- When a promise word is buried inside a sentence, the deterministic fix removes only the word, which can
  leave an awkward sentence; those cases fail the correction check.
- Matching uses the requirement ID, so a correct finding filed under the wrong ID counts as both a false
  positive and a false negative.
