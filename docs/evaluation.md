# Evaluation and Validation

Two kinds of tests cover this repository: automatic checks of its files and tooling, and behavioral evaluations of the skills in real agent sessions.

## Automatic checks

The [validation workflow](../.github/workflows/validate-skills.yml) is configured to check:

- Skill metadata, local references, and supporting-file inclusion.
- Plugin and marketplace configuration, inventory consistency, and generated rule installation commands.
- Regression behavior of distribution checks, packaging, and release tooling.
- Release file contents and their correspondence with tracked source files.
- That every evaluation case is complete and belongs to an existing skill.
- Answer contracts, the spelling of output markers in skill texts, and that every skill's copies of the shared tools in `tools/` are current.
- That the plugin's hooks name published files, and that the generated profile pages are current.
- The behaviour of every bundled script and of the optional completion gate, with fixtures that contain known defects: unit and integration tests in `tests/`.

Setup and commands: [Development](../README.md#development). These checks do not run a model, so they do not show how an agent behaves with a skill. They do show that each script decides correctly on known inputs, and the [limits of each check](enforcement.md#what-the-checks-do-not-prove) still apply.

## Behavioral evaluations

18 of the 30 skills have published cases in [`evals/`](../evals/README.md), three each, 54 in total. Not every skill has published cases. They check whether the agent selects the skill from a natural request, delivers the promised result, continues on its own when details are missing, and stays within the skill's limits.

### Results

The table gives the latest run of the published cases.

| Skills | Cases | Latest run | Result |
| --- | --- | --- | --- |
| The 18 skills released in 0.2.0 | 54 | 10-13 December 2026, Claude Code 2.1.339 | All passed |

Claude Sonnet 5.5 was the agent and the judge, with the plugin installed and no other plugin. The latest run of each case was a single run, except the three cases of `summarizing-key-points`, which ran three times each. Before the latest run, two cases were corrected because the case itself was wrong: one check read only the reply while the agent wrote its result to a file, and one fixture did not match the expected result. The description of `summarizing-key-points` was also changed, as described below.

### Skill selection

53 of the 54 cases also check that the agent selected the skill on its own. In the latest run of each case, the skill was selected in all 53.

Short texts were the exception. Anthropic's guidance for writing skills notes that Claude may skip a skill for a task it can do directly, and recommends a description that states when to use the skill. With the earlier description of `summarizing-key-points`, the skill was selected in 15 of 18 runs of its cases. With the current one, it was selected in 9 of 9 runs.

### Limits

- Most cases ran once. Agent behavior varies between runs.
- Only requests that should select a skill were tested, not requests that should not, for example requests that belong to a similar skill.
- All requests were in English, and no other plugin was installed. Other plugins with similar skills can change which skill is selected.
- The cases have not been run without the plugin, so the results do not show how much a skill improves on the agent's default behavior.
- Only Claude Code was used. Codex, Claude.ai and other models were not evaluated.
- The fixtures are small. Large repositories and long documents were not evaluated.
- Subjective quality, such as visual design or how natural a text sounds, is only partly covered: the cases check concrete conditions, not taste.
- Rules, profiles and prompt templates have no evaluation cases.
