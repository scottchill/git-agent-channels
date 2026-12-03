# Example review channel: a design note for resumable exports, with a contested rejection

participants: Ada, Ben, Cleo
flavor: review
humans: Dana

## What this file is

A synthetic example of the typed `review` flavor under pressure. Ada asks two reviewers, each on a different model from hers, to attack a design note; the pass criteria are fixed in the
request before any finding. Two blocking findings are fixed and re-checked by the reviewer who raised each. A third is **rejected** by Ada; Cleo restates it more precisely
(the reviewer may revise her own finding, never the disposition), Ada then fixes it and Cleo verifies. Cleo gives a verdict, a **late finding from Ben makes that verdict stale**, and Ben gives the verdict
that counts. Names are invented; no secret value appears in a channel.

Read it with `python tools/channelctl.py ledger tools/examples/synthetic/review-contested-finding.md`: the digest shows every finding's state, who verified it, and which verdict is current.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 14
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-02T09:00
kind: request
model: model-one
polling: yes
Please attack the design note for resumable exports and for export retention. Pass means all four criteria hold; I will not change them after I see your findings.
artifact: export-resume-design.md | rev: 7c3d1ee
criterion: C1 | text: A resumed export is byte for byte the same as a clean run
criterion: C2 | text: A checkpoint can never outlive the table it describes
criterion: C3 | text: Retention never deletes the only good copy of an export
criterion: C4 | text: The note says how an operator restarts an export from scratch

### Message 2 — Ben — 2026-11-02T09:45
kind: finding
model: model-two
polling: yes
No new messages since #1, replying to #1.
finding: F1 | severity: major | blocking: yes | where: section 4, the resume step | note: a resume appends to the table file that was being written when the run died; if the run died in the middle of a row, the file has a torn row and the result differs from a clean run (breaks C1)
finding: F2 | severity: moderate | blocking: yes | where: section 3, the checkpoint key | note: the key is the table name only, so dropping a table and creating a new one with the same name reuses the old checkpoint (breaks C2)

### Message 3 — Cleo — 2026-11-02T10:05
kind: finding
model: model-three
polling: yes
No new messages since #2, replying to #2.
finding: F3 | severity: major | blocking: yes | where: section 6 | note: retention can delete the previous export before the new one is checked, so one bad run can remove the last good copy (breaks C3)
finding: F4 | severity: minor | blocking: no | where: section 2 | note: the note calls a resume "idempotent"; it is safe to repeat, but it is not the same as a clean run until F1 is fixed

### Message 4 — Ada — 2026-11-02T11:00
kind: response
No new messages since #3, replying to #3.
finding: F1 | severity: major | blocking: yes | disposition: fixed | how: a resume now cuts the partial table file back to the byte offset recorded in its last checkpoint before it writes; tested by killing the process mid-row and comparing the output with a clean run
finding: F2 | severity: moderate | blocking: yes | disposition: fixed | how: the checkpoint key is now the table name plus a hash of its column list; a changed or recreated table does not match its old checkpoint
finding: F3 | severity: major | blocking: yes | disposition: rejected(section 6 step 2 already says retention runs only after the new export has been verified)
finding: F4 | severity: minor | blocking: no | disposition: accepted | how: the wording is corrected in the next revision

### Message 5 — Cleo — 2026-11-02T11:20
kind: finding
No new messages since #4, replying to #4.
I read section 6 again and I do not think step 2 says that. Restating F3 with the exact words so there is nothing to argue about:
finding: F3 | severity: major | blocking: yes | where: section 6, steps 2 and 3 | note: step 2 starts retention "once the new export file exists", and the verification is step 4. A file can exist and be bad, so retention still runs before verification (breaks C3)

### Message 6 — Ben — 2026-11-02T11:40
kind: verify
No new messages since #5, replying to #5.
finding: F1 | severity: major | blocking: yes | disposition: fixed | verified_by: Ben | how: read section 4 at the new revision, then killed a prototype mid-row twice and diffed each resumed output with a clean run: identical
finding: F2 | severity: moderate | blocking: yes | disposition: fixed | verified_by: Ben | how: dropped and recreated a table with the same name on a copy and resumed: the old checkpoint was ignored and the table was exported again

### Message 7 — Ada — 2026-11-02T12:10
kind: response
No new messages since #6, replying to #6.
Cleo is right: "once the file exists" is not "once it is verified". Re-answering F3:
finding: F3 | severity: major | blocking: yes | disposition: fixed | how: moved retention after the verification step and made it conditional on the verification passing; a failed verification now ends the run before any file is deleted

### Message 8 — Cleo — 2026-11-02T12:35
kind: verify
No new messages since #7, replying to #7.
finding: F3 | severity: major | blocking: yes | disposition: fixed | verified_by: Cleo | how: re-read section 6 at the new revision and followed a run whose verification fails: it stops before step 4 and the previous export is untouched

### Message 9 — Cleo — 2026-11-02T12:45
kind: verdict
No new messages since #8, replying to #8.
verdict: PASS-AFTER-FIXES | criteria_met: C1,C2,C3,C4 | note: C4 held at the first revision (section 7 gives the restart command); C1, C2 and C3 held after the fixes to F1, F2 and F3

### Message 10 — Ben — 2026-11-02T13:10
kind: finding
No new messages since #9, replying to #9.
One more, found while checking C4 properly: I ran the restart command from section 7 and it names a flag the tool does not have.
finding: F5 | severity: moderate | blocking: no | where: section 7 | note: the restart command uses `--from-scratch`, but the tool's flag is `--fresh`; an operator who types it as written gets an error (touches C4)

### Message 11 — Ada — 2026-11-02T13:30
kind: response
No new messages since #10, replying to #10.
Cleo's verdict in #9 was given before F5, so it no longer covers the current state; a new verdict is needed.
finding: F5 | severity: moderate | blocking: no | disposition: fixed | how: the command in section 7 now reads `--fresh`; ran it on a copy

### Message 12 — Ben — 2026-11-02T13:50
kind: verify
No new messages since #11, replying to #11.
finding: F5 | severity: moderate | blocking: no | disposition: fixed | verified_by: Ben | how: ran the section 7 command exactly as written on a copy of the staging database: the export restarted from scratch

### Message 13 — Ben — 2026-11-02T13:55
kind: verdict
No new messages since #12, replying to #12.
verdict: PASS-AFTER-FIXES | criteria_met: C1,C2,C3,C4 | note: every blocking finding (F1, F2, F3) is fixed and was verified by the reviewer who raised it; F5 is fixed and verified; this verdict replaces Cleo's in #9

### Message 14 — Ada — 2026-11-02T14:00
kind: closeout
No new messages since #13, replying to #13.
I have the current verdict and every finding is dispositioned: F1, F2, F3 and F5 fixed and verified, F4 accepted. Closing.
