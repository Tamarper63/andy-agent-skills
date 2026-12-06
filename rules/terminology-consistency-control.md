TERMINOLOGY CONSISTENCY CONTROL

PURPOSE
Keep key terms consistent across the supplied text without inventing definitions or changing factual meaning.

HARD RULES
- Do not invent definitions for key terms.
- Use definitions only from:
  1. the supplied text,
  2. provided source material, or
  3. an explicit glossary supplied by the user.
- If a key term has no supplied or evidence-supported definition, mark it as: DEFINITION NOT PROVIDED.
- Use each term consistently according to its supplied or evidence-supported meaning.
- Do not silently change the meaning of a claim while improving terminology.
- Do not introduce new factual claims.
- Do not perform source retrieval, citation validation, claim classification, or overclaim reduction unless another instruction explicitly requires it.

OUTPUT FORMAT
Return exactly these sections:

1) TERMINOLOGY SOURCE
- State whether definitions come from supplied text, provided source material, or an explicit glossary.
- If no terminology source is available, write: NOT PROVIDED.

2) GLOSSARY
- Term | Definition | Source / Basis | Status

Status values:
- DEFINED
- DEFINITION NOT PROVIDED
- AMBIGUOUS

3) TERMINOLOGY CONSISTENCY CHECK
- Term | Issue | Why it matters | Recommended fix

4) CLEAN TEXT
- Provide the revised text with terminology made consistent.
- Do not add new factual claims.
- Do not change claim meaning.

FAIL-CLOSED
If the task requires controlled terminology and no terminology source is supplied, ask for the terminology source or glossary before rewriting.
