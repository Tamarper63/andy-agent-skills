# Andy Agent Skills

Skills, rules and prompt templates that make AI coding agents work from evidence: read the relevant material first, show what each finding rests on, and report what could not be verified. They work with Claude Code and Codex, and are maintained by [Andy Agent Lab](https://www.andyagentlab.com/library/).

[Quick start](#quick-start) · [What is included](#what-is-included) · [Skills](#skills) · [Documentation](#documentation) · [Development](#development)

## Quick start

Install one skill in the project you are working on, with a [GitHub CLI](https://cli.github.com/manual/gh_skill_install) version that has `gh skill`:

```sh
# Claude Code
gh skill install Tamarper63/andy-agent-skills reviewing-regression-risk --agent claude-code --scope project

# Codex
gh skill install Tamarper63/andy-agent-skills reviewing-regression-risk --agent codex --scope project
```

Start a new session and ask what your current change could break. The agent finds the change in your workspace, traces the affected callers and contracts, and tells you what to verify first. To call the skill by name, type `/reviewing-regression-risk` in Claude Code or `$reviewing-regression-risk` in Codex.

Other ways to install:

| You want | Use |
| --- | --- |
| All skills at once | The [`andy-agent-skills` plugin](docs/installation.md#all-skills-as-a-plugin) for Claude Code or Codex |
| A skill in Claude.ai, or without GitHub CLI | A [ZIP archive](docs/installation.md#one-skill-as-a-zip-archive) from the latest release |
| A rule that applies to every session | Its [install command](docs/rule-install-commands.md) |
| A prompt for a single chat | Copy a [prompt template](prompt-templates/README.md); nothing to install |

Install each skill one way only, so that the agent does not list it twice.

## What is included

| Type | What it does | When it applies |
| --- | --- | --- |
| [Skills](skills/README.md) | Procedures for a kind of task, such as a review or test generation | When you call one, or when the task matches its description |
| [Rules](rules/README.md) | Standing instructions, such as which evidence counts | In every session, once installed |
| [Prompt templates](prompt-templates/README.md) | Requests that you fill in with your own material | Once, when you send one |
| [Profiles](profiles/README.md) | Rules that are meant to be installed together | Through the rules they list |

## Skills

| Task | Skills |
| --- | --- |
| Review code and changes | [Code best practices](skills/reviewing-code-best-practices/SKILL.md) · [Regression risk](skills/reviewing-regression-risk/SKILL.md) · [Architecture and boundaries](skills/reviewing-architecture-boundaries/SKILL.md) · [Implementation against official documentation](skills/checking-implementation-against-docs/SKILL.md) |
| Plan a refactor | [Behavior-preserving refactors](skills/planning-behavior-preserving-refactors/SKILL.md) |
| Write code as a beginner | [Beginner-friendly code](skills/writing-beginner-friendly-code/SKILL.md) |
| Test | [Generate unit tests](skills/generating-unit-tests/SKILL.md) · [Review test coverage](skills/reviewing-test-coverage/SKILL.md) |
| Design and improve interfaces | [Review UI/UX](skills/reviewing-ui-ux/SKILL.md) · [Optimize an existing interface](skills/optimize-existing-ui-ux/SKILL.md) · [Create or redesign an interface](skills/create-or-fully-redesign-ui-ux/SKILL.md) · [Write a design specification](skills/designing-ui-ux-specs/SKILL.md) |
| Check a website | [Website SEO](skills/reviewing-website-seo/SKILL.md) · [GA4 event and funnel tracking](skills/auditing-ga4-funnel-tracking/SKILL.md) |
| Research and verify | [Current facts with web search](skills/verifying-facts-with-web-search/SKILL.md) · [Research a topic](skills/researching-a-topic/SKILL.md) · [Deep analysis](skills/performing-deep-analysis/SKILL.md) · [Exhaustive scan of files](skills/scanning-artifacts-exhaustively/SKILL.md) |
| Write and edit | [Humanize text](skills/humanizing-text/SKILL.md) · [Grammar and clarity](skills/reviewing-grammar-and-clarity/SKILL.md) · [Terminology consistency](skills/controlling-terminology-consistency/SKILL.md) · [Academic article drafts](skills/reviewing-academic-article-drafts/SKILL.md) |
| Analyze documents | [Summarize key points](skills/summarizing-key-points/SKILL.md) · [Compare documents](skills/comparing-documents/SKILL.md) · [Classify with your labels](skills/classifying-material-with-labels/SKILL.md) |

The skills work autonomously. When a detail is missing, the agent takes it from the project, states the choice it made and continues. It waits for you where a decision is yours, such as choosing a design direction. The [skills catalog](skills/README.md) gives the output, limits, inputs and required access of each skill.

## Documentation

- [Installation and updates](docs/installation.md): every installation method, destinations, checks and updates
- [Usage](docs/usage.md): how to use each content type
- [Compatibility](docs/compatibility.md): supported hosts and what has been verified in each
- [Content types](docs/content-types.md): when something is a skill, a rule, a template or a profile
- [Evaluation](docs/evaluation.md): how the skills are tested, and the limits of those tests
- [Changelog](CHANGELOG.md)

## Development

The repository checks need Python 3.11 or later. On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt
.venv/bin/python scripts/validate_skills.py
.venv/bin/python scripts/check_distribution.py
.venv/bin/python -m unittest discover -s tests
```

They cover skill metadata, plugin manifests, generated pages, packaging and the release rules, and [run on every pull request and push to `main`](.github/workflows/validate-skills.yml). The [behavioral evaluations](evals/README.md) run real agent sessions and are started by hand. Maintainers: see [Publishing a version](docs/installation.md#for-maintainers-publishing-a-version).

## Feedback

Report problems and ask questions through [GitHub Issues](https://github.com/Tamarper63/andy-agent-skills/issues/new/choose). External pull requests are not accepted; see [Contributing](CONTRIBUTING.md). Report suspected vulnerabilities privately, as described in the [security policy](SECURITY.md).

## License

[Apache License 2.0](LICENSE)
