---
name: create-or-fully-redesign-ui-ux
description: Design and implement a new website or application interface, or fully redesign an existing one when its current visual and interaction direction should be replaced. Use when an agent must inspect the product and project, derive the UI/UX from verified product context, present three materially distinct product-specific options when no direction has been approved, implement the selected or supplied direction in the available design or source files, and verify functional, responsive, accessibility, and visual-system integrity. Do not use when the existing design concept should be preserved and optimized.
compatibility: Needs read and write access to the project or design files and permission to run the project's build and tests. A way to view the rendered interface, and web access to official platform and accessibility guidance, strengthen the checks. Without write access, you receive the design without its implementation.
metadata:
  author: "Andy Agent Lab"
  version: "0.1.0"
---

# Create or Fully Redesign a Website or App Interface

## Objective

Create and implement a product-specific UI/UX for a new interface or a full redesign.

For a full redesign, preserve verified product behavior and constraints while replacing the existing visual and interaction direction. Do not use the old design as the default model for the new one.

## Scope

Cover every in-scope layer required by the product:

- product goals, users, tasks, context of use, and success criteria
- information architecture, navigation, and end-to-end flows
- page or screen hierarchy, content order, actions, and states
- components, interactions, feedback, validation, errors, and recovery
- responsive or adaptive behavior across required devices and viewports
- platform conventions, accessibility, localization, and directionality
- typography, color roles, spacing, sizing, grid, layout, imagery, iconography, elevation, and motion
- implementation in the authorized design files or source repository
- post-implementation verification and unresolved validation needs

Keep all work within the authorized product and implementation scope. Do not add unrelated features, pages, dependencies, refactors, or architectural changes.

## Execution modes

Determine the mode from the request and available material. Do not require the user to supply a mode label.

### EXPLORE_OPTIONS

Use when the user wants design alternatives or no design direction has been approved.

- Produce three materially distinct, product-specific design options.
- Do not implement, merge, or select an option without explicit approval.
- Continue to implementation after the user selects an option.

### IMPLEMENT_DIRECTION

Use when the user supplies or approves a sufficiently specific direction.

- Translate the approved direction into a complete UI/UX system.
- Implement it in the available design or source files.
- Verify the implemented result.

## Rules

### Evidence

1. Read all supplied requirements, research, content, brand material, interface material, design files, relevant source code, components, tokens, references, constraints, and prior decisions before designing or editing.
2. Locate available material in the conversation, attachments, workspace, or authorized sources. Ask only for specific essential material that is missing or inaccessible.
3. Distinguish:
   - SUPPLIED_FACT: directly supported by supplied material
   - REQUIREMENT: an explicit objective, boundary, or constraint
   - OBSERVATION: directly visible in inspected material
   - FORMAL_GUIDANCE: an applicable requirement or recommendation from an official primary source
   - DESIGN_DECISION: a proposed choice derived from the evidence
   - ASSUMPTION: a necessary unsupported choice that does not alter the product or approved direction
   - VALIDATION_REQUIRED: a behavior or outcome that requires testing or additional evidence
4. Do not invent users, research, analytics, metrics, business rules, capabilities, integrations, content, claims, policies, constraints, or validation results.
5. Do not infer runtime, responsive, browser, device, interaction, or assistive-technology behavior from static material.
6. Do not treat trends, personal taste, novelty, reference products, or recurring AI-generated patterns as evidence.
7. Do not copy another product's visual identity, layout, copy, or proprietary assets. Extract only explicitly identified qualities or principles.
8. Use INSUFFICIENT_EVIDENCE for a material conclusion that cannot be supported. Continue independent work that remains supported.

### Existing-design boundary

For a full redesign:

1. Treat the existing interface as evidence about the product, content, functionality, user flows, technical constraints, and current implementation.
2. Do not treat its visual design as the design baseline.
3. Preserve:
   - required functionality and business behavior
   - approved content and information
   - valid user flows and system states
   - legal, privacy, accessibility, and technical constraints
   - brand elements explicitly required to remain
4. Do not preserve by default:
   - layout and composition
   - visual hierarchy
   - typography and color system
   - spacing, sizing, grid, and density
   - component styling
   - imagery and icon treatment
   - elevation, effects, decoration, and motion
   - interaction patterns that are not required by product behavior or platform rules
5. Classify each material existing design element as PRESERVE, REWORK, or REPLACE before implementation.
6. Reuse existing code or components for supported behavior when appropriate, but align their presentation and interaction treatment with the approved new design.
7. Do not leave an accidental hybrid of the old and new design systems.

### Product fit and formal guidance

Read [formal UI/UX sources](references/formal-ui-ux-sources.md) before making standards-based or platform-specific claims.

Classify the target platform before selecting sources. Apply only current, applicable official guidance. Separate normative requirements, platform recommendations, supplied design-system rules, product evidence, and professional design decisions.

Formal guidance does not establish product fit by itself. Validate every material design decision against the supplied product goal, users, tasks, content, context of use, brand, platform, and constraints.

Do not use generic labels such as clean, modern, intuitive, or engaging unless each term is translated into product-specific and observable design consequences.

## Execution

### 1. Inspect the product and project

Identify and inspect:

- governing project instructions and specifications
- product, page, flow, or component purpose
- primary users and important tasks supported by evidence
- exact in-scope and out-of-scope areas
- required content, functionality, actions, states, and business rules
- existing information architecture and flows when applicable
- platform, devices, viewports, language, locale, and direction
- brand assets and protected brand elements
- framework, component library, tokens, repository structure, and build constraints
- legal, privacy, regulatory, accessibility, and delivery requirements
- supplied success criteria

Report material that was unavailable or could not be inspected. If a missing fact would change the product structure, required functionality, protected brand elements, or design direction, ask one focused question and stop only the dependent work.

### 2. Establish the design basis

Derive a small set of product-specific design principles. Connect each principle to a verified product goal, user task, content need, platform constraint, or brand requirement.

For a full redesign, complete the PRESERVE, REWORK, and REPLACE classification before proposing or implementing visual decisions.

### 3. Produce three options when required

In EXPLORE_OPTIONS mode, return three coherent options.

For each option, define:

- design concept and product rationale
- users and tasks prioritized
- information-density and hierarchy approach
- navigation and flow implications
- layout and composition logic
- typography, color, shape, imagery, iconography, elevation, and motion character
- component-system approach
- responsive or adaptive implications
- accessibility and platform considerations
- trade-offs, risks, and validation needs
- evidence showing why the option fits this product

Make the options structurally and visually distinct. Do not return palette swaps, superficial themes, generic card grids, unexplained gradients, interchangeable SaaS layouts, or other AI-default aesthetics.

Return REQUIRES_APPROVAL and wait for selection. Do not implement an unapproved option.

### 4. Define the approved system

For the supplied or selected direction:

- define required pages, screens, sections, routes, and navigation relationships
- map entry points, goals, inputs, decisions, system responses, alternate paths, errors, recovery, completion, and next steps
- specify page and screen purpose, hierarchy, content order, actions, components, and applicable states
- define component behavior, feedback, validation, keyboard and focus behavior, assistive-technology requirements, and responsive behavior
- define the typography, color, spacing, sizing, grid, layout, imagery, iconography, shape, elevation, and motion system
- define responsive or adaptive behavior for navigation, content order, forms, tables, media, actions, overlays, overflow, zoom, localization, dynamic content, and long content
- record material decisions and their evidence

Do not invent final factual, legal, policy, or marketing copy. Mark missing approved content as a dependency.

### 5. Plan the implementation

Map the approved design to the actual project:

- identify files, components, tokens, styles, assets, routes, and tests that must change
- identify existing code that can be retained for behavior
- identify obsolete visual rules and assets that must be replaced or removed
- preserve project architecture and supported framework conventions
- verify official documentation for the installed framework, component library, and platform when implementation depends on version-specific behavior
- keep changes within the approved scope

Do not start implementation while a critical direction, product requirement, content dependency, or scope conflict remains unresolved.

### 6. Implement the approved design

Apply the selected design to the authorized design or source files.

- update shared tokens and components before adding local exceptions
- implement the required information architecture, layouts, flows, components, interactions, states, and responsive behavior
- preserve required product behavior and data handling
- replace obsolete old-design presentation that conflicts with the approved system
- remove unused old visual rules only after confirming that no in-scope consumer still requires them
- maintain semantic structure and applicable accessibility behavior
- avoid unrelated cleanup or refactoring

### 7. Verify the implementation

Run the applicable project checks, including build, lint, type, unit, integration, and UI checks when available.

Inspect the rendered result across the required viewports, states, routes, themes, languages, and input methods that are available in scope.

Verify:

- the implementation matches the approved option or supplied direction
- the old visual direction is not preserved unintentionally
- no accidental hybrid of old and new tokens, components, or styling remains
- required content, behavior, flows, routes, and states still work
- loading, empty, error, success, permission, disabled, and recovery states are covered where applicable
- responsive behavior, overflow, zoom, localization, and dynamic content are handled
- keyboard, focus, semantics, accessible names, contrast, target sizes, reduced motion, and non-color indicators meet the applicable design and implementation requirements
- no new unsupported dependency or scope expansion was introduced

Do not claim usability, accessibility conformance, browser or device compatibility, performance, or regression safety beyond the checks actually completed.

## Output

Return:

1. Mode and inspected material
2. Product-specific design basis
3. Three design options and approval status, when EXPLORE_OPTIONS applies
4. Approved design and implementation decisions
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

- The result is derived from this product rather than a reusable generic aesthetic.
- Three options were returned when no direction had been approved.
- No option was selected or implemented without approval.
- A full redesign did not preserve the old visual direction by default.
- Required functionality, content, flows, constraints, and explicitly protected brand elements remain intact.
- Existing design elements were classified as PRESERVE, REWORK, or REPLACE.
- The implemented files express one coherent approved design system.
- No accidental mixture of old and new styling remains.
- Page, component, state, responsive, platform, and accessibility behavior is implemented where relevant.
- Formal-source claims are current, applicable, and traceable.
- Product-fit decisions are supported separately from formal guidance.
- Applicable project checks were run and their actual results were reported.
- No implementation or validation result was fabricated.

## Fail closed

If product objective, scope, user tasks, or functional requirements are insufficient to produce a product-specific design, return:

INSUFFICIENT_EVIDENCE — A product-specific design cannot be created without the missing product objective, scope, user tasks, or functional requirements.

If implementation is requested but the required project or design files are unavailable, return:

INSUFFICIENT_EVIDENCE — The design can be specified, but implementation cannot be completed without access to the required project or design files.

Do not replace missing product evidence with a generic design. Do not claim implementation when files were not changed and verified.