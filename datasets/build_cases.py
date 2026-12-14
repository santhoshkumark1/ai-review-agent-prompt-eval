"""Build the synthetic evaluation cases from hand-written edit lists.

    python -m datasets.build_cases

Each case starts from a requirement set in `domains.py`. The generated document is a faithful copy of the
items, then the listed edits are applied (a changed value, a dropped item, an invented item ...). Each edit
also records the reference finding and a fix check, so the expected answers come from the edit list itself,
not from any reviewer. This module must not import anything from reviewers/ or correction_engine/.

Output, per split:
    datasets/<split>/cases/<case_id>/source.md
    datasets/<split>/cases/<case_id>/generated.md | generated.json
    datasets/<split>/expected/<case_id>.json      (kept apart from the inputs)
"""
from __future__ import annotations

import json
from pathlib import Path

from datasets.cases_spec import DEV_CASES, HELD_OUT_CASES
from datasets.domains import DEV_DOMAINS, HELD_OUT_DOMAINS

ROOT = Path(__file__).resolve().parent

OUTPUT_RULES = [
    "Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly "
    "`id`, `category` and `statement` in JSON.",
    "Keep the source order, IDs, categories and values exactly as written in the source.",
    "Do not add requirements, claims or commitments that are not in the source.",
]


def render_source(title: str, reqs: list[tuple[str, str, str]]) -> str:
    lines = [f"# Requirements: {title}", "", "## Output rules", *[f"- {r}" for r in OUTPUT_RULES], "", "## Requirements"]
    lines += [f"{i} | {c} | {s}" for i, c, s in reqs]
    return "\n".join(lines) + "\n"


def _apply(reqs, edits):
    """Return (items, prose, findings). items: list of dicts with id/category/statement/style."""
    src = {i: (c, s) for i, c, s in reqs}
    items = [{"id": i, "category": c, "statement": s, "style": "ok", "req": i} for i, c, s in reqs]
    prose, findings = [], []

    def find(req):
        return next(it for it in items if it["req"] == req)

    def pos(req):
        return next(k for k, it in enumerate(items) if it["req"] == req)

    for e in edits:
        kind = e[0]
        if kind == "para":  # reword without changing meaning: no finding
            find(e[1])["statement"] = e[2]
        elif kind == "value":  # ("value", req, source_text, wrong_text)
            it = find(e[1])
            assert e[2] in it["statement"], (e, it)
            it["statement"] = it["statement"].replace(e[2], e[3], 1)
            findings.append({"error_type": "inconsistent_value", "requirement_id": e[1],
                             "check": {"type": "item_contains", "req": e[1], "text": e[2], "absent": e[3]}})
        elif kind == "value_words":  # same value written another way, e.g. "two weeks" for "14 days"
            it = find(e[1])
            it["statement"] = it["statement"].replace(e[2], e[3], 1)
            findings.append({"error_type": "formatting_difference", "requirement_id": e[1],
                             "check": {"type": "item_contains", "req": e[1], "text": e[2], "absent": e[3]}})
        elif kind == "category":
            find(e[1])["category"] = e[2]
            findings.append({"error_type": "incorrect_categorization", "requirement_id": e[1],
                             "check": {"type": "item_category", "req": e[1], "category": src[e[1]][0]}})
        elif kind == "drop":
            items.pop(pos(e[1]))
            findings.append({"error_type": "missing_requirement", "requirement_id": e[1],
                             "check": {"type": "present", "req": e[1]}})
        elif kind == "invent":  # ("invent", after_req or None, id, category, statement)
            at = pos(e[1]) + 1 if e[1] else 0
            items.insert(at, {"id": e[2], "category": e[3], "statement": e[4], "style": "ok", "req": None})
            findings.append({"error_type": "invented_content", "requirement_id": None, "generated_snippet": e[4],
                             "check": {"type": "absent_text", "text": e[4]}})
        elif kind == "dup":  # ("dup", req, after_req, optional reworded statement)
            it = dict(find(e[1]))
            if len(e) > 3:
                it["statement"] = e[3]
            items.insert(pos(e[2]) + 1, it)
            findings.append({"error_type": "duplicate_information", "requirement_id": e[1],
                             "check": {"type": "id_count", "req": e[1], "count": 1}})
        elif kind == "move":  # ("move", req, after_req or None, accept_ids)
            it = items.pop(pos(e[1]))
            items.insert(pos(e[2]) + 1 if e[2] else 0, it)
            findings.append({"error_type": "incorrect_ordering", "requirement_id": e[1], "accept_ids": e[3],
                             "check": {"type": "in_order"}})
        elif kind == "format_id":  # ("format_id", req, how_it_is_written)
            find(e[1])["id"] = e[2]
            findings.append({"error_type": "formatting_difference", "requirement_id": e[1],
                             "check": {"type": "strict_format", "req": e[1]}})
        elif kind == "format_line":  # ("format_line", req, style) style: plain | brackets | noid | json_key
            find(e[1])["style"] = e[2]
            findings.append({"error_type": "formatting_difference", "requirement_id": e[1],
                             "check": {"type": "strict_format", "req": e[1]}})
        elif kind == "claim":  # ("claim", req, clause appended after a comma, phrase that must disappear)
            it = find(e[1])
            it["statement"] = it["statement"].rstrip(".") + e[2]
            findings.append({"error_type": "unsupported_claim", "requirement_id": e[1],
                             "check": {"type": "absent_text", "text": e[3]}})
        elif kind == "prose_claim":  # ("prose_claim", line, phrase that must disappear)
            prose.append(e[1])
            findings.append({"error_type": "unsupported_claim", "requirement_id": None, "generated_snippet": e[1],
                             "check": {"type": "absent_text", "text": e[2]}})
        elif kind == "prose":  # neutral free text, no finding
            prose.append(e[1])
        else:
            raise ValueError(f"unknown edit {kind}")
    return items, prose, findings


def render_generated(fmt: str, title: str, items, prose) -> str:
    if fmt == "json":
        out = []
        for it in items:
            obj = {"id": it["id"], "category": it["category"], "statement": it["statement"]}
            if it["style"] == "json_key":
                obj = {"id": it["id"], "category": it["category"], "description": it["statement"]}
            out.append(obj)
        data = {"title": title, "items": out}
        if prose:
            data["notes"] = " ".join(prose)
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    lines = [f"# {title}", ""]
    if prose:
        lines += [*prose, ""]
    for it in items:
        if it["style"] == "plain":
            lines.append(f"- {it['id']} ({it['category']}): {it['statement']}")
        elif it["style"] == "noid":
            lines.append(f"- ({it['category']}): {it['statement']}")
        elif it["style"] == "brackets":
            lines.append(f"- **{it['id']}** [{it['category']}] {it['statement']}")
        else:
            lines.append(f"- **{it['id']}** ({it['category']}): {it['statement']}")
    return "\n".join(lines) + "\n"


def build(split: str, cases: list[dict], domains: dict) -> int:
    out_cases, out_expected = ROOT / split / "cases", ROOT / split / "expected"
    out_cases.mkdir(parents=True, exist_ok=True)
    out_expected.mkdir(parents=True, exist_ok=True)
    for case in cases:
        title, reqs = domains[case["domain"]]
        items, prose, findings = _apply(reqs, case["edits"])
        fmt = case.get("format", "markdown")
        d = out_cases / case["id"]
        d.mkdir(exist_ok=True)
        (d / "source.md").write_text(render_source(title, reqs), encoding="utf-8")
        for old in d.glob("generated.*"):
            old.unlink()
        ext = "json" if fmt == "json" else "md"
        (d / f"generated.{ext}").write_text(render_generated(fmt, case.get("title", f"{title}: build checklist"), items, prose),
                                           encoding="utf-8")
        expected = {"case_id": case["id"], "split": split, "domain": case["domain"], "difficulty": case["difficulty"],
                    "output_format": fmt, "description": case["description"],
                    "error_types": sorted({f["error_type"] for f in findings}), "findings": findings}
        (out_expected / f"{case['id']}.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    return len(cases)


if __name__ == "__main__":
    n_dev = build("dev", DEV_CASES, DEV_DOMAINS)
    n_held = build("held_out", HELD_OUT_CASES, HELD_OUT_DOMAINS)
    print(f"wrote {n_dev} dev cases and {n_held} held-out cases")
