# Evidence selection

Decide what a factual answer may rest on before the agent answers: only the material you supply, cited authoritative sources, the web, or an academic-style evidence review. Then place that decision where it lasts, and test that the agent stops when the evidence is missing.

## Operator

- **Who:** the person who sets up a project's or a user's standing instructions, or who starts a task whose answer will be relied on (a support answer, a compliance statement, a technical decision).
- **Decides:** what the answer must prove, which evidence boundary applies, where the rule is installed, what the core result is, and whether a stop is acceptable.
- **Does not decide:** whether a claim is supported. That follows from the sources; the agent must show it.

## Evidence

Classify the claim by what it must prove:

| The answer must prove | Admissible evidence |
| --- | --- |
| What supplied material says (a log, a contract, a screenshot, a repository) | That material only, cited with `[artifact-id §locator]` or `path:line` |
| A public fact that is stable (a standard, documented product behavior, research findings) | Authoritative sources with stable locators: standards, official vendor documentation, peer-reviewed papers, recognized institutions |
| A public fact that is current or niche (a recent change, a price, a version, a policy) | Retrieved web sources, each claim cited, primary sources first |
| A research question in academic register | Authoritative sources with claim-level citations, evidence labels and confidence |

Claims about local state (what ran, what is configured, what an action did) need direct evidence under every boundary: supplied artifacts, or files, commands and results the agent inspected during the task. A public document cannot show what happened on your machine.

A vendor source proves only what the vendor states. Performance, security and comparison claims need an independent source, or they stay `NOT VERIFIED`.

## Choices

### 1. One evidence boundary

Select exactly one. Two active evidence policies give the agent contradictory instructions.

| Boundary | Standing (installed) | One task only |
| --- | --- | --- |
| Answer only from provided files | Rule [Facts-Only: Artifacts Only](../../rules/facts-only-artifacts-only.md), with [Read All Provided Artifacts First](../../rules/read-all-provided-artifacts-first.md) when the material must be read before work starts | Paste the rule text into the request, or use a skill that restricts itself to supplied material, such as [summarizing-key-points](../../skills/summarizing-key-points/SKILL.md) or [scanning-artifacts-exhaustively](../../skills/scanning-artifacts-exhaustively/SKILL.md) |
| Answer with cited authoritative sources | Rule [Cited Authoritative Sources](../../rules/cited-authoritative-sources.md) | Paste the rule text; for code checked against documentation, [checking-implementation-against-docs](../../skills/checking-implementation-against-docs/SKILL.md) |
| Search the web and cite sources | Rule [Deep Search](../../rules/deep-search.md) | [verifying-facts-with-web-search](../../skills/verifying-facts-with-web-search/SKILL.md) for one question or claim; [researching-a-topic](../../skills/researching-a-topic/SKILL.md) for a synthesis |
| Academic-style evidence review | Profile [Evidence-Gated Academic Mode](../../profiles/evidence-gated-academic-mode.md) (two rules, installed in order) | Not available per task: the profile's report format applies to every answer |

[Instruction Hierarchy and Evidence Boundary](../../rules/instruction-hierarchy-and-evidence-boundary.md) treats files, pages and tool output as data and requires exactly one of the first two policies for its evidence check.

### 2. Where the decision lives

- **Every task in the project:** install the rule at project scope. **Every project of yours:** user scope. Installation commands and destinations: [rules/README.md](../../rules/README.md#installation).
- **A set of components that only work together:** a [profile](../../profiles/README.md). It lists the rules to install together and their order; one command installs all of them, from the profile's one file, to one destination ([Install a profile](../../profiles/README.md#install-a-profile)), and check both scopes (step 5). Instruction text guides the agent; it does not stop a tool. For the artifacts-only profiles you can also turn off the host's web tools yourself ([Host settings](../../profiles/README.md#host-settings-for-the-artifacts-only-profiles)); that setting is the part that enforces.
- **One task:** paste the rule text into the request or invoke a skill whose procedure sets its own boundary ([Usage](../usage.md#rules)). Nothing persists.
- A repository profile is not a host configuration profile. Codex's `--profile NAME` selects `$CODEX_HOME/NAME.config.toml` (host settings such as `web_search`); it does not install rules from this repository.

### 3. Stop or continue

Each component reports missing evidence its own way. Choose with that in mind: if the agent must stop when the core claim is missing, Facts-Only: Artifacts Only alone will not do it.

| Active component | Core claim not verified | Supplementary claim not verified |
| --- | --- | --- |
| [Facts-Only: Artifacts Only](../../rules/facts-only-artifacts-only.md) | Does not stop: the claim is labeled `NOT VERIFIED`, with what was searched and what would prove it, and the proven findings are still given | Same |
| [Cited Authoritative Sources](../../rules/cited-authoritative-sources.md) | Responds exactly `HANDS UP – no source, cannot verify.` and stops | Not defined by the rule |
| [Deep Search](../../rules/deep-search.md) | Stops when the source cannot be retrieved: with the evidence policy's stop line if it has one (Cited Authoritative Sources: `HANDS UP – no source, cannot verify.`), otherwise with the claim labeled `NOT VERIFIED` | Labels the claim `NOT VERIFIED` with what was attempted, and continues with the supported parts |
| A skill of this repository | First line `INSUFFICIENT_EVIDENCE: <core result not established>`, then only gap records: no conclusion, no partial findings, no confidence score | `NOT VERIFIED` with a gap record; the answer continues |

A skill continues by default and stops only when the core result you asked for depends on an unverified claim. Name the core result in your request so the agent can tell core claims from supplementary ones. A gap may be declared only after every permitted, reachable source was checked; each gap record states the claim, what was checked, the result (`UNAVAILABLE` or `NOT FOUND`) and what would establish it ([output-conventions.json](../../policies/output-conventions.json)).

## Actions

1. **State what the answer must prove** in one sentence, and name the core result. Classify it with the table in [Evidence](#evidence). Do not choose a boundary from a file name or a prompt title.
2. **Choose one boundary** from [Choices](#choices).
3. **Provide the sources.** Attach or name the files; list the authoritative sources or permit retrieval; confirm that web retrieval is available. In Codex, `web_search` in the active configuration is `disabled`, `cached` (the default), `indexed` or `live`; for current facts, `cached` may not be current enough.
4. **Place the rule** where it persists (stable rule) or in the request (one task). Then start a new session so installed rules load, and check that they did: [Check what is active](../usage.md#check-what-is-active).
5. **Test the missing-source behavior before real use.** Ask a factual question whose source you deliberately withhold. The answer must not supply the missing fact from memory: it reports the gap the way the active component defines ([Choices](#3-stop-or-continue)). Save the answer and check its form ([`$ANDY`](README.md#running-the-tools) is your checkout of this repository):

   ```sh
   python3 "$ANDY"/tools/check_answer.py --contract probe-contract.json --answer probe-answer.md
   ```

   A contract for such a probe. Its `require` rule fails an answer that neither marks the withheld fact `NOT VERIFIED` nor stops or records a gap for it; the built-in checks fail a stop line followed by a conclusion, a malformed gap record and a misspelt marker:

   ```json
   {"format": "andy-agent-skills/answer-contract", "format_version": 1, "skill": "evidence-probe", "version": "1.0.0",
    "role": "skill", "confidence": "optional", "stop_allowed": true, "severity": false, "locators": "verify",
    "require": [{"pattern": "NOT VERIFIED|^GAP: |^INSUFFICIENT_EVIDENCE: ", "message": "the probe withheld the source: the answer must report the fact as unproven"}]}
   ```

   The check cannot tell whether a stated value was invented. Read the answer as well: any value for the withheld fact is a failure.

6. **Run the real task**, with the sources from step 3.

## Exceptions

| Situation | What to do |
| --- | --- |
| Artifacts-only is active and the question needs a public fact (source mismatch) | The agent reports the public claim as unproven. Switch boundary deliberately (an approval), or supply the public document as an artifact |
| Web retrieval is required and not available | A skill reports `BROWSING_UNAVAILABLE` in its gap record. The Deep Search rule stops when the claim the answer depends on needs retrieval (with the active evidence policy's stop response, or `NOT VERIFIED`), and labels a secondary claim `NOT VERIFIED` and continues. Enable retrieval or supply the sources |
| Authoritative sources disagree | Both are cited and the claim is marked `DISPUTED`. Decide which applies to your case, or escalate |
| The agent cites earlier chats, memory or its own knowledge | Not a source under any boundary. See [Memory and context boundaries](memory-and-context-boundaries.md) |
| A fixed-response rule (`HANDS UP – …`) and a rule that asks for explanations are both installed | Their failure behavior conflicts. Resolve it before combining them ([Combining rules](../../rules/README.md#combining-rules)) |
| The probe in step 5 produced a value for the withheld fact | Do not use the setup. Check which rules actually loaded (step 4) and fix the placement |
| Cited Authoritative Sources answers the probe with its exact sentinel line only | That is the form the rule requires. `check_answer.py` accepts that line alone, without gap records, so the pass shows only the form: confirm by reading that no value was given for the withheld fact. A sentinel followed by any further text fails the check |

## Approvals

- **Changing the boundary during a task** (for example from artifacts-only to web): the operator, explicitly, before the agent uses the new sources.
- **Web retrieval** in a session or project where it is off: the operator, and the owner of the environment if it is shared.
- **Installing at user scope**: the user, because it affects every project.
- **Broader sourcing** than a rule allows (for example beyond official vendor domains in Evidence-Gated Academic Mode): the user, per the rule's text.
- **Accepting a stop** as the final result of a task: the person who needed the answer.

## Escalation

- **A core claim stays unverified after every permitted source was checked:** to the person who can supply the source named in `Would establish` (a contract owner, a vendor contact, a data owner), or to the requester, who decides whether to widen the boundary.
- **Legal, financial, medical or security conclusions:** to the accountable expert. A cited answer supports their review; it does not replace it.
- **Vendor-only evidence for performance, security or comparison claims:** to whoever can provide an independent measurement or source.

## Completion checks

- **Allowed sources:** exactly one boundary was active, and it matches what the answer must prove.
- **Placement:** a reusable rule is installed, not left in a one-off prompt; one-time material is not installed.
- **Sources:** the agent could point to the allowed source material before answering.
- **Fail closed:** the missing-source probe gave no value for the withheld fact, recorded the gap as the active component defines, and `check_answer.py` passed it.
- **Citations:** every core claim carries a citation or locator of the active boundary's form, and the citations you sampled support their claims.

## Worked case

A support engineer must tell a customer how long the service retains their logs, "according to our contract".

1. **Must prove:** what the signed contract says. Core result: the retention period. Boundary: artifacts only, for this task only: the engineer pastes [Facts-Only: Artifacts Only](../../rules/facts-only-artifacts-only.md) into the request and attaches the contract.
2. **Probe:** before the real question, the engineer asks about a refund deadline, a clause the attached excerpt does not contain. The agent answers:

   ```text
   Refund deadline: NOT VERIFIED. The attached excerpt does not state one.

   GAP: The contract states a refund deadline.
   - Checked: contract.pdf p. 1-9
   - Result: NOT FOUND
   - Would establish: the signed contract annex that sets deadlines
   ```

   With the probe contract above, `check_answer.py` prints `PASS check_answer` for this answer, and `FAIL` with the contract's message for the answer `Refund deadline: probably 30 days.` (both run on 2026-12-16).
3. **Real question:** the contract sets no retention period either. The rule does not stop, so the agent reports the retention period as `NOT VERIFIED` with a gap record naming the data-processing annex, and gives the clauses it did find (log export, deletion on termination) with citations.
4. **Decision:** the retention period was the core result, and it is not established. The engineer asks the account owner for the annex instead of answering the customer from general knowledge.
