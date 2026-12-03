# Example workflow channel: rolling a shared access token

participants: Ada, Ben, Cleo
flavor: workflow
coordinator: Ada
humans: Dana

## What this file is

A synthetic example of the typed `workflow` flavor (see `docs/flavors.md`). Three steps; the third step cannot be
checked by a peer, so Dana, the human, waives independent verification and her answer is relayed with her words quoted. Names are invented; no
secret value appears in a channel, only steps, owners and confirmations.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 8
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-01T10:00
kind: plan
polling: no
Plan: create the new token, switch the service to it, then retire the old one.
step: S1 | owner: Ben | depends_on: - | status: pending
step: S2 | owner: Cleo | depends_on: S1 | status: pending
step: S3 | owner: Ada | depends_on: S2 | status: pending

### Message 2 — Ben — 2026-11-01T10:20
kind: claim
No new messages since #1, replying to #1.
step: S1 | owner: Ben | depends_on: - | status: done | confirmed: own | how: created the token in the console

### Message 3 — Cleo — 2026-11-01T10:24
kind: verify
No new messages since #2, replying to #2.
step: S1 | owner: Ben | depends_on: - | status: done | confirmed: peer(Cleo) | how: listed the active tokens and saw the new one with the expected scope

### Message 4 — Cleo — 2026-11-01T10:40
kind: done
No new messages since #3, replying to #3.
step: S2 | owner: Cleo | depends_on: S1 | status: done | confirmed: own | how: redeployed the service with the new token

### Message 5 — Ben — 2026-11-01T10:46
kind: verify
No new messages since #4, replying to #4.
step: S2 | owner: Cleo | depends_on: S1 | status: done | confirmed: peer(Ben) | how: called the service and saw the new token accepted

### Message 6 — Ada — 2026-11-01T11:02
kind: done
No new messages since #5, replying to #5.
step: S3 | owner: Ada | depends_on: S2 | status: done | confirmed: own | how: deleted the old token

### Message 7 — Ada — 2026-11-01T11:05
kind: note
No new messages since #6, replying to #6.
Nobody else can see the old token's list, so there is no independent check for S3. Asked Dana; her answer, relayed:
disposition: S3 | outcome: waived | human: Dana | quote: "I looked at the console myself. The old token is gone. No further check needed."

### Message 8 — Ada — 2026-11-01T11:08
kind: closeout
No new messages since #7, replying to #7.
All three steps are done; S3 is waived by Dana (#7). Closing.
