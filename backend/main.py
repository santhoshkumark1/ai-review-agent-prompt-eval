"""FastAPI service: review documents, generate corrections, run evaluations, fetch results.

    uvicorn backend.main:app --reload

If REVIEW_API_KEY is set, every endpoint except /health needs the header `X-API-Key: <value>`.
"""
from __future__ import annotations

import hmac
import logging
import os
import threading
import uuid
from collections import OrderedDict
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from backend.logging_config import setup_logging
from backend.service import ParseError, run_corrections, run_review
from evaluations.harness import evaluate, load_results
from evaluations.report import comparison_rows, write_reports
from reviewers.llm_client import llm_available
from reviewers.parsing import MAX_DOC_CHARS
from reviewers.prompts import PromptError, list_prompts
from schemas.findings import Finding, ReviewResult

load_dotenv()
setup_logging()
log = logging.getLogger("ai_review_agent.api")

app = FastAPI(title="AI Review Agent", version="1.0.0",
              description="Detect inconsistencies between a source requirements document and a generated document.")

MAX_STORED_REVIEWS = 200
_reviews: OrderedDict[str, dict] = OrderedDict()
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("REVIEW_API_KEY")
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="missing or invalid X-API-Key")


# ---------------- request / response models ----------------

class ReviewRequest(BaseModel):
    source: str = Field(min_length=1, max_length=MAX_DOC_CHARS)
    generated: str = Field(min_length=1, max_length=MAX_DOC_CHARS)
    reviewer: Literal["deterministic", "llm"] = "deterministic"
    prompt_version: Literal["v1", "v2", "v3"] = "v2"


class ReviewResponse(BaseModel):
    review_id: str
    result: ReviewResult
    injection_warnings: list[str]


class CorrectionRequest(BaseModel):
    source: str = Field(min_length=1, max_length=MAX_DOC_CHARS)
    generated: str = Field(min_length=1, max_length=MAX_DOC_CHARS)
    findings: list[Finding] | None = Field(default=None, max_length=100)
    review_id: str | None = None
    decisions: dict[int, bool] = Field(default_factory=dict, description="finding index -> approved?")


class CorrectionRecordOut(BaseModel):
    finding_index: int
    error_type: str
    requirement_id: str | None
    action: str
    status: str
    reason: str
    before: str
    after: str
    needs_approval: bool


class CorrectionResponse(BaseModel):
    corrected_text: str
    records: list[CorrectionRecordOut]
    pending_approval: int


class EvalRequest(BaseModel):
    reviewers: list[Literal["deterministic", "v1", "v2", "v3"]] = Field(default=["deterministic"], min_length=1)
    splits: list[Literal["dev", "held_out"]] = Field(default=["dev", "held_out"], min_length=1)


# ---------------- endpoints ----------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "llm_configured": llm_available(), "provider": os.getenv("LLM_PROVIDER", "anthropic")}


@app.get("/prompts", dependencies=[Depends(require_key)])
def prompts() -> list[dict]:
    return [{"version": p.version, "name": p.name, "description": p.description, "file": p.path.name} for p in list_prompts().values()]


@app.post("/review", response_model=ReviewResponse, dependencies=[Depends(require_key)])
def review(req: ReviewRequest) -> ReviewResponse:
    try:
        result, warnings = run_review(req.source, req.generated, req.reviewer, req.prompt_version)
    except ParseError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except PromptError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    review_id = uuid.uuid4().hex[:12]
    with _lock:
        _reviews[review_id] = {"result": result, "source_len": len(req.source)}
        while len(_reviews) > MAX_STORED_REVIEWS:
            _reviews.popitem(last=False)
    return ReviewResponse(review_id=review_id, result=result, injection_warnings=warnings)


@app.get("/reviews/{review_id}", response_model=ReviewResult, dependencies=[Depends(require_key)])
def get_review(review_id: str) -> ReviewResult:
    item = _reviews.get(review_id)
    if not item:
        raise HTTPException(status_code=404, detail="review not found")
    return item["result"]


@app.post("/corrections", response_model=CorrectionResponse, dependencies=[Depends(require_key)])
def corrections(req: CorrectionRequest) -> CorrectionResponse:
    findings = req.findings
    if findings is None:
        stored = _reviews.get(req.review_id or "")
        if not stored:
            raise HTTPException(status_code=422, detail="provide findings or a known review_id")
        findings = stored["result"].findings
    try:
        res = run_corrections(req.source, req.generated, findings, req.decisions)
    except ParseError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except RuntimeError as e:  # CorrectionError: a safety guard stopped the edit
        raise HTTPException(status_code=409, detail=str(e)) from e
    return CorrectionResponse(corrected_text=res.corrected_text, records=[CorrectionRecordOut(**r.__dict__) for r in res.records],
                              pending_approval=len(res.pending))


def _run_job(job_id: str, req: EvalRequest) -> None:
    try:
        for rv in req.reviewers:
            for split in req.splits:
                out = evaluate(rv, split)
                _jobs[job_id]["runs"].append({"reviewer": rv, "split": split, "status": out["status"], "summary": out.get("summary")})
        write_reports()
        _jobs[job_id]["status"] = "done"
    except Exception as e:  # noqa: BLE001 - report any failure to the caller instead of crashing the worker
        log.exception("evaluation job failed")
        _jobs[job_id].update(status="failed", error=type(e).__name__)


@app.post("/evaluations/run", status_code=202, dependencies=[Depends(require_key)])
def run_evaluations(req: EvalRequest) -> dict:
    job_id = uuid.uuid4().hex[:12]
    _jobs[job_id] = {"job_id": job_id, "status": "running", "runs": [], "request": req.model_dump()}
    threading.Thread(target=_run_job, args=(job_id, req), daemon=True).start()
    return {"job_id": job_id, "status": "running"}


@app.get("/evaluations/jobs/{job_id}", dependencies=[Depends(require_key)])
def eval_job(job_id: str) -> dict:
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="job not found")
    return _jobs[job_id]


@app.get("/evaluations/results", dependencies=[Depends(require_key)])
def eval_results() -> list[dict]:
    return comparison_rows()


@app.get("/evaluations/results/{split}/{reviewer}", dependencies=[Depends(require_key)])
def eval_result(split: Literal["dev", "held_out"], reviewer: Literal["deterministic", "v1", "v2", "v3"]) -> dict:
    data = load_results().get((split, reviewer))
    if not data:
        raise HTTPException(status_code=404, detail="no saved results for that reviewer and split")
    return data
