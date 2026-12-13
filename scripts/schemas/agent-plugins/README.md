# Agent Plugins schema (vendored)

`1.0.0/plugin.schema.json` is the official machine-readable schema for `plugin.json` in Agent Plugins 1.0.0. `scripts/check_distribution.py` validates the repository's `plugin.json` against this local copy, so the check works offline and does not change when the published file changes.

| | |
|---|---|
| Source | <https://agent-plugins.org/schemas/1.0.0/plugin.schema.json> (its `$id`) |
| Retrieved | 2026-12-08, unmodified |
| SHA-256 | `0a4aad95ce337878ad38802ebf0daa3fde76abe3f65400c86bcbb1ec0b3ab883` |
| Specification | <https://agent-plugins.org/specification>, section 5 |

The specification text is authoritative if it conflicts with the schema.

## License and attribution

Agent Plugins schema, by the Agent Plugins documentation contributors, 2026, from <https://agent-plugins.org/>. The site states that its content is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The file is included without changes. This license applies to the schema file only, not to the rest of this repository, which is licensed under the [Apache License 2.0](../../../LICENSE).

## Updating

Replace the file only with the official schema for a new Agent Plugins version, in a new version folder. Then update `AGENT_PLUGINS_SCHEMA` and the schema path in `scripts/check_distribution.py`, the `$schema` value in `plugin.json`, and the SHA-256 above and in `tests/test_check_distribution.py`.
