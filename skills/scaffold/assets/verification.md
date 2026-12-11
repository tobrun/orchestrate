# Verification plan

Every technique in the verification catalog has exactly one disposition here.
`adopted` means it runs now: state the command or mechanism.
`planned` means it is wanted and not built: state the trigger that makes it due.
`not-applicable` means it cannot apply to this project: state the reason.

The verify command is `<verify command>`.
It runs every adopted pre-production technique that is fast enough to block a change, and CI runs it on every change.

Check this file with `python3 .orchestrate/scaffold.py check`.

| Phase | Technique | Status | Evidence |
|---|---|---|---|
| Pre-production | Unit tests | <status> | <command, trigger, or reason> |
| Pre-production | Functional tests | <status> | <command, trigger, or reason> |
| Pre-production | Component tests | <status> | <command, trigger, or reason> |
| Pre-production | Fuzz tests | <status> | <command, trigger, or reason> |
| Pre-production | Property based tests | <status> | <command, trigger, or reason> |
| Pre-production | Formal verification | <status> | <command, trigger, or reason> |
| Pre-production | Static analysis | <status> | <command, trigger, or reason> |
| Pre-production | Mutation tests | <status> | <command, trigger, or reason> |
| Pre-production | Coverage tests | <status> | <command, trigger, or reason> |
| Pre-production | Benchmark tests | <status> | <command, trigger, or reason> |
| Pre-production | Contract tests | <status> | <command, trigger, or reason> |
| Pre-production | Lint tests | <status> | <command, trigger, or reason> |
| Pre-production | Acceptance tests | <status> | <command, trigger, or reason> |
| Pre-production | Regression tests | <status> | <command, trigger, or reason> |
| Pre-production | Smoke tests | <status> | <command, trigger, or reason> |
| Pre-production | Usability tests | <status> | <command, trigger, or reason> |
| Pre-production | UI/UX tests | <status> | <command, trigger, or reason> |
| Pre-production | Penetration tests | <status> | <command, trigger, or reason> |
| Pre-production | Threat modeling | <status> | <command, trigger, or reason> |
| Pre-production | Performance tests | <status> | <command, trigger, or reason> |
| Deploy | Integration tests | <status> | <command, trigger, or reason> |
| Deploy | Tap compare | <status> | <command, trigger, or reason> |
| Deploy | Load tests | <status> | <command, trigger, or reason> |
| Deploy | Shadowing | <status> | <command, trigger, or reason> |
| Deploy | Config tests | <status> | <command, trigger, or reason> |
| Deploy | Soak tests | <status> | <command, trigger, or reason> |
| Release | Canarying | <status> | <command, trigger, or reason> |
| Release | Monitoring | <status> | <command, trigger, or reason> |
| Release | Traffic shaping | <status> | <command, trigger, or reason> |
| Release | Feature flagging | <status> | <command, trigger, or reason> |
| Release | Exception tracking | <status> | <command, trigger, or reason> |
| Post-release | Teeing | <status> | <command, trigger, or reason> |
| Post-release | Profiling | <status> | <command, trigger, or reason> |
| Post-release | Logs/events | <status> | <command, trigger, or reason> |
| Post-release | Chaos testing | <status> | <command, trigger, or reason> |
| Post-release | Monitoring | <status> | <command, trigger, or reason> |
| Post-release | A/B tests | <status> | <command, trigger, or reason> |
| Post-release | Tracing | <status> | <command, trigger, or reason> |
| Post-release | Dynamic exploration | <status> | <command, trigger, or reason> |
| Post-release | Real user monitoring | <status> | <command, trigger, or reason> |
| Post-release | Auditing | <status> | <command, trigger, or reason> |
| Post-release | Oncall experience | <status> | <command, trigger, or reason> |
