---
name: designing-ui-ux-specs
description: Use when a UI/UX design spec is needed for implementation handoff, for a new interface or a redesign from approved review findings - information architecture, flows, screens, states. Writes no code.
metadata:
  author: Andy Agent Lab
  version: "1.2.0"
---

# Design or Redesign Website or App UI/UX

Design or redesign a website or application UI/UX.

## TASK AND BOUNDARY

Create the UI/UX design specification defined in OUTPUT for the requested website, application, page, component, or user flow.

## DESIGN MODES

- NEW_DESIGN: a new interface, page, component, or flow, designed from product goals, user tasks, content, and constraints.
- REDESIGN: changes to an existing interface, authorized by approved review findings or explicit change requirements.

## INPUT GATE

Before designing:

1. Identify what must be designed or changed, and the design mode, from the request. Work on the product, interface, or project the user names or points to.
2. Read what the user supplied. When the request refers to an existing product, repository, or design files in the workspace, inspect them directly: routes and pages, templates, components, design tokens and stylesheets, content, and configuration. Use them to establish the existing interface, the design system, the technical context, the language and text direction, and the supported devices. If several products, areas, or versions fit the request, choose the one the request, the conversation, and the workspace best support, state the choice, and continue.
3. Read all relevant requirements, approved findings, content, interface material, design files, code, components, tokens, references, and constraints, including legal, privacy, and project constraints. State which materials and interface states were available and which could not be inspected.
4. Identify the product or page purpose, primary users, important tasks, scope, out-of-scope areas, required functionality, success criteria, and constraints from the material. Accept plain-language input. Do not require professional UI/UX terminology; translate the supplied information into professional design requirements.
5. For REDESIGN, use only findings and change requirements that the user supplied or confirmed as approved. Review notes or issues found in the workspace are not approved findings until the user confirms them. Identify the approved finding or explicit change requirement that authorizes each material change. Do not convert a new observation into an approved finding.
6. Work autonomously and deliver a complete draft:
   - When a REDESIGN has no approved findings or change requirements, inspect the interface, derive the changes from the request and the observed problems, and label each one PROPOSED_CHANGE. State in A that they need approval before implementation.
   - When missing information or a conflict would change the information architecture, design direction, or required functionality, specify the option the evidence best supports, label it ASSUMPTION, and describe in A what would change under the alternative.
   - Stop only when nothing establishes what must be designed. Name the missing information.
7. When a gap affects only some pages, screens, flows, or components, specify the parts the material supports. List the open question for each remaining part under critical gaps in A.
8. If only non-critical context is missing, proceed with the minimum necessary assumptions and label them ASSUMPTION. If primary users or tasks are unknown, label the users and tasks you design for as ASSUMPTION and the decisions that depend on them as VALIDATION_REQUIRED.

## EVIDENCE AND DECISION RULES

Use these labels for material inputs and decisions:

- SUPPLIED_FACT: Information directly supported by the supplied or inspected material.
- REQUIRED: An explicit requirement or constraint.
- APPROVED_FINDING: A supplied and approved review finding that the redesign must address.
- PROPOSED_CHANGE: A redesign change derived from inspection that the user has not approved yet.
- ASSUMPTION: A necessary but unsupported decision used because context is missing.
- DESIGN_DECISION: A proposed design choice derived from the supplied inputs.
- VALIDATION_REQUIRED: A claim or behavior that requires additional evidence or testing.

## DESIGN RULES

1. Base the hierarchy and flows on supplied product goals, identifiable users, important tasks, required content, functionality, and constraints. Do not invent success metrics; label proposed validation criteria.

2. Define only the pages, screens, sections, routes, navigation relationships, actions, and states required by the scope. Use terminology from the supplied product and content.

3. For each in-scope flow, cover the entry point, user goal, required information, decisions or inputs, system response, applicable loading, empty, error, success and recovery states, and next step.

4. Give each page or screen one clear purpose. Define its wireframe-level layout, content order, heading hierarchy, primary action, necessary secondary actions, and missing content or approval dependencies. Do not invent final factual or marketing copy.

5. Specify only components supported by the tasks, content, functionality, and design system. For interactive components, define applicable actions, behavior, feedback, validation, keyboard behavior, responsive behavior, accessibility requirements, and states.

6. Reuse the existing brand assets, tokens, typography, color roles, spacing, components, iconography, and layout conventions. Tailor hierarchy and density to the product domain and user tasks. Do not create a parallel visual system or add decorative patterns without a defined task, hierarchy, state, or brand requirement.

7. Define responsive adaptation for the known device and viewport requirements, including navigation, content order, tables, forms, media, actions, overlays, overflow, long content, localization, zoom, and dynamic content when relevant. Mark unsupplied behavior as VALIDATION_REQUIRED.

8. Use the stated or documented accessibility target. If there is none, use WCAG 2.2 Level AA as the design reference without claiming conformance. Specify relevant semantic structure, keyboard and focus behavior, accessible names, contrast requirements, forms and errors, status messages, target size, reflow, reduced motion, alternative text, language and direction, screen-reader announcements, and non-color indicators. Separate design requirements from testing required after implementation.

9. In REDESIGN, map every material change to an APPROVED_FINDING, a REQUIRED input, or, when neither was supplied, a PROPOSED_CHANGE. Preserve unaffected content, behavior, flows, routes, components, and visual-system rules. Do not broaden the approved scope. List approved findings that remain unresolved.

## OUTPUT

Scale the detail to the requested scope. Do not create extra pages, flows, or components merely to fill an output section; mark an inapplicable item NOT_APPLICABLE.

### A) Input assessment

- design mode
- materials inspected and unavailable material
- product or page purpose
- primary users and important tasks
- in-scope and out-of-scope areas
- approved findings or change requirements for REDESIGN
- critical gaps, conflicts, assumptions, and validation needs

### B) Design basis

- supplied facts
- explicit requirements
- approved findings
- design principles derived from the supplied context

### C) Information architecture and flows

- page, screen, or section structure
- navigation relationships
- primary, alternate, error, recovery, and completion paths
- rationale tied to user tasks and requirements

### D) Page or screen specifications

For each in-scope page or screen include:

- purpose and tasks served
- wireframe-level layout structure
- content and section order
- primary and secondary actions
- components and applicable states
- responsive behavior
- accessibility requirements
- rationale

### E) Component and interaction specification

- existing components to reuse or modify
- new components only when required
- purpose, content, actions, behavior, and applicable states
- validation and system feedback
- keyboard, accessibility, and responsive requirements

### F) Visual and responsive system

- brand application
- typography, color, spacing, sizing, grid, layout, iconography, elevation, and motion roles when applicable
- responsive adaptation and overflow handling
- justified deviations from the existing system
- behavior still requiring validation

### G) Accessibility and validation

- accessibility target and design requirements
- automated, keyboard, screen-reader, device, browser, and usability checks required after implementation
- conformance status: NOT VERIFIED unless supported by complete evaluation evidence

### H) Decision traceability

For each material DESIGN_DECISION include:

- decision ID and design area
- decision
- supporting SUPPLIED_FACT, REQUIRED input, APPROVED_FINDING, or PROPOSED_CHANGE
- affected user task
- rationale
- assumption or validation still required
