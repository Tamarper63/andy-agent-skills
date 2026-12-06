# Boundary checks

Read this file while mapping boundaries, as EVIDENCE GATHERING in SKILL.md directs. Apply the questions for the categories being reviewed, and answer each from inspected evidence only.

## Contents

- Responsibilities and dependencies
- Layering
- Dependency direction
- Boundary leakage
- Interface contracts
- State ownership
- Coupling
- Common mistakes

## Responsibilities and dependencies

- What is each component responsible for, and where does that responsibility end?
- Which components does it depend on, through which imports, calls, events, or shared data?
- Are unrelated responsibilities, which change for different reasons, combined in one component?
- Do names, folders, and declared interfaces match what the code actually does? Treat a mismatch as evidence; treat a match alone as insufficient.

## Layering

- What layers does the material show (for example presentation, application, domain, infrastructure), and where is each defined?
- Does any layer call past an adjacent layer or reach into a layer it should not know about?
- Are layer rules stated anywhere (supplied boundary rules, architecture notes)? If not, report observed layering without asserting an intended one.

## Dependency direction

- Do dependencies point from higher-level policy toward abstractions, or does policy code import infrastructure details directly (dependency inversion)?
- Are there cycles between modules or packages?
- Does the observed direction preserve the intended architecture, when one was supplied?

## Boundary leakage

- Do internal types, persistence models, transport formats, or framework objects cross a module or layer boundary?
- Do callers depend on another module's internals instead of its public interface?

## Interface contracts

- Who owns each interface or contract (API, schema, event, function signature)?
- Do consumers use the contract as defined, or rely on behavior it does not promise?
- Do implementations preserve the behavioral contract their consumers expect, so one implementation can replace another (substitutability)?
- Do consumers depend only on the capabilities they use, or on a broad interface that couples them to unrelated operations (interface segregation)?
- Has the implementation drifted from a declared contract, schema, or interface?

## State ownership

- Which component owns each piece of state, and is that ownership single and clear?
- Is state mutated from more than one place without a defined owner?
- Is shared or global state used where ownership should be explicit?
- Is ownership of resource initialization, use, and cleanup clear when a resource is shared across components?

## Coupling

- Which modules change together, and is that coupling justified by the domain or accidental?
- Does a change in one component force changes across boundaries?
- Do intended extension points allow a new variant to be added without modifying unrelated components?
- Is environment-specific configuration embedded in components, so that a configuration change forces code changes across boundaries?

## Common mistakes

- Treating inferred architecture as evidence. Report what the material shows; mark inferences `NOT VERIFIED`.
- Introducing abstractions solely to satisfy a design principle, or forcing a principle where it does not apply.
- Drifting into framework guidance, security review, or performance tuning.
- Escalating a local boundary problem into a whole-system rewrite.
- Passing tests or API documentation do not establish architectural correctness.
