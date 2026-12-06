# Skills

Each directory is an [Agent Skills](https://agentskills.io/specification) package: a `SKILL.md` file with `name` and `description` frontmatter, plus any supporting files under `references/`. Some skills also include `agents/openai.yaml`, interface metadata used by Codex.

A skill is a reusable procedure that runs when it is needed. It does not apply all the time.

- **Selection:** the host lists each skill's name and description and loads the full `SKILL.md` only when the skill is used.
- **Invocation:** none of these skills restricts it. You can name a skill to use it, and Claude Code and Codex can also select one on their own when the task matches its description.

## Install and invoke

Install a skill in one of two ways. The way you install it decides the name you invoke it by.

| Installed as | How | Claude Code | Codex |
|---|---|---|---|
| A standalone skill | `gh skill install` one skill or `--all`, or copy the skill folder | `/reviewing-website-seo` | `$reviewing-website-seo` |
| Part of the `andy-agent-skills` plugin | Install the plugin from the `andy-agent-lab` marketplace: all skills at once | `/andy-agent-skills:reviewing-website-seo` | `$andy-agent-skills:reviewing-website-seo` |

Commands, scopes, checks and updates: [Installation › Skills](../docs/installation.md#skills).

**Install each skill one way.** A host does not merge a standalone copy with the plugin's copy. With both installed, Claude Code lists `reviewing-website-seo` (Project) and `andy-agent-skills:reviewing-website-seo` (Plugin), and Codex lists both names, so the same instructions are offered twice and the two copies update separately. Before installing the plugin, delete the standalone copies of its skills: `gh skill list` shows each one with its path, and `gh skill` has no remove command, so delete that folder. To keep a single skill, install it standalone and leave the plugin out.

Validation: `python scripts/validate_skills.py` (see [Validation](../README.md#validation)).

## Choosing among the UI/UX skills

Four skills cover website and app interfaces. They differ in whether an interface already exists, whether its design concept is kept, and whether the skill changes files:

| Situation | Skill | Changes files |
|---|---|---|
| Review an existing interface and get prioritized recommendations | [Reviewing UI/UX](reviewing-ui-ux/SKILL.md) | No |
| Improve an existing interface as a whole while keeping its design concept and brand | [Optimize Existing Website and App UI/UX](optimize-existing-ui-ux/SKILL.md) | Yes |
| Build a new interface, or replace the current visual and interaction direction | [Create or Fully Redesign Website and App UI/UX](create-or-fully-redesign-ui-ux/SKILL.md) | Yes |
| Produce a design specification for implementation handoff, from requirements or from approved review findings | [Designing UI/UX Specifications](designing-ui-ux-specs/SKILL.md) | No |

## Code & Engineering

### [Reviewing Code Against Language and Framework Best Practices](reviewing-code-best-practices/SKILL.md)

Reviews the quality of specific code against language and framework best practices, from naming and control flow to error handling, input validation, configuration and testability. You receive findings with code locations and suggested changes, with guidance-backed findings kept apart from conventions and required fixes kept apart from optional improvements.

- **Use when:** Use when the main question is the implementation quality of specific code.
- **Limits:** Not for architecture boundary reviews, standards-compliance verification against official docs, security audits, or refactor planning.
- **Inputs:**
  - Code to review: The function, file, module, component, or configuration.
  - Technical context: Language, framework, runtime, library, platform, and package manager where known.
- **Access:** Needs read access to the code under review (repository or pasted excerpts). Web access is optional and only used to consult official language or framework guidance. Read-only; does not modify files.
- **Related:** [Reviewing Architecture and Boundaries](reviewing-architecture-boundaries/SKILL.md), [Checking Implementation Against Official Documentation](checking-implementation-against-docs/SKILL.md), [Planning Behavior-Preserving Refactors](planning-behavior-preserving-refactors/SKILL.md)

### [Checking Implementation Against Official Documentation](checking-implementation-against-docs/SKILL.md)

Checks your code, configuration, API usage, runtime behavior or design material against official documentation, standards or vendor guidance for the versions you use. You receive findings tied to the source behind each one, a file-by-file remediation plan and a confidence score.

- **Use when:** Use when an implementation must be validated against authoritative guidance, especially for version-sensitive framework, library, runtime, API, or protocol behavior.
- **Limits:** Requires supplied authoritative sources or web access to them. Not for architecture classification or general code-quality review.
- **Inputs:**
  - Goal: The change, review question, or implementation decision to validate.
  - Implementation materials: Code, file tree, configuration, API usage, logs, or design and documentation excerpts.
  - Constraints: Language, framework, library, runtime, platform, API version, compatibility target, and non-functional limits.
  - Authoritative sources, or permission and capability to retrieve them: Official documentation, standards, or primary vendor references.
- **Access:** Needs read access to the implementation under review and either supplied authoritative sources or web access to official documentation. Without either, the review stops with INSUFFICIENT_EVIDENCE. Read-only; does not modify files.
- **Related:** [Reviewing Architecture and Boundaries](reviewing-architecture-boundaries/SKILL.md), [Reviewing Code Against Language and Framework Best Practices](reviewing-code-best-practices/SKILL.md)

### [Reviewing Architecture and Boundaries](reviewing-architecture-boundaries/SKILL.md)

Reviews your system's architecture and module boundaries from the code or design material you supply. You receive an evidence-based classification, findings on layering, dependency direction, boundary leakage, interface contracts, state ownership and coupling, and the smallest set of structural changes, with a confidence score.

- **Use when:** Use when the main question is whether system structure, layers, ownership, or dependency flow are correct.
- **Limits:** Not for framework best-practice sweeps, code-quality review, security review, or performance tuning.
- **Inputs:**
  - Review goal: What to evaluate: the observed architecture, layering, dependency direction, state ownership, module or interface boundaries, or a specific structural concern.
  - Materials: Code, file tree or module map, diagrams, design notes, interface contracts, configuration excerpts, or repository access.
  - Constraints: Language, framework, runtime, platform, and deployment constraints that are known.
- **Access:** Needs read access to the code or design material under review (repository, files, or pasted excerpts). No network access required. Read-only; does not modify files.
- **Related:** [Checking Implementation Against Official Documentation](checking-implementation-against-docs/SKILL.md), [Reviewing Code Against Language and Framework Best Practices](reviewing-code-best-practices/SKILL.md), [Planning Behavior-Preserving Refactors](planning-behavior-preserving-refactors/SKILL.md)

### [Planning Behavior-Preserving Refactors](planning-behavior-preserving-refactors/SKILL.md)

Plans a small, staged refactor that improves code structure, readability or maintainability without changing what the code does from the outside. You receive the behavior to preserve, current structure issues, required and optional changes, behavior-change risks and the tests or checks to run.

- **Use when:** Use before extracting functions, reducing duplication, simplifying control flow, renaming internals, or separating responsibilities.
- **Limits:** Produces a plan only; does not edit code or claim the refactor was run or tested.
- **Inputs:**
  - Current code: The function, file, module, or component to refactor.
  - Refactor goal: What should improve: readability, duplication, function size, naming, control flow, responsibility boundaries, or maintainability.
- **Access:** Needs read access to the code to refactor (repository or pasted excerpts); searching callers and existing tests improves the plan. Running existing tests for a baseline is optional and requires command-execution permission. Does not modify files.
- **Related:** [Reviewing Architecture and Boundaries](reviewing-architecture-boundaries/SKILL.md), [Reviewing Code Against Language and Framework Best Practices](reviewing-code-best-practices/SKILL.md), [Reviewing Test Coverage](reviewing-test-coverage/SKILL.md)

### [Reviewing Regression Risk](reviewing-regression-risk/SKILL.md)

Identifies what a specific code, API, schema, configuration, dependency, integration or runtime change could break. You receive the directly affected behavior, adjacent flows, contract and compatibility risks, shared state, permissions, error handling and data validation, prioritized by where verification should focus.

- **Use when:** Use when assessing the regression risk of a diff, pull request, or described change.
- **Limits:** Does not review test coverage, write tests, create patches, or produce a change set.
- **Inputs:**
  - Change summary: What changed, why, and which area may be affected.
  - Changed files or excerpts: Code, configuration, schema, API contract, dependency, or integration changes.
- **Access:** Needs the change itself (a diff, changed files, or a git repository with read access) and read access to related code for tracing callers. No network access required. Read-only; does not modify files.
- **Related:** [Reviewing Test Coverage](reviewing-test-coverage/SKILL.md), [Generating Unit Tests](generating-unit-tests/SKILL.md), [Planning Behavior-Preserving Refactors](planning-behavior-preserving-refactors/SKILL.md)

## Testing

### [Generating Unit Tests](generating-unit-tests/SKILL.md)

Writes focused unit tests for the code you name, following your project's existing test framework, runner, file layout, fixtures and conventions. You receive the complete test code, the test command and the actual result of the narrowest relevant test run, or a clear note that the tests were not written or not run.

- **Use when:** Use when new unit tests are needed for a file, function, class, module, or component.
- **Limits:** Not for auditing whether existing tests are adequate.
- **Inputs:**
  - Repository, ZIP, or code: Enough of the project to identify the implementation, test framework, file structure, configuration, and existing conventions.
  - Target code: The file, function, class, module, or component to test.
- **Access:** Needs read access to the project and its existing tests. Writing test files and running tests require file-write and command-execution permission; without them, returns the proposed tests and marks them not written and not run.
- **Related:** [Reviewing Test Coverage](reviewing-test-coverage/SKILL.md), [Reviewing Regression Risk](reviewing-regression-risk/SKILL.md)

### [Reviewing Test Coverage](reviewing-test-coverage/SKILL.md)

Audits your existing tests against the features, behavior, requirements or implementation they should cover. You receive a coverage rating per feature (Covered, Weakly covered, Not covered or Not assessable), test quality problems such as weak assertions or fixture, mock and setup issues, and the missing scenarios.

- **Use when:** Use when the question is whether existing tests adequately cover specified behavior.
- **Limits:** Does not write tests, analyze broader regression risk, or produce a remediation plan.
- **Inputs:**
  - Test basis: The features, behavior, requirements, or implementation evidence that define what should be tested.
  - Existing tests: Test files or excerpts, assertions, fixtures, mocks, setup, cleanup, and test data.
- **Access:** Needs read access to the tests and to the behavior, requirements, or implementation they should cover (repository or pasted excerpts). Running tests or coverage tools is optional, requires command-execution permission, and is done only when the user asks. Does not modify files.
- **Related:** [Generating Unit Tests](generating-unit-tests/SKILL.md), [Reviewing Regression Risk](reviewing-regression-risk/SKILL.md)

## Website & UX

### [Reviewing UI/UX](reviewing-ui-ux/SKILL.md)

Reviews an existing website or app interface against UI/UX best practices, platform guidance and accessibility standards. You receive prioritized, concrete design recommendations on hierarchy, layout, typography, spacing, color, consistency, navigation, interaction feedback, accessibility and responsive behavior, each linked to its supporting source.

- **Use when:** Use when someone wants to improve the visual quality, consistency, or usability of an existing interface.
- **Limits:** Recommendations only; does not implement changes or produce a full design specification.
- **Inputs:**
  - Interface: A URL, screenshots, or design files you can inspect.
  - Product and intended users: What the product does and who uses it.
  - Main user task: What users need to accomplish.
  - Scope and constraints: Screens to review, platform, brand, or design-system requirements.
- **Access:** Needs access to the interface (URL with a browser or fetch tool, screenshots, or design files) and web search for current best-practice sources. Without web search, recommendations are limited to observed issues and marked unsourced. Does not modify files.

### [Optimize Existing Website and App UI/UX](optimize-existing-ui-ux/SKILL.md)

Evaluates the complete in-scope UI/UX of an existing website or app against your product's goals, user tasks and platform guidance, from flows and information hierarchy to interaction states, visual consistency, responsive behavior and accessibility. Weak, inconsistent, inaccessible or misaligned execution is corrected even where it is long established, and the improvements are implemented across the affected pages, components and design tokens. The changes are checked with the build, tests and rendered views available in your project, and each one is traced to the finding behind it.

- **Use when:** Use when an existing interface needs its UI/UX improved as a whole, not only individual defects fixed.
- **Limits:** Not for a new interface or a change of direction: it does not introduce a new visual identity, a different design concept, or a parallel design system.
- **Inputs:**
  - Existing interface: A live URL, screenshots, recordings, design files, or a running build.
  - Product context: What the product does, who uses it, and the tasks that matter most.
  - Scope: The pages, flows, or components to cover, and any areas to leave out.
  - Project or design files: The repository or design files to change, with their components and tokens.
  - Brand and constraints: Brand and design-system guidelines, platforms and devices, languages, and accessibility requirements.
- **Access:** Needs a way to view the current interface, read and write access to the project or design files, and permission to run the project's build and tests. Web access to official platform and accessibility guidance strengthens the evaluation. Without write access, the improvements are specified but not implemented.
- **Related:** [Create or Fully Redesign Website and App UI/UX](create-or-fully-redesign-ui-ux/SKILL.md), [Reviewing UI/UX](reviewing-ui-ux/SKILL.md)

### [Create or Fully Redesign Website and App UI/UX](create-or-fully-redesign-ui-ux/SKILL.md)

Develops the UI/UX of a new website or app, or of a complete redesign, from your product's goals, users and tasks, covering user flows, information hierarchy, interaction design, the visual system, responsive behavior and accessibility. If no direction is set, you first choose from three distinct directions developed for your product. The selected or supplied direction is then implemented in your design or source files and checked with the build, tests and rendered views available in your project.

- **Use when:** Use when there is no interface yet, or when the current visual and interaction direction should be replaced rather than refined.
- **Limits:** A redesign starts from the product, not the current look: required content, functionality and protected brand elements carry over, while layout, typography, color and component styling are not kept by default.
- **Inputs:**
  - Product brief: What the product, page, or flow is for, who uses it, and their key tasks.
  - Scope and requirements: The pages, flows, and features in scope, with required content and business rules.
  - Brand and constraints: Brand assets, platforms and devices, languages, and accessibility or legal requirements.
  - Project or design files: The repository or design files to implement in; for a redesign, the current interface as well.
  - Chosen direction (optional): A design direction you have already decided on.
- **Access:** Needs read and write access to the project or design files and permission to run the project's build and tests. A way to view the rendered interface, and web access to official platform and accessibility guidance, strengthen the checks. Without write access, you receive the design without its implementation.
- **Related:** [Optimize Existing Website and App UI/UX](optimize-existing-ui-ux/SKILL.md), [Reviewing UI/UX](reviewing-ui-ux/SKILL.md)

### [Designing UI/UX Specifications](designing-ui-ux-specs/SKILL.md)

Turns product requirements, or approved review findings, into a UI/UX design specification for a new interface or a redesign. You receive the information architecture, user flows, page and component specifications, interaction states, responsive behavior and accessibility requirements, each traced to its decision, ready for implementation handoff.

- **Use when:** Use when product goals, user tasks, and requirements or approved findings are available and a design spec is needed.
- **Limits:** Does not review an existing interface, write code, or claim usability or accessibility conformance.
- **Inputs:**
  - Product and user context: What the product, site, page, or flow must do, who it serves, and the important user tasks.
  - Design scope and requirements: The pages, screens, components, flows, content, actions, and states in scope; out-of-scope areas. For REDESIGN, the approved findings or explicit change requirements.
  - Design and technical constraints: Existing interface material, brand assets, design-system tokens and components, framework or component library, browsers and devices, accessibility target, language and text direction, and other limits.
- **Access:** Works from supplied requirements, content, and interface material (files, screenshots, design files, or code with read access). No network access required. Does not modify code.
- **Related:** [Reviewing UI/UX](reviewing-ui-ux/SKILL.md)

### [Reviewing Website SEO](reviewing-website-seo/SKILL.md)

Reviews a website's technical SEO, on-page content, site structure, rendering and relevant search features against official search guidance, Google Search Central by default. You receive prioritized findings, each with its evidence, the guidance behind it, a concrete recommendation and a way to verify it.

- **Use when:** Use for a full website SEO review, a pre-publication check, a migration, or a review after site changes.
- **Limits:** Review and recommendations only; does not change files, deploy, or submit indexing requests, and does not audit analytics tracking or forecast rankings.
- **Inputs:**
  - Website or project: A live URL, repository, uploaded ZIP or archive, individual site files, or a combination.
  - Scope and context: Pages or sections in scope, production or staging, audience, locales, and recent changes.
  - Search evidence (optional): Search Console or performance data you can share, and any search engines beyond Google to consider.
- **Access:** Needs read access to what you supply: file access for a repository or archive, network access for a live site, and a browser or rendered evidence for rendering checks. Web access to official documentation strengthens the citations. Read-only; does not modify files, publish, or change account settings.
- **Related:** [Reviewing UI/UX](reviewing-ui-ux/SKILL.md), [Checking Implementation Against Official Documentation](checking-implementation-against-docs/SKILL.md), [Audit GA4 Event and Funnel Tracking](../prompt-templates/ga4-and-funnel-visibility-audit.md)

## Writing & Documents

### [Summarizing Key Points](summarizing-key-points/SKILL.md)

Condenses the documents, text, conversations, logs or screenshots you supply into an overview, key points or a timeline, using only that material. You receive a summary that keeps names, numbers, dates, conditions and qualifications, attributes claims to their sources and cites a location for each major point.

- **Use when:** Use when you need a faithful summary of material you provide, in a chosen focus, length, or format.
- **Limits:** Uses only the supplied material: no web research, added background, own recommendations, or detailed document comparison.
- **Inputs:**
  - Material to summarize: Files, pasted text, messages, logs, screenshots, or document links.
  - Focus and audience (optional): For example an executive overview, technical summary, timeline, or key points.
  - Format (optional): Language, length, structure, and whether several sources are summarized separately or together.
- **Access:** Needs read access to the supplied sources; opening a document link requires web access to that link. Does not change the sources.
- **Related:** [Compare Two Documents or Versions](../prompt-templates/compare-documents.md), [Classify Material With Your Labels](../prompt-templates/classify-provided-material.md)

### [Humanizing Text](humanizing-text/SKILL.md)

Rewrites text that sounds robotic or formulaic, such as stock openings, filler transitions, repetition and inflated wording, into direct, natural, professional language. You receive only the revised text, with its claims, facts, qualifications, terminology, language and formatting kept.

- **Use when:** Use when a draft sounds mechanical, generic, or over-formal and should read naturally without changing what it says.
- **Limits:** Does not add facts, examples, opinions, or personality, and does not translate, fact-check, or expand the text. Returns the revised text only, without explanations or change notes unless asked.
- **Inputs:**
  - Text to humanize: The passage, section, message, or document text to rewrite.
  - Audience, tone, and format (optional): Instructions about audience, context, tone, language, or format that should override the defaults.
- **Access:** Works on the text supplied or selected in the conversation. No file, repository, or network access required.
- **Related:** [Review Grammar and Clarity](../prompt-templates/grammar-and-clarity-review-without-changing-claims.md), [Summarizing Key Points](summarizing-key-points/SKILL.md)

## Research & Verification

### [Verifying Facts With Web Search](verifying-facts-with-web-search/SKILL.md)

Answers a factual question or checks a public claim against inspected public sources, preferring primary and official ones from the last 30 days, or up to 12 months with disclosure. You receive the answer, a claim-to-citation map, limits and disagreements, unverified claims and a numbered source list, or INSUFFICIENT_EVIDENCE instead of an unsupported conclusion.

- **Use when:** Use when the answer depends on current, changing, specialized, or citation-required public information.
- **Limits:** Public sources only: it cannot establish private account data, local configuration, or runtime state, and it does not answer from model recall.
- **Inputs:**
  - Question or claim: The exact question to answer or the claim to verify.
  - Scope (optional): The organization, product, version, jurisdiction, or timeframe the answer must apply to.
  - Source and citation requirements (optional): Sources to prefer or exclude, and how citations should appear.
- **Access:** Needs web search and the ability to open result pages; search snippets alone are not used as evidence. Without browsing it works only from public-source material you supply and says no live check was done, or reports BROWSING_UNAVAILABLE. Does not modify files.
- **Related:** [Cited Authoritative Sources](../rules/cited-authoritative-sources.md), [Research a Topic](../prompt-templates/research-a-topic.md)
