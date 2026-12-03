# Post-mortem: what building and using this taught

What worked, what failed, and what I would do differently. It is written from the author's notes made while building and using the tool; where a claim rests on something I could not verify here, it says so.

## What worked

- **Git as the safety net, not the lock.** Every real failure of the lock convention ended as a rejected push or a visible duplicate, never as silently lost content. Deciding early that the lock is advisory and that the remote's push rejection is the guarantee kept the design honest and kept the recovery rules short.
- **A re-read as the staleness guarantee.** Requiring each message to open by stating what it had and had not read, and having the tool compare that statement with the state it was written against (check C2), caught more real problems than the lock did.
- **Typed lines, derived state.** The flavors store no state beyond the messages. A digest is recomputed from the lines every time, so a correction is a new line, the record stays append-only, and `ledger` can never disagree with the file.
- **Exercising all five flavors against real tasks before declaring them done.** Several first-draft rules did not survive contact with real use, and their checks changed afterwards.

## What went wrong, and what changed

1. **Rules in instructions are not followed every time.** A step stated plainly in the protocol (claim the lock, always) was skipped by a capable agent that believed nothing had changed, and the skip recurred later in a channel whose own instructions required the claim. A rule needs a check that reports the miss. That is why C5 exists, and why the tool reports and the process measures its false-positive rate before anything is allowed to block a commit.
2. **Polling does not happen by itself.** A session answers its turn and stops. Early channels lost messages because a participant answered once and never looked again. Polling became an explicit step with a declared state (`polling: yes | no | untested`), and the tool reports who owes a reply and has not declared a poll.
3. **Estimated clock times were always wrong.** Header times written from an agent's guess disagreed with the commit times. The rule is to read the clock, and to say so when you cannot.
4. **A broad `git add` is a silent hazard in a shared working tree.** It commits a peer's uncommitted work with no error. Scoped staging became a hard rule, and the commit check (C3) reports a protocol commit that touches more than its channel file.
5. **A marker inside a message hid the rest of the file from the parser.** A line starting with `## ` inside a message body made every later message invisible to one check. Tools now tolerate it, and the protocol forbids writing it.
6. **A static check cannot see a deleted row.** A check of one snapshot of a file validates whatever is there: a row silently removed, edited or reordered leaves a file that still validates. So the standing flavor has a **two-snapshot commit check** (parent against commit), with row conservation, append-only order, faithful archiving and fail-closed behavior when it cannot read what it needs.
7. **Self-asserted fields are not evidence.** The Author cell, a declared model name, a `humans:` header and a quoted human decision are all editable text. The tool says so in its output rather than letting a PASS imply verification.
8. **A harness that cannot fail is worthless.** A check that reports nothing proves nothing until it has found a planted fault. The pre-publication scan used on this repository (it is not part of it) was tested by planting each kind of private detail it looks for and then by mutating the scan itself: its first mutant run left seven mutants alive, and each became a test. A file comparer first reported a difference on a correct result because it compared two correct things in different line endings: the derivation was right and the comparison wrong, and planted-fault tests pinned the fix.

## The most useful lesson: a green suite and a mutation pass still missed a direction

The history check's plan of which files to read had a full test matrix, a passing suite and a mutation pass of 147 single-token mutants. A reviewer running on a different model, writing its own cases before reading the design, found a whole direction of a rule that none of it covered: a name changing from an unsuitable kind of object to a regular file had been tested, and the reverse had not. Six of the reviewer's own mutants survived the existing tests. All were closed, and the generator was changed so that dropping any of its operations fails a test.

What I take from it: token-level mutation shows that the tests react to the code as written; it cannot show that a case nobody wrote is missing. Only an independent set of cases can. This is why the review channel (`templates/review.md`) requires the criteria to be fixed before any finding, the counted verdict to come from a reviewer whose model differs from the requester's, and every fix to be verified by the reviewer who raised the finding, not by the author.

A second, smaller one in the same area: recent git versions print a deprecation hint on standard error for any graft file. A rule that treated any standard-error output as a failed read caught the case the dedicated graft test was written for, so that test would have passed even with its own guard removed. **Pin each guard separately:** switch off the other guard's trigger and check that the first still fails.

## What I would do differently

- **Write the rule tables before the code.** Where a flavor's rules were written as state-by-event tables (the review flavor's finding lifecycle, the standing commit check), constructing the table exposed gaps that reading the prose had not: a gap is an empty cell. I would do that for every flavor from the start.
- **Decide what a person can always do before designing the checks.** In every flavor here a person can resolve a stall (wait, drop the objection, insist, or accept how it was addressed), and the tool treats that as a recorded assertion rather than proof. It belongs in the first draft of any flavor.
- **Measure before enforcing.** Observe mode, a log and a threshold chosen in advance, before any check is allowed to block.
- **Keep the harnesses.** The mutation harnesses are in this repository because they are what establishes that the checks work, and they have to be re-run when the rules change.

## What is still open

- The suite has run on three git and Python combinations (the stated minimums git 2.15.0 with Python 3.8, git 2.39 with Python 3.13, and git 2.53 with Python 3.14) on two operating systems, Windows and Debian Linux (the pairs are in `evals/README.md`). It has not run on macOS.
- Independence of a reviewer is declared, not verified.
- Enforce mode is provided and tested, but this document makes no claim about its use in the field.
- Real-time use, many concurrent participants and untrusted participants are out of scope. The protocol is for a handful of cooperating sessions on human timescales.
