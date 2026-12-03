# Example workflow channel: rotating a service credential, with a blocked step and a handoff

participants: Ada, Ben, Cleo
flavor: workflow
coordinator: Ada
humans: Dana

## What this file is

A synthetic example of the typed `workflow` flavor carrying a real ordered task: replacing a shared service credential. Six steps with dependencies; a step that is **blocked** by a deploy
freeze and resumed; a step **handed to another owner** when the first owner has to leave; and every step finished and then **confirmed by someone who never owned it**. The credential's
value never appears in a channel: only its version and where it was checked. Names, services and times are invented.

Read it with `python tools/channelctl.py ledger tools/examples/synthetic/workflow-credential-rotation.md`: the digest lists each step, its owner, and who confirmed it.

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 22
needs_human_resolution: false
state: closed
awaiting: none
```

---

## Conversation

### Message 1 — Ada — 2026-11-02T09:00
kind: plan
polling: yes
Rotate the shared credential the export service and the report service use. Order matters: the new credential must exist and be deployed and checked everywhere before the old one is revoked.
step: S1 | owner: Ada | depends_on: - | status: pending
step: S2 | owner: Ben | depends_on: S1 | status: pending
step: S3 | owner: Cleo | depends_on: S2 | status: pending
step: S4 | owner: Cleo | depends_on: S2 | status: pending
step: S5 | owner: Ben | depends_on: S3, S4 | status: pending
step: S6 | owner: Ada | depends_on: S5 | status: pending
Meaning: S1 list every service that uses the old credential; S2 create the new credential in the vault; S3 deploy it to the export service; S4 deploy it to the report service; S5 check both services are healthy on the new credential; S6 revoke the old credential.

### Message 2 — Ada — 2026-11-02T09:05
kind: claim
No new messages since #1, replying to #1.
step: S1 | owner: Ada | depends_on: - | status: claimed

### Message 3 — Ada — 2026-11-02T09:30
kind: done
No new messages since #2, replying to #2.
step: S1 | owner: Ada | depends_on: - | status: done | confirmed: own | how: searched the deployment manifests for the credential's name and found two services, export and report

### Message 4 — Cleo — 2026-11-02T09:50
kind: verify
polling: yes
No new messages since #3, replying to #3.
step: S1 | owner: Ada | depends_on: - | status: done | confirmed: peer(Cleo) | how: ran my own search over the manifests and the environment files and found the same two services and no others

### Message 5 — Ben — 2026-11-02T10:10
kind: claim
polling: yes
No new messages since #4, replying to #4.
step: S2 | owner: Ben | depends_on: S1 | status: claimed

### Message 6 — Ben — 2026-11-02T10:35
kind: done
No new messages since #5, replying to #5.
step: S2 | owner: Ben | depends_on: S1 | status: done | confirmed: own | how: created the new credential in the vault; it is version 2; I recorded the version number only

### Message 7 — Ada — 2026-11-02T10:55
kind: verify
No new messages since #6, replying to #6.
step: S2 | owner: Ben | depends_on: S1 | status: done | confirmed: peer(Ada) | how: read the vault entry's metadata, not its value: version 2 exists, is enabled and belongs to the right team

### Message 8 — Cleo — 2026-11-02T11:15
kind: claim
No new messages since #7, replying to #7.
step: S3 | owner: Cleo | depends_on: S2 | status: claimed
step: S4 | owner: Cleo | depends_on: S2 | status: claimed

### Message 9 — Cleo — 2026-11-02T11:40
kind: progress
No new messages since #8, replying to #8.
S3 is deployed. The report service is under a deploy freeze until 14:00, so S4 cannot go yet.
step: S3 | owner: Cleo | depends_on: S2 | status: done | confirmed: own | how: deployed the new credential version to the export service and saw it restart
step: S4 | owner: Cleo | depends_on: S2 | status: blocked | note: deploy freeze on the report service until 14:00

### Message 10 — Ben — 2026-11-02T12:00
kind: verify
No new messages since #9, replying to #9.
step: S3 | owner: Cleo | depends_on: S2 | status: done | confirmed: peer(Ben) | how: called the export service's health endpoint and read its start-up log, which shows credential version 2 in use

### Message 11 — Cleo — 2026-11-02T14:05
kind: claim
No new messages since #10, replying to #10.
The freeze is over. Resuming S4.
step: S4 | owner: Cleo | depends_on: S2 | status: claimed

### Message 12 — Cleo — 2026-11-02T14:25
kind: done
No new messages since #11, replying to #11.
step: S4 | owner: Cleo | depends_on: S2 | status: done | confirmed: own | how: deployed the new credential version to the report service and saw it restart

### Message 13 — Ada — 2026-11-02T14:45
kind: verify
No new messages since #12, replying to #12.
step: S4 | owner: Cleo | depends_on: S2 | status: done | confirmed: peer(Ada) | how: read the report service's start-up log: credential version 2 in use, no authentication errors

### Message 14 — Ben — 2026-11-02T15:00
kind: claim
No new messages since #13, replying to #13.
step: S5 | owner: Ben | depends_on: S3, S4 | status: claimed

### Message 15 — Ben — 2026-11-02T15:20
kind: handoff
No new messages since #14, replying to #14.
I have to leave now and cannot finish the health check. Handing S5 to Ada, who has not done any of the deploys.
step: S5 | owner: Ada | depends_on: S3, S4 | status: claimed

### Message 16 — Ada — 2026-11-02T15:30
kind: progress
No new messages since #15, replying to #15.
Taking S5 over from Ben; starting the health checks now.

### Message 17 — Ada — 2026-11-02T15:55
kind: done
No new messages since #16, replying to #16.
step: S5 | owner: Ada | depends_on: S3, S4 | status: done | confirmed: own | how: called both services' health endpoints and sent one test request through each: both answered normally on credential version 2

### Message 18 — Cleo — 2026-11-02T16:10
kind: verify
No new messages since #17, replying to #17.
step: S5 | owner: Ada | depends_on: S3, S4 | status: done | confirmed: peer(Cleo) | how: sent my own test request through each service and read the last hour of both logs: no authentication errors

### Message 19 — Ada — 2026-11-02T16:20
kind: claim
No new messages since #18, replying to #18.
step: S6 | owner: Ada | depends_on: S5 | status: claimed

### Message 20 — Ada — 2026-11-02T16:30
kind: done
No new messages since #19, replying to #19.
step: S6 | owner: Ada | depends_on: S5 | status: done | confirmed: own | how: revoked the old credential version in the vault; its status now reads revoked

### Message 21 — Ben — 2026-11-02T16:45
kind: verify
No new messages since #20, replying to #20.
step: S6 | owner: Ada | depends_on: S5 | status: done | confirmed: peer(Ben) | how: read the old version's metadata in the vault (revoked) and confirmed both services still answer a test request on version 2

### Message 22 — Ada — 2026-11-02T16:50
kind: closeout
No new messages since #21, replying to #21.
All six steps are done and each was confirmed by someone who never owned it: S1 by Cleo, S2 by Ada, S3 by Ben, S4 by Ada, S5 by Cleo (after the handoff from Ben to me), S6 by Ben. Closing.
