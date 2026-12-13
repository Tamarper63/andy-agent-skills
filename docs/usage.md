# Usage

How to use each type of content once it is available to your agent. Install commands, destinations and updates are in [Installation](installation.md); which type fits a need is explained in [Content Types](content-types.md).

| Type | Takes effect | Use it when |
|---|---|---|
| [Skill](#skills) | When you invoke it, or when the host matches the task to its description | A task needs a defined procedure: a review, a test plan, a specification |
| [Rule](#rules) | At every session start, once installed | A behavior should apply to all relevant tasks |
| [Prompt template](#prompt-templates) | Once, each time you send it | A one-off request with your own inputs |
| [Profile](#profiles) | Through the components it lists | A task needs several components together |

## Skills

Pick a skill from the [skills catalog](../skills/README.md). Each entry says what the skill delivers and what it does not cover; for website work, [Choosing among the UI/UX skills](../skills/README.md#choosing-among-the-uiux-skills) separates review, specification, optimization and redesign.

- **Invoke it by name** for predictable results. The name depends on how it was installed; see [Install and invoke](../skills/README.md#install-and-invoke). A standalone `reviewing-regression-risk` is `/reviewing-regression-risk` in Claude Code and `$reviewing-regression-risk` in Codex.
- **Or let the host choose it.** Both hosts can load a skill on their own when the task matches its description ([How the hosts use installed skills](installation.md#how-the-hosts-use-installed-skills)). Results of the selection tests in Claude Code, and their limits: [Evaluation](evaluation.md#behavioral-evaluations).
- **Supply the inputs the skill asks for.** Each `SKILL.md` describes its inputs, such as a diff, a repository path, a URL or the documents to compare, and what it does when one is missing.

Example: in a project with a pending change, invoke `/reviewing-regression-risk` and ask which callers the diff could affect and what to verify first.

## Rules

A rule is a standing instruction. Choose one in the [rules catalog](../rules/README.md#choose-a-rule), check its **Requires** note, and install it with its [install command](rule-install-commands.md). After a new session starts, it applies to every relevant task without being named.

- Install only the rules a project needs: each one adds standing text to every session. [Dependencies and interactions](../rules/README.md#dependencies-and-interactions) lists the rules that conflict or depend on each other.
- To apply a rule to one task only, paste its text into the request instead of installing it.
- Check that a rule loaded with the steps in the [worked example](installation.md#worked-example-preserve-task-scope).

Example: with [Preserve Task Scope](../rules/preserve-task-scope.md) installed, give the agent the specification for a change. It checks each planned action against the approved scope, and goes beyond that scope only after you explicitly authorize the specific change.

## Prompt templates

A prompt template is not installed. Open one from the [catalog](../prompt-templates/README.md), copy its **Prompt** block, replace each placeholder with your material, and send it ([How to use a template](../prompt-templates/README.md#how-to-use-a-template)).

Example: to see what changed between two drafts, fill in [Compare documents](../prompt-templates/compare-documents.md) with the baseline and the revised document, and attach both.

A template does not load rules or skills. Install those separately if the request needs them.

## Profiles

A profile names components that only produce the intended behavior together. Apply it by installing each component it lists, in the stated order and to the same destination ([Profiles](../profiles/README.md)).

Example: [Evidence-Gated Academic Mode](../profiles/evidence-gated-academic-mode.md) combines two rules for answers with authoritative citations and fixed VERIFIED / NOT VERIFIED / CONFIDENCE / NEXT STEPS sections.

## Check what is active

| To check | See |
|---|---|
| Which skills a host has loaded | [One skill with gh skill](installation.md#one-skill-with-gh-skill) and [All skills as a plugin](installation.md#all-skills-as-a-plugin), "Check" |
| Whether a rule loaded | [Worked example: Preserve Task Scope](installation.md#worked-example-preserve-task-scope), step 5 |
| Whether a skill is installed twice | [Install and invoke](../skills/README.md#install-and-invoke) |
| Whether updates are available | [Updates](installation.md#updates) |

## Feedback

Report a problem or ask a question through [GitHub Issues](https://github.com/Tamarper63/andy-agent-skills/issues/new/choose), using the bug report or question form; see [Contributing](../CONTRIBUTING.md). Report suspected vulnerabilities privately as described in the [security policy](../SECURITY.md), and conduct concerns through the [Code of Conduct](../CODE_OF_CONDUCT.md#reporting). Do not post credentials or private information in an issue.
