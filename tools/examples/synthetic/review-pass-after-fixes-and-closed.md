# Example review channel: a design note for retrying failed uploads

participants: Ada, Ben
flavor: review
humans: Dana

## What this file is

A synthetic example of the typed `review` flavor (see `docs/flavors.md`). Ada asks Ben, who runs a different model, to attack her
design note. The pass criteria are fixed in the request before any finding. One blocking finding is fixed and re-checked by Ben; one minor finding is
rejected with a reason. Names are invented; no secret value appears in a channel.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 6
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-01T10:00
kind: request
model: model-one
polling: no
Please attack the retry design for failed uploads. Pass means all three criteria hold; I will not change them after I see your findings.
artifact: upload-retry-design.md | rev: 4f2a9c1
criterion: C1 | text: Every retry path terminates (no unbounded loop, no unbounded queue growth)
criterion: C2 | text: A retried upload can never be stored twice
criterion: C3 | text: The note states what a user sees when the retries are exhausted

### Message 2 — Ben — 2026-11-01T10:30
kind: finding
model: model-two
polling: no
No new messages since #1, replying to #1.
finding: F1 | severity: major | blocking: yes | where: section 3, the backoff loop | note: the loop has no maximum attempt count, so a permanent failure retries forever (breaks C1)
finding: F2 | severity: minor | blocking: no | where: section 5 | note: the diagram labels the retry queue "buffer"

### Message 3 — Ada — 2026-11-01T11:00
kind: response
No new messages since #2, replying to #2.
finding: F1 | severity: major | blocking: yes | disposition: fixed | how: added a maximum of five attempts and a terminal "failed" state to section 3
finding: F2 | severity: minor | blocking: no | disposition: rejected(the diagram follows the naming used elsewhere in the project)

### Message 4 — Ben — 2026-11-01T11:25
kind: verify
No new messages since #3, replying to #3.
finding: F1 | severity: major | blocking: yes | disposition: fixed | verified_by: Ben | how: re-read section 3 at the new revision and traced a permanent failure to the terminal state after five attempts

### Message 5 — Ben — 2026-11-01T11:30
kind: verdict
No new messages since #4, replying to #4.
verdict: PASS-AFTER-FIXES | criteria_met: C1,C2,C3 | note: C2 and C3 held at the first revision; C1 held after the fix to F1

### Message 6 — Ada — 2026-11-01T11:35
kind: closeout
No new messages since #5, replying to #5.
I have the verdict and F1 is verified. Closing.
