# Content Types

The repository distributes four types of content. Each item's type is decided by how it is used, not by its title or length.

| Type | What it is | How it takes effect | Directory |
|---|---|---|---|
| Rule | A behavioral obligation, with the conditions under which it applies | Installed into a host's standing instructions, then applies with no further action | [`rules/`](../rules/README.md) |
| Skill | A reusable procedure or capability, with its reference knowledge | Installed as an Agent Skills package. The host loads it when you invoke it or when the task matches its description | [`skills/`](../skills/README.md) |
| Prompt Template | A reusable request with variable inputs | Copied, filled in and sent once per task | [`prompt-templates/`](../prompt-templates/README.md) |
| Profile | A deliberate combination of other components | Installed as one file that holds the components it lists, in order | [`profiles/`](../profiles/README.md) |

## Classification criteria

- **Rule:** the content states how the assistant must behave across responses or tasks: evidence boundaries, scope limits, register, output form. It is short and has no task-specific procedure. A rule file contains only the text the host loads. Usage guidance lives in [`rules/README.md`](../rules/README.md).
- **Skill:** the content defines a procedure for a kind of task: inputs, steps, checks, output and failure behavior. It may need supporting references. It follows the [Agent Skills specification](https://agentskills.io/specification).
- **Prompt Template:** the content is a single request whose placeholders the user fills in for each run. Each template file documents its inputs and keeps the prompt verbatim in a code block, so the placeholder text is distinct from your own data.
- **Profile:** the content depends on, or is designed to be layered on, other components. The profile records the components, their order, their responsibilities and what changes when one is used alone.

## Host support

The Agent Skills format is an open specification, used by Claude Code and Codex. Rules, prompt templates and profiles are conventions of this repository:

- **Rules:** a host gives a rule effect only through its own instruction mechanism, such as `.claude/rules/`, `CLAUDE.md`, `AGENTS.md` or an instruction field.
- **Prompt templates and profiles:** neither host has a matching artifact type.

See [Installation](installation.md).
