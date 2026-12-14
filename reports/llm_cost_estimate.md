# Estimated LLM evaluation cost (NOT measured)

These are planning estimates. No model was called. Real token counts and cost are recorded by
`python -m evaluations.run_evals` and replace these numbers once a key is set.

**Assumptions**

- Input tokens = characters of the real rendered prompts / 4 (tokenizer may differ by about +/-25%).
- Output tokens per call (findings JSON + hidden reasoning at effort `low`): low 800, typical 2,000, high 4,000.
- One call per case, no repair retries (a retry adds roughly one more call for that case).
- Prices per million tokens (input / output): `claude-opus-5-5` $4.00 / $20.00, `claude-sonnet-5-5` $2.00 / $10.00, `claude-haiku-5-5` $0.10 / $0.50.

## Full run: 3 prompt versions x 40 cases = 120 calls

| Model | Input tokens (est.) | Low | Typical | High |
|---|---|---|---|---|
| `claude-opus-5-5` | 204,809 | $2.74 | $5.62 | $10.42 |
| `claude-sonnet-5-5` | 204,809 | $1.37 | $2.81 | $5.21 |
| `claude-haiku-5-5` | 204,809 | $0.07 | $0.14 | $0.26 |

## Per prompt version and split (typical scenario)

| Prompt | Split | Calls | Input tokens (est.) | `claude-opus-5-5` | `claude-sonnet-5-5` | `claude-haiku-5-5` |
|---|---|---|---|---|---|---|
| v1 | dev | 20 | 10,007 | $0.840 | $0.420 | $0.021 |
| v1 | held_out | 20 | 9,728 | $0.839 | $0.419 | $0.021 |
| v2 | dev | 20 | 28,899 | $0.916 | $0.458 | $0.023 |
| v2 | held_out | 20 | 28,618 | $0.914 | $0.457 | $0.023 |
| v3 | dev | 20 | 63,919 | $1.056 | $0.528 | $0.026 |
| v3 | held_out | 20 | 63,638 | $1.055 | $0.527 | $0.026 |
