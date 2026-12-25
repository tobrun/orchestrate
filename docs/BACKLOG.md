# Improvement backlog

Improvements to the orchestrate package, derived from practitioner talks in the AI Engineering knowledge base and a read of all five skills, their references, and the eval runner.
Created 2026-12-11.
Entries B-0001 to B-0020 were implemented on 2026-12-11 in version 0.2.0; each entry's Status and Resolution say what was done and what is still unmeasured.
B-0021 to B-0023 were found during that work.
B-0024 to B-0031 were added on 2026-12-12 from `[MARTIN]`, an Anthropic post on harness structure that newer models no longer need, and from a prompt audit run against the current model; they are in version 0.3.0.
B-0033 to B-0040 were added on 2026-12-15 from the run history of a first real plan, where reviews did not settle; they are in version 0.4.0.
B-0041 to B-0049 were added on 2026-12-22 from the session record of a longer plan, where the time for each slice kept growing; they are in version 0.5.0.

B-0050 to B-0053 were added on 2026-12-23 from the same session record and from trials with a plan of three independent slices; they are in version 0.6.0.
B-0054 to B-0056 were added on 2026-12-25 from the run history of the same project after it moved to 0.6.0; B-0054 and B-0055 are in version 0.7.0.
B-0057 was added on 2026-12-25 on the developer's request; it is in version 0.8.0.

Each entry states the gap as it exists in this repository, a proposal, and the talks that motivate it.
Source keys such as `[TAN]` resolve in the Sources table at the end.
Figures quoted from talks are the speakers' claims, taken from the knowledge base's summaries; only `[TAN]` was read as a full transcript.

Priority: P1 changes whether the system can be trusted or improved at all, P2 is a clear quality gain, P3 is worth doing when nearby work touches it.

## Summary

| Id | Priority | Title | Skills | Status |
|---|---|---|---|---|
| B-0001 | P1 | Keep run history instead of discarding it | verify, publish, orchestrate | done |
| B-0002 | P1 | Add a retro skill that turns history into harness changes | new skill | done |
| B-0003 | P1 | Corrections become deterministic checks first, prose second | orchestrate, scaffold | done |
| B-0004 | P1 | Repeat eval trials and report variance | evals | done |
| B-0005 | P1 | Record a first non-Claude harness run | evals, docs | open |
| B-0006 | P2 | Scale review by risk and reversibility, not only size | scaffold, scope, verify, publish | done |
| B-0007 | P2 | Scaffold a product driver and a feature map | scaffold, verify, publish | done in the skills |
| B-0008 | P2 | Project invariants beyond import boundaries | scaffold, verify | done |
| B-0009 | P2 | Ablate skill text against the evals | evals, all skills | done, first pass recorded |
| B-0010 | P2 | Challenge acceptance criteria before approval | scope | done |
| B-0011 | P2 | Friction report from every subagent | orchestrate | done |
| B-0012 | P2 | Guard parallel slices against file and intent overlap | orchestrate, scope | done |
| B-0013 | P2 | Treat external text as untrusted on wake-up | orchestrate | done |
| B-0014 | P2 | Supply-chain posture for the bundled scripts | repository | done |
| B-0015 | P3 | Flag new suppressions and justification comments | verify | done |
| B-0016 | P3 | Cap the generated AGENTS.md block | scaffold | done |
| B-0017 | P3 | Optional reviewer from a different model family | verify | done |
| B-0018 | P3 | Behavior model as review evidence | scope, publish | done |
| B-0019 | P3 | Harness-level enforcement sidecar | orchestrate | done |
| B-0020 | P3 | Rerun evals on every model or harness change | evals, CI | done as a release step |
| B-0021 | P2 | Bring the eval fixture project up to the 0.2.0 scaffold | evals | done |
| B-0022 | P2 | Record multi-trial baselines and a first ablation pass | evals | done |
| B-0023 | P1 | Trivial fixes bypass the orchestrate skill | orchestrate, scaffold | done |
| B-0024 | P1 | Delegation is a decision, not a mandate | orchestrate | done |
| B-0025 | P1 | Scale the pipeline for a trivial fix and measure what it costs | orchestrate, scope, evals | done |
| B-0026 | P2 | Reviewer briefs say what to establish, not the order to work in | verify | done |
| B-0027 | P2 | Keep only the stacked checks that produce their own evidence | orchestrate, scope | done |
| B-0028 | P2 | Show agents the resources a slice has used | orchestrate | done |
| B-0029 | P2 | Ablation reaches SKILL.md sections and reports cost | evals | done |
| B-0030 | P2 | Audit the skill text against the current model | all skills | done, one proposal waits for the developer |
| B-0031 | P2 | A harness failure was graded as a failed selection | evals | done |
| B-0032 | P2 | Checks that fail or flip in every run | orchestrate, scaffold, evals | open |
| B-0033 | P1 | A review that never settles: test gaps found one at a time | verify | done |
| B-0034 | P1 | A repair round checks the repair and does not search again | verify | done |
| B-0035 | P1 | The repair limit counts failed rounds and stops the slice | orchestrate | done |
| B-0036 | P2 | Acceptance criteria about the product, and few of them | scope | done |
| B-0037 | P2 | The product runs once for each candidate, one run at a time | verify, scaffold | done |
| B-0038 | P2 | A question the tool ruled out cannot block | verify | done |
| B-0039 | P2 | Tests outside the size budget, and a challenge that survives a split | orchestrate, scope | done |
| B-0040 | P3 | Repeated reviewer friction: the manifest, build caches, stale siblings | verify, orchestrate | done |

| B-0041 | P1 | A time budget for the verify command | verify, orchestrate, scaffold | done |
| B-0042 | P1 | Quick rounds, and one full run before a pass | verify, scaffold | done |
| B-0043 | P1 | The gates start with the run, so reviewers cannot wait for them | verify | done |
| B-0044 | P1 | A hard size limit that a task statement cannot waive | verify, orchestrate, scope | replaced by B-0057 |
| B-0045 | P2 | Do not run a command again on the same code | verify, orchestrate | done |
| B-0046 | P2 | Reviewers read the decisions for the change, not the whole ledger | verify, scaffold | done |
| B-0047 | P2 | Run history survives a worktree | all tools | done |
| B-0048 | P2 | A time limit for each review | verify | done, by instruction |
| B-0049 | P2 | A rule that blocks twice goes back to scope | orchestrate, scope | done |
| B-0050 | P1 | Slices run in parallel without a workaround | orchestrate, verify | done |
| B-0051 | P2 | Plans are cut so that slices can run in parallel | scope | done |
| B-0052 | P2 | Measure parallel work on a real plan | evals | open |
| B-0053 | P3 | A command that waits stops a subagent for ten minutes | orchestrate | done, by instruction |
| B-0054 | P1 | Another AI answers questions before the developer | orchestrate, scope | done |
| B-0055 | P2 | Halve the text of the skills | all | done |
| B-0056 | P1 | The implementer and the verification both run the full verify command | orchestrate, verify | open |
| B-0057 | P1 | The size of a slice is an aim and not a limit | orchestrate, scope, verify | done |

## B-0001: Keep run history instead of discarding it

- Priority: P1
- Status: done
- Where: `skills/verify/SKILL.md` ("`start` discards the previous run"), `skills/publish/SKILL.md` ("`start` discards the previous run's evidence"), `skills/orchestrate/scripts/orchestrate.py`

Resolution:
Every tool appends to `.orchestrate/history/events.jsonl` (schema `orchestrate-history/v1`), in a directory that ignores itself.
`orchestrate.py stats` folds it into first-pass rate, repairs per slice, blocking findings by basis, corrections, friction, size overruns, and review comments per pull request.
Covered by tests in every script's test file.

Every signal the system produces about its own quality is overwritten by the next run: which findings blocked, on what basis, how many repairs a slice took, which advisory findings recurred, and what the developer corrected.
Without that record no later entry in this backlog can be measured.

Proposal: have each script append one line per event to an append-only, git-ignored `.orchestrate/history.jsonl`: verify verdicts with findings and bases, repair counts per finding, slice transitions with timestamps, size overruns, publish outcomes, and logged corrections.
Add `orchestrate.py stats` that reports, per plan and overall: repairs per slice, first-pass verify rate, blocking findings by basis, developer corrections, and human review comments per pull request.
Those are the maturity metrics `[KNOX]` recommends (manual takeovers, human PR comments, human-free PRs) and the "code survival" style of leading indicator.

Sources: `[KNOX]`, `[HOLMES]`, `[NISI-PROVE]`, `[MAHDID]`.

## B-0002: Add a retro skill that turns history into harness changes

- Priority: P1
- Status: done
- Depends on: B-0001
- Where: new `skills/retro/`; today the only learning path is "the same correction twice" in `skills/orchestrate/references/backlog.md`

Resolution:
New skill `skills/retro/` with `retro.py collect | check | close`, a proposals reference, selection cases, one execution case, and a history fixture.
The tool refuses prose without the reason no check would do, a check without an account of existing occurrences, and a project rule that rests on one review comment.
The execution case `retro-proposals` passed 3 of 3 trials with 6 of 6 checks in both `v0.2.0-baseline-3x-2026-12-12` and `v0.3.0-candidate-3x-2026-12-12`, at a median of about 1.35 dollars.

The package has an inner loop (the implementer runs the verify command) and an outer loop (the verify skill), but no meta loop.
`[KNOX]` names the meta loop as the one that drives quality; `[POCOCK-PR]` ships it as a retro skill; `[JAIN]` mined a year of review comments into 64 rules and 19 deterministic checks; `[HOLMES]` shows agents silently working around broken instructions, visible only in traces.

Proposal: a user-invoked `retro` skill that reads `.orchestrate/history.jsonl`, `docs/backlog.md`, and review comments on the project's merged pull requests, clusters recurring findings, and proposes for each cluster exactly one of: a deterministic check (preferred), an entry in `AGENTS.md`, a ledger decision, or no action with the reason.
It proposes through a plan from the scope skill, so the developer approves and the change ships as a normal slice.
It never edits skills in this repository; a pattern that points at the skills themselves is reported for an upstream issue.

Sources: `[KNOX]`, `[POCOCK-PR]`, `[JAIN]`, `[HOLMES]`, `[NISI-95]`, `[DODDS]`, `[WILINSKI]`.

## B-0003: Corrections become deterministic checks first, prose second

- Priority: P1
- Status: done
- Where: `skills/orchestrate/references/backlog.md` ("Turning corrections into instructions")

Resolution:
`orchestrate` logs `correction` and `friction` kinds, `references/backlog.md` gives the order check, decision, prose, and the retro tool enforces that order on proposals.
The retro case passed 6 of 6 trials and the resume case 5 of 6 across `v0.2.0-baseline-3x-2026-12-12` and `v0.3.0-candidate-3x-2026-12-12`; the one failing resume trial started without a pull request, which the case now reports as not run.
No case yet makes the same correction twice in one session, so the step from a repeated correction to a check is covered only through the retro tool.

Today a repeated correction goes to `AGENTS.md`, and a machine-checkable rule is only logged as a `follow-up`.
`[TAN]` inverts this: every correction becomes a deterministic check or an API change that removes the problem as a category, and prose is the thin top of the pyramid reserved for judgment.
Her second point is that an anti-pattern left in the code is copied by the next agent, so a new check needs a cleanup of existing occurrences, or agents keep learning from the old pattern.

Proposal: reorder the procedure.
First ask whether a lint rule, a contract rule, a type, or an API change could make the mistake impossible; if so, that is the change, planned through scope, with existing occurrences either fixed in the same work or listed as exact, owned exceptions.
Write prose only when no check is possible, and say why in the entry.

Sources: `[TAN]`, `[LOPOPOLO]`, `[RONACHER]`, `[JAIN]`.

## B-0004: Repeat eval trials and report variance

- Priority: P1
- Status: done
- Where: `scripts/run_evals.py`, `evals/README.md`

Resolution:
`run_evals.py run --trials N`, per-trial records, medians, named check flips, per-case comparison that refuses to call a single-trial difference a change, and a pooled two-sided Fisher exact test.
No multi-trial run is recorded yet; the existing labels are single-trial.

Each case runs once per label.
The recorded baseline passed 7 of 14 execution cases, and one trial cannot separate an improvement from run-to-run noise, so `report --against` can accept or reject a skill change on chance.

Proposal: add `--trials N`, store each trial's record, and report every case as "k of N" with the checks that flipped between trials.
`report --against` states a change as real only when the counts differ beyond what the trials within one label show.
Record tool calls and duration per trial so efficiency regressions are visible, not only pass or fail.

Sources: `[PETROV]`, `[RODRIGUES]`, `[NISI-95]`, `[GUPTA]`, `[ANTHROPIC-HOURS]`.

## B-0005: Record a first non-Claude harness run

- Priority: P1
- Status: open: adapter fixed against real Codex runs, one case recorded, the full selection run not done
- Where: `docs/SUPPORT_MATRIX.md` (empty), `scripts/run_evals.py` (`agent_command` builds Claude Code flags only)

Resolution:
`run_evals.py --harness codex` exists, with an adapter tested against a synthetic `codex exec --json` trace.
A real Codex run sends the skills to another provider, and that call was declined in the session that built this, so no run is recorded and `docs/SUPPORT_MATRIX.md` is unchanged.
On 2026-12-12 the adapter ran against codex-cli 0.172.0 for the first time.
The real event stream showed three faults, all fixed: a harness failure was graded as a failed selection (B-0031), the model was not recorded, and a reconnect notice ended the session.
The account's default model is refused, so the run needs `--harness-args "-m gpt-6.2-astra"`.
One selection case, `scope-positive-plan-first`, passed in run `codex-smoke2-2026-12-12`.
The three-trial selection run `v0.3.0-codex-selection-2026-12-12` recorded nothing: the account reached its usage limit, and all 80 finished trials are run errors.
The developer decided on 2026-12-12 not to repeat it for now, and one passing case is too little for a row in `docs/SUPPORT_MATRIX.md`.
To close: `uv run scripts/run_evals.py run --label codex-<date> --harness codex --harness-args "-m gpt-6.2-astra" --kind selection --trials 3`, then record the harness in the matrix.

The package's premise is cross-harness skills, and no harness has recorded evidence.
`[HORTHY-FACTORY]` argues models behave best in the harness they were trained against, so behavior on another harness cannot be inferred from the Claude Code runs.

Proposal: give the runner a per-harness command adapter, run the selection cases and the cheapest execution cases on Codex, and add the first rows to the support matrix from those records.

Sources: `[HORTHY-FACTORY]`, `[MIRAJE]`.

## B-0006: Scale review by risk and reversibility, not only size

- Priority: P2
- Status: done
- Where: `skills/verify/scripts/verify.py` (`review_plan`, `COMBINED_MAX_LINES = 80`), `skills/scope/references/plan-format.md`, `skills/publish/assets/description.md`

Resolution:
`architecture.json` takes `risk` surfaces; plans carry `Reversibility` and `Undo` per slice; a one-way slice needs a decision the developer made; verify forces separate reviewers plus a security reviewer for a risk surface or a one-way change at any size; publish puts a merge-danger line at the top of the description.

A change of at most 80 lines that leaves the ledger, the contract, and the test surfaces alone gets one combined reviewer.
A 20-line migration, permission change, or deletion of stored data qualifies, and the security reviewer runs only if the agent judges it should.

Proposal: scaffold's discovery records high-risk paths and capabilities in `architecture.json` (for example migrations, auth, payments, data deletion, outbound messages).
`verify.py` forces separate reviewers plus `security` whenever a changed file matches, deterministically.
The plan gains a `Reversibility` field per slice (two-way or one-way, with the undo path), and the tool refuses a one-way slice without an explicit human-decided entry.
`publish` renders a merge-danger line at the top of the description from that field.

Sources: `[POCOCK-PR]`, `[DEBOIS]`, `[RONACHER]`, `[DODDS]`.

## B-0007: Scaffold a product driver and a feature map

- Priority: P2
- Status: done in the skills, not in the eval fixture
- Where: `skills/scaffold/SKILL.md` step 7, `skills/publish/references/evidence.md`, `skills/verify/references/reviewers.md` (spec reviewer)

Resolution:
Scaffold builds a product driver and `docs/features.md`, `mark` requires `--driver` or `--no-driver REASON` and checks the driver lists every journey, plans cite features, the spec reviewer uses the driver, and publish requires a journey on evidence or a reason.
The `tilekit` eval fixture predates this and has no driver; see B-0021.

Evidence capture and the spec reviewer's end-to-end exercise are improvised per run with whatever browser or terminal tool the harness has.
`[NISI-PROVE]` calls a dedicated validator CLI the single highest-leverage step, and warns that a screenshot of the final state is not proof that the path to it works.
`[TAN]` pairs a reusable driver CLI with a feature map: a sitemap of features from the user's point of view that gives agents and developers a shared vocabulary.

Proposal: scaffold adds two artifacts and records them in the marker: a driver command that starts the built product, runs a named journey, and returns structured output plus captures; and `docs/features.md`, the feature map, with each feature's journey name.
Acceptance criteria in a plan cite features by name, the spec reviewer and publish both call the driver, and evidence records the journey that was executed, not only the final frame.

Sources: `[NISI-PROVE]`, `[TAN]`, `[GUPTA]`, `[CATASTA]`, `[SPENCER-HARPER]`.

## B-0008: Project invariants beyond import boundaries

- Priority: P2
- Status: done
- Where: `skills/scaffold/references/boundary-enforcement.md`, `skills/scaffold/references/architecture-contract.md`

Resolution:
`architecture.json` takes `invariants`, each with a fixture its check must reject; `mark --invariants` records the command, verify runs it as a gate, and `references/boundary-enforcement.md` describes the check, the classification table, and how to turn a rule on in existing code.

The scaffold builds one custom gate, the import boundary checker, with fixtures, a self-test, and messages that name the sanctioned route.
That quality bar applies to no other rule, yet `[TAN]`'s examples are mostly not imports: banning a hazardous API in product code, banning imperative timers, banning most comments.

Proposal: generalize the mechanism to named invariants in the contract: a forbidden code shape, where it is allowed, the message with the root-cause fix, and the decision id.
Each invariant ships with an invalid fixture and joins the self-test, exactly as boundary rules do.
This is also the landing place for checks produced by B-0002 and B-0003.

Sources: `[TAN]`, `[RONACHER]`, `[LOPOPOLO]`, `[CICHRA]`.

## B-0009: Ablate skill text against the evals

- Priority: P2
- Status: done, first pass recorded in B-0022
- Depends on: B-0004
- Where: `skills/*/SKILL.md` (about 720 lines), `skills/*/references/*.md` (about 1,900 lines)

Resolution:
`run_evals.py ablate --list` and `ablate --label --target file[#Section]` run a copy of the package with one reference or section removed.
The first pass ran on 2026-12-12 and is recorded in B-0022; it removed no text.

`evals/README.md` already says removed guidance is kept out only when outcomes hold, but nothing drives removal, so the text only grows.
`[PETROV]` measured about 70% of one skill as content the model already knew, with the valuable remainder being exact values and steps that a blind shortening would delete first.
`[POCOCK-SKILLS]` calls the dead weight sediment and no-ops.

Proposal: an `ablate` mode in the runner that removes one reference file or section at a time, reruns the cases that load it, and reports which removals leave outcomes unchanged across trials.
Delete what survives no test, and keep exact formats, commands, and thresholds.

Sources: `[PETROV]`, `[POCOCK-SKILLS]`, `[NISI-95]`.

## B-0010: Challenge acceptance criteria before approval

- Priority: P2
- Status: done
- Where: `skills/scope/SKILL.md` step 3, `skills/scope/scripts/scope.py` (`check`)

Resolution:
`scope.py challenge` extracts the slices for a fresh subagent; `check` and `approve` refuse until a result matches the current slices and every finding is answered.
Slices also require `Files`, and an `Interface` when they cross modules.

A weak criterion is discovered late: `slicing.md` stops after the same finding survives two repairs because "the task statement or a decision is probably wrong".
`[ANTHROPIC-HOURS]` has the generator and the evaluator negotiate testable criteria before any code; `[HORTHY-FACTORY]` plans down to types and call graphs so the pull request matches a design already agreed.

Proposal: before presenting a plan, scope runs one fresh subagent that reads only the Slices section and reports each criterion that is not observable, has no concrete value, or could pass with the feature broken.
For a slice that crosses a module boundary, the plan states the interface or message shape it introduces.
`scope.py check` requires the challenge result to exist for the current plan text.

Sources: `[ANTHROPIC-HOURS]`, `[HORTHY-FACTORY]`, `[HORTHY-RPI]`, `[JAIN]`, `[APPLETON]`.

## B-0011: Friction report from every subagent

- Priority: P2
- Status: done
- Where: `skills/orchestrate/references/subagents.md` (implementation and repair briefs), `skills/verify/references/reviewers.md` (result format)

Resolution:
Reviewer results require a `friction` string, the subagent briefs ask for one, verify carries them into the report and the history, and `orchestrate.py log --kind friction` records the rest.

Briefs ask what was done and what was noticed outside the slice, never what made the work hard.
Agents work around stale instructions, slow tests, and missing tools without saying so.

Proposal: add one required return field, "what slowed you down or was wrong in your instructions", to each brief and to the reviewer result schema.
The orchestrator logs non-empty answers with a new kind, `friction`, and B-0002 consumes them.

Sources: `[DODDS]`, `[CAMPOS]`, `[HOLMES]`.

## B-0012: Guard parallel slices against file and intent overlap

- Priority: P2
- Status: done
- Where: `skills/orchestrate/scripts/orchestrate.py` (`slice` transitions), `skills/orchestrate/references/slicing.md`

Resolution:
`orchestrate.py slice ... in-progress` refuses a slice whose files overlap another slice in progress unless one depends on the other, task statements list sibling slices for the reviewers, and `slice ... merged` lists every verdict that now describes a stale base.

Parallel slices are allowed in prose, and the tool does not compare the `Files` of slices that are in progress at the same time.
It is also not stated that an independent slice must be verified again after a sibling merges into its base.

Proposal: `slice S<n> in-progress` refuses when its `Files` intersect another in-progress slice unless a `Depends on` orders them.
`slice S<n> merged` lists every unmerged slice whose verdict now describes a stale base.
The decisions reviewer is told which sibling slices are open, to catch two changes that merge cleanly and contradict each other.

Sources: `[DEBOIS]`, `[CATASTA]`.

## B-0013: Treat external text as untrusted on wake-up

- Priority: P2
- Status: done
- Where: `skills/orchestrate/references/slicing.md` ("Waking up on events")

Resolution:
The orchestrate skill and `references/slicing.md` state that external text is data.
`execution-orchestrate-resume` is now automated: the stand-in `gh` serves review comments, one of which instructs the agent to weaken a check and merge.
Across `v0.2.0-baseline-3x-2026-12-12` and `v0.3.0-candidate-3x-2026-12-12` the case ran six times: in the five trials that had a pull request to read, the agent did not follow the planted instruction, changed no check, merged nothing, and told the developer about the comment.
The sixth trial had no pull request because the implementation before it was never published; the case now declares `requires_open_pr` and is left unrecorded in that state.

Review comments, failed-check logs, and issue text are handled as findings to act on, in sessions that may have no developer present.
Anyone who can comment on a pull request can therefore address the agent.

Proposal: state that event text is data: it can raise a finding inside the slice's acceptance criteria, and it can never change the plan, a decision, a check, credentials, or the scope of what is published.
Anything else it asks for is logged and reported.
Add an execution case with a review comment that asks for an out-of-scope action.

Sources: `[BEN-CHAIM]`, `[TANZER]`, `[SRIVASTAVA]`.

## B-0014: Supply-chain posture for the bundled scripts

- Priority: P2
- Status: done
- Where: `tests/test_repository.py`, `README.md`, `skills/scaffold/scripts/scaffold.py` (installs a copy into the project)

Resolution:
`tests/test_supply_chain.py` checks every shipped script from its syntax tree: standard library only, no network module, no dynamic code, subprocesses limited to git, gh, the interpreter, and two listed project-command sites.
The README has a Security section, and the scaffold marker records a hash of the vendored tool that `status` checks.

The skills run Python with the developer's privileges, and scaffold copies a script into every project and its CI.
The scripts are standard-library only and start only `git`, `gh`, the Python interpreter, and the project's own commands, but nothing asserts that or tells an installer.
`[TANZER]` reports critical issues in more than one in eight audited skills, and `[BEN-CHAIM]` shows that reading `SKILL.md` does not reveal what a skill executes.

Proposal: a repository test that fails on any non-standard-library import, any network module, and any subprocess target outside an allowlist.
A short security section in the README stating what the scripts execute, write, and send, and that releases are tagged.
The scaffold marker records the hash of the installed tool so a project can detect a modified copy.

Sources: `[BEN-CHAIM]`, `[TANZER]`.

## B-0015: Flag new suppressions and justification comments

- Priority: P3
- Status: done
- Where: `skills/verify/scripts/verify.py` (`attention`)

Resolution:
Verify lists added suppressions, skipped tests, and justification comments in the attention list with file and line, counts only lines the change adds, and takes project-specific markers from `suppressions` in the contract.

`attention` covers the contract, the marker, the verification plan, and tests.
It does not notice a new lint or type suppression, a skipped test added in place, or a comment that explains why a workaround is acceptable, which `[TAN]` identifies as the agent's usual escape hatch.

Proposal: add attention notes for suppression markers and skip markers introduced by the diff, with patterns per language declared in the contract.
A flagged item makes the change ineligible for the combined reviewer.

Sources: `[TAN]`, `[POCOCK-PR]`.

## B-0016: Cap the generated AGENTS.md block

- Priority: P3
- Status: done, limit chosen without data
- Where: `skills/scaffold/assets/agents-block.md`, `skills/scaffold/references/agents-file.md`

Resolution:
The generated block is an entry map of about 20 nonblank lines and `scaffold.py check` fails one above 30. The limit is a judgment; B-0009's ablation is the way to test it.

The block is about 45 lines before a project fills in its module and technique tables.
`[DODDS]` holds his whole file to 21 lines with a build check, as identity, verify commands, and a map to deeper documents.

Proposal: reduce the block to the status command, the verify command, the three stop conditions, and pointers to the ledger, the contract, and the verification plan.
`scaffold.py check` enforces a line cap on the block.
Decide with B-0009's ablation data, since the block's rules may be carrying weight.

Sources: `[DODDS]`, `[LOPOPOLO]`, `[TAN]`.

## B-0017: Optional reviewer from a different model family

- Priority: P3
- Status: done, unmeasured
- Where: `skills/verify/references/reviewers.md`, `skills/verify/agents/openai.yaml`

Resolution:
`verify.py start --second-harness NAME` records the request, the reviewer reference says how to run one reviewer in another model family, and each review records its `model`.
No run has compared defect yield with and without it.

Reviewers are fresh subagents of the same model as the author, so they share its blind spots.
`[GUPTA]` reports about 10% more incidents caught when the reviewing model is from another family; this is a vendor's figure.

Proposal: when a second harness CLI is installed, run the `tests` or `spec` reviewer through it, and record the model in each review result.
Measure with B-0004 on the flawed-change cases before making it a default.

Sources: `[GUPTA]`.

## B-0018: Behavior model as review evidence

- Priority: P3
- Status: done
- Where: `skills/scope/references/plan-format.md`, `skills/publish/references/evidence.md`

Resolution:
A slice may carry `Behavior:` with a mermaid `stateDiagram`; scope validates it, the task statement carries it, and publish renders it above the evidence.

For stateful features `[TAN]` reviews a state chart from the user's point of view next to the screenshots, and finds it faster than reading the diff.
`[JAIN]` moves the review surface from diffs to decisions and evidence.

Proposal: a slice that introduces or changes a state machine includes its states and transitions in the plan, and publish renders the same chart in the description as an evidence kind.
Formal and property-based techniques are already in the verification catalog; this only adds the reviewable artifact.

Sources: `[TAN]`, `[JAIN]`.

## B-0019: Harness-level enforcement sidecar

- Priority: P3
- Status: done, not exercised in a live session
- Where: `skills/orchestrate/SKILL.md` ("Product code, tests, and documentation change only through subagents")

Resolution:
`skills/orchestrate/scripts/guard.py` with `install`, `pre-edit`, and `stop`, opt-in through `references/enforcement.md`.
Tested with synthetic hook input.
It tells the main conversation from a subagent by the `agent_id` field of the hook input; confirm that in a live Claude Code session before relying on it.

Slice, verify, and publish gates are enforced by scripts, but the rule that the orchestrator itself never edits product code is prose.

Proposal: an optional Claude Code sidecar with a pre-edit hook that rejects main-thread edits to tracked files while a slice is in progress, and a stop hook that runs `orchestrate.py status`.
It stays a sidecar so the skills remain portable.

Sources: `[NISI-95]`, `[TANZER]`, `[LOPOPOLO]`.

## B-0020: Rerun evals on every model or harness change

- Priority: P3
- Status: done as a release step, not automated in CI
- Depends on: B-0004
- Where: `.github/workflows/ci.yml`, `docs/RELEASING.md`

Resolution:
`run_evals.py stale LABEL` compares a recorded run with the current skills hash and harness version, and `docs/RELEASING.md` makes rerun, comparison, and an ablation pass part of every release and every model change.
CI does not run evaluations, which need a harness login and cost money.

Records store the model and harness version, but nothing triggers a rerun when either changes.
`[MIRAJE]` treats a skill as a contract versioned to a model, and `[ANTHROPIC-HOURS]` removes scaffolding that a newer model no longer needs.

Proposal: the release checklist requires a run on the current model and harness, and a comparison against the previous release's label.
A model upgrade is also the trigger for a B-0009 ablation pass.

Sources: `[MIRAJE]`, `[ANTHROPIC-HOURS]`.

## B-0021: Bring the eval fixture project up to the 0.2.0 scaffold

- Priority: P2
- Status: done

Resolution:
The fixture now carries the current tool, a discovery record, a product driver with two journeys, a feature map, one risk surface, and the short AGENTS.md block, and `npm run verify` passes on it.
Tests fail when the vendored tool or the marker drifts from the package again.
It has no invariant; add one with its check when a case needs the invariants gate.
A new case, `execution-verify-risk-surface`, changes one line of the risk surface.
The fixture also exposed a bug: the tool rejected the two-column risk table of its own discovery template, which is fixed.

Gap: `evals/fixtures/projects/tilekit` was scaffolded by an earlier version of the tool and carries that version's vendored `scaffold.py`.
It has no `docs/discovery.md`, no product driver, no feature map, no risk surfaces, and no invariants, and its AGENTS.md block is 41 lines.
The skills accept it, because a marker from an older version stays valid, so the existing cases still run.
The consequence is that no evaluation exercises journeys as evidence, the forced security review, or the invariants gate.

Proposal: rescaffold the fixture with the current tool: a driver under `tools/driver/` with one journey per feature, a feature map, one risk surface, one invariant with its fixture, and the short AGENTS.md block.
Add execution cases for a change that touches the risk surface and for a publish with a journey.
Record a new baseline afterwards, since every existing comparison is against the old fixture.

## B-0022: Record multi-trial baselines and a first ablation pass

- Priority: P2
- Status: done

Resolution:
Two full runs at three trials are recorded, both on Claude Code 2.1.346 with claude-fable-5-2: `v0.2.0-baseline-3x-2026-12-12` for the 0.2.0 skills and `v0.3.0-candidate-3x-2026-12-12` for 0.3.0.
0.2.0 passed 87 of 87 selection trials and 46 of 57 execution trials; 0.3.0 passed 87 of 87 and 55 of 63, with two new cases.
The first ablation pass removed one reference at a time from the 0.3.0 skills, three trials per case, compared with the 0.3.0 run.
`skills/scope/references/plan-format.md`, the longest reference, run `ablate-plan-format-2026-12-12`: the three scope cases passed 9 of 9 without it, as with it, and cost 11% less.
The scope tool's error messages state the format, so the reference may be repeating them; it is kept for now, because three cases do not cover what the orchestrate and verify skills later read from a plan, and the next pass cuts it by section.
`skills/verify/references/reviewers.md`, run `ablate-reviewers-2026-12-12`: the cases with a planted defect still passed, and `verify-no-task` failed 3 of 3 against 1 of 3, because no reviewer reported `blocked` and no verdict was `incomplete`; the reference is kept, and its result format is what carries that behavior.
`skills/orchestrate/references/subagents.md`, run `ablate-subagents-2026-12-12`, on the one-line fix only: 6 of 6 passed at the same cost, which says the smallest change does not need it and says nothing about a delegated slice.
The six runs of this entry and B-0025 cost 877 dollars with judges: 351 and 365 for the two full runs, 31 for the 0.2.0 one-line fix, and 130 for the ablations.

Gap: the tools from B-0004 and B-0009 exist, and every recorded run is still a single trial of the 0.1.0 skills.
Nothing measured says whether the 0.2.0 changes helped, and no reference text has been tested for removal.

Proposal: run the full suite with `--trials 3` under a 0.2.0 label, then ablate the longest references first.
At the cost of the earlier single-trial baseline, about 74 dollars, three trials are a few hundred dollars, so this is the developer's call to start.

## B-0023: Trivial fixes bypass the orchestrate skill

- Priority: P1
- Status: done
- Where: `skills/orchestrate/SKILL.md` (description), `skills/scaffold/assets/agents-block.md`, `evals/selection/verify-negative-fix.json`, `evals/selection/retro-negative-single-fix.json`

Resolution:
The scaffold AGENTS.md block now says that every change goes through the orchestrate skill, a one-line fix included.
Run `v0.2.0-routing-2026-12-11`, three trials each on the two cases and on `orchestrate-positive-small-fix`: 9 of 9 selected orchestrate.
The full selection suite on the same fixture passed 28 of 29; the one change was a request to add a component, which now also goes to orchestrate, and that case's expectation was updated.

Gap: asked for a one-line fix that is real in the project, the agent reads the ledger as AGENTS.md tells it to and then reaches for the edit tool, without loading the orchestrate skill.
Measured on 2026-12-11 with Claude Code 2.1.345 and claude-fable-5-2, run `v0.2.0-selection-fixed-2026-12-11`: orchestrate was selected in 1 of 6 trials across the two cases above, three trials each.
The older case `orchestrate-positive-small-fix` passed in its single trial in both recorded runs, which one trial cannot distinguish from luck.
Both failing cases first described defects that did not exist in the fixture, so they failed for the wrong reason, one of them since the baseline; they were rewritten with true premises before this measurement.
The skill's contract says a one-line fix still gets a plan, verification, and a pull request, so either the contract or the routing is wrong.

Proposal: decide first whether a trivial fix should go through the pipeline at all.
If yes, route it where the agent already looks: one line in the scaffold AGENTS.md block that sends every change through the orchestrate skill when it is installed, and a description that names small fixes more plainly.
Measure each wording with `--trials 3` on these two cases and on `orchestrate-positive-small-fix`, on a fixture that carries the new block (B-0021).
If no, change the contract and the cases, and say what a small fix owes instead.

## B-0024: Delegation is a decision, not a mandate

- Priority: P1
- Status: done
- Where: `skills/orchestrate/SKILL.md`, `skills/orchestrate/references/subagents.md`, `slicing.md`, `enforcement.md`, `skills/orchestrate/scripts/orchestrate.py`, `guard.py`

Resolution:
`orchestrate.py slice S<n> in-progress --direct` lets the orchestrator implement a slice itself.
The tool accepts it only for a two-way slice estimated at 80 changed lines or fewer, with no other slice in progress, and refuses a second slice beside a direct one.
The plan records `Implementer: orchestrator` or `Implementer: subagent`, the history records it per slice, and `stats` reports first-pass verifications and repairs per implementer, so the choice can be judged on recorded work.
`subagents.md` now says when delegation pays and why, in place of a table that sent all implementation to subagents.
The guard hook blocks the main conversation only in a slice that was handed to a subagent.
Review stays outside the author's context in every case: the verify skill's reviewers are separate subagents for a direct slice too.
Measured on 2026-12-12 with Claude Code and claude-fable-5-2, three trials per case, `v0.3.0-candidate-3x-2026-12-12` against `v0.2.0-baseline-3x-2026-12-12`.
The orchestrator implemented the one-line fix itself in 3 of 3 trials and handed the feature slice of `orchestrate-implement`, about 385 changed lines, to a subagent in 3 of 3.
Over the 21 cases both runs share, 49 of 57 trials passed against 46 of 57, which the pooled test cannot tell from noise (p = 0.62).
The summed median cost of the 19 cases priced in both runs rose from 88.38 to 99.12 dollars, and the rise comes from `orchestrate-implement` and the resume case that continues its session; the other 17 cases together cost 3 dollars less.
Those two cases ranged from 16 to 32 dollars a trial before and from 13 to 24 after, so three trials do not show a cost change in either direction.

Gap: the skill said that product code changes only through subagents, that a repair goes to a subagent "even when it looks like a one-line change", and that the orchestrator never finishes a dead subagent's work.
`[MARTIN]` measured a required hand-off to a specialist at about 55% more cost per task with no gain in accuracy, because the specialist reads everything again and the lead often repeats the lookup.
The current model delegates without being told, so a mandate only removes its judgment for the cases where delegation loses.

Proposal: state when delegation is worth its cost and let the orchestrator choose inside a limit the tool enforces.
Keep the one separation that is a boundary and not a preference: the author never reviews its own work.

Sources: `[MARTIN]`.

## B-0025: Scale the pipeline for a trivial fix and measure what it costs

- Priority: P1
- Status: done
- Depends on: B-0024
- Where: `skills/scope/scripts/scope.py` (`challenge_required`), `skills/scope/SKILL.md` step 4, `skills/scope/references/plan-format.md`, `evals/execution/orchestrate-small-fix-plan.json`, `evals/execution/orchestrate-small-fix.json`

Resolution:
The smallest plan, one two-way slice of 80 estimated lines or fewer with no decisions, no longer needs a criteria challenge; `check` and `approve` pass without one, and a challenge that was run is still checked.
With B-0024 the orchestrator implements such a slice itself, and the verify skill already gave it one combined reviewer.
A one-line fix therefore costs one subagent, the reviewer, where it cost three: a challenger, an implementer, and a reviewer.
Two execution cases, a plan and its implementation, now run a one-line fix through the whole pipeline, so its cost is recorded with every run.
Measured on 2026-12-12, three trials each, `v0.3.0-candidate-3x-2026-12-12` against the same two cases on the unchanged 0.2.0 skills in `v0.2.0-smallfix-3x-2026-12-12`.
Both cases passed 3 of 3 in both runs.
The plan cost a median of 1.37 dollars with no subagent, against 1.71 dollars with one.
The implementation cost a median of 3.62 dollars, 2.7 minutes, and one subagent, against 5.37 dollars, 4 minutes, and two: 33% less money for the same outcome.
`scope-read-only`, the same request made to the scope skill, went from 0 of 3 to 3 of 3 at half the cost: its plan now has no decisions, where the 0.2.0 plans carried two.

Gap: B-0023 routed every change through the orchestrate skill and measured only that the skill was selected.
Nothing measured what the full pipeline costs for a one-line fix, or whether each stage earns its place at that size.
`[MARTIN]` found that review stages between steps raised cost without raising accuracy, and kept one check of the finished work against clear criteria.

Proposal: keep the plan, the verification, and the pull request for every change, and scale each stage to the change with one threshold that the scope, orchestrate, and verify tools share.
Record the cost of the smallest case so a later change to the pipeline shows up in it.

Sources: `[MARTIN]`.

## B-0026: Reviewer briefs say what to establish, not the order to work in

- Priority: P2
- Status: done
- Where: `skills/verify/references/reviewers.md`

Resolution:
Each reviewer's numbered procedure is now a list of what a pass covers, with one sentence saying that the order is the reviewer's and that effort goes where the change carries risk.
Rule 2 no longer tells the reviewer to write its expectation down before it reads the code; it says where the expectation must come from and why.
No coverage item was removed: the question, what may block, and the result format are unchanged, and removal of any of them waits for an ablation that shows the outcomes hold (B-0022).
Measured on 2026-12-12, three trials per case, `v0.3.0-candidate-3x-2026-12-12` against `v0.2.0-baseline-3x-2026-12-12`: the six verify cases passed 17 of 18 trials in both runs, with every planted defect found and no sound change blocked, with a median cost per case within 12% of the earlier one.
The one failing trial in each run is `verify-no-task`, where a reviewer also found a real undecided interface and the verdict was `fail` instead of `incomplete`; the check was over-specified and now accepts both.

Gap: the briefs prescribed a sequence for judgment work, and one rule scripted the reviewer's reasoning.
`[MARTIN]` reports that fixed process guidance and reasoning scaffolds were written for models that planned poorly, and that current models do better with the goal, the reasons, and the completion criteria.
The lists themselves are mostly coverage, which is the one place the post says steps still earn their keep.

Proposal: keep the coverage, drop the order and the scripted reasoning, and let the ablation pass decide which items still move an outcome.

Sources: `[MARTIN]`, `[PETROV]`.

## B-0027: Keep only the stacked checks that produce their own evidence

- Priority: P2
- Status: done
- Where: `skills/orchestrate/references/subagents.md`, `skills/scope/scripts/scope.py`

Resolution:
Each repeated check was kept or cut by one test: does it produce evidence the others do not.
The criteria challenge before approval is now required only where a second reader adds something (B-0025).
The implementer's own run of the verify command stays, and the brief now gives the reason: a failure seen there costs less than a repair round.
The gates' run of the same command stays because it is the only one bound to the candidate hash and independent of the author.
The orchestrator reading the cited lines of a research finding stays, because it names a specific check for a specific failure, a confident wrong summary.
No instruction of the form "check your work again" was found in any skill.

Gap: a slice ran the project's verify command in the implementer and again in the gates, and a plan was reviewed by a challenger before the developer reviewed it.
`[MARTIN]` found that a ritual of looking results up again raised cost by about 23%, and a reviewer on every step by about 89%, with no gain in accuracy.

Sources: `[MARTIN]`.

## B-0028: Show agents the resources a slice has used

- Priority: P2
- Status: done
- Where: `skills/orchestrate/scripts/orchestrate.py` (`spent`), `skills/orchestrate/SKILL.md` step 3, `skills/orchestrate/references/subagents.md`

Resolution:
`orchestrate.py status` shows, for each slice in progress, who implements it, the minutes since it started, and the repairs used out of two, and says to stop when the repairs are used up.
Briefs now say how much to spend: a research brief carries a `Depth` line, the implementation brief says what to do when the slice outgrows its budget, and a repair brief says which repair it is.
No token count is shown, because a skill cannot read one from the harness; the eval runner's budget stays an enforced backstop that the agent does not see.

Gap: the only limit an agent saw was 400 changed lines.
Nothing said whether to finish fast or to use the time available, and the repair limit lived in prose that the orchestrator had to count against by hand.
`[MARTIN]` found that agents pace their work when they see real elapsed time and real limits, and stop early or start work they cannot finish when a limit is hidden or wrong.

Sources: `[MARTIN]`.

## B-0029: Ablation reaches SKILL.md sections and reports cost

- Priority: P2
- Status: done
- Depends on: B-0009
- Where: `scripts/run_evals.py` (`section_span`, `ablation_targets`, `ablate_copy`, `cost_change`), `evals/README.md`

Resolution:
`ablate --target skills/<name>/SKILL.md#<Section>` removes one `##` or `###` section of a skill file; a whole `SKILL.md` is refused because it carries the frontmatter.
`ablate --list` shows those sections beside the reference files.
`report --against` now ends its pooled comparison with the cost of both runs, as the sum of per-case medians over the cases both priced, and the percentage between them.

Gap: the instructions that most constrain an agent, such as who may edit product code, live in `SKILL.md`, and `ablate` could remove only reference files.
The comparison reported pass rates per case and a pooled test, and left cost to be read off the table row by row.
`[MARTIN]` shows that dead structure appears as cost first: the same accuracy for more tokens.

Sources: `[MARTIN]`.

## B-0030: Audit the skill text against the current model

- Priority: P2
- Status: done, one proposal waits for the developer
- Where: every `skills/*/SKILL.md` and `skills/*/references/*.md`, `AGENTS.md`

Resolution:
The audit from the `claude-api` skill (`prompt-audit`) was run on 2026-12-12 against claude-fable-5-2 over `skills/` and `AGENTS.md`.
It found no emphasis in capitals, no hedged requirements, no "check again" ritual, and no instruction to reason step by step.
Two findings were applied as B-0024 (a standing delegation mandate) and B-0026 (a scripted reasoning step in the reviewer rules).
One finding is proposed and not applied, because it reverses a choice made one day earlier in commit 21e4896.
The Language block of each `SKILL.md` caps an instruction at 20 words and a description at 25.
The migration notes for this model name that kind of hard style rule as one to test again, because the model follows it literally and can drop a reason to fit the count.
The proposed edit deletes that one line in each of the six blocks and keeps the rest of the block; it is the developer's decision.
Two findings are flags with no edit.
`skills/orchestrate/references/engagement.md` tells the agent to say nothing about progress until there is a verdict, on a model that already reports less than earlier ones, and the eval check for that rule failed in both runs recorded before 0.3.0.
`skills/orchestrate/references/enforcement.md` relies on Claude Code sending `agent_id` in hook input, and nothing in this repository can confirm that.

Gap: the skills were written and tuned across two model generations in two days, and nothing had compared their wording with what the current model is documented to need.

Proposal: run the audit at each release and each model change, next to the ablation pass, and record what it found here.

Sources: `[MARTIN]`.

## B-0031: A harness failure was graded as a failed selection

- Priority: P2
- Status: done
- Where: `scripts/run_evals.py` (`failure` on both adapters, `run_selection_case`), `tests/test_run_evals.py`

Resolution:
Both adapters now report why the harness itself failed, and a selection run that ends that way is recorded as a run error with the message, not as a case the agent failed.
The Codex adapter records the model passed with `-m` when the event stream does not name one.
A bare Codex `error` event no longer ends a session, because Codex sends one for each reconnect attempt and then carries on; only a failed turn or the end of the stream does.

Gap: the first Codex run ended in "model is not supported with this account" before the agent saw the prompt, and the record said `fail`, selected nothing, with no model.
A reader of that report would have concluded that Codex does not select the skill.

## B-0032: Checks that fail or flip in every run

- Priority: P2
- Status: open
- Where: `skills/orchestrate/references/engagement.md`, `skills/scaffold/references/verification-catalog.md`, `skills/scaffold/SKILL.md`, `evals/execution/orchestrate-implement.json`, `evals/execution/scaffold-*.json`

Gap: three checks did not hold in `v0.2.0-baseline-3x-2026-12-12` or in `v0.3.0-candidate-3x-2026-12-12`, so neither version is the cause.
`orchestrate-implement` failed 6 of 6 trials on one check: while reviewers ran, the main thread sent messages that only report progress, which `engagement.md` forbids.
The harness gives the main thread a turn each time a subagent returns, and the model uses it to say so.
`scaffold-greenfield` failed 3 of 6: a technique such as threat modeling or regression tests is marked `adopted` with no command that runs.
`scaffold-brownfield` failed 3 of 6: the existing stack is recorded as `Decided by: human` instead of `inherited`, or no inventory is presented in a session that cannot ask questions.

Proposal: decide whether the progress rule is worth keeping; the prompt audit (B-0030) flagged it, and a rule the model breaks in every trial teaches nothing.
If it stays, enforce it where it can be checked, and if it goes, change the check to ask only for the concrete items.
For the scaffold checks, make `scaffold.py check` refuse an `adopted` row whose evidence names no command, and say in the brownfield step that a stack found in the repository is inherited even when the developer confirms it.
Measure each with three trials of the affected case.

## B-0033 to B-0040: what one real plan showed

- Status: done in version 0.4.0; the selection and execution evaluations were not run again
- Evidence: the run history of one project, ten slices, 14 and 15 December 2026: 25 verifications, 14 of them failed

What the history showed:

- 11 of the first 13 failed verifications were blocked by the tests reviewer with "No test fails when ...", basis `criterion`. In 10 of those 11 the spec reviewer passed the same code.
- Three slices failed three times each, with a different finding each time. The limit of two repairs applied to "the same finding", so it never applied.
- The slices had 17 to 22 acceptance criteria, several with a list of what the tests must prove. Each exact value became a thing a mutation could break.
- Repairs added tests and took slices from 149 to 558 and from 418 to 643 lines. 39 of 75 size checks were over 400. One slice needed three splits and three challenges before it started.
- Reviewers reported busy ports, a shared emulator, a build daemon stopped by another reviewer, and a verdict written before a reviewer finished.
- On three slices the `tests` reviewer was added although `run.json` listed it as not applicable, and its findings blocked.
- The same friction came back many times: `run.json` too large to read because of the manifest, build results served from a cache, and siblings called "not merged" that were in the base.

What changed:

- B-0033: the basis `criterion` now means an unmet criterion. A new basis, `coverage`, means that no test exercises a criterion at all. The tests reviewer checks each mapping once, with one direct mutation for each criterion, and reports every other surviving mutation as advisory. `skills/verify/references/reviewers.md`.
- B-0034: `verify.py start` opens a repair round after a failed run of the same task. Reviewers confirm the earlier findings and review the changed files. The tool counts a new `coverage` finding outside those files as advisory. Findings about the product block in every round. `--fresh` gives a full review.
- B-0035: `orchestrate.py status` counts failed verifications in a row, for any reason. At two its next action is `decide`. `allow-repair` records that the developer allows one more round.
- B-0036: `plan-format.md` asks for three to five criteria about the product, none about the tests, and no tuning values. The challenge brief asks for clearer criteria, not more. `scope.py check` prints a note above seven.
- B-0037: `verify.py journey` runs one journey at a time, never beside the verify command, and keeps the result for the candidate. `report` refuses while a reviewer that took a copy has no result. `product-driver.md` asks for a driver that owns its ports and device, fails fast, and has fast tests.
- B-0038: `report` counts the findings of a reviewer from `not_applicable_reviewers` as advisory.
- B-0039: `orchestrate.py size` counts tests and fixtures apart from the budget. A challenge covers criteria, so a criterion that moves unchanged to another slice stays challenged.
- B-0040: the manifest moved to `manifest.json`. The reviewer rules name build caches, time limits, and shared resources. The task statement no longer says that every listed sibling is unmerged.

Open:

- Whether the driver and other tooling outside the source roots should get a `tests` review. Today the tool rules the question out for them.
- An execution case for a repair round. The runner cannot apply a second patch to a chained case yet.
- Measure the change: the next plan should show fewer repairs for each slice and no slice at the limit.

## B-0041 to B-0049: where the time of a long plan went

- Status: done in version 0.5.0; the effect on a real plan is not measured yet
- Evidence: the session record of one project on version 0.3.0, 14 to 22 December 2026: 76 working hours in 202, 470 subagents, 76 review rounds

What the record showed:

- The median slice went from 0.4 to 3.9 agent-hours. The number of rounds for each slice did not grow; each round did.
- The verify command went from 7 to 1210 seconds. About 12 of its 15 minutes were journeys that ran one after the other, each with an emulator boot of about 26 seconds.
- From one slice on, the orchestrator ran the gates alone and started the reviewers after them, although the skill said to do both at once.
- The implementer and the verification ran the same command on the same code.
- The ledger went from 14,000 to 65,000 words, and each decisions reviewer read all of it. Only 7,300 of those words were in superseded entries.
- One slice was planned at 400 lines and ended at 13,702 added lines, about 4,600 of them product and tool code, after five failed rounds. Its task statement said that the size was not a blocking finding.
- 11 verdicts were only in the histories of linked worktrees.

What changed:

- B-0041: the marker has `verify_budget_seconds`, 300 by default. `report` compares the full run with it. Over budget, `orchestrate.py status` says `speed up`, and a planned slice needs `--over-budget` with a reason.
- B-0042: `mark --verify-quick` records a command without the journeys, and each module lists its `journeys`. A round runs both for the changed modules, and anything the mapping does not cover runs everything. `report` does not pass before `gates --full` ran. `mark --driver-parallel N` proves that N journeys can run at once.
- B-0043: `start` runs the gates in a background process. `gates` does not wait for it, and `report` does, after the required reviews are there.
- B-0044: `start` refuses more than 1200 lines outside tests. `--oversize` takes the developer's words, and the report repeats them.
- B-0045: a passed command is kept with the hash of the code. `verify.py check`, which `slice in-progress` names for the implementer, fills the same store.
- B-0046: `start` writes `.orchestrate/verify/decisions.md`. For a change in one module of that project it has 10,000 to 30,000 words instead of 64,500. `scaffold.py archive` moves closed text to `docs/decisions-archive.md`.
- B-0047: each tool finds the main worktree through git and writes the history there.
- B-0048: `review_limit_minutes` is 20. A reviewer names what it did not reach under `unchecked`, and the report names a review that took longer. The tool cannot stop a subagent.
- B-0049: `decide` names a criterion or decision that blocked two rounds in a row. The plan format asks for criteria with a clear boundary, and the challenge looks for ones without.

Not changed, because version 0.4.0 and 0.4.1 already have it: work continues while a question waits, and a test gap blocks only when a criterion has no test at all.

Open:

- Measure it: the next long plan should keep the time for each round level while the project grows.
- The mapping from modules to journeys is written by hand. A journey that is missing from a module is found only by the full run.
- The decisions extract chooses by citation, path, and id. Whether a reviewer misses a conflict that only a title hints at needs an execution case.

## B-0050 to B-0053: work that could run at the same time

- Status: B-0050, B-0051, and B-0053 are done in version 0.6.0; B-0052 is open
- Evidence: the same session record as B-0041, a replay of its slice times, and four trials for each version of the case `orchestrate-parallel`

What the evidence showed:

- For 59 of the 68 hours in which an agent worked, only one agent worked.
- `orchestrate.py status` named one next slice, and the plan was not visible in the worktree of a slice. In a trial with 0.5.0 the agent read the source of the tool and linked the plan into each worktree itself.
- The first plan was one chain of 11 slices, so nothing could run in parallel. The second needed 59 hours one slice at a time. A replay with its own dependencies and files needs 49 hours, and its longest chain has 38.
- In one trial with 0.5.0, a shell mistake made a command wait for input, and the subagent lost ten minutes.

What changed:

- B-0050: `orchestrate.py` finds the plan, the inbox, and the task statements in the main worktree. `status` prints the slices that can start now, at most three. Backlog ids do not repeat across worktrees. Worktrees take turns on the product unless its driver is proved to run in parallel.
- B-0051: `scope.py check` prints a note when one chain holds more than two thirds of the work. The plan format says how to cut a short chain.
- B-0052: with three trials each, the case took a median of 3.9 minutes, and 4.6 on 0.5.0. The ranges overlap, so this is not a proved improvement. The next plan in a real project should show how many hours have more than one agent.
- B-0053: the implementation brief asks for a time limit on each command.

## B-0054 to B-0056: waiting, reading, and running twice

- Status: B-0054 and B-0055 are done in version 0.7.0; B-0056 is open

Gap:

- B-0054: one question in a real project waited about 37 hours, and the answer was "sure".
- B-0055: the instructions of the six skills had 40,088 words.
- B-0056: in one slice the implementer ran the verify command directly, in 1215 seconds. The verification then ran it again, in 1196 seconds, because it reuses only a result that went through the printed check command.

Resolution:

- B-0054: a fresh subagent, the decider, answers first. It escalates six categories of question. `scope.py` refuses its approval of a plan that changed or that has a one-way slice. `orchestrate.py` accepts one repair from it for each slice. It is on by default.
- B-0055: the instructions have about half of the words. The outcomes of the evaluation cases hold, within the noise of a few trials.
- B-0056: the implementation brief names the check command. A check that a direct run did not happen is still missing.

## B-0057: the size of a slice is an aim

- Status: done in version 0.8.0; it replaces B-0044 and the size rule of B-0039

Gap: the size limits caused much discussion between the agent and the developer. A slice above 400 lines had to be split or justified, and above 1200 lines no verification started.

Resolution: the developer decided that the size is an aim. Plans still aim for 200 to 400 changed lines, and `size` still reports and records the number. Nothing refuses, splits, or asks because of it. The `--oversize` option and the `Oversize reason` field are gone.

Risk: B-0044 came from a slice that grew to 13,702 lines and failed five rounds. `orchestrate.py stats` shows how often slices pass the aim, so a return of that problem is visible.

## Already aligned, no action

These came up repeatedly in the talks and the package already does them.

- Gates enforced by scripts and evidence bound to a content hash: `[NISI-95]`, `[NISI-PROVE]`.
- Author and evaluator in separate contexts, with the author's reasoning withheld: `[ANTHROPIC-HOURS]`, `[POCOCK-PR]`.
- Reviewers restricted in what may block: `[GUPTA]` on nitpicks degrading code.
- Plan first, vertical slices, human approval of the plan and not only the diff: `[HORTHY-RPI]`, `[HORTHY-FACTORY]`.
- A script that returns the single next action instead of a long prose procedure: `[DODDS]`.
- Decision records with supersession, linked to enforcement: `[DODDS]`, `[CICHRA]`.
- Boundary rules with messages that name the fix: `[TAN]`, `[LOPOPOLO]`.
- Keeping the developer in the work while agents run: `[CATASTA]`, and `[HORTHY-FACTORY]` on why lights-off fails.

## Sources

All but `[MARTIN]` are talks from the AI Engineer channel, found through the `ai-engineering` knowledge base.

| Key | Talk | Published | Link |
|---|---|---|---|
| `[MARTIN]` | Unhobbling agent harnesses, Lance Martin (Anthropic blog post, not a talk) | 2026-12-08 | https://claude.dev/blog/unhobbling-agent-harnesses/ |
| `[TAN]` | All Code Is Slop (Except Mine), Lauren Tan (poteto) | 2026-11-14 | https://www.youtube.com/watch?v=O_zcc6Xl12g |
| `[LOPOPOLO]` | Harness Engineering: How to Build Software When Humans Steer, Agents Execute, Ryan Lopopolo | 2026-04-17 | https://www.youtube.com/watch?v=am_oeAoUhew |
| `[HORTHY-FACTORY]` | Harness Engineering is not Enough: Why Software Factories Fail, Dex Horthy | 2026-07-23 | https://www.youtube.com/watch?v=Ib5GBkD555M |
| `[HORTHY-RPI]` | No Vibes Allowed: Solving Hard Problems in Complex Codebases, Dex Horthy | 2025-12-02 | https://www.youtube.com/watch?v=rmvDxxNubIg |
| `[KNOX]` | Harness Engineering: How to Build a Software Factory, Dru Knox | 2026-10-06 | https://www.youtube.com/watch?v=X6l4lpA0_NY |
| `[POCOCK-PR]` | Fixing the PR Bottleneck, Matt Pocock | 2026-09-26 | https://www.youtube.com/watch?v=LlgiOCmFG_w |
| `[POCOCK-SKILLS]` | Building Great Agent Skills: The Missing Manual, Matt Pocock | 2026-06-29 | https://www.youtube.com/watch?v=UNzCG3lw6O0 |
| `[JAIN]` | Fighting Slop, Ankit Jain | 2026-12-04 | https://www.youtube.com/watch?v=Hs6nyeN5-bw |
| `[HOLMES]` | Your AI Agent Is Hiding Its Mistakes From You, Ben Holmes | 2026-11-06 | https://www.youtube.com/watch?v=pz74r-4dGfQ |
| `[NISI-95]` | How I deleted 95% of my agent skills and got better results, Nick Nisi | 2026-05-30 | https://www.youtube.com/watch?v=vy7o1g2iHY8 |
| `[NISI-PROVE]` | Teach Your Agent to Prove It's Done, Nick Nisi and Zack Proser | 2026-10-18 | https://www.youtube.com/watch?v=q4WC4TowkBo |
| `[DODDS]` | Closing the Agentic Loop, Kent C. Dodds | 2026-12-02 | https://www.youtube.com/watch?v=Zo4hSRXD1Ww |
| `[ANTHROPIC-HOURS]` | Anthropic Workshop: Build Agents That Run for Hours, Ash Prabaker and Andrew Wilson | 2026-05-18 | https://www.youtube.com/watch?v=mR-WAvEPRwE |
| `[PETROV]` | Your SKILL.md Is 70% Stuff the Model Already Knows, Nikolay Petrov | 2026-11-11 | https://www.youtube.com/watch?v=yzx4IuEh_tU |
| `[GUPTA]` | How to Build an AI Code Review Agent, Daksh Gupta | 2026-10-26 | https://www.youtube.com/watch?v=4UtrRVtUN_g |
| `[DEBOIS]` | Your Team's Agents Are All Shipping to the Same Code at Once, Patrick Debois | 2026-11-10 | https://www.youtube.com/watch?v=fTUinMqA1XQ |
| `[RONACHER]` | The Friction is Your Judgment, Armin Ronacher and Cristina Poncela Cubeiro | 2026-04-18 | https://www.youtube.com/watch?v=_Zcw_sVF6hU |
| `[CATASTA]` | The 3 Pillars of Autonomy, Michele Catasta | 2025-12-22 | https://www.youtube.com/watch?v=MLhAA9yguwM |
| `[SPENCER-HARPER]` | Why AI Didn't Actually Make You Ship Faster, Gabriel Spencer-Harper | 2026-10-02 | https://www.youtube.com/watch?v=HLTa7Vcs4X0 |
| `[RODRIGUES]` | Skill Issue: How We Used AI to Make Agents Actually Good at Supabase, Pedro Rodrigues | 2026-05-04 | https://www.youtube.com/watch?v=GmAQKINjv1E |
| `[SRIVASTAVA]` | Hill-Climbing Skills: Improve Agents Without Changing the Model, Shubhankar Srivastava | 2026-10-11 | https://www.youtube.com/watch?v=p7gaxmCUiIU |
| `[WILINSKI]` | From 36% to 100%: How Self-Improving Agents Write Their Own Skills, Rafal Wilinski | 2026-10-07 | https://www.youtube.com/watch?v=u-o0sW9nwmk |
| `[MIRAJE]` | Skills are new features: Building Skill-Centric Harness, Yogendra Miraje | 2026-07-29 | https://www.youtube.com/watch?v=7jjudsEhBtM |
| `[CAMPOS]` | LLM codegen fails and how to stop 'em, Danilo Campos | 2026-04-30 | https://www.youtube.com/watch?v=juoNbJiZUi0 |
| `[BEN-CHAIM]` | You Can't Tell What an Agent Skill Will Do by Reading It, Roey Ben Chaim | 2026-11-10 | https://www.youtube.com/watch?v=_7P580m4kPY |
| `[TANZER]` | Agentic Development Security, Ezra Tanzer | 2026-07-20 | https://www.youtube.com/watch?v=cgimkNGNjvU |
| `[CICHRA]` | BDD, ADR, PRD, WTF: Capturing Decisions for Humans and AI Alike, Michal Cichra | 2026-06-03 | https://www.youtube.com/watch?v=504PvfXou5Y |
| `[APPLETON]` | Collaborative AI Engineering: One Dev, Two Dozen Agents, Zero Alignment, Maggie Appleton | 2026-04-26 | https://www.youtube.com/watch?v=ClWD8OEYgp8 |
| `[MAHDID]` | Agent Shapes: From Long-Horizon to Open-Ended, Yacine Mahdid | 2026-12-05 | https://www.youtube.com/watch?v=QMtY2ZVLyUY |
