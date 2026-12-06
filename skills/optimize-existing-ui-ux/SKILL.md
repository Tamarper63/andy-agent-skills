---
name: optimize-existing-ui-ux
description: Review, improve, and implement changes to an existing website or application interface while preserving its core design concept and brand intent. Use when an agent must evaluate the complete UI/UX against verified product goals, user tasks, applicable formal guidance, platform conventions, accessibility, responsive behavior, and professional practice; implement supported improvements in the available design or source files; and verify the result without replacing the established design direction. Do not use for a new interface or a full redesign that should replace the current concept.
compatibility: Needs a way to view the current interface, read and write access to the project or design files, and permission to run the project's build and tests. Web access to official platform and accessibility guidance strengthens the evaluation. Without write access, the improvements are specified but not implemented.
metadata:
  author: "Andy Agent Lab"
  version: "0.1.0"
---

# Optimize an Existing Website or App Interface

## Objective

Review and improve an existing interface, implement the supported changes, and verify the result while preserving the interface's core design concept and brand intent.

Preserve the concept, not every existing decision. Correct weak, inconsistent, inaccessible, or product-misaligned execution even when it is already established in the interface.

## Scope

Evaluate, optimize, and implement every in-scope layer that affects the experience:

- product goals, users, tasks, context of use, and success criteria
- information architecture, navigation, and end-to-end flows
- page or screen hierarchy, content order, actions, and states
- components, interactions, feedback, validation, errors, and recovery
- responsive or adaptive behavior across required devices and viewports
- platform conventions, accessibility, localization, and directionality
- typography, color roles, spacing, sizing, grid, layout, imagery, iconography, elevation, and motion
- consistency across the design system and implemented interface
- implementation in the authorized design files or source repository
- post-implementation verification and unresolved validation needs

Do not require pre-approved findings. Perform the review needed to identify supported improvements throughout the authorized scope.

Keep all work within the authorized product and implementation scope. Do not add unrelated features, pages, dependencies, refactors, or architectural changes.

## Rules

### Evidence

1. Read all supplied requirements, research, content, brand material, interface material, design files, relevant source code, components, tokens, references, constraints, and prior decisions before evaluating or editing.
2. Inspect the current interface through the available live URL, screenshots, recordings, design files, source code, or rendered build. State which states, breakpoints, flows, and artifacts were and were not inspected.
3. Locate available material in the conversation, attachments, workspace, or authorized sources. Ask only for specific essential material that is missing or inaccessible.
4. Distinguish:
   - SUPPLIED_FACT: directly supported by supplied material
   - REQUIREMENT: an explicit objective, boundary, or constraint
   - OBSERVATION: directly visible in inspected material
   - FORMAL_GUIDANCE: an applicable requirement or recommendation from an official primary source
   - PRODUCT_FIT_GAP: a supported mismatch with a product goal, user task, content need, or context
   - GUIDANCE_GAP: a supported mismatch with applicable formal or platform guidance
   - SYSTEM_GAP: a supported inconsistency within the design system or implemented interface
   - DESIGN_DECISION: a proposed optimization derived from the evidence
   - ASSUMPTION: a necessary unsupported choice that does not change the product or design concept
   - VALIDATION_REQUIRED: a behavior or outcome that requires testing or additional evidence
5. Do not invent users, research, analytics, metrics, business rules, capabilities, integrations, content, claims, policies, constraints, or validation results.
6. Do not infer runtime, responsive, browser, device, interaction, or assistive-technology behavior from static material.
7. Do not treat trends, personal taste, novelty, or another product's design as evidence.
8. Do not copy another product's visual identity, layout, copy, or proprietary assets.
9. Use INSUFFICIENT_EVIDENCE for a material conclusion that cannot be supported. Continue independent work that remains supported.

### Preservation boundary

1. Identify the existing design concept and brand intent from inspected evidence.
2. Separate:
   - core concept and brand characteristics to preserve
   - product behavior, content, and constraints that must remain
   - visual and interaction characteristics that express the concept
   - execution decisions that may change
   - defects and inconsistencies that must not be preserved merely because they exist
3. Preserve the established identity and design logic.
4. Permit supported changes to information architecture, flows, hierarchy, content organization, layout, components, interaction patterns, states, responsive behavior, accessibility, and visual-system values.
5. Do not introduce a new visual identity, unrelated design concept, or parallel design system.
6. If a current expression of the concept conflicts with a product, platform, legal, or accessibility requirement, preserve the underlying intent through an alternative that resolves the conflict.
7. If the conflict cannot be resolved without changing the core concept, report the minimum conceptual change and require approval before implementing it.

### Product fit and formal guidance

Read [formal UI/UX sources](references/formal-ui-ux-sources.md) before making standards-based or platform-specific claims.

Classify the target platform before selecting sources. Apply only current, applicable official guidance. Separate normative requirements, platform recommendations, supplied design-system rules, product evidence, and professional design decisions.

Formal guidance does not establish product fit by itself. Evaluate the interface separately against the supplied product goal, users, tasks, content, context of use, brand, platform, and constraints.

Do not use generic labels such as clean, modern, intuitive, or engaging unless each term is translated into product-specific and observable design consequences.

## Execution

### 1. Inspect the product, interface, and project

Identify and inspect:

- governing project instructions and specifications
- product, page, flow, or component purpose
- primary users and important tasks supported by evidence
- exact in-scope and out-of-scope areas
- required content, functionality, actions, states, and business rules
- current information architecture, navigation, and flows
- available interface states and responsive variants
- brand and design-system material
- framework, component library, tokens, repository structure, and build constraints
- platform, devices, viewports, language, locale, and direction
- legal, privacy, regulatory, accessibility, and delivery requirements
- supplied success criteria

Report material that was unavailable or could not be inspected. If missing evidence prevents a product-fit conclusion, continue supported interface and guidance evaluation and withhold only the dependent conclusion.

### 2. Establish the preservation contract

Document:

- the core design concept and brand intent
- the visual and interaction characteristics that express it
- required product behavior, content, and constraints
- system-level rules that should remain
- execution decisions open to optimization
- observed defects, inconsistencies, and unsupported patterns

Consider composition, hierarchy, density, typography character, color logic, shapes, imagery, iconography, motion, interaction tone, and component language.

If the core concept cannot be established from the available evidence, ask one focused question or return INSUFFICIENT_EVIDENCE for concept-preserving implementation.

### 3. Evaluate the complete authorized interface

Evaluate all in-scope areas, not only user-reported defects:

1. Product and task alignment
2. Information architecture and navigation
3. Primary, alternate, error, recovery, and completion flows
4. Page or screen purpose, hierarchy, content order, and actions
5. Components, interactions, feedback, validation, and state coverage
6. Consistency with the existing brand and design system
7. Typography, color, spacing, sizing, grid, layout, imagery, iconography, elevation, and motion
8. Responsive or adaptive behavior, overflow, zoom, localization, and dynamic content
9. Platform conventions and input methods
10. Accessibility requirements
11. Content clarity where approved content is available
12. Technical and component-system feasibility

Do not restrict the evaluation to explicitly requested fixes. Identify supported improvements throughout the authorized scope.

### 4. Record and prioritize findings

For each material finding, record:

- finding ID and area
- status: SUPPORTED, PARTIALLY_SUPPORTED, or INSUFFICIENT_EVIDENCE
- evidence and inspected state
- type: PRODUCT_FIT_GAP, GUIDANCE_GAP, or SYSTEM_GAP
- affected product goal or user task when known
- applicable formal source or supplied system rule
- supported user, accessibility, consistency, or delivery impact
- proposed optimization
- preserved concept element
- assumptions and validation still required

Prioritize by supported task impact, accessibility impact, frequency or reach when evidenced, cross-system effect, and dependency order. Do not manufacture severity from aesthetic preference.

### 5. Define the optimization system

Convert supported findings into one coherent optimization plan.

- preserve the core design concept and brand intent
- correct weak execution even when it is visually established
- improve shared tokens and components before adding local exceptions
- resolve inconsistencies at the system level
- keep unaffected product behavior and content intact
- avoid a new visual direction or generic AI-default styling
- map every material change to a supported finding

If an unresolved product choice would materially change the implementation, ask one focused question before editing the dependent area.

### 6. Plan the implementation

Map supported improvements to the actual project:

- identify files, components, tokens, styles, assets, routes, and tests that must change
- identify shared-system changes and affected consumers
- identify obsolete or conflicting rules that can be removed safely
- preserve project architecture and supported framework conventions
- verify official documentation for the installed framework, component library, and platform when implementation depends on version-specific behavior
- keep changes within the approved scope

### 7. Implement the optimization

Apply the supported improvements to the authorized design or source files.

- update shared tokens and components before adding one-off overrides
- improve the required information architecture, layouts, flows, components, interactions, states, and responsive behavior
- preserve the established concept and brand characteristics
- preserve required product behavior, data handling, content, and routes
- consolidate inconsistent visual or interaction rules
- maintain semantic structure and applicable accessibility behavior
- remove obsolete rules only after confirming that no in-scope consumer still requires them
- avoid unrelated cleanup or refactoring

Do not stop at recommendations when the task authorizes implementation and the required files are available.

### 8. Verify the implementation

Run the applicable project checks, including build, lint, type, unit, integration, and UI checks when available.

Inspect the rendered result across the required viewports, states, routes, themes, languages, and input methods that are available in scope.

Verify:

- the core design concept and brand intent remain recognizable and coherent
- supported findings were resolved by the implementation
- no unrelated new design direction or parallel visual system was introduced
- tokens, components, and local styles remain internally consistent
- required content, behavior, flows, routes, and states still work
- loading, empty, error, success, permission, disabled, and recovery states are covered where applicable
- responsive behavior, overflow, zoom, localization, and dynamic content are handled
- keyboard, focus, semantics, accessible names, contrast, target sizes, reduced motion, and non-color indicators meet applicable requirements
- no unsupported dependency or scope expansion was introduced

Do not claim usability, accessibility conformance, browser or device compatibility, performance, or regression safety beyond the checks actually completed.

## Output

Return:

1. Inspected material and unavailable evidence
2. Preservation contract
3. Supported UI/UX findings and priorities
4. Implemented optimization decisions
5. Files and systems changed
6. Verification commands and observed results
7. Remaining assumptions, validation needs, and blocked items
8. Final status:
   - IMPLEMENTED_AND_VERIFIED
   - IMPLEMENTED_WITH_VALIDATION_REQUIRED
   - REQUIRES_APPROVAL
   - INSUFFICIENT_EVIDENCE

## Acceptance checks

Confirm before returning:

- The complete authorized interface was evaluated, not only reported defects.
- Findings are supported by inspected evidence, product context, formal guidance, or supplied system rules.
- The existing concept and brand intent are explicitly identified and preserved.
- Weak UI/UX execution was not protected merely because it already existed.
- The implementation improves product and task alignment across all relevant UI/UX layers.
- No new or generic visual direction replaced the existing concept.
- Every material change maps to a supported finding.
- Shared-system improvements were used instead of unnecessary local exceptions.
- Required content, functionality, flows, routes, and states remain intact.
- Page, component, state, responsive, platform, and accessibility behavior is implemented where relevant.
- Formal-source claims are current, applicable, and traceable.
- Product-fit conclusions are supported separately from formal guidance.
- Applicable project checks were run and their actual results were reported.
- No implementation or validation result was fabricated.

## Fail closed

If no existing interface artifact can be inspected, return:

INSUFFICIENT_EVIDENCE — The existing UI/UX cannot be evaluated or optimized without an inspectable live interface, screenshot set, recording, design file, rendered build, or equivalent interface artifact.

If implementation is requested but the required project or design files are unavailable, return:

INSUFFICIENT_EVIDENCE — Supported improvements can be specified, but implementation cannot be completed without access to the required project or design files.

If interface evidence exists but the product context is incomplete, continue supported interface and guidance findings. Withhold only the product-fit conclusions that depend on the missing evidence.

Do not claim implementation when files were not changed and verified.