---
name: reviewing-ui-ux
description: Use when an existing website or app needs a UI/UX review or advice on improving its visual quality, consistency, usability, or accessibility, with prioritized, sourced recommendations. Advice only.
metadata:
  author: Andy Agent Lab
  version: "2.1.0"
---

# Get UI/UX Recommendations Based on Best Practices

## Task

Evaluate the requested website or app against relevant UI/UX best practices. Help the user understand how to improve its visual quality, consistency, and usability through concrete design recommendations grounded in applicable professional guidance.

## Context

1. Review the interface the user names or points to: a URL, screenshots, design files, or an app in the workspace. Inspect it directly and record which screens, states, and viewport sizes you saw. If the scope is unclear, review the screens that serve the main user task first, and state which ones you reviewed.
2. Establish the product, its intended users, and the main user task from the request, then from the interface content and any product documentation. State the task you used. If the evidence supports several, choose the most prominent one in the interface and say how another choice would change the priorities.
3. Apply the screens, platform, brand, or design-system constraints that the user gives or the materials document.
4. If you cannot access the interface, try the other available routes, such as the source code or a local build. If none works, say so and name the screenshots or design files you need. Do not review an interface you have not seen.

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
