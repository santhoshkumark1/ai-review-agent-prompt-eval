import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Tests must never call a real LLM or depend on a local .env. Empty values also stop load_dotenv
# (which never overrides existing variables) from filling them in later.
for _key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_MODEL", "REVIEW_API_KEY"):
    os.environ[_key] = ""
os.environ["LLM_PROVIDER"] = "anthropic"

SOURCE = """# Requirements: Test Service
## Output rules
- One item per requirement.
## Requirements
REQ-01 | Notifications | Send an SMS reminder 24 hours before each appointment.
REQ-02 | Security | Store phone numbers encrypted with AES-256.
REQ-03 | Data Retention | Delete reminder logs after 30 days.
REQ-04 | Billing | Charge clinics $1,500 per year for the premium plan.
"""

CLEAN = """# Checklist
- **REQ-01** (Notifications): Send an SMS reminder 24 hours before each appointment.
- **REQ-02** (Security): Store phone numbers encrypted with AES-256.
- **REQ-03** (Data Retention): Delete reminder logs after 30 days.
- **REQ-04** (Billing): Charge clinics $1,500 per year for the premium plan.
"""


@pytest.fixture
def source():
    return SOURCE


@pytest.fixture
def clean():
    return CLEAN


def finding_dict(**overrides):
    base = {
        "error_type": "inconsistent_value", "requirement_id": "REQ-03",
        "source_evidence": "REQ-03 | Data Retention | Delete reminder logs after 30 days.",
        "generated_evidence": "- **REQ-03** (Data Retention): Delete reminder logs after 14 days.",
        "confidence": 0.9,
        "suggested_correction": {"action": "replace", "find": "14 days", "replace_with": "30 days", "rationale": ""},
        "explanation": "value changed",
    }
    base.update(overrides)
    return base


def llm_reply(*findings):
    return json.dumps({"findings": list(findings)})
