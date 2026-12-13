# Research a Topic

Write a cited synthesis of up to 500 words covering key findings, disagreements, and evidence gaps.

## When to use

Use this prompt to research and synthesize a topic from public sources. Use another prompt when the task must stay inside supplied material or only verify one specific claim.

- **Primary focus: Research a topic.** Use this prompt for a concise synthesis of a topic, not only for reports or documents.
- **Evidence boundary: Support factual claims with sources.** Use relevant, authoritative sources, prefer primary sources when available, and cite the claims they support.
- **Use a different prompt when: The task is files-only or claim verification.** Use [the Summarizing Key Points Skill](../skills/summarizing-key-points/SKILL.md) when the answer must stay inside supplied files, or [the Verifying Current Facts With Web Search Skill](../skills/verifying-facts-with-web-search/SKILL.md) when the task is to answer or verify a specific current question or claim.

## Inputs

Provide the topic and include any relevant scope, timeframe, geography, audience, or exclusions in the same input block.

- **Topic:** The subject or question area to research.
- **Scope, when relevant:** The timeframe, geography, audience, perspective, or exclusions that should shape the research.

## How to use

Copy the prompt and replace the TOPIC block before running the request.
The text inside the placeholder blocks is template text: replace it with your own material.

## Related

- [Verifying Current Facts With Web Search](../skills/verifying-facts-with-web-search/SKILL.md): Use this Skill when the task is to answer or verify a specific current, changing, or hard-to-verify question or claim.
- [Cited Authoritative Sources](../rules/cited-authoritative-sources.md): Add this component when public-world factual claims require authoritative support and stable source locators.
- [Summarizing Key Points](../skills/summarizing-key-points/SKILL.md): Use this Skill when the answer must summarize only files, notes, logs, reports, threads, or excerpts supplied by the user.

## Prompt

```text
Research the topic below.

REQUIRED CONTENT:
- Core concepts, relevant context, and current state when applicable
- Key findings and supporting evidence
- Significant disagreements or competing interpretations
- Limitations, evidence gaps, and unresolved questions

SOURCE REQUIREMENTS:
- Use relevant, authoritative sources. Prefer primary sources when available.
- Cite substantive factual claims with direct source links.
- If sources materially disagree, represent each position and cite its supporting source.
- If evidence is insufficient, state the limitation. Do not fill gaps or present unsupported claims as facts.
- End with a Sources section listing the cited sources.

OUTPUT LIMIT:
Maximum 500 words, excluding the Sources section.

TOPIC:
"""
Enter the topic and any relevant scope, timeframe, geography, audience, or exclusions here.
"""
```
