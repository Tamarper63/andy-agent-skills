---
name: controlling-terminology-consistency
description: Use when key terms in a document or set of texts must be used consistently, with a glossary, a list of inconsistencies, and a corrected text whose claims keep their meaning.
metadata:
  author: Andy Agent Lab
  version: "1.0.0"
---

# Control Terminology Consistency

## Task

Make the key terms of the text consistent, without inventing definitions and without changing what the text claims.

## Workflow

1. Read the full text, and any glossary or source material the user supplied or pointed to.
2. Establish each key term's meaning from these sources, in this order: an explicit glossary, the source material, the text itself. If there is no glossary, work from the text and say so; do not stop to ask for one.
3. Find inconsistencies: several terms for one concept, one term for several concepts, and changing spelling, capitalization, or abbreviations.
4. Choose one form for each concept: the glossary's form, otherwise the form the text defines, otherwise the one it uses most. State the basis for the choice.
5. Correct the text, then compare it with the original to confirm that no claim changed.

## Rules

- Do not invent a definition. A term without a supported one gets the status DEFINITION NOT PROVIDED.
- If one term may stand for different concepts and the sources do not settle it, mark it AMBIGUOUS and leave those uses unchanged.
- Keep quotations, code, product names, and identifiers exactly as they are.
- Do not add facts, check citations, or rewrite for style.
- When the text is a file, return the corrected text and change the file only if the user asks for it.

## Output

1. **TERMINOLOGY SOURCE:** where the definitions come from.
2. **GLOSSARY:** a table with Term, Definition, Source, and Status. Status is DEFINED, DEFINITION NOT PROVIDED, or AMBIGUOUS.
3. **TERMINOLOGY CONSISTENCY CHECK:** a table with Term, Issue, Why it matters, and Fix.
4. **CLEAN TEXT:** the corrected text. For a long document, return only the changed passages with their locations, unless the user asks for the full text.
