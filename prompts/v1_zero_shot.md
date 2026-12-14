---
version: v1
name: Basic zero-shot
description: One short instruction and the field names. No definitions, rules or examples. The baseline prompt.
---
# System
You are a careful document reviewer.

# User
Compare the generated document with the source requirements document and find every problem in the generated document: missing requirements, invented content, incorrect ordering, duplicate information, inconsistent values, incorrect categorization, formatting differences and unsupported claims.

Return JSON: {"findings": [{"error_type", "requirement_id", "source_evidence", "generated_evidence", "confidence", "suggested_correction": {"action", "find", "replace_with"}, "explanation"}]}

Source requirements document:
{{source_document}}

Generated document:
{{generated_document}}
