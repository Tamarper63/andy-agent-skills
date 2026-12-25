# Prompt Templates

A prompt template is a reusable request that you send once per task, after filling in its inputs. Unlike a rule, it is not installed and does not apply on its own.

Each file has the same parts:

- when to use the template and what it does not cover;
- the inputs it needs;
- how to fill it in;
- the prompt itself, in a `text` code block under **Prompt**.

## How to use a template

1. Open the template and copy the text of its **Prompt** block.
2. Replace each placeholder block (for example `MATERIALS: """Replace this block with …"""`) or bracketed input field (for example `Document A: [Exact filename or pasted text]`) with your own material. The text inside the placeholders is template text, not example data.
3. Send the completed prompt to the assistant, attaching any files it refers to.

To apply a standing rule with a template, such as [No Simulation / No Fabrication](../rules/no-simulation-no-fabrication.md), install the rule separately (see [Rules](../rules/README.md)). A template does not load rules or skills.

## Catalog

Seven templates have a related [skill](../skills/README.md) for the same task, which the agent loads when a task matches it, with no placeholders to fill in. A skill defines its own procedure and report, so its result can differ from the template's.

| Template | Purpose | Skill |
|---|---|---|
| [Classify Material With Your Labels](classify-provided-material.md) | Classify supplied material into predefined labels without inventing new categories. | [`classifying-material-with-labels`](../skills/classifying-material-with-labels/SKILL.md) |
| [Compare Two Documents or Versions](compare-documents.md) | Separate substantive differences from wording changes and explain how meaning changed, with quoted evidence. | [`comparing-documents`](../skills/comparing-documents/SKILL.md) |
| [Audit GA4 Event and Funnel Tracking](ga4-and-funnel-visibility-audit.md) | Check whether key user actions and conversion steps are measurable through GA4 events, and map missing events. | [`auditing-ga4-funnel-tracking`](../skills/auditing-ga4-funnel-tracking/SKILL.md) |
| [Write Beginner-Friendly Code](generate-beginner-friendly-code-with-assumption-checks.md) | Check the goal, missing context, and assumptions before writing minimal code a beginner can follow. | [`writing-beginner-friendly-code`](../skills/writing-beginner-friendly-code/SKILL.md) |
| [Review Grammar and Clarity](grammar-and-clarity-review-without-changing-claims.md) | Improve grammar, clarity, terminology, and readability without changing claims. | [`reviewing-grammar-and-clarity`](../skills/reviewing-grammar-and-clarity/SKILL.md) |
| [Research a Topic](research-a-topic.md) | Write a cited synthesis of up to 500 words covering key findings, disagreements, and evidence gaps. | [`researching-a-topic`](../skills/researching-a-topic/SKILL.md) |
| [Review an Academic Article Draft](review-academic-article-draft.md) | Review claim support, citation coverage, argument flow, and overclaim risk. | [`reviewing-academic-article-drafts`](../skills/reviewing-academic-article-drafts/SKILL.md) |
