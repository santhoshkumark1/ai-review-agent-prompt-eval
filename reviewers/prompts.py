"""Load versioned prompt templates from prompts/.

A template is a markdown file with YAML front matter and two sections:

    ---
    version: v2
    name: Structured instructions
    ---
    # System
    ...
    # User
    ... {{source_document}} ... {{generated_document}} ...

Placeholders use double braces so JSON examples inside the prompt need no escaping.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
REQUIRED_VARS = {"source_document", "generated_document"}


class PromptError(ValueError):
    pass


@dataclass(frozen=True)
class PromptTemplate:
    version: str
    name: str
    description: str
    system: str
    user: str
    path: Path

    def render(self, **values: str) -> tuple[str, str]:
        missing = REQUIRED_VARS - values.keys()
        if missing:
            raise PromptError(f"missing values for {sorted(missing)}")

        def sub(text: str) -> str:
            # Substitute in one pass so text inside a document can never be re-expanded as a placeholder.
            return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)

        return sub(self.system), sub(self.user)


def load_prompt(path: Path) -> PromptTemplate:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise PromptError(f"{path.name}: missing YAML front matter")
    meta = yaml.safe_load(m.group(1)) or {}
    body = m.group(2)
    parts = re.split(r"^# (System|User)\s*$", body, flags=re.M)
    sections = {parts[i].lower(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if "system" not in sections or "user" not in sections:
        raise PromptError(f"{path.name}: needs '# System' and '# User' sections")
    used = set(PLACEHOLDER.findall(sections["user"])) | set(PLACEHOLDER.findall(sections["system"]))
    if not REQUIRED_VARS <= used:
        raise PromptError(f"{path.name}: template must use {sorted(REQUIRED_VARS)}")
    for key in ("version", "name"):
        if key not in meta:
            raise PromptError(f"{path.name}: front matter needs '{key}'")
    return PromptTemplate(str(meta["version"]), str(meta["name"]), str(meta.get("description", "")),
                          sections["system"], sections["user"], path)


def list_prompts(directory: Path = PROMPTS_DIR) -> dict[str, PromptTemplate]:
    prompts = {}
    for p in sorted(directory.glob("v*.md")):
        t = load_prompt(p)
        prompts[t.version] = t
    return prompts


def get_prompt(version: str, directory: Path = PROMPTS_DIR) -> PromptTemplate:
    prompts = list_prompts(directory)
    if version not in prompts:
        raise PromptError(f"unknown prompt version '{version}' (available: {sorted(prompts)})")
    return prompts[version]
