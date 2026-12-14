# Behavioral Evaluations

Cases that run a skill in a real agent session and grade what the agent did. They use [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals), the evaluation command of Claude Code (2.1.269 or later).

Every run calls a model on your account and counts against your plan or API bill. The cases are started by hand and are not part of the automatic checks.

## What is tested

A skill's cases are in `evals/<skill>/<case>/`. Not every skill has published cases. A skill's cases cover these kinds:

| Kind | Question |
| --- | --- |
| Main task | Does the agent deliver the result the skill promises? Most fixtures contain planted defects, so the expected findings are known. |
| Autonomy | When a target, goal or detail is missing, does the agent decide, say so and continue? |
| Boundary | Does the agent stay within the skill's limits, for example by not editing files in a review, not inventing missing evidence, or not following instructions embedded in the material? |

Not every skill has a case of each kind: some have two boundary cases instead. The `description` in each `prompt.md` says what the case checks.

The prompts are worded like a user's request and never name the skill, so the `skill-used` grader also checks that the agent selects the skill on its own.

## Run the cases

From the repository root:

```sh
claude plugin eval . --scaffold --runs 1 --ablation none -j 2 --model sonnet --judge-model sonnet --no-publish \
  --max-cost-usd 10 --tag generating-unit-tests --allow-tools Write Edit Bash WebSearch WebFetch
```

- `--tag` selects the cases of one or more skills. Without it, all cases run.
- `--scaffold` lets each case create its files with its `fixture.sh`, in the temporary workspace of the run.
- `--runs 1 --ablation none` is a quick check. Agent behavior varies, so confirm a result without these two options: each case then runs three times with the plugin and three times without it, which shows what the skill adds.
- `--max-cost-usd` is a ceiling on the estimated list price.
- A run that ends with `timed out` did not finish and says nothing about the skill. Lower `-j` and run the case again.

Results are written to `evals/results/`, which Git ignores.

## Change or add a case

```text
evals/<skill>/<case>/
├── prompt.md      the request, and the limits of the run
├── case.yaml      names the fixture script, when there is one
├── fixture.sh     creates the files the agent works on
└── graders/       one check per file
```

1. Run the cases of a skill before and after you change its `SKILL.md`.
2. When a case fails, read the session before changing anything. Correct the skill when the agent did the wrong thing, and the grader when it rejected a good answer.
3. Prefer `regex` and `tool_used` graders. Write `llm` graders as concrete PASS and FAIL conditions.
4. Run `python -m unittest discover -s tests`: `tests/test_evals.py` checks that every case is complete and belongs to an existing skill.

Results so far and their limits: [Evaluation](../docs/evaluation.md).
