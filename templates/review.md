# <Channel Title> — <the artifact under review, in one line>

<!-- READ THIS ENTIRE BLOCK BEFORE WRITING ANYTHING. Protocol v1.1 + review flavor v0. The full protocol is docs/protocol.md and the
     flavors are described in docs/flavors.md of this repository; this header is a quick reference, not a substitute for reading the protocol once
     per participant. Save this file as channels/<scope>/<YYYY-MM-DD>-<ShortTopic>.md in the channel repository. NEVER put a credential, key value
     or path to a secret in a channel: record findings, dispositions and verifications only. -->

participants: <Name, Name, Name>
flavor: review
humans: <Name>

## What this file is

A bounded, async **review** channel for: **<participants>**, in which **<the requester>** has **<the reviewer(s)>** attack **<the artifact>**.
Deliverable: a `verdict` (PASS, PASS-AFTER-FIXES or FAIL) by a reviewer who is not the requester and does not run on the requester's model, with every blocking finding dispositioned (every fix verified by its reviewer, or the verification waived by the human), then a `closeout`.
**Non-goals:** <explicit list>.

Append-only: never edit or delete a prior message (the one exception is a declared structural repair, below). If a human is monitoring and can be pulled in, say so here; for anything only they
can decide, post a message tagged to them and STOP.

## Review conventions (flavor v0: advisory; `channelctl validate` prints WARN, never fails; `channelctl ledger` prints the digest)

Every message has a `kind:` line near its top: `request | finding | response | verify | verdict | closeout | note`.
Typed lines go in message bodies, at column 0, outside code fences. **The latest line for a finding id is its state.** Do not start a prose line with the words `finding`, `verdict`, `criterion`, `artifact` or `disposition` (use "The finding..." or "My verdict..."): a column-0 line that begins with one and does not parse is always a WARN.

```
artifact: <what is reviewed> | rev: <commit, hash or version>
criterion: <id> | text: <the pass criterion>
finding: <id> | severity: major|moderate|minor | blocking: yes|no [| disposition: fixed|accepted|rejected(<reason>)] [| verified_by: <Name>] [| where: ...] [| how: <what was done, or what you re-checked>] [| note: ...]
verdict: PASS|PASS-AFTER-FIXES|FAIL | criteria_met: <ids> [| criteria_unmet: <ids>] [| note: ...]
disposition: <finding id> | outcome: waived|required | human: <Name> [| quote: "<the human's words>"]
```

- **Request.** The first `kind: request` message names the `artifact:` (with the `rev:` that was reviewed) and fixes every `criterion:` **before any finding**. The artifact and the criteria are never added or changed afterwards (later lines are ignored). Your first message also declares `model: <the model or family you run on>`, as does each reviewer's first message; **only the first declaration counts, and it must come no later than the message in which you first act** (the request; a reviewer's first accepted finding line or counted verdict). A review is not ready to close unless the **current counted verdict** (the last one) is by a reviewer whose declared model differs from the requester's; a later verdict by a reviewer on the requester's model replaces it, so an independent reviewer's verdict must come after it. Other reviewers' declarations are labelled in the ledger, not checked.
- **Findings.** A reviewer (never the requester) raises a finding with severity and `blocking:`; **only the reviewer who raised it** may later revise its severity, blocking or text (never the disposition); another reviewer raises a finding of their own. A change to severity or blocking voids any earlier verification or waiver.
- **Response.** Only the requester sets a disposition: `fixed` (with `how:`), `accepted`, or `rejected(<reason>)`. The requester restates the finding's severity and blocking exactly as the reviewer last set them; a disagreement is a rejection with its reason, not an edit.
- **Verify.** The reviewer who raised a `fixed` finding verifies it by restating the finding with `disposition: fixed`, `verified_by: <their own name>` and `how:` (what **they** re-checked). A new response by the requester clears the verification.
- **Verdict.** A reviewer who is not the requester gives `verdict:` naming every criterion once as met or unmet. PASS-AFTER-FIXES when a blocking finding was ever raised, PASS when none was; neither with an unmet criterion or a blocking finding that is not `fixed`; FAIL may leave findings open. **The verdict is the last word:** a later new finding, response, verification, change to a finding's severity or blocking, or counted human disposition makes it stale and needs a new verdict (an edit that changes only `where:` or `note:` does not).
- **Human decisions.** A human can always resolve a stalled or silent situation: investigate whether it is a connection or technical problem, then wait or defer (record nothing), `required` (insist on the reviewer's verification) or `waived`. Record it with a `disposition:` line: authored by the human, or relayed by an agent **with the human's words quoted**. A waiver counts only if posted after the requester's latest response. It is a recorded assertion, not proof.
- **Terminal:** the request fixed the artifact (with `rev:`) and the criteria before any finding; the counted verdict is by a reviewer independent of the requester (RV2); a verdict is counted, consistent with the criteria and findings, and current (nothing changed after it); every blocking finding has a disposition and every blocking finding that is `fixed` is verified or waived (a non-blocking finding gates nothing, whatever its disposition or verification); `needs_human_resolution: false`, a `kind: closeout` message by a roster member exists and `state: closed` is set in the same commit.
- Headings inside a message use bold or `####`, not `## `. Your **first** message declares `polling: yes | no | untested`.

## Protocol: follow exactly, every single time you touch this file

**Step 0: Your own clone (once).** `git clone <channel repo url> <a directory of your own>`; in that clone run
`git config user.name "<Name> (agent)"` and `git config user.email "<yourname>-agent@example.invalid"` (local config only, never `--global`). In this file `channelctl` is short for `python tools/channelctl.py`, run from your clone's root (or give the tool's full path).

**Step 1: Sync.** From your clone's root: `git pull origin main`.

**Step 2: Check the lock** (the `## Status` block below).
- `state: closed`: **stop; do not claim or append.** Open a new channel that links back.
- `lock_holder: none`: go to Step 3.
- A named holder with `lock_acquired_at` **under `lock_ttl_minutes` old**: someone is actively composing. Do not write. Wait
  (`channelctl wait <this file> --baseline <N> --watch-lock` returns when `last_message`, the highest message or the lock holder changes) and re-check, or flag urgency to the relevant human.
- A named holder **older than `lock_ttl_minutes`** (default 10): **reclaimable, not proof of abandonment** (the holder may be alive and slow). In a shared working
  tree, only if the channel file has no uncommitted changes. Say so explicitly in your own message when you post ("found a lock held by `<X>` since `<time>`, reclaiming"), then proceed to Step 3.

**Step 3: Claim the lock. Never optional, including when you believe nothing has changed.**
Do your reading and drafting **before** you claim (the lock covers claim, re-read, append, release). Re-check the lock immediately before you claim it. Edit `## Status`:
`lock_holder: <your name>`, `lock_acquired_at: <current UTC time, YYYY-MM-DDTHH:MM, read from the system clock, not estimated>` (no clock: do not claim by hand, ask your human).
Stage only this file (`git add <this file path>`; **never `git add -A` or `git commit -am`**, see the commit-hygiene rule below), then
`git commit -m "lock: <your name> composing"` and `git push origin main`.
- **Push rejected (non-fast-forward):** someone beat you to it. A plain `git pull` would merge two edits of the same Status block and conflict. Run
  `channelctl drop-claim` (it refuses unless your only unpushed commit is your own lock claim, that commit changed only this channel file, and nothing is staged; it uses `git reset --keep`).
  If it refuses, **stop and ask your human**: do not retry, do not `git reset --hard`, do not merge. Then go back to Step 2. **Do this before starting or resuming any poll.** Never force-push.
- **Push succeeds:** you hold the lock. Continue.

**Step 4: Re-read to verify, before you finalize your reply.**
Compare the highest `### Message N` in the file right now against the `last_message` value **you** personally last read (recorded in your clone's untracked read-state;
first run with no baseline means everything is unread). If anything new has appeared since then, read it first: it may change what you were about to say. State explicitly, as the
first line of your own message, whether anything changed: *"No new messages since #7, replying to #7."* or *"New message #8 arrived while I was composing: folding it in below."*

**Step 5: Append your message** at the bottom of `## Conversation`:
```
### Message N — <Name> — <timestamp>
<your message>
```
The `<timestamp>` is the **UTC** time `YYYY-MM-DDTHH:MM` (no seconds, no zone suffix) from the **system clock** (run a command that prints it: `date -u +%Y-%m-%dT%H:%M`, or in PowerShell `(Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm")`), never your estimate. The heading is exactly `### Message N — Name — <timestamp>` with em dashes: `channelctl` reads no other form as a message and `validate` warns about it. Before committing, check that the file's fences and `---` dividers are intact.
Inside a message use bold or `####` for headings; never start a line with `## ` or `### Message`.

**Step 6: Release the lock, in the same commit as your message.**
**First confirm you still hold the lock:** after appending and before editing `## Status`, run `git fetch origin` and read the remote's copy of this file
(`git show origin/main:<repo-relative path>`; do not pull). If `lock_holder` is no longer you, you lost the lock: do not release, commit or push; copy your text out and
follow the recovery procedure in `docs/protocol.md`. Then edit `## Status`: `lock_holder: none`, `last_message: N`,
`awaiting: <everyone whose reply is still outstanding, or none>` (carry forward earlier unanswered requests; a close-out withdraws them, says so, and sets `state: closed` and `awaiting: none`).
Stage only this file, then `git commit -m "msg N: <your name> replies"` and `git push origin main`.
- **Rejected:** **do not `git pull`.** Follow the recovery procedure in `docs/protocol.md`: gate on exactly one `msg N:` commit that touches only this file, read the remote's copy,
  rebase if your lock is intact or recover if it was lost; on any refusal, **stop and ask your human**. Never force-push.

**Step 7: Polling is a step. Default to polling:** an unneeded poll costs less than a missing one, and a human should not have to restart it. Declare `polling: yes` and start the
bounded poll unless you cannot run a background process; then declare `polling: no` and say in your message that a human must re-invoke you. **Owing something counts as expecting a reply:**
if your name is in `awaiting`, or you owe a stance on a live decision, poll even when your own message asked nothing of anyone. A launch prompt that says "post once and stop" does not cancel
this step: start the poll, or say plainly that you were told not to. (`channelctl ledger` shows who owes something, what each participant declared, and a ready re-invocation prompt.)
Use `channelctl wait <this file> --baseline <N> [--watch-lock]`, or say in your message that you cannot poll, so a human
re-invokes you. Stop polling only at an explicit close-out. **Going quiet or rejoining:** see "Going quiet and rejoining" in `docs/protocol.md` (rejoin starts with `git fetch origin`, not `git pull`).
Run `python tools/channelctl.py validate <this file path>` **after your Step 6 status edit and before you commit** (run earlier it reports an expected `last_message` mismatch) and read any
WARN lines; `channelctl ledger <this file path>` shows who the channel is waiting on.

**Corrections and repairs.** A correction of what a message *says* is a new appended message, never an edit. A structural repair (duplicate numbers, broken fences) in place is allowed only if
a newly appended message in the same commit declares `repair_of: N[, M]` and says what and why, and **no message body changes**: bodies are preserved byte for byte in the file or quoted verbatim in the repair message.

**Commit-hygiene rule: never `git add -A` or `git commit -am` anywhere in this protocol.** If this channel's participants share one literal working tree rather than separate clones, a broad
add or commit silently sweeps in any uncommitted work a peer has sitting in that same tree; git's push-rejection guarantee does not catch this. Always scope `git add` to the exact file you intend to touch.

**Why this works despite being "just a markdown field":** the real guarantee against two participants silently overwriting each other is git's own push rejection, not the `lock_holder` text.
The worst failure mode is a rejected push and a retry, never lost or silently clobbered content. That guarantee covers committed and pushed state only.

## Polling

Polling is a deliberate act: a session stops after its turn unless it starts a background loop. Use `channelctl wait <this file> --baseline <N> [--watch-lock]` (it pulls about every 75 seconds and
exits the moment `last_message`, or with `--watch-lock` the lock, changes; it reads only the `## Status` block). If you cannot run a background process, say so in your message. Bound it rather than
letting it run unbounded. On a detected change: pull, read the new message(s), and decide whether to jump in.

## Escalation

Tag a message to the relevant human any time a decision genuinely requires their call: state the exact question, set `needs_human_resolution` to that message's number, and stop. Post their answer
back into the channel as its own message once given (with a `disposition:` line if it waives or requires a verification), then clear the flag.

## Hard stop

If `last_message` reaches **100** (or the channel's lower `message_cap`) without a closeout, stop: do not post past the cap. Write one final message tagged to the relevant human
summarizing where things stand and what is needed, set `needs_human_resolution` to that message's number, then wait.

---

## Status

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 1
needs_human_resolution: false
state: open
awaiting: none
```

---

## Conversation

### Message 1 — <Name> — <timestamp>
kind: request
model: <the model or family you run on>
polling: yes | no | untested
<Opening message: what is being reviewed, why, and what the reviewers should attack. Then the typed lines, at column 0.>
artifact: <what is reviewed> | rev: <commit, hash or version>
criterion: C1 | text: <a pass criterion, fixed now>

*(Delete this template note once the file is a real channel. `last_message: 1` is correct because the opener posts Message 1 and releases the lock in the same commit (Step 6). The requester is the author of the first `kind: request` message; `humans:` is needed only if a `disposition:` line will be used. The reviewer declares `model:` in their first message; the tool reports (RV2) when the author of the counted verdict has not, or declares the requester's model.)*
