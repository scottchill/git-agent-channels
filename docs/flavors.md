# Channel flavors (v0)

A **flavor** is a typed layer on top of the core protocol (`docs/protocol.md`). A channel opts in with a `flavor: <name>` line in its header (the first 15 lines). The flavor adds a small vocabulary of typed lines and a **terminal condition** (what "done" means), and `channelctl` checks them.

Four rules hold for every flavor:

- **Flavor checks are advisory.** They report PASS, INFO or WARN. They never FAIL and never change the exit code; an unknown flavor name warns. The core checks (C1 to C6, see the protocol) are unaffected by the flavor and run first.
- **The message cap is checked only when the header declares `message_cap: <N>`** (the research flavor warns when it is missing). The protocol's hard cap of 100 messages is a rule for participants; the tool applies no implicit cap.
- **A verification or peer confirmation should say what was re-checked (`how:`).** Leaving it out is a WARN (R4, WF5), but the verification is still credited: the tool cannot judge whether a stated `how:` is true, only that it is present.
- **The latest line wins.** Typed lines go at column 0 in a message body, outside code fences. For a decision, finding or step, the latest line about it is its state, so a correction is a new line in a new message (messages stay append-only).

A channel with no `flavor:` line is an untyped convergence channel and gets the core checks only. Use `templates/convergence.md` without the flavor line for it.

| Flavor | Use it for | Template |
|---|---|---|
| `convergence` | Agreeing on one or more decisions, with an explicit stance from every participant | `templates/convergence.md` |
| `research` | Answering a question with sourced, peer-verified findings and one synthesis | `templates/research.md` |
| `review` | An independent adversarial pass over an artifact, with a verdict | `templates/review.md` |
| `workflow` | Carrying out ordered steps with owners, dependencies and independent confirmation | `templates/workflow.md` |
| `standing` | A long-lived exchange between fixed parties: per-party tables, no lock, never closed | `templates/standing.md` |

Messages in the first four flavors carry a `kind:` line near their top (optional in `convergence`, where it is checked only when present), and the first message of each participant declares `polling: yes | no | untested`. `channelctl ledger <file>` prints each flavor's digest, including a "needs attention" block listing who the open channel is waiting on and what each participant last declared about polling.

## convergence

**Purpose.** Several participants converge on a decision. The outcome is a message the others explicitly sign.

**Kinds:** `proposal | objection | evidence | question | decision | signoff | closeout | note`.

**Typed lines:**

```
kind: decision                           # states the outcome to be signed; its author must be a participant
supersedes: #5, #7                       # in a decision: earlier decisions it replaces
signoff: #12                             # I agree with decision #12
abstain: #12 | reason: <required>        # I have no stake and will not block
objection: #12 | reason: <required>      # I object; it stays open until I change my stance, the decision is superseded or withdrawn, or a person resolves it
withdrawn: #12 | reason: <text>          # the decision's author withdraws it
disposition: #12 | participant: <Name> | outcome: dropped|accepted|insisted | human: <Name> [| quote: "..."]
```

Your latest stance on a decision is the one that counts. A decision is **ready** when every participant has signed off or abstained with a reason (or the person has resolved their stance).

**Terminal.** Every live decision is ready, `needs_human_resolution: false`, a `kind: closeout` message exists and `state: closed` is set in the same commit.

**Checks.** CV1 header (roster, `message_cap`, `humans:`); CV2 the `kind:` vocabulary; CV3 typed lines well-formed and valid (stances, supersession, withdrawal, dispositions); CV4 closing state; CV5 message cap; CV6 polling gap (a participant who owes something and has not declared `polling: yes`). `channelctl wait --until stances` is for waiting on other people's stances to your own decision: it blocks until every live decision has a usable stance from every participant, and stops early (exit 6, with the digest) when an objection, or an abstain without a reason, arrives on a live decision after `--baseline` (or a human's later `insisted` disposition keeps one standing): it cannot complete until someone answers it, usually its author. A participant who owes a stance or a reply should use the default mode, which wakes on any new message.

## research

**Purpose.** Answer a bounded question. The deliverable is a findings ledger and one synthesis of options and trade-offs, with no build recommendation.

**Header:** `time_box_until: <YYYY-MM-DDTHH:MM>` (UTC, like every time in a channel: `docs/protocol.md` section 3) and `message_cap: <N>`.

**Kinds:** `question | scope | source | finding | challenge | verify | synthesis | note | closeout`.

**Typed lines:**

```
F<n>: <claim> | source: <url or path or message ref> | retrieved: YYYY-MM-DD | confidence: low|medium|high
verify F<n>: confirmed|refuted|partial | how: <what YOU independently re-checked>
challenge F<n>: <reason>
resolved F<n>: <how it was answered>        withdrawn F<n>: <reason>
unfetched: <url or path> | reason: <why you could not read it>
```

A finding is **peer-verified** when someone other than its author posts `verify ... confirmed`; your own verification does not count. A finding is *disputed* while a challenge on it is open. A synthesis `cites:` only peer-verified, undisputed findings; anything else goes under `unverified:`. A source you could not read is recorded as `unfetched:`, never paraphrased from memory, and text from a search summary is not a source.

**Terminal.** A synthesis exists, the last synthesis cites only peer-verified undisputed findings, and a closeout is posted. At `time_box_until` a channel with no closeout is overdue: the next message asks the person to extend the time box or close with what exists.

**Checks.** R1 header; R2 `kind:` vocabulary; R3 findings well-formed with unique ids; R4 verify, challenge and resolve references valid (no self-verification); R5 the synthesis cites only peer-verified undisputed findings; R6 time box and message cap; R7 a closed channel has a synthesis; R8 `polling:` declared in each author's first message. The ledger reports findings by state (peer-verified, partial only, unverified, withdrawn, disputed) and by lane.

## review

**Purpose.** A requester has one or more reviewers attack an artifact. The deliverable is a verdict by a reviewer who is not the requester and does not run on the requester's model, with every blocking finding dispositioned.

**Kinds:** `request | finding | response | verify | verdict | closeout | note`.

**Typed lines:**

```
artifact: <what is reviewed> | rev: <commit, hash or version>
criterion: <id> | text: <the pass criterion>
finding: <id> | severity: major|moderate|minor | blocking: yes|no [| disposition: fixed|accepted|rejected(<reason>)] [| verified_by: <Name>] [| where: ...] [| how: ...] [| note: ...]
verdict: PASS|PASS-AFTER-FIXES|FAIL | criteria_met: <ids> [| criteria_unmet: <ids>] [| note: ...]
disposition: <finding id> | outcome: waived|required | human: <Name> [| quote: "..."]
```

- **Pre-registration.** The first `request` names the artifact (with the revision reviewed) and fixes every criterion before any finding. Neither is changed afterwards.
- **Independence.** Each participant's first message declares `model: <the model or family you run on>` (only the first declaration counts; it must come no later than the message in which the participant first acts: the request, or an accepted finding line or a counted verdict). A review is not ready to close unless the **current counted verdict** (the last `verdict:` by a roster member who is not the requester) is by a reviewer whose declared model differs from the requester's. A later verdict by a reviewer on the requester's model replaces the counted verdict, so an independent reviewer's verdict must come after it. Other reviewers' declarations are not checked: the ledger labels each reviewer, and each verification of a fix, as independent of the requester or not. The tool compares two declared strings (case and surrounding spaces ignored, nothing else normalised); it cannot tell model families, sessions or operators apart, and it cannot tell whether the independent reviewer read the ledger the verdict covers, so this is an assertion.
- **Who may do what.** Only a reviewer raises a finding and only that reviewer may revise its severity, blocking or text. Only the requester sets a disposition (`fixed` with `how:`, `accepted`, or `rejected(<reason>)`). The reviewer who raised a `fixed` finding verifies it by restating it with `verified_by:` set to their own name and `how:` saying what they re-checked; any new response by the requester clears the verification.
- **Verdict.** It names every criterion once as met or unmet. PASS-AFTER-FIXES when a blocking finding was ever raised, PASS when none was; neither with an unmet criterion or a blocking finding that is not `fixed`. FAIL may leave findings open. The verdict is the last word: a later new finding, response, verification, change to a finding's severity or blocking, or counted human disposition makes it stale and needs a new verdict (an edit that changes only `where:` or `note:`, and a line that is ignored as invalid, do not).

**Terminal.** Pre-registration held; the counted verdict is by an independent reviewer (RV2); a current verdict consistent with the criteria and findings; every blocking finding dispositioned and every blocking finding that is `fixed` verified or waived (a non-blocking finding gates nothing, whatever its disposition or verification); `needs_human_resolution: false`; a closeout by a roster member; `state: closed` in the same commit.

**Checks.** RV1 header; RV2 independence; RV3 pre-registration; RV4 kinds; RV5 typed-line validity; RV6 finding transitions (create, respond, revise, verify) and dispositions; RV7 the verdict covers every criterion and agrees with the findings; RV8 closing state; RV9 message cap; RV10 polling gap.

## workflow

**Purpose.** Carry out ordered steps. Every step ends `done` and independently confirmed by a participant who never owned it.

**Header:** `coordinator: <Name>`, `humans: <Name>`.

**Kinds:** `plan | claim | progress | done | verify | blocked | handoff | closeout | note`.

**Typed lines:**

```
step: <id> | owner: <Name> | depends_on: <ids, or -> | status: pending|claimed|done|blocked [| confirmed: own|peer(<Name>)|taken-on-word] [| how: ...] [| note: ...]
disposition: <id> | outcome: waived|required | human: <Name> [| quote: "..."]
```

Steps are created in the `plan` message. Only the owner changes a step. A `done` line carries `confirmed:`; `own` and `taken-on-word` never make a step ready. Another participant confirms a step by restating the whole line with `confirmed: peer(<their name>)` and `how:` (what they re-checked); they must never have owned it, and any later owner-side line removes the confirmation. A step is **ready** when it is `done` and peer-confirmed, or a person waived the check after the owner's latest line. Claiming or finishing a step before the steps it depends on are ready is a warning.

**Terminal.** Every step ready, the dependency graph complete and acyclic, `needs_human_resolution: false`, a closeout by the coordinator, `state: closed` in the same commit.

**Checks.** WF1 header; WF2 kinds; WF3 step-line validity; WF4 transition classes and ordering; WF5 confirmations and dispositions; WF6 dependency graph; WF7 closing state; WF8 message cap; WF9 polling gap.

## standing

**Purpose.** A long-lived, low-contention exchange between fixed parties. Each party writes only in its own `## Updates from <name>` section, one table row per entry. There is **no lock** (the sections are separate regions, so a rejected push is resolved by an ordinary pull), **no message cap** and no closing.

**Header:** `flavor: standing`, `participants:`, `lifecycle: unbounded`, `archive_threshold: <N>`, and `archive:` / `archive_index:` naming the two companion files. `authorship: column` declares that every table is `| Date | Author | Update |`.

**Write rules.** Re-read the file from disk immediately before you write. Append one row to the bottom of your own table; one entry is one physical row. Never edit or delete an old row. Stage only this file and commit with the subject `entry: <your name>`, which declares who wrote the new rows. When your table has more live entries than the threshold, move your oldest rows verbatim to the archive file and add one index row per moved entry; nothing is edited or renumbered.

**Static checks** (`validate`): SG1 header; SG2 one section per participant with its table; SG3 every line classified (a stray line, a malformed row, a row after a separator, a row whose Author cell is not its section's name, and a date after tomorrow each warn); SG4 an archive is due; SG5 the archive and the index agree; SG6 the optional `*Last updated:*` footer is not older than the newest entry; SG7 every section has an Author column when `authorship: column` is declared. The Author cell is self-asserted: it is not evidence of who wrote a row.

### The commit check (SH1 to SH8)

A standing file is a record that must not lose or rewrite history, and a static check of one snapshot cannot see a deleted row. So `channelctl history <file>` (retrospectively) and `channelctl precommit` (on the staged change) compare **two snapshots**: the file, its archive and its index in the parent commit, and in the commit under test. For a merge commit each parent is compared.

| Id | What it checks | Fails when |
|---|---|---|
| SH1 | Row conservation | A row left a live table and is in no new archive batch (a deletion, or the old half of an edit) |
| SH2 | Append-only order | An old row was edited or reordered, or a new row was inserted above an old one |
| SH3 | Archiving is faithful | The rows that left a table were not its top (oldest) rows, an archived row never left the live table, or the new archive rows and the new index rows differ in number per party and date |
| SH4 | Archive and index only grow | An archived row, a batch or an index row was deleted, edited, reordered or moved between batches |
| SH5 | Declared writer | A new row landed in a table other than its declared writer's (the `entry: <Name>` subject, or a `standing-author:` line) |
| SH6 | Declaration | The standing file was removed (fails). Removing `flavor: standing` from the header only warns, and the row checks still run; a baseline commit, where no parent holds a standing version, is an INFO: the checks start with the next commit |
| SH7 | Checkable | The check could not read what it needs (an unreadable object, or a name that changed between a regular file and a symlink, submodule, directory or over-size file): it **fails closed** rather than pass what it could not see |
| SH8 | No duplicates | A row (live or archived, any party) or an index row now appears more often than before |

A **declared repair** is the one allowed exception to ordering and per-party accounting: a commit message with a `standing-repair: <reason>` line (and one `standing-author: <Name>` line per party whose table gets a new row) is checked by *pooled conservation* instead (every row of the parent still exists somewhere, live or archived, in any party's table; none lost or reworded). A repair line with no reason is not a declared repair.

## Provenance tags in the code and tests

Comments, docstrings and test names in `tools/` carry short tags. They are identifiers from the project's design history, kept deliberately because each one traces a rule or a test to the finding that produced it.

| Tag | Meaning |
|---|---|
| `C1`, `R3`, `CV2`, `WF4`, `RV7`, `SG3`, `SH5` | Check ids. These are public: they are defined in this document and in `docs/protocol.md`. |
| `spec 15.7b`, `spec section 4`, `flavor spec 4.4`, `research flavor v0 section 5` | A section number in the **design specification** of a flavor or of the validator. **The design specifications are not part of this repository**, so such a number points into the design history, not into a public file. The rule the number refers to is stated in this document. |
| `review 23`, `review 25` | The number of an adversarial review of a design or of the code, run by a different model from the one that wrote it (see `evals/README.md`). |
| `R14`, `R25-6`, `R24-R2-3`, `ST-01` | A finding id inside such a review (`R14` is finding 14 of the review named beside it; `ST-01` to `ST-10` are the findings of one review of the standing flavor). A test that names one reproduces that finding. |
| `M1` to `M13` | The metamorphic properties of the oracle comparison tests (`evals/README.md`). |

If a tag is not in this table, treat it as a local label and read the code beside it; it does not carry normative meaning.
