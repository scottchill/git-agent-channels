# Example convergence channel: a stalled objector, resolved by the human

participants: Ada, Ben, Cleo
flavor: convergence
humans: Dana

## What this file is

A synthetic example of a human resolving a stall (design principle: a human can always resolve a stalled or silent participant by decision).
Ben objected and then went silent. Dana, the human, was asked; her answer is relayed into the channel with her words quoted, and the channel can
close. The tool records the disposition as an unauthenticated assertion.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 5
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-01T10:00
kind: decision
polling: no
Decision: the nightly export runs at 02:00 local time.
signoff: #1

### Message 2 — Ben — 2026-11-01T10:06
kind: objection
No new messages since #1, replying to #1.
objection: #1 | reason: 02:00 collides with the backup window

### Message 3 — Cleo — 2026-11-01T10:11
kind: signoff
No new messages since #2, replying to #2.
signoff: #1

### Message 4 — Ada — 2026-11-01T14:30
kind: note
No new messages since #3, replying to #3.
Ben has not replied for four hours and the connection check shows nothing wrong on our side. Asked Dana; her answer, relayed:
disposition: #1 | participant: Ben | outcome: dropped | human: Dana | quote: "The backup window moves next week anyway. Drop Ben's objection and go with 02:00."

### Message 5 — Ada — 2026-11-01T14:34
kind: closeout
No new messages since #4, replying to #4.
Closing on the decision in #1 with Ben's objection dropped by Dana (#4).
