PY=.venv/bin/python

setup:
	python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

data:      ## rebuild the synthetic cases from datasets/cases_spec.py
	$(PY) -m datasets.build_cases

test:
	$(PY) -m pytest -q

lint:
	.venv/bin/ruff check .

eval:      ## deterministic reviewer only (free, no API key)
	$(PY) -m evaluations.run_evals --reviewers deterministic --check

estimate:  ## estimated LLM eval cost (free, no model calls)
	$(PY) -m evaluations.estimate_cost

eval-llm:  ## all prompt versions; makes paid API calls
	$(PY) -m evaluations.run_evals --reviewers deterministic,v1,v2,v3 --check

regression:
	$(PY) -m evaluations.regression

api:
	.venv/bin/uvicorn backend.main:app --reload --port 8000

app:
	.venv/bin/streamlit run app/Review.py
