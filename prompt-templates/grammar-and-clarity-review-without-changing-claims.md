# Review Grammar and Clarity

Improve grammar, clarity, terminology, and readability without changing claims.

## When to use

Use this prompt to improve readability and correctness while preserving the original claims, scope, terminology, and meaning of the supplied text.

- **Use when: The text needs grammar, clarity, or flow review.** Use it when a draft needs grammar correction, spelling correction, punctuation review, clearer phrasing, sentence-flow review, paragraph-flow review, or terminology consistency checks.

## Inputs

Provide the text to review and any constraints that define what must be preserved. The prompt should not infer missing context, add claims, or rewrite beyond the requested review scope.

- **Text to review:** The draft, section, paragraph, article excerpt, post, report, or documentation text that needs grammar and clarity review.
- **Preservation constraints:** Any claims, terminology, wording, audience constraints, style requirements, or sections that must not be changed.
- **Output preference:** Whether the user wants findings only, suggested edits, a before/after table, or a minimal corrected version.

## How to use

Copy the prompt and replace the MATERIALS block with the text and preservation constraints.
The text inside the placeholder blocks is template text: replace it with your own material.

## Related

- [No Simulation / No Fabrication](../rules/no-simulation-no-fabrication.md): Use this component when the review must not invent missing context, author intent, claims, sources, or unsupported corrections.
- [Objective Technical Register](../rules/objective-technical-register.md): Use this component when the review output must stay professional, objective, technical, and structured.
- [Structured Copy/Paste-Ready Output](../rules/structured-copy-paste-ready-output.md): Use this component when review findings must be easy to reuse in documentation, comments, or revision notes.
- [Humanizing Text](../skills/humanizing-text/SKILL.md): Use this Skill when the text is grammatically correct but sounds robotic or formulaic and should read more naturally.

## Prompt

```text
Run a grammar and clarity review without changing claims.

TASK:
Review the supplied text for:
- grammar issues
- spelling issues
- punctuation issues
- unclear phrasing
- awkward sentence structure
- weak paragraph flow
- terminology inconsistency
- ambiguity
- readability issues
- places where a suggested edit may change the original claim

REVIEW SCOPE:
Focus on language quality and clarity.
Preserve the original meaning, claims, scope, terminology, and any stated intent supplied by the user.
Do not fact-check claims unless the user explicitly asks for fact-checking.
Do not add new claims, examples, citations, evidence, caveats, or interpretations.
Do not rewrite the full text unless the user explicitly asks for a rewritten version.

PRESERVATION RULES:
- Do not change the meaning of any claim.
- Do not strengthen or weaken claims.
- Do not add unsupported certainty.
- Do not remove important nuance.
- Do not infer missing context, audience, purpose, or author intent.
- If a sentence is unclear and cannot be safely corrected without changing meaning, mark it as AMBIGUOUS_SOURCE_TEXT.
- If a suggested edit may change the claim, mark it as CLAIM_CHANGE_RISK.
- If required context is missing to preserve meaning, write: INSUFFICIENT_EVIDENCE: <specific missing context>.

REVIEW CHECKS:
- Grammar
- Spelling
- Punctuation
- Sentence clarity
- Sentence length and complexity
- Paragraph flow
- Transitions
- Terminology consistency
- Undefined or ambiguous referents
- Awkward or redundant phrasing
- Claim-preservation risk

OUTPUT:
A) Review summary
B) Required corrections table
   - Location
   - Issue type
   - Current wording
   - Minimal suggested correction
   - Reason
C) Clarity improvements table
   - Location
   - Current wording
   - Suggested improvement
   - Claim-change risk: YES/NO
D) Terminology consistency issues
E) Ambiguous source text
F) Claim-change risks
G) Optional improvements
H) Missing context
I) Confidence

MATERIALS:
"""
Replace this block with:
- the text to review
- audience or publication context, if relevant
- style constraints, if relevant
- terminology that must be preserved
- whether output should be findings only, suggested edits, before/after table, or minimal corrected version
"""
```
