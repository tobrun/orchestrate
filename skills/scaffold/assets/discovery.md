# Discovery

The record of the interview that preceded this project's foundation.
It exists so nobody has to guess which questions were asked, what was assumed, and what is still open.

## Product contract

<Two or three paragraphs: what the product is, who uses it, what it must do in its first release, and what it deliberately does not do.>

## Coverage

Every topic has exactly one disposition.
`decided` cites the ledger entries that settle it.
`deferred` names an owner and the trigger that forces the decision.
`not-applicable` gives the reason.

| Area | Topic | Status | Evidence |
|---|---|---|---|
| Product | Purpose and users | <status> | <decision ids, owner and trigger, or reason> |
| Product | Scope and non-goals | <status> | <decision ids, owner and trigger, or reason> |
| Product | Success criteria | <status> | <decision ids, owner and trigger, or reason> |
| Product | Critical user journeys | <status> | <decision ids, owner and trigger, or reason> |
| Domain | Domain model and invariants | <status> | <decision ids, owner and trigger, or reason> |
| Domain | Data ownership and lifecycle | <status> | <decision ids, owner and trigger, or reason> |
| Domain | Ambiguous and edge-case behavior | <status> | <decision ids, owner and trigger, or reason> |
| Interfaces | External systems and integrations | <status> | <decision ids, owner and trigger, or reason> |
| Interfaces | Public interface and compatibility | <status> | <decision ids, owner and trigger, or reason> |
| Interfaces | Trust boundaries and untrusted input | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | Module responsibilities | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | Communication between modules | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | State and concurrency | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | Failure modes and recovery | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | Configuration and environments | <status> | <decision ids, owner and trigger, or reason> |
| Architecture | Hazardous capabilities | <status> | <decision ids, owner and trigger, or reason> |
| Quality | Performance and scale | <status> | <decision ids, owner and trigger, or reason> |
| Quality | Security and privacy | <status> | <decision ids, owner and trigger, or reason> |
| Quality | Accessibility and localization | <status> | <decision ids, owner and trigger, or reason> |
| Quality | Observability | <status> | <decision ids, owner and trigger, or reason> |
| Delivery | Platforms and runtime | <status> | <decision ids, owner and trigger, or reason> |
| Delivery | Build and distribution | <status> | <decision ids, owner and trigger, or reason> |
| Delivery | Release and rollback | <status> | <decision ids, owner and trigger, or reason> |
| Delivery | Dependency policy | <status> | <decision ids, owner and trigger, or reason> |
| People | Ownership and approval | <status> | <decision ids, owner and trigger, or reason> |
| People | Agent authority limits | <status> | <decision ids, owner and trigger, or reason> |
| People | Constraints and deadlines | <status> | <decision ids, owner and trigger, or reason> |
| Legacy | Existing debt and violations | <status> | <decision ids, owner and trigger, or reason> |
| Legacy | Migration and compatibility with current users | <status> | <decision ids, owner and trigger, or reason> |

## Assumptions

Things taken as true without proof. Each names what would break if it is wrong.

- <assumption> - if wrong: <consequence>

## Risks and edge cases

The outcome of the blind-spot pass: what could make this foundation wrong, and where each item is handled.

| Risk or edge case | Handled by |
|---|---|
| <risk> | <decision id, verification technique, or deferred topic> |

## Open questions

Questions nobody could answer yet. Each has an owner and the date or event by which it must be settled.

- <question> - owner: <name> - due: <date or event>
