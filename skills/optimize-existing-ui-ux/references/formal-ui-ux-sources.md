# Formal UI/UX source routing

Use this file to select and verify sources. Do not treat it as a universal checklist.

## Evidence classes

Keep these evidence classes separate:

1. Normative standard — establishes requirements within its stated scope.
2. Official platform guidance — establishes vendor-recommended platform behavior and patterns.
3. Supplied product or design system — establishes project-specific rules and constraints.
4. Product evidence — establishes user, task, content, domain, and context needs.
5. Professional design decision — a reasoned proposal that remains subject to validation.

Never present a professional decision or common pattern as a formal requirement.

## Source selection procedure

1. Identify the interface platform, operating system, delivery technology, component system, and required accessibility target.
2. Select only sources whose scope applies to that environment.
3. Open the current official source and verify its title, version or update state, relevant section, and qualification.
4. Record the exact source beside each material standards-based or platform-specific claim.
5. If an exact requirement depends on a paywalled or unavailable standard, use a supplied licensed copy or return INSUFFICIENT_EVIDENCE for that requirement. Do not reconstruct the requirement from memory or a summary.
6. When official sources conflict, compare scope, platform, version, and normative status. Do not combine incompatible rules.
7. Treat formal alignment and product fit as separate checks. A platform-compliant pattern can still be wrong for the product or task.

## Human-centred design and usability

- [ISO 9241-210:2019 — Human-centred design for interactive systems](https://www.iso.org/standard/77520.html)
  - Use to establish the applicable human-centred design lifecycle framework.
  - The official catalog confirms the standard and its scope; use the standard text itself for exact requirements.
- [ISO 9241-11:2018 — Usability: Definitions and concepts](https://www.iso.org/standard/63500.html)
  - Use when exact usability terminology or the relationship among users, goals, context, effectiveness, efficiency, and satisfaction matters.
  - Use the standard text itself for exact requirements or definitions.

Do not claim that a design is usable without evidence from evaluation with representative users and tasks in the relevant context.

## Web interfaces

- [W3C Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/)
  - Use for web-content accessibility requirements and success criteria.
  - Treat Level AA as a design target only when supplied or explicitly adopted. Do not claim conformance from a specification, screenshot, automated check, or partial inspection.
- [W3C Understanding Conformance](https://www.w3.org/WAI/WCAG22/Understanding/conformance)
  - Use when defining or qualifying a WCAG conformance claim.
- [W3C ARIA Authoring Practices Guide](https://www.w3.org/WAI/ARIA/apg/)
  - Use for applicable web-widget semantics, keyboard interaction, roles, states, and properties.
  - Confirm that the chosen pattern matches the actual component and technology.
- [W3C Involving Users in Web Projects](https://www.w3.org/WAI/planning/involving-users/)
  - Use to distinguish design assumptions from evidence gathered with users, including users with disabilities.

WCAG applies to web content. Do not use it as the only platform guidance for a native application.

## Apple platforms

- [Apple Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines/)
- [Apple Human Interface Guidelines — Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility)

Use the sections applicable to the actual Apple platform and input methods. Do not transfer iOS conventions automatically to macOS, watchOS, tvOS, or visionOS.

## Android and Material

- [Android — Principles for improving app accessibility](https://developer.android.com/guide/topics/ui/accessibility/principles)
- [Material Design 3](https://m3.material.io/)
- [Material Design 3 — Foundations](https://m3.material.io/foundations/)

Use Android guidance for native Android behavior and accessibility. Use Material guidance only when Material is the selected or supplied design system; do not impose Material on a product using another approved system.

## Windows and Fluent

- [Windows app design guidelines](https://learn.microsoft.com/windows/apps/design/guidelines-overview)
- [Windows app accessibility overview](https://learn.microsoft.com/windows/apps/design/accessibility/accessibility-overview)
- [Fluent 2 Design System](https://fluent2.microsoft.design/)

Use Windows guidance for Windows-native applications. Use Fluent rules only when Fluent is selected or supplied.

## Supplied design systems and component libraries

Treat current official documentation for the supplied design system, framework, and component library as implementation constraints. Verify the installed version when repository evidence is available. Do not recommend a component or behavior that the installed version does not support without labeling the dependency.

## Product-fit evidence

Use supplied product requirements, approved research, user tasks, content, analytics, domain rules, brand rules, technical constraints, and observed interface material to establish product fit.

Formal sources cannot establish:

- who the product's users are
- which tasks matter most
- what information users require
- the correct business rules or content
- whether a design succeeds with representative users
- whether a visual direction expresses the intended brand

Return INSUFFICIENT_EVIDENCE when a material product-fit conclusion lacks this evidence.