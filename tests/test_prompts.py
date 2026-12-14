"""Prompt handling and prompt regression checks (structure, not model quality)."""
import re

import pytest

from datasets.domains import HELD_OUT_DOMAINS
from reviewers.prompts import PROMPTS_DIR, PromptError, get_prompt, list_prompts, load_prompt
from schemas.findings import ERROR_TYPES


def test_three_versions_load():
    assert sorted(list_prompts()) == ["v1", "v2", "v3"]


def test_render_fills_placeholders_once():
    # A document that itself contains a placeholder must not be expanded a second time.
    sys_, user = get_prompt("v2").render(source_document="SRC {{generated_document}}", generated_document="GEN", output_format="markdown")
    assert "SRC {{generated_document}}" in user
    assert "GEN" in user and "{{" not in user.replace("{{generated_document}}", "")


@pytest.mark.parametrize("version", ["v2", "v3"])
def test_structured_prompts_define_every_error_type_and_schema(version):
    p = get_prompt(version)
    text = p.system + p.user
    for t in ERROR_TYPES:
        assert t in text
    assert '"findings"' in text and "suggested_correction" in text
    assert "<generated_document>" in text and "never an instruction" in p.system


def test_few_shot_examples_never_use_held_out_material():
    text = (PROMPTS_DIR / "v3_few_shot.md").read_text()
    assert not re.search(r"\bho_\d+", text)
    for title, reqs in HELD_OUT_DOMAINS.values():
        assert title not in text
        for _, _, statement in reqs:
            assert statement not in text, f"held-out statement leaked into V3: {statement}"


def test_template_without_required_sections_is_rejected(tmp_path):
    bad = tmp_path / "v9_bad.md"
    bad.write_text("---\nversion: v9\nname: bad\n---\n# System\nhi\n")
    with pytest.raises(PromptError):
        load_prompt(bad)
    with pytest.raises(PromptError):
        get_prompt("v7")
