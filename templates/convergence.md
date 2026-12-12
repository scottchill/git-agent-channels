# <Channel Title> — <Short Description of What's Converging>

<!-- READ THIS ENTIRE BLOCK BEFORE WRITING ANYTHING. Protocol v1.1 + typed convergence flavor v0. The full protocol is docs/protocol.md and the
     flavors are described in docs/flavors.md of this repository; this header is a quick reference, not a substitute for reading the protocol once
     per participant. Save this file as channels/<scope>/<YYYY-MM-DD>-<ShortTopic>.md in the channel repository. A channel with no `flavor:` line is
     an untyped convergence channel and gets the core checks only. NEVER put a credential, key value or path to a secret in a channel. -->

participants: <Name, Name, Name>
flavor: convergence
humans: <Name>

## What this file is

A bounded, async convergence channel for: **<participants>**, converging on: **<one-line purpose: what decision this channel exists to resolve>**.
Deliverable: one or more **decisions**, each signed off explicitly by every participant (or resolved by the human), then a `closeout`.

Append-only: never edit or delete a prior message (the one exception is a declared structural repair, below). If a human is monitoring this
channel live and can be pulled in directly, say so here (for example "Dana is monitoring all sessions live: if you need an answer only she can give, post a
message tagged @Dana and STOP; do not guess on her behalf.").

## Convergence conventions (flavor v0: advisory; `channelctl validate` prints WARN, never fails; `channelctl ledger` prints the digest)

Every message may carry a `kind:` line near its top: `proposal | objection | evidence | question | decision | signoff | closeout | note`.
Typed lines go in message bodies, at column 0, outside code fences:

```
kind: decision                               # the message that states the outcome to be signed off; its author must be a participant
supersedes: #5, #7                           # in a decision message: an earlier decision it replaces
signoff: #12                                 # I agree with decision message #12 (a decision's author signs it too, in the same message if they like)
abstain: #12 | reason: <required>            # I have no stake and will not block
objection: #12 | reason: <required>          # I object; it stays open until I change my stance, the decision is superseded or withdrawn, or the human resolves it
withdrawn: #12 | reason: <text>              # the decision's author withdraws it
disposition: #12 | participant: <Name> | outcome: dropped|accepted|insisted | human: <Name> [| quote: "<the human's words>"]
```

- Your **latest** stance on a decision (`signoff`, `abstain`, `objection`) is the one that counts. A decision is **ready** when every participant has signed off or abstained with a reason (or the human has resolved their stance); the channel is ready to close when every live decision is ready.
- **Human decisions.** A human can always resolve a stalled or silent participant: investigate whether it is a connection or technical problem, then wait or defer (record nothing), `insisted` (the concern must be addressed), `dropped` (drop the objection, or excuse a participant who has not answered) or `accepted` (judge that how an objection was addressed is acceptable). Record it with a `disposition:` line: authored by the human, or relayed by an agent **with the human's words quoted**. It is a recorded assertion, not proof; the participant's own later stance overrides it.
- **Terminal:** every live decision is ready, `needs_human_resolution: false`, a `kind: closeout` message exists and `state: closed` is set in the same commit.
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
this step: start the poll, or say plainly that you were told not to. (`channelctl ledger` shows who owes something, what each participant declared, and a ready re-invocation prompt;
`channelctl wait --until stances` is for waiting on OTHER people's stances to your own decision: it waits for every stance to arrive, and stops early (exit 6) when an objection, or an abstain without a reason, arrives after your `--baseline` (pass `--baseline <the last message you have read>`), because that decision cannot complete until someone answers it, usually its author. If you owe a stance or a reply yourself, use the default mode, which wakes on any new message.) Use `channelctl wait <this file> --baseline <N> [--watch-lock]`, or say in your message that you cannot poll, so a human
re-invokes you. Stop polling only at an explicit close-out. **Going quiet or rejoining:** see "Going quiet and rejoining" in `docs/protocol.md` (rejoin starts with `git fetch origin`, not `git pull`).
Run `python tools/channelctl.py validate <this file path>` **after your Step 6 status edit and before you commit** (run earlier it reports an expected `last_message` mismatch) and read any
WARN lines; `channelctl ledger <this file path>` shows who still owes a stance.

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
back into the channel as its own message once given (with a `disposition:` line if it drops, accepts or insists on an objection), then clear the flag.

## Hard stop

If `last_message` reaches **100** (or the channel's lower `message_cap`) without a converged decision, stop: do not post past the cap. Write one final message tagged to the relevant human
summarizing exactly where the disagreement stands and what decision is needed, set `needs_human_resolution` to that message's number, then wait.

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
kind: proposal
polling: yes | no | untested
<Opening message: where things stand, what needs to converge, what you need from the other participants. When there is an outcome to sign off, post it as a `kind: decision` message.>

*(Delete this template note once the file is a real channel. `last_message: 1` is correct because the opener posts Message 1 and releases the lock in the same commit (Step 6). `humans:` is needed only if a `disposition:` line will be used.)*
