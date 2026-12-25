# Review selection

Choose the right review for a question about code, supply the evidence it needs, and decide when a second review is justified. Five routes cover architecture, implementation against official guidance, test coverage and regression risk, code quality, and refactor planning.

## Operator

- **Who:** the person who asks for the review and owns what happens next: the author of the change, the reviewer or the technical lead who decides whether it merges.
- **Decides:** the dominant question, whether a second route is needed, which findings are fixed, accepted or deferred, and whether any code changes follow.
- **Does not decide:** what a finding rests on. The skill must show its evidence; your agreement with a finding is not evidence for it.

## Evidence

Supply what the selected route needs. A route without its evidence ends in a stop, not in a guess.

| Route | What you supply |
| --- | --- |
| Architecture and boundaries | The code or design material that shows structure: modules, imports or dependency manifests, ownership boundaries, state flow, interface definitions, and the goal of the change |
| Implementation against official guidance | The code or configuration, the official documentation or standard for the versions in use (or permission to retrieve it), and the versions themselves. [detect_versions.py](../../tools/detect_versions.py) reads declared and resolved versions with `file:line` |
| Test coverage and regression risk | The diff, pull request or described change, the tests, and the behavior or requirements the tests must protect |
| Language and framework code quality | The code, its language and framework, and any project conventions |
| Behavior-preserving refactor planning | The code, the behavior that must not change, and the existing tests |

Two evidence rules apply to every review: architecture findings require structural evidence, and standards-backed findings require authoritative guidance or a supplied source boundary.

## Choices

### 1. The dominant question

Pick one route by the question you need answered, not by file names or by the words in the ticket. The five routes and their skills:

| Your question | Route | Run |
| --- | --- | --- |
| Is the system structure correct? Module boundaries, layering, dependency direction, ownership, interface boundaries, state flow | 1. Architecture and boundaries | [reviewing-architecture-boundaries](../../skills/reviewing-architecture-boundaries/SKILL.md) |
| Is this implementation correct according to official guidance? Code, configuration, API usage, runtime or platform behavior checked against documentation, standards or primary vendor guidance | 2. Implementation against official guidance | [checking-implementation-against-docs](../../skills/checking-implementation-against-docs/SKILL.md) |
| Both: is the structure right, and does the implementation follow official guidance (or, with no official source named, language and framework practice)? | 1, then 2 or 4 (engineering quality gate) | [running-engineering-quality-gate](../../skills/running-engineering-quality-gate/SKILL.md) (workflow) |
| Do the existing tests cover the changed behavior? Missing scenarios, weak assertions, fixture, mock or setup gaps | 3. Test coverage and regression risk | [reviewing-test-coverage](../../skills/reviewing-test-coverage/SKILL.md) |
| What could this change break, and where should verification focus? | 3. Test coverage and regression risk | [reviewing-regression-risk](../../skills/reviewing-regression-risk/SKILL.md) |
| Is this change adequately tested, given what it could break? (both halves of route 3) | 3. Test coverage and regression risk | [assessing-change-test-adequacy](../../skills/assessing-change-test-adequacy/SKILL.md) (workflow) |
| Is the code readable and maintainable? Naming, modularity, error handling, dependency use, testability, language or framework guidance | 4. Language and framework code quality | [reviewing-code-best-practices](../../skills/reviewing-code-best-practices/SKILL.md) |
| How do we improve the structure without changing behavior? | 5. Behavior-preserving refactor planning | [planning-behavior-preserving-refactors](../../skills/planning-behavior-preserving-refactors/SKILL.md) |

Not a review: writing new tests is [generating-unit-tests](../../skills/generating-unit-tests/SKILL.md). Security and performance are outside these routes; for security, see [Escalation](#escalation).

### 2. One route or more

The default is one route. Run a second route only when the task explicitly needs both answers, and then as a separate pass whose findings stay separate. Do not merge two review contracts into one request.

### 3. The engineering quality gate

The engineering quality gate is narrower than the five-route selector. It covers routes 1 and 2 for the case where one change raises a structural question, a standards question, or both, and adds a code-quality pass (route 4) as an alternative to the standards pass. [running-engineering-quality-gate](../../skills/running-engineering-quality-gate/SKILL.md) runs it as a workflow:

| | Five-route selector | running-engineering-quality-gate |
| --- | --- | --- |
| Scope | Any of the five routes | Architecture, implementation against official docs, or code quality when no official source is named |
| Excludes | Nothing; it routes | Test coverage, regression risk, refactor planning, code generation, security, performance and others: recorded as routed findings with their target review, not answered |
| Passes | One by default; more only on request | One route: a single pass, or architecture first and then implementation or code quality |
| Output | The selected skill's report | One section per pass, carried open findings, routed findings, gap records and next actions |

A code-quality pass does not replace a standards pass whose official sources are missing: that pass reports the missing sources instead. If test coverage, regression risk or refactoring is part of the question, run those routes separately with the selector.

## Actions

1. **Write the question in one sentence.** Name the change (branch, pull request, diff or paths) and what you need to know.
2. **Match it to one row** of the table in [Choices](#choices). If two rows match, decide which answer you need first. Choose a workflow skill only when you need both answers for the same change.
3. **Supply the evidence** listed in [Evidence](#evidence) for that route. For route 2, state whether the agent may retrieve documentation from the web.
4. **Invoke the skill by name**: `/<skill>` in Claude Code, `$<skill>` in Codex (plugin installs use the plugin prefix; see [Install and invoke](../../skills/README.md#install-and-invoke)).
5. **Check the answer's form.** Of the skills this page names, `running-engineering-quality-gate`, `assessing-change-test-adequacy` and `reviewing-code-security` have an answer contract: their CHECKS step runs [check_answer.py](../../tools/check_answer.py) against it, and with the plugin's completion gate turned on (`ANDY_COMPLETION_GATE` set to `on`, `1`, `true` or `yes`) the hook checks it again at the end of the turn. The other skills have no answer check: the steps below are your check. If the agent reports that a check could not run, treat the answer as unchecked.
6. **Read the findings against the code.** Open a sample of the cited `path:line` locators yourself. Decide per finding: fix, accept with a reason, or defer.
7. **Start any fix as a separate task.** Review skills do not change code. A fix is implementation work under its own scope (see [Preserve Task Scope](../../rules/preserve-task-scope.md)).

## Exceptions

| Situation | What to do |
| --- | --- |
| The answer starts with `INSUFFICIENT_EVIDENCE:` and lists gap records | The core result could not be established. Supply what each gap's `Would establish` line names and rerun, or accept that this review cannot be done with the available evidence |
| Findings marked `NOT VERIFIED` | They limit only the conclusions that depend on them. Decide whether they matter for the merge decision; if they do, supply the missing evidence |
| The review shows that the real question belongs to another route | Do not let the skill switch contracts mid-run. Finish or stop the current pass, then run the other route as a new pass |
| Documentation for the installed version cannot be found | Route 2 findings tied to that version stay `NOT VERIFIED`; guidance for another version does not establish them |
| The question is about security or performance | Not covered by these routes. Escalate (see [Escalation](#escalation)) |

## Approvals

- **A second review route or the full gate** when the original request named one question: the operator approves the extra pass and its cost.
- **Web retrieval** for route 2 when sources were not supplied: the operator permits it, or supplies the documentation.
- **Any code change** that follows a review: a separate approval of the change's scope. A review result is not permission to edit.
- **Accepting a P0 finding without a fix**: the person who owns the merge decision, with the reason recorded in the pull request.

## Escalation

- **Security-relevant findings**, or any question about vulnerabilities: route code to [reviewing-code-security](../../skills/reviewing-code-security/SKILL.md), and an agent's access to private data and tools to the [Agent data access](agent-data-access.md) playbook. Send the result to the person responsible for security review. Neither is a security audit or a penetration test, and neither declares a system secure.
- **Performance, security or comparison claims resting only on a vendor's own statement**: a vendor source proves only what the vendor states. Ask for an independent source, or keep the claim `NOT VERIFIED`.
- **A finding that contradicts a recorded architecture decision**: to the owner of that decision. The skill can show that the code departs from a boundary; whether the boundary should change is not the skill's decision.
- **A review that stops twice for the same missing evidence**: to whoever can provide it (the owner of the design documents, the team that runs the service, the vendor contact).

## Completion checks

- **Scope:** the answer stayed inside the selected route.
- **Routing:** the route matches the dominant question; a second route ran only by explicit decision.
- **Evidence:** findings cite `path:line` locators, and the locators you sampled support them. A locator that exists does not by itself support the finding.
- **Order (gate only):** when both paths ran, architecture ran before standards.
- **Separation:** architecture findings, implementation findings, missing evidence and next actions are kept apart.
- **Check result** (skills with an answer contract): the answer passed `check_answer.py`, and if anything changed since, it passes again, or its receipt (written with `--receipt-out`) still verifies: `python3 "$ANDY"/tools/verify_receipt.py <answer>.receipt.json --check check_answer` ([`$ANDY`](README.md#running-the-tools) is your checkout of this repository).
- **Decisions recorded:** each P0 and P1 finding has an owner decision: fix, accept with reason, or defer.

## Worked case

A pull request moves database access from a web controller into a new repository class and upgrades the ORM by one major version.

1. The lead writes two questions: "Is data access now in the right layer?" and "Do we use the new ORM session API as its documentation requires?" One is route 1, the other route 2. Both concern the same change, so the lead chooses the quality gate.
2. Evidence: the diff, the module layout, the dependency manifest and lock file, and permission to retrieve the ORM's official documentation. `python3 "$ANDY"/tools/detect_versions.py .` reports the resolved ORM version with its lock-file line.
3. The lead runs `/running-engineering-quality-gate` (Claude Code). The architecture pass runs first and reports that the controller still imports the session factory directly (a boundary leak, with `path:line`). The standards pass then reports one session-lifetime finding with a citation to the documentation of the resolved version.
4. The lead also asks "Is the change tested?" That is route 3 and outside the gate, so it becomes a separate request: `/assessing-change-test-adequacy` on the same diff.
5. The lead samples three locators, assigns the boundary leak to the author as a fix, and defers one P2 naming finding. The fix is a new, separately scoped task.
