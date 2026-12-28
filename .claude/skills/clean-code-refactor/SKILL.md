---
name: clean-code-refactor
description: Assess and refactor an existing file, module, or codebase for clarity, cohesion, maintainability, and testability while preserving behavior. Use when Codex is asked to clean up, simplify, modernize, untangle, make readable, reduce duplication in, or apply clean-code principles to legacy or hard-to-follow code; also use for focused maintainability reviews that should lead to safe refactoring.
---

# Clean Code Refactor

Improve code through evidence-driven, behavior-preserving refactoring. Treat clarity as a property of the whole system: names, boundaries, data flow, error handling, tests, and dependencies must agree.

Do not apply rules mechanically. Prefer the repository's established conventions when they are coherent, and reject a "cleaner" abstraction when it obscures behavior or couples unrelated concepts.

## Choose The Scope

- For one file or module, inspect its callers, callees, tests, types, configuration, and public contract before editing it.
- For a codebase, map its entry points, major modules, dependency directions, test commands, and recurring pain points. Rank hotspots and improve them incrementally; do not attempt a big-bang rewrite.
- If the user asks only for assessment or recommendations, report findings without editing. Otherwise, carry the work through implementation and verification.
- Keep changes within the requested boundary unless a neighboring change is necessary to preserve a contract or remove the actual source of complexity.

## Establish The Contract

1. Read repository instructions and relevant documentation.
2. Inspect `git status` and preserve unrelated user changes.
3. Identify observable behavior: public APIs, outputs, persisted data, ordering, errors, side effects, timing-sensitive behavior, and performance constraints.
4. Trace representative execution paths and read existing tests before deciding what is dirty.
5. Run the narrowest useful tests to establish a baseline. If risky behavior lacks coverage, add characterization tests before restructuring it.
6. Record uncertainties as uncertainties. Do not infer business rules from naming alone when code, tests, fixtures, or callers can answer them.

## Diagnose Before Editing

Find concrete friction rather than counting style violations. Look for:

- names that hide domain meaning or use one term for several concepts;
- functions or modules combining unrelated responsibilities;
- mixed abstraction levels, deeply nested control flow, and implicit state transitions;
- duplicated knowledge, scattered policy, or parallel conditionals that must change together;
- long parameter lists, boolean switches, primitive data bundles, and hidden global dependencies;
- boundary code mixed with domain logic;
- swallowed errors, misleading fallbacks, and inconsistent failure semantics;
- comments that compensate for confusing code or no longer match it;
- tests that depend on implementation details or fail to describe important behavior.

Separate cosmetic issues from structural ones. Fix the smallest root cause that removes meaningful reading or change cost. Read [references/review-checklist.md](references/review-checklist.md) for a detailed diagnostic and final-review checklist.

## Plan A Safe Sequence

Create a short refactoring sequence in dependency order. Prefer steps such as:

1. Capture missing behavior with tests.
2. Rename concepts without changing logic.
3. Isolate side effects and external boundaries.
4. Simplify control flow.
5. Extract cohesive units or introduce a domain type.
6. Consolidate genuinely duplicated policy.
7. Remove obsolete code and stale explanation.

Each step should be independently understandable and verifiable. Avoid combining cleanup with feature changes unless the user explicitly requests both and the separation would be artificial.

## Refactor In Small Loops

For each step:

1. Make one coherent change.
2. Format and run the narrowest relevant test or static check.
3. Inspect the diff for accidental behavior changes and unnecessary churn.
4. Continue only after the result is understood.

Apply these principles with judgment:

- **Names:** Use precise domain language and one consistent vocabulary. Name booleans as predicates. Avoid type noise, unexplained abbreviations, and generic containers such as `data`, `info`, or `manager` when a real concept exists.
- **Functions:** Keep each function cohesive and at a consistent abstraction level. Extract only when the new unit has a meaningful name or boundary; do not chase an arbitrary line count. Prefer explicit inputs and outputs over hidden mutation.
- **Arguments and data:** Group values that travel together into an existing or justified domain type. Avoid boolean mode flags when separate operations express intent better. Do not introduce wrapper types that add ceremony without enforcing meaning.
- **Control flow:** Make the normal path easy to scan. Use guard clauses when they reduce nesting, named predicates when conditions encode policy, and explicit state transitions when behavior depends on state.
- **Errors:** Preserve error semantics unless changing them is part of the request. Add useful context at boundaries, clean up resources reliably, and never convert failures into silent success.
- **Comments:** Keep comments that explain intent, constraints, tradeoffs, or externally imposed oddities. Prefer clearer code over narration, and remove stale or redundant comments. Do not remove documentation required for public APIs or non-obvious safety constraints.
- **Duplication:** Remove duplicated knowledge, not merely similar-looking syntax. Delay abstraction when examples may evolve independently. Prefer a small amount of obvious duplication to a misleading shared abstraction.
- **Modules and dependencies:** Keep policy separate from I/O and framework wiring. Make dependencies visible, follow existing ownership boundaries, and avoid new global state or cycles.
- **Tests:** Test observable behavior and edge cases. Keep tests readable, deterministic, and focused on contracts rather than private implementation structure.

## Preserve Behavior Deliberately

Unless requested otherwise, do not change:

- public names, signatures, schemas, serialization, or persistence formats;
- result ordering, default values, exception types, or user-visible messages;
- concurrency, transaction, caching, retry, timeout, or resource-lifetime semantics;
- asymptotic performance or network/database call counts;
- compatibility behavior that appears strange but is exercised by callers or tests.

When a behavior change is required to make the code correct, identify it explicitly, test it, and report it separately from refactoring.

## Verify The Result

1. Run formatter, linter, type checker, targeted tests, and broader tests appropriate to the change's risk.
2. Re-read the changed code without relying on the old implementation. Confirm the main path and failure paths are evident.
3. Review the complete diff for churn, dead code, stale imports, contract drift, accidental public renames, and unrelated edits.
4. Compare complexity before and after in practical terms: fewer concepts to hold at once, clearer ownership, less policy duplication, and safer extension points. Do not claim improvement from line count alone.
5. Report what became clearer, what behavior was intentionally preserved or changed, what verification ran, and any remaining risks or deferred hotspots.

Stop when the requested area is coherent and verified. Do not continue polishing unrelated code merely because more cleanup is possible.
