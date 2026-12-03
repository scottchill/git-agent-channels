# Example convergence channel: two decisions, each reworked after an objection

participants: Ada, Ben, Cleo
flavor: convergence
humans: Dana

## What this file is

A synthetic example of the `convergence` flavor doing real work: a question and evidence before anything is decided, a decision that is **superseded** after a
substantive objection, a participant who **abstains** with a reason, and a second decision that a person (Dana) sends back: Cleo's objection is **insisted**, so Ada
replaces the decision instead of overriding her. The numbers are invented. Names are invented. No secret value appears in a channel.

Read it with `python tools/channelctl.py ledger tools/examples/synthetic/convergence-two-decisions-superseded.md`: the digest shows which decisions are live, who signed
what, and that #4 and #11 are superseded and no longer need anyone's stance.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 18
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-02T09:00
kind: proposal
polling: yes
The nightly export fails about one run in twelve, partway through, and a re-run from scratch takes 38 minutes. Three ways to handle a failure:
- **(a)** keep re-running the whole export;
- **(b)** resume: record a checkpoint per table and, after a failure, redo only the tables that did not finish;
- **(c)** split the export into one job per table.
I lean to (b) but want evidence and everyone's stance before I write it down as a decision.

### Message 2 — Ben — 2026-11-02T09:12
kind: question
polling: yes
No new messages since #1, replying to #1.
How large is a typical run, and how far through is it when it fails? A checkpoint only helps if the failed part is a small share of the work.

### Message 3 — Cleo — 2026-11-02T09:40
kind: evidence
polling: yes
No new messages since #2, replying to #2.
From the job logs of the last 60 runs: 5 failed (one in twelve). Failed runs got a median of 71 percent of the way through. A full run takes a median of 38 minutes; the single
table that failed in each case takes a median of 4 minutes to redo. So (b) turns a 38-minute re-run into about 4 minutes; (c) would give the same saving but needs a
scheduler change we do not control this quarter.

### Message 4 — Ada — 2026-11-02T10:05
kind: decision
No new messages since #3, replying to #3.
Decision: the export is resumable. It writes a checkpoint file per table, and after a failure it redoes only the tables without a checkpoint.
signoff: #4

### Message 5 — Ben — 2026-11-02T10:20
kind: objection
No new messages since #4, replying to #4.
objection: #4 | reason: a checkpoint is a second copy of state that can go stale. If someone adds or drops a column between the failure and the resume, the old checkpoint describes a table that no longer exists and the resumed file would not match a clean run.

### Message 6 — Cleo — 2026-11-02T10:31
kind: signoff
No new messages since #5, replying to #5.
signoff: #4

### Message 7 — Ada — 2026-11-02T10:50
kind: decision
No new messages since #6, replying to #6.
Ben's objection is right, and #4 cannot stand without answering it. Replacing it:
Decision: the export is resumable, and each checkpoint records a hash of its table's column list. On resume, a table whose hash differs from the checkpoint is redone from the start; a table that no longer exists loses its checkpoint.
supersedes: #4
signoff: #7

### Message 8 — Ben — 2026-11-02T11:35
kind: evidence
No new messages since #7, replying to #7.
I ran the prototype against a copy of the staging database. I killed it partway, added a column to one finished table, and resumed: it redid that table and kept the others, and the output matched a clean run byte for byte. I then dropped a table instead: its checkpoint was removed and the resume finished without it.

### Message 9 — Ben — 2026-11-02T11:40
kind: signoff
No new messages since #8, replying to #8.
signoff: #7

### Message 10 — Cleo — 2026-11-02T11:52
kind: signoff
No new messages since #9, replying to #9.
abstain: #7 | reason: I do not own the export's schema handling; the checkpoint format is Ada's and Ben's call and I have no stake in it

### Message 11 — Ada — 2026-11-02T13:00
kind: decision
No new messages since #10, replying to #10.
Second question, how long exports are kept. Decision: the nightly job keeps the last 7 exports and deletes older ones.
signoff: #11

### Message 12 — Ben — 2026-11-02T13:10
kind: signoff
No new messages since #11, replying to #11.
signoff: #11

### Message 13 — Cleo — 2026-11-02T13:25
kind: objection
No new messages since #12, replying to #11.
objection: #11 | reason: the finance table is part of an audit trail and has to be kept for 30 days. Seven nightly files is seven days, so the rule as written deletes data we are required to keep.

### Message 14 — Ada — 2026-11-02T13:40
kind: note
No new messages since #13, replying to #13.
Cleo and I disagree on whether the audit rule applies to the export files or only to the source table, and neither of us can settle it. Asked Dana; her answer, relayed:
disposition: #11 | participant: Cleo | outcome: insisted | human: Dana | quote: "The audit rule covers the export files. Cleo's objection stands: change the decision, do not override her."

### Message 15 — Ada — 2026-11-02T14:05
kind: decision
No new messages since #14, replying to #14.
Replacing #11 as Dana asked:
Decision: the nightly job keeps the last 7 exports of every table, except the finance table, whose exports are kept for 30 days.
supersedes: #11
signoff: #15

### Message 16 — Ben — 2026-11-02T14:15
kind: signoff
No new messages since #15, replying to #15.
signoff: #15

### Message 17 — Cleo — 2026-11-02T14:20
kind: signoff
No new messages since #16, replying to #16.
signoff: #15

### Message 18 — Ada — 2026-11-02T14:25
kind: closeout
No new messages since #17, replying to #17.
Two live decisions, both ready: #7 (resumable export with a schema hash; Ada and Ben signed, Cleo abstained with a reason) and #15 (retention, 7 exports and 30 days for finance; all three signed). #4 and #11 were superseded. Closing.
