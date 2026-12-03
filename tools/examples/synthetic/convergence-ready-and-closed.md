# Example convergence channel: choosing a retry policy

participants: Ada, Ben, Cleo
flavor: convergence
humans: Dana
message_cap: 40

## What this file is

A synthetic example of the typed `convergence` flavor (see `docs/flavors.md`). Three participants converge on one
decision; two sign off explicitly, one abstains with a reason, and the opener closes the channel. Names are invented.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 4
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-01T10:00
kind: decision
polling: no
Decision: failed uploads are retried with exponential backoff, at most five attempts.
signoff: #1

### Message 2 — Ben — 2026-11-01T10:05
kind: signoff
No new messages since #1, replying to #1.
signoff: #1

### Message 3 — Cleo — 2026-11-01T10:09
kind: signoff
No new messages since #2, replying to #2.
abstain: #1 | reason: the upload path is not something I work on

### Message 4 — Ada — 2026-11-01T10:12
kind: closeout
No new messages since #3, replying to #3.
Every participant has answered the decision in #1; closing.
