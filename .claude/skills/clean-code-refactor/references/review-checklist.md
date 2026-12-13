# Refactoring Review Checklist

Use this checklist selectively. A clean result does not require every technique; each change must solve a demonstrated problem.

## Contents

1. Contract and context
2. Naming and vocabulary
3. Functions and control flow
4. Data and state
5. Modules and dependencies
6. Errors and resources
7. Comments and documentation
8. Duplication and abstraction
9. Tests
10. Final diff audit

## Contract And Context

- What externally observable behavior must remain unchanged?
- Which callers, tests, schemas, fixtures, and configuration constrain this code?
- Are ordering, timing, retries, caching, transactions, or side effects part of the contract?
- Is apparently odd behavior compatibility logic rather than accidental complexity?
- Does the proposed scope address the root cause, or only make one file look nicer?

## Naming And Vocabulary

- Does each important concept have one precise name?
- Does the name reveal purpose, units, and lifecycle where relevant?
- Are abbreviations established in the domain rather than locally invented?
- Are predicates phrased so conditions read naturally?
- Do similar names represent similar concepts, and distinct names distinct concepts?
- Are misleading historical names worth changing despite migration cost?

Prefer a repository-wide or module-wide coherent rename over aliases that prolong two vocabularies. Preserve public compatibility when required.

## Functions And Control Flow

- Can the function's responsibility be stated without using "and"?
- Does it mix policy with parsing, persistence, networking, rendering, or logging?
- Are abstraction levels mixed within the same block?
- Do guard clauses make exceptional cases clearer?
- Can a complex condition become a named policy predicate?
- Are boolean parameters selecting unrelated behaviors?
- Are outputs and mutations evident at the call site?
- Would extraction improve understanding, reuse, testing, or ownership?

Do not split cohesive logic into tiny fragments that force readers to jump between files. Locality is also clarity.

## Data And State

- Do several parameters or fields form a stable domain concept?
- Can invalid states currently be represented too easily?
- Are units, identifiers, optionality, and ownership explicit?
- Is mutation localized and sequenced clearly?
- Are state transitions validated and testable?
- Are raw dictionaries, arrays, or strings carrying implicit schemas?
- Is derived data stored in ways that can become inconsistent?

Introduce a type or object when it protects meaning or invariants, not merely to replace several variables.

## Modules And Dependencies

- Does each module have a clear reason to change?
- Does dependency direction follow the repository's architecture?
- Are domain decisions isolated from frameworks and external services?
- Are dependencies passed or imported in the locally established way?
- Is global mutable state avoidable?
- Will extraction create a cycle or a miscellaneous utility module?
- Is shared code owned by the right layer?

Avoid generic `utils`, `helpers`, or `common` dumping grounds. Name shared modules after the capability or policy they own.

## Errors And Resources

- Are failures distinguished from valid empty or unavailable results?
- Are exceptions caught only where recovery, translation, or context is possible?
- Is original failure context preserved?
- Are cleanup and rollback reliable on every path?
- Are timeouts, retries, and fallback semantics explicit?
- Can logging leak secrets or produce duplicate noise?
- Does a fallback conceal corruption or make debugging harder?

Do not broaden catch blocks or add defaults solely to make tests green.

## Comments And Documentation

- Does the comment explain why, a constraint, or a non-obvious tradeoff?
- Does it merely paraphrase the next statement?
- Is it still accurate after the refactor?
- Can a name or extracted policy make it unnecessary?
- Must public API documentation, legal attribution, protocol detail, or safety rationale remain?
- Are TODOs actionable and tied to a real limitation?

## Duplication And Abstraction

- Is duplicated business knowledge likely to require synchronized changes?
- Are similar blocks actually governed by the same rule?
- Does the abstraction have a precise domain name?
- Will callers become clearer, or will configuration flags recreate the original branches?
- Is inheritance being used only to reuse implementation?
- Would composition or a direct function be simpler?
- Is the abstraction based on enough examples to be stable?

Prefer duplication over the wrong abstraction. Remove a bad abstraction before inventing a more general one.

## Tests

- Is current behavior characterized before risky restructuring?
- Do tests cover success, boundary, failure, and state-transition paths?
- Do assertions describe behavior rather than private method calls?
- Are fixtures concise and relevant?
- Are tests deterministic and isolated from real time, randomness, network, and global state where practical?
- Did the refactor expose a simpler testing boundary?
- Were tests weakened, deleted, or broadly updated to accommodate accidental changes?

## Final Diff Audit

- Is every changed line necessary for the stated cleanup?
- Did formatting create unrelated churn?
- Are imports, dead branches, compatibility shims, and stale comments cleaned up?
- Did any public name, error, schema, ordering, or side effect change unintentionally?
- Does the new structure reduce concepts and branching rather than only redistribute them?
- Are new abstractions used enough to justify their existence?
- Do tests and static checks pass at a scope proportionate to risk?
- Can the final report distinguish refactoring from behavior changes?
