# Evaluation and Validation

Two kinds of tests cover this repository: automatic checks of its files and tooling, and behavioral evaluations of the skills in real agent sessions.

## Automatic checks

The [validation workflow](../.github/workflows/validate-skills.yml) is configured to check:

- Skill metadata, local references, and supporting-file inclusion.
- Plugin and marketplace configuration, inventory consistency, and generated rule installation commands.
- Regression behavior of distribution checks, packaging, and release tooling.
- Release file contents and their correspondence with tracked source files.
- That every skill has at least three complete evaluation cases.

Setup and commands: [Development](../README.md#development). These checks do not run a model, so they do not show how an agent behaves with a skill.

## Behavioral evaluations

Each of the 18 skills has three cases in [`evals/`](../evals/README.md), 54 in total. They check whether the agent selects the skill from a natural request, delivers the promised result, continues on its own when details are missing, and stays within the skill's limits.

### Results

Claude Code 2.1.339, with Claude Sonnet 5.5 as agent and judge, the plugin installed and no other plugin. Every case has passed in its latest run:

| Run | Cases | Result |
| --- | --- | --- |
| 10 December 2026: every case once | 54 | 43 passed, 3 failed, 8 did not finish |
| 13 December 2026: every case of the six skills that had a failure or no result, once | 18 | 17 passed, 1 failed |
| 13 December 2026: the three cases of `summarizing-key-points`, three times each, after a change to its description | 3 | 9 of 9 runs passed |

What the failures showed:

| Case | What happened | Follow-up |
| --- | --- | --- |
| `designing-ui-ux-specs/redesign-without-approved-findings` | The agent wrote the specification to a file, and the check read only the reply. | The request now asks for the specification in the reply. Passed on 13 December. |
| `reviewing-test-coverage/classifies-coverage` | The case expected "Covered" for a function whose tests had real gaps. | The fixture's tests now cover that function. Passed on 13 December. |
| `summarizing-key-points`: two cases | The summary was correct, but for short texts the agent summarized without selecting the skill. | The description now says to use the skill for short texts too. See below. |
| Eight cases of `reviewing-ui-ux`, `reviewing-website-seo` and `scanning-artifacts-exhaustively` | Timed out while the computer was asleep. | Passed on 13 December. |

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
- Rules, the profile and prompt templates have no evaluation cases.
