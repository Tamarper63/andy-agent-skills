# Classify Material With Your Labels

Classify supplied material into predefined labels without inventing new categories.

## When to use

Use this prompt when the task is classification and the answer must stay inside the supplied material and explicit label set.

- **Primary focus: Classify provided material into explicit labels.** Use this prompt to classify user-provided files, notes, logs, reports, screenshots, threads, or pasted excerpts.
- **Boundary: Do not invent labels or categories.** The answer must use only the labels, categories, statuses, or rules supplied by the user. Add the Use provided material only (not included in this repository) component when this evidence boundary must be reused in a larger workflow.
- **Use a different prompt when: The task needs summarization, public research, or rewriting.** Use [the Summarizing Key Points Skill](../skills/summarizing-key-points/SKILL.md) when the goal is explaining the material, [the Verifying Facts With Web Search Skill](../skills/verifying-facts-with-web-search/SKILL.md) when external sources are needed, or a writing prompt when the goal is rewriting.

## Inputs

Provide the material to classify, the allowed labels, and the rule for assigning each label. If the labels or rules are missing, the prompt should ask for them instead of inventing categories.

- **Material to classify:** Files, notes, logs, reports, screenshots, threads, pasted excerpts, or other user-provided source material.
- **Allowed labels:** The exact labels, categories, statuses, severity levels, or classes that may be assigned.
- **Classification rules:** The criteria for assigning each label, including what to do when evidence is missing, ambiguous, or conflicting.

## How to use

Copy the prompt and replace the MATERIALS and ALLOWED LABELS blocks with the material and classification rules.
The text inside the placeholder blocks is template text: replace it with your own material.

## Related

- [Facts-Only: Artifacts Only](../rules/facts-only-artifacts-only.md): Defines the rule that answers must stay inside supplied files, logs, screenshots, excerpts, or other provided artifacts.
- [Terminology Consistency Control](../rules/terminology-consistency-control.md): Add this component when labels, categories, statuses, or severity levels must retain one supplied meaning throughout the classification.

## Prompt

```text
Classify the provided material.

TASK:
Classify only the material supplied in the MATERIALS block using only the labels and rules supplied in the ALLOWED LABELS block.

SOURCE BOUNDARY:
- Use only the provided material.
- Use only the provided labels, categories, statuses, or classes.
- Do not invent labels.
- Do not add outside facts, inferred context, assumptions, or background knowledge.
- Do not fill gaps.
- If the material does not support a label, mark the result as INSUFFICIENT_EVIDENCE.
- If the allowed labels or rules are missing, ask for them before classifying.

CLASSIFICATION CHECKS:
- Identify the unit being classified.
- Match each unit to the allowed labels.
- Cite or quote the specific material that supports each label when available.
- Mark ambiguous cases separately.
- Do not force a label when the evidence is unclear.
- Preserve important constraints, dates, numbers, names, entities, and dependencies when they affect classification.

OUTPUT:
A) Classification summary
B) Classification table
   - Item
   - Assigned label
   - Supporting evidence from the provided material
   - Reason
   - Confidence
C) Ambiguous or conflicting cases
D) Missing information
E) Items that cannot be classified from the provided material
F) Confidence

ALLOWED LABELS:
"""
Replace this block with the allowed labels and classification rules.
"""

MATERIALS:
"""
Replace this block with the material to classify.
"""
```
