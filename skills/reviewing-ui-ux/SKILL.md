---
name: reviewing-ui-ux
description: Reviews an existing website or app interface against relevant UI/UX best practices, platform guidance, and accessibility standards, and returns prioritized, concrete design recommendations - covering visual hierarchy, layout, typography, spacing, color, consistency, navigation, interaction feedback, accessibility, and responsive behavior - each linked to its supporting source. Use when someone wants to improve the visual quality, consistency, or usability of an existing interface. Recommendations only; does not implement changes or produce a full design specification.
compatibility: Needs access to the interface (URL with a browser or fetch tool, screenshots, or design files) and web search for current best-practice sources. Without web search, recommendations are limited to observed issues and marked unsourced. Does not modify files.
metadata:
  author: Andy Agent Lab
  version: "2.0.0"
---

# Get UI/UX Recommendations Based on Best Practices

## Task

Evaluate the requested website or app against relevant UI/UX best practices. Help the user understand how to improve its visual quality, consistency, and usability through concrete design recommendations grounded in applicable professional guidance.

## Context

1. Review the interface the user names or points to: a URL, screenshots, design files, or an app in the workspace. Inspect it directly and record which screens, states, and viewport sizes you saw. If several products or screens fit the request and the scope is unclear, ask which ones to review.
2. Establish the product, its intended users, and the main user task from the request, then from the interface content and any product documentation. If the main task cannot be determined and it would change the priorities, ask one focused question; otherwise state the task you used.
3. Apply the screens, platform, brand, or design-system constraints that the user gives or the materials document.
4. If you cannot access the interface, say so and ask for screenshots or design files. Do not review an interface you have not seen.

## Instructions

1. Inspect the interface and its context as described in Context.

2. Deep search the web for relevant interface examples and applicable UI/UX best practices from official design systems, platform documentation, and accessibility standards. Select references that match the user task and platform. Explain what is applicable rather than copying their visual style. If web search is unavailable, continue the review, label recommendations without a supporting source as design judgments, and state the limitation.

3. Evaluate the interface against the relevant UI/UX best practices and applicable standards identified in your research. Examine visual hierarchy, layout, typography, spacing, color, consistency across components and screens, navigation, and interaction feedback. Include accessibility and adaptation to relevant screen sizes where the available materials support assessment. Identify what needs improvement and what should be retained.

4. Develop a coherent set of concrete recommendations. Prioritize changes that support the main user task, and explain the basis for that ordering.

## Constraints

- Provide recommendations only; do not implement changes.
- Respect the product and design constraints established in Context.
- Distinguish observed issues, design judgments, and conclusions requiring testing.
- State access or research limitations. Do not invent findings, sources, or user behavior.

## Output

Return a prioritized list of concrete design recommendations. For each:
- Identify the screen or element and the issue to address.
- Describe the proposed change precisely.
- Explain how it addresses the issue and which applicable design principle or guideline supports it.
- Link to the supporting source when one supports the recommendation and, where useful, an interface example illustrating it. Label recommendations without a source as design judgments.

Describe changes precisely enough to guide a subsequent design iteration. Avoid generic instructions such as "improve the hierarchy" without explaining how.

Distinguish guidance-based recommendations from aesthetic judgments. Use visual references as examples, not as proof of usability or standards compliance.
