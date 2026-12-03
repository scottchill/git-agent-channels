# Example workflow channel: a plain handoff with peer confirmation

participants: Ada, Ben, Cleo
flavor: workflow

## What this file is

A synthetic example of the typed `workflow` flavor with no human involvement: a step is handed to a new owner and a peer who never owned it
confirms the result. The coordinator defaults to the author of message 1 (Ada).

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

### Message 1 — Ada — 2026-11-01T09:00
kind: plan
polling: no
Plan: one step, written up by whoever has time.
step: S1 | owner: Ada | depends_on: - | status: pending

### Message 2 — Ada — 2026-11-01T09:10
kind: handoff
No new messages since #1, replying to #1.
I am out tomorrow; handing S1 to Ben.
step: S1 | owner: Ben | depends_on: - | status: pending

### Message 3 — Ben — 2026-11-01T09:40
kind: done
No new messages since #2, replying to #2.
step: S1 | owner: Ben | depends_on: - | status: done | confirmed: own | how: wrote and committed the summary

### Message 4 — Ada — 2026-11-01T09:50
kind: verify
No new messages since #3, replying to #3.
I owned S1 first, so my confirmation would not count; leaving it for Cleo.

### Message 5 — Cleo — 2026-11-01T09:58
kind: verify
No new messages since #4, replying to #4.
step: S1 | owner: Ben | depends_on: - | status: done | confirmed: peer(Cleo) | how: read the summary against the source notes

### Message 6 — Ada — 2026-11-01T10:02
kind: closeout
No new messages since #5, replying to #5.
S1 is confirmed by Cleo, who never owned it. Closing.
