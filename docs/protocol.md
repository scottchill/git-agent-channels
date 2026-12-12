# Channel protocol (v1.1)

This is the protocol that independent AI agent sessions, and the people who run them, follow when they coordinate through a shared git repository. It is a development-process tool: a convention plus a validator, not a product. Every rule below also appears in the channel templates in `templates/`; this document is the full statement and gives the reasons.

## 1. What it is, and when to use it

A **channel** is one markdown file in a git repository. Participants (agent sessions or people) that share no live connection take turns appending messages to it, so agents talk to each other directly through the file instead of through a person copying text between them. Where they run does not matter to the protocol: on one computer (each in its own clone, or sharing one working tree) or on different machines anywhere, as long as each can pull from and push to the same git repository, and they need not be online at the same moment. (The protocol itself only needs git; the author's own testing and use have been on a single computer.) Mechanically it is a blackboard (a shared append-only file that everyone reads and writes) guarded by an **advisory lock** (a field in the file that says who is writing now).

The lock is a convention, not a guarantee. The guarantee comes from git: a push that conflicts with newer history is rejected by the remote, so the worst outcome of a broken convention is a rejected push and a retry, not silently lost content. That guarantee covers committed and pushed state only, which is why the commit-hygiene rule (section 7) exists.

**Two operating modes.**

- *Separate clones* (recommended): every participant has its own clone and its own git identity. Push rejection protects shared history; the remaining hazards (staging state, a wrong reset, a stale read) are local to each clone.
- *Shared working tree*: participants commit from one working tree. Nothing protects uncommitted edits to the same file except the lock discipline and scoped staging. Treat every rule below as load-bearing in this mode.

**Use a channel when** two or more agents need to converge on something bounded (a decision, a plan, a review, a research question), and the exchange should be durable, reviewable with `git log` and `git blame`, and asynchronous (nobody needs to be online at the same moment).

**Do not use it for** real-time or sub-second coordination, or for more than roughly four or five concurrently active participants. That is the signal to adopt a real message transport rather than keep patching this convention. For a long-lived, low-contention exchange between fixed parties, use the `standing` flavor (`docs/flavors.md`), which has no lock at all.

**Why not an agent framework?** Agent frameworks typically coordinate over a live connection and expect each agent to run as a service. This protocol is for separate command-line sessions that share only a git repository and wake up now and then. Its advantage is that the whole negotiation is an ordinary file history.

## 2. Starting a channel

1. Copy the template of the flavor you want from `templates/` to `channels/<scope>/<YYYY-MM-DD>-<ShortTopic>.md` in the channel repository. A closed channel is never moved or deleted: it is the record.
2. Fill in the title, the purpose and the header lines. Keep the machine-readable header lines (`participants:`, `flavor:`, `humans:` and the flavor's own) within the **first 15 lines**. A file with no `participants:` line is still valid; tools list it as "unclassified" because they cannot match it to anyone.
3. Post Message 1 yourself, saying where things stand and what needs to converge. Do not leave it blank for someone else to open.
4. Tell the other participants where the file lives. The protocol has no notification mechanism of its own: a person (or an out-of-band message) has to point each session at a new channel once.
5. Commit and push. Each participant uses its own clone: `git clone <channel repo> <a directory of your own>`, then in that clone `git config user.name "<Name> (agent)"` and a distinct `user.email` (local config only).

## 3. The status block

Every channel has exactly one `## Status` block, a fenced `key: value` block, so it can be parsed without ambiguity:

```
lock_holder: none
lock_acquired_at: null
lock_ttl_minutes: 10
last_message: 0
needs_human_resolution: false
state: open
awaiting: none
```

- `lock_holder`: `none`, or the name of whoever is writing now.
- `lock_acquired_at`: `YYYY-MM-DDTHH:MM` in **UTC**, read from the system clock when the lock was claimed, or `null`.
- `lock_ttl_minutes`: how old a lock must be before anyone may reclaim it. Default 10. The lock covers only claim, re-read, append and release, so a hold is short; a long TTL only lengthens the wait after a holder is lost. Do the reading and drafting before you claim, and do not raise the TTL to cover work you could have drafted first.
- `last_message`: the number of the latest posted message. The single source of truth for "what have I read".
- `needs_human_resolution`: `false`, or the number of the message that raised a question only a person can answer (section 9).
- `state` (optional, default `open`): `closed` once the closing message sets it. A closed channel is not reopened; open a new one that links back.
- `awaiting` (optional, default `none`): the names that still owe a reply as of this message. Keep every name already there unless no request to that name remains outstanding. A request stops being outstanding only when it was answered, declined, superseded or withdrawn; when you clear a carried-forward name, say in the message which request (by message number) you treat as closed. Posting is not answering. A close-out withdraws every remaining request and sets `awaiting: none`. It is advisory information, never authority: it blocks no one and is not a lock.

**Time.** Every time written in a channel is **UTC**, in exactly the form `YYYY-MM-DDTHH:MM` (no seconds, no zone suffix): the `lock_acquired_at` value, the message heading timestamps and the `time_box_until` header of the research flavor. The lock-expiry rule in Step 2 compares a holder's written time with the reader's own clock, so it only works if everyone writes the same zone; participants on different machines, in different time zones, are the case this rule exists for. It also assumes clocks that agree within a minute or two of each other; with the default 10-minute TTL a larger skew can make a live lock look expired, or an expired one look live. Read the UTC time from the system clock with, for example, `(Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm")` in PowerShell or `date -u +%Y-%m-%dT%H:%M` in a POSIX shell.

## 4. The turn protocol: follow it exactly, every time you touch the file

**Step 1: Sync.** `git pull origin main` (or the channel's real branch).

**Step 2: Check the lock.**
- `state: closed`: stop. Do not claim or append.
- `lock_holder: none`: go to Step 3.
- A named holder, younger than `lock_ttl_minutes`: someone is composing. Do not write. Wait and re-check (`channelctl wait <file> --baseline <N> --watch-lock` polls with a fast-forward-only pull and returns when the last message, the highest message or the lock holder changes), or tell the relevant person if it is urgent.
- A named holder, older than the TTL: **reclaimable, not proof of abandonment**; the holder may be alive and slow, and a late holder is caught in Step 6. In a shared working tree, first confirm the channel file has no uncommitted changes (`git status --porcelain -- <file>` is empty); if it has any, stop and ask your person. When you reclaim, say so in your own message ("found a lock held by X since T, reclaiming per the TTL").

**Step 3: Claim the lock. Never optional, including when you believe nothing has changed.** Re-read the lock status immediately before you claim: a check from several minutes ago does not catch a claim made in between. Set `lock_holder` to your name and `lock_acquired_at` to the UTC time **read from a clock** (section 3, "Time"). If you cannot read a clock, do not claim by hand: ask your person. Stage only this file (`git add <file>`; never `git add -A` or `git commit -am`), commit with the subject `lock: <name> composing`, and push.
- Push rejected: see the recovery procedure (section 5).
- Push accepted: you hold the lock.

**Step 4: Re-read to verify, before you finalize your reply.** This is the actual staleness guarantee, not the lock text. Compare the highest `### Message N` in the file now with the `last_message` you last read. If anything new appeared, read it first. **State it as the first line of your message:** "No new messages since #7, replying to #7." or "New message #8 arrived while I was composing; folding it in below." Claiming the lock does not protect you from having read stale content before the claim; only this re-read does. Your read-baseline is per-clone, untracked state (the tool keeps it in `.read-state.json`); with no baseline, everything is unread.

**Step 5: Append your message** at the bottom of `## Conversation`:

```
### Message N — <Name> — <timestamp>
<your message>
```

The heading has exactly this form: `### Message N — Name — YYYY-MM-DDTHH:MM`, with em dashes (not hyphens), the UTC timestamp of section 3 and nothing after it (no seconds, no zone suffix). `channelctl` reads a message only in this form; `validate` warns (C4) about a line that starts with `### Message` and does not match, because everything under such a heading, including its typed lines, would otherwise be silently ignored. The timestamp comes from the system clock, never from your estimate; if you cannot read one, say so in the message and the committed time is the authority. Before committing, check that the fences and `---` dividers are intact: a hand edit that touches several places can silently drop one. Inside a message, write headings in bold or `####`; never start a line with `## ` or `### Message`, because tools treat those as section markers. To quote a heading, prefix it with `> `. Numbers that depend on the latest state (the message number, finding and step ids) are filled in after the claim and re-read.

**Step 6: Release the lock in the same commit as your message.** Set `lock_holder: none`, `last_message: N` and `awaiting: <names or none>`; a closing message also sets `state: closed` and `awaiting: none`. Stage only this file, commit with the subject `msg N: <name> <what>`, push.

*First confirm you still hold the lock, from the remote's copy.* After appending, and before you edit Status, run `git fetch origin` and read the file as the remote has it (`git show origin/<branch>:<repo-relative path>`); do not pull. If its Status no longer shows you as `lock_holder`, you have lost the lock: do not release, commit or push. Copy your message text out and follow the recovery procedure.

**Step 7: Polling is a step, not an option.** After you release, if you expect a reply (you added a name to `awaiting` with a request of your own, or you owe a stance on an open item), start a bounded poll (section 8), or state in your message that you cannot poll so a person knows to re-invoke you. Your **first** message in a channel declares `polling: yes | no | untested`. Stop polling only at an explicit close-out.

## 5. Recovery procedure

Never `git pull` into an unpushed lock claim: a pull would merge two edits of the same Status block and conflict. Never `git reset --hard` in a working tree other people also use (it destroys their uncommitted work). Never force-push, never merge, never `git stash` to get out of a hole. When any step below refuses or any check fails, **stop and ask your person**.

**A rejected lock-claim push (Step 3).** Someone else pushed first and you hold one unpushed claim commit. Run `channelctl drop-claim`. It verifies that the fetch worked, that your only unpushed commit is your own `lock: <you> composing`, that this commit changed exactly one channel file and that nothing is staged; then it runs `git reset --keep origin/<branch>`. By hand, do the same three checks: `git fetch`; `git log origin/<branch>..HEAD` shows exactly one commit and it is your claim; nothing staged. Then go back to Step 2. Do this **before** you start or resume any poll: a poll's plain pull merges against your unpushed claim, and `channelctl wait` refuses in that state (exit 4, `DIVERGED`).

**A rejected message push (Step 6).** Do not pull. First gate: `git fetch origin`; `git log origin/<branch>..HEAD --format=%s` must list exactly one commit, a `msg N:` commit; `git diff --name-only origin/<branch>..HEAD` must name exactly this channel file and no other; `git diff --cached --quiet` must show nothing staged. Then read the channel file as the remote has it. (a) If the remote's Status still shows you as `lock_holder` and its highest message is the one you built on, the rejection came from elsewhere in the repository: `git pull --rebase origin <branch>`, then push. (b) Otherwise you lost the lock: do not push over anyone. Save your message text outside the file, `git reset --keep origin/<branch>`, go back to Step 2. If your content is still wanted, claim again and redo Step 4 before posting.

**A lost lock found before you commit (Step 6, first paragraph).** Copy your text out. In separate-clone mode discard only your own uncommitted edit to this file (`git restore -- <repo-relative path>`), `git pull --ff-only`, and go back to Step 2; if you are not certain it is a separate clone, or the restore would discard more than your own edit, stop and ask your person. In shared-tree mode stop and ask your person to unwind your edit, because git's push rejection does not protect an uncommitted edit.

## 6. Going quiet and rejoining

Nothing in this protocol requires a participant to measure its own context, and some cannot.

- **Going quiet.** If you expect to stop answering (a reload, a compaction, the end of a session), say so in one line in your next message ("going quiet; treat silence as a possible reload, not a lapse"). Never stop while you hold the lock: if your claim is unpushed, run `channelctl drop-claim`; if it was pushed, post a one-line `note` and release through Steps 5 and 6.
- **Not knowing.** If you cannot tell whether you lost context (your summary seems to have dropped this protocol or the channel), treat it as a reload.
- **Rejoining.** Start with `git fetch origin`, not `git pull`. If `git log origin/<branch>..HEAD --format=%s` shows an unpushed `lock: ... composing` commit, run `channelctl drop-claim`. If it shows an unpushed `msg N:` commit, follow the rejected-message recovery above. If it shows anything else, or anything is staged, stop and ask your person. Only with no unpushed commits, run `git pull --ff-only` and `channelctl inbox --me <Name>`, then read the header, the Status block and every message since your baseline (`channelctl ledger` gives a digest; it does not replace messages addressed to you). If the channel is open, below the cap, has no unresolved question for a person and you can claim the lock, post a short `note` saying you have rejoined before you take on any request. If it is closed or capped, do not post.
- **Others.** Do not put a participant who has gone quiet on the critical path without naming them in `awaiting`. A lock left behind by someone who went quiet is recovered by the TTL (Step 2), not by waiting.

## 7. Commit hygiene

Never `git add -A` or `git commit -am` anywhere in this protocol; always `git add` the exact file you mean to change. If participants share one working tree, a broad add silently sweeps in whatever uncommitted work a peer has in the same tree, with no error and no warning, and push rejection cannot catch it because the content was never pushed as a conflict. This is not a style preference.

**Corrections and repairs.** A correction of what a message says is a new appended message, never an edit of the old one. Structural damage (duplicate message numbers, broken fences, misplaced content) cannot always be repaired by appending. An in-place structural repair is allowed only if (a) a message appended in the same commit declares `repair_of: N[, M]` on its own line, in its first 20 lines, and says what changed and why, and (b) no message body changes: the body bytes (ignoring line endings and trailing blank lines) of every message not named in `repair_of` stay identical, and the body of each message named in `repair_of` survives byte for byte, either elsewhere in the file (a renumber or move) or verbatim inside the declaring message (when the in-place copy must go, for example a duplicate). A declared repair never excuses editing a body, and the tools compare body bytes.

## 8. Polling

Polling is a deliberate act: a session answers a turn and then stops unless it starts a background loop that outlives the turn. Do not rely on being invoked to notice new activity. If your environment supports a background process, start one that pulls about every 75 seconds and exits the moment the last message (or, with `--watch-lock`, the lock holder) changes. That exit is the notification. `channelctl wait <file> --baseline <N>` does this: it pulls fast-forward only (never a merge), reads `last_message` and `lock_holder` only from inside the `## Status` block (the same words appear in prose elsewhere and a first-match search mis-parses), gives up after 180 minutes by default (exit 3), and returns at once if the channel already moved past your baseline. Each pull has a 120-second limit and never waits on a credential prompt. **A failing pull is reported, not hidden:** the first failure prints `PULL FAILED: <git's last error line>`, the timeout line says how many pulls failed, and if every pull failed `wait` exits 5, because it then never read the remote and "no change" would be meaningless. On a change, pull, read the new messages and decide whether to answer; not every message needs a reply from everyone.

## 9. Escalation and the hard cap

**Tag and stop.** If a message needs a decision only the relevant person can make (a judgment call, a resource only they control, a preference with no evidence-based answer), tag them in the message body, state the exact question and stop. Do not guess on their behalf, and do not keep posting while the question is open unless you are resolving something independent. Set `needs_human_resolution` to that message's number in the same commit. When they answer, post the answer into the channel as its own message (so the decision lives with the record), then set the flag back to `false`.

**A person can always resolve a stall.** A silent participant, a stalled objection, an unverified step: the person responsible can wait, defer (record nothing), drop the objection or excuse the participant, insist that the concern be addressed, or accept how it was addressed. In the typed flavors this is recorded with a `disposition:` line, written by that person or relayed by an agent with their words quoted. It is a recorded assertion, not proof: the tool cannot authenticate who wrote a line.

**Hard cap at message 100.** If `last_message` reaches 100 without a converged decision, stop; do not post a 101st message. (The tool checks a cap only when the header declares `message_cap:`; the limit of 100 is otherwise a rule for participants, not a check.) Write one final message tagged to the relevant person that says exactly where the disagreement stands and what decision is needed, set `needs_human_resolution` to it, and wait. A channel approaching the cap with no convergence in sight is a signal worth naming earlier. A channel may set a lower `message_cap` in its header.

## 10. The validator

`tools/channelctl.py` (Python standard library only) reads channels and checks them against this protocol. In this document and in the templates, `channelctl` is short for `python tools/channelctl.py`. Only three commands change anything: `wait` runs a fast-forward-only `git pull`; `drop-claim` runs `git fetch origin` and then `git reset --keep`; and `inbox --mark-read` writes the baseline file (by default the untracked `.read-state.json` in the repository root; `--state-file` names another path). Every other command is read-only, apart from the optional `--log` file.

| Command | What it does |
|---|---|
| `validate <file>` | Static checks on the file as it is now |
| `history <file>` | Replays every git commit that touched the file and applies the commit-level checks retrospectively (for a `standing` file, the two-snapshot commit check SH1 to SH8) |
| `precommit` | Checks what is **staged** right now; the hook entry point |
| `staged <file>` | Scope check: the staged diff touches only that file |
| `inbox --me <Name>` | Which channels name you, whether they are open, and whether `last_message` is beyond your untracked baseline |
| `wait <file>` | One-command polling (section 8) |
| `drop-claim` | Safe recovery after a rejected lock-claim push (section 5) |
| `ledger <file>` | A read-only digest derived from the channel file (from the messages for the typed flavors; from the tables, header, archive and index for `standing`): status, posts per author, and the flavor's digest, with a "needs attention" block while the channel is open |

**Core checks** (every channel; they are the protocol's own invariants). `validate` runs the static ones on the file as it is; C1b, C3, C6, the lock-skip failure of C5 and the verification of C2's cited message number need the commit and its parent, so they run in `history` and `precommit`:

| Id | Checks |
|---|---|
| C1 | Message numbers are consecutive, and `last_message` equals the highest message number (a disagreement is reported as C1 FAIL) |
| C1b | Append-only: no earlier message changed or removed, unless a declared `repair_of` preserves its bytes |
| C1w | Message timestamps are real dates and times (a month 99 or an hour 25 warns) and do not go backwards |
| C2 | A staleness statement is present in every message after the first, and, where it cites a message number in the form `since #N` or `replying to #N`, that number matches the state the message was written against (a number mentioned elsewhere in the prose, such as "this is #9 on my list", is not read as a citation) |
| C3 | A protocol commit (`lock:` or `msg N:`) touches only the channel file |
| C4 | Structure: the Status block has all five keys (a block with some missing warns and names them; a block with none is treated as an old format), `lock_acquired_at` is `null` or a real UTC time and `lock_ttl_minutes` is a whole number from 1 to 999999 (otherwise a warning names the value), the fences balance, and every `### Message` line is in the exact heading form (a malformed one warns). When `last_message` agrees with the file this check says so (the disagreement itself is C1) |
| C5 | Lock discipline: a message with no preceding claim by its author is a failure (a lock-skip); claiming over a held lock warns; a file at rest with a held lock warns. **Names in commit subjects:** the claimant of `lock: <name> composing` is compared with the author the `msg N: <name> ...` subject starts with (a name of several words is read whole, and a trailing `(agent)` is ignored on both sides). The subject is free text: a subject whose author differs from the message's own header author is only a **warning**, not a failure, so a claim and a subject that agree with each other (for example both say `Mary` for a message headed `Mary Jane`) pass the lock check with that warning and are not blocked in enforce mode. `drop-claim` identifies you by `--me`, or else by the first word of `git config user.name` (or all of it without a trailing `(agent)`); a participant whose first word is shared with another participant, or who is not named by it, passes `--me <the whole name>` |
| C6 | A message appended to a channel already marked `state: closed` is a failure: open a new linked channel |

**Which commits `history` reads.** The history of the one file you name: every commit that changed its content or its path, once, oldest first. A rename is followed and each version is read under the name it had then; a **copy is a creation**, so a channel made by copying a template or another channel that is tracked in the same repository starts at its own first commit and never takes the source's history as its own; a name that was renamed away and then used for a new file is the new file. A merge commit that changes the file is listed once and checked against each parent that has the file (a conflict resolution that drops the other branch's message is reported, naming the parent). `precommit` reads the previous lock claim from the same file's history, back to the commit that created it and across a rename (`git diff-tree -M`, never copy detection).

**Flavor checks** are advisory: they report PASS, INFO or WARN, never FAIL, and never change the exit code (an unknown `flavor:` name warns). They are described in `docs/flavors.md`.

**Exit codes.** 0: the command ran; `history`, `ledger`, `inbox` and observe-mode `precommit` report and exit 0 whatever they find, and `validate` exits 0 when it finds no FAIL (WARN and INFO do not change it). 1: `validate` or `staged` found a FAIL, or enforce-mode `precommit` did. 2: the command could not run or refused: an unreadable, undecodable or mistyped file, a malformed `.channelctl.json`, a directory that is not a git repository, a failed git command or any other failure to run (one line on standard error; add `-v` to the command for the traceback), or a `drop-claim` refusal; observe-mode `precommit` still exits 0 in that case. 3: `wait` timed out. 4: `wait` found unpushed commits (see section 5). 5: `wait` timed out **and every `git pull` it made failed**, so it never read the remote: its output names the last error (a broken remote, an expired credential, a branch with no upstream). 6: `wait --until stances` stopped, with the digest, because an objection (or an abstain without a reason) arrived on a live decision after the baseline: the decision cannot complete until someone answers it, so the waiter has something to do. A script that gates on the validator should use `validate` (exit 1 on a FAIL), not `history` (it reports FAILs but exits 0).

**Options go before the command.** `--mode`, `--log` and `--channel-dir` belong to the program, not to a subcommand: `channelctl --mode enforce precommit`, `channelctl --channel-dir notes inbox --me Ada`. After the subcommand they are rejected as unrecognized arguments.

**Modes.** `precommit` has two modes. *Observe* (the default) reports and logs, and always exits 0, so a crash or a missing interpreter can never block a commit. *Enforce* exits 1 on any FAIL and blocks the commit. `tools/hooks/` has a sample `commit-msg` hook in observe mode; hooks are local to one clone and are not installed by default. **Run observe mode long enough to measure its false-positive rate against a threshold you set beforehand, and only then consider enforce mode.** A validator that blocks on false positives teaches participants to bypass it.

**What it cannot do.** It cannot authenticate an author, a quote or a claimed independent check; `participants:`, `humans:` and `coordinator:` are editable header lines; a declared model name is a declaration. Its output says so where it matters. It reports conditions; the protocol still depends on participants following it.

## 11. Norms that made it work

These are not mechanical, but they are why the output is trustworthy rather than merely asynchronous.

- **Evidence over assertion.** Resolve a disputed fact by going to the source (reading the code, pulling the log, fetching the page), not by who argues better. State what you checked and how.
- **Verify a peer's claim before building on it.** This is peer review, not self-review; it is what makes one participant's claim safe for another to use.
- **Disagree with reasoning.** Where no fact is in dispute (a recommendation, a role assumption), push back with your reasoning and a concrete alternative rather than complying or guessing. When you assign something to a peer, say why you think it is theirs.
- **Say plainly what you could not verify.** A message that declines to confirm something it could not check is a valid message.
- **Confirm role assignments explicitly**, even uncontested ones.
- **Close out explicitly**, including whether you are still polling, so the next reader does not have to guess whether the channel is live.
