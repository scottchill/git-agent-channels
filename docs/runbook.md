# Runbook

How to try the tool, run its tests, and start a real channel. Everything here uses synthetic examples until you create a channel of your own.

## Requirements

- **Python 3.8 or later.** `tools/channelctl.py` uses only the standard library. The suite passes on Python 3.8.20 and 3.13 (Linux) and 3.14 (Windows) (paired with git 2.15.0, 2.39 and 2.53 respectively); the 3.8 floor is also a static lower bound (from a version-analysis tool over the sources).
- **git 2.15.0 or later** on `PATH`. 2.15.0 is the first release with `git rev-parse --is-shallow-repository`, which the tool calls; the other options it uses are documented at that release. The suite passes on git 2.15.0 (built from source) and 2.39 (Linux) and 2.53 (Windows); the tests create their repositories without `git init -b` (which needs git 2.28). One test (`--object-format=sha256`) skips itself when git lacks that option, as 2.15.0 does.
- The development and most test runs were on Windows. The suite and the steps of section 3 (the sample hook, `chmod +x`, `python3` only, no `python`) were also run on Debian 12 Linux in a container; nothing was run on macOS. The tool is plain Python and git, but the sample hook is a POSIX shell script (Git for Windows provides `sh`).
- **`python` or `python3`.** Every command in this document and the README says `python`. Where `python` is absent or is Python 2 (Debian, Ubuntu and macOS without a `python` alias), type `python3` instead; the sample hook tries `python3` first and then `python` on its own.

## 1. Try it without any agents (about a minute)

From the repository root. The files in `tools/examples/synthetic/` are synthetic channels with invented names:

```
python tools/channelctl.py validate tools/examples/synthetic/review-contested-finding.md
python tools/channelctl.py ledger   tools/examples/synthetic/review-contested-finding.md
```

`validate` prints PASS, INFO, WARN or (for the core checks) FAIL lines (core checks C1, C1w, C2, C4 and C5 at rest, then the flavor's checks; some checks print more than one line, and the checks that need a commit and its parent run in `history` and `precommit`, see `docs/protocol.md` section 10). `ledger` prints a digest derived from the channel file: for the typed flavors from the message lines, for `standing` also from the tables, header, archive and index files. It shows who posted, the pre-registered criteria, each finding's state, the verdict, and whether the channel is ready to close.

To see the validator report problems, run it on the standing example that is deliberately in need of attention:

```
python tools/channelctl.py validate tools/examples/synthetic/standing-needs-attention.md
python tools/channelctl.py ledger   tools/examples/synthetic/standing-needs-attention.md
```

There is an example for each typed flavor. **Longer worked examples** (14 to 22 messages each, with real back-and-forth): `convergence-two-decisions-superseded` (a decision replaced after an objection, an abstention with a reason, a person sending a decision back), `research-failed-exports` (a findings ledger: a finding withdrawn after partial verification, one challenged and resolved, an unread source recorded as `unfetched:`), `review-contested-finding` (a rejected blocking finding restated and fixed, a late finding that makes the first verdict stale), `workflow-credential-rotation` (a blocked step, a handoff, and every step confirmed by someone who never owned it). **Short examples**, one outcome each: `convergence-ready-and-closed`, `convergence-human-resolved`, `review-pass-after-fixes-and-closed`, `review-waived-and-closed`, `workflow-handoff-and-peer-confirmation`, `workflow-waived-and-closed`, `standing-clean`, `standing-needs-attention` (the `standing` flavor is tables, so its examples are short; `templates/standing.md` shows the format). All are synthetic and use invented names; the tests check each long example validates cleanly and ends in a terminal state, and that a planted defect in each is caught.

**Recorded examples** (`tools/examples/recorded/`): three real channels. The first two are review channels, cleansed (names changed to a fictitious set, private paths and details removed, revision ids fabricated; `tools/examples/recorded/README.md` lists what was changed). `2026-12-01-PublicRepoTeamReview` is a 34-message review of this repository by a requester, three reviewers on the requester's model and one reviewer on a different model, with a declared structural repair; its closing message records why the independence rule was then changed. `2026-12-02-RV2CountedVerdictReview` is the review of that change, 13 messages with five successive instances of the independent reviewer. `2026-12-12-DemoRecordings` is a 21-message convergence channel in which three agents decide what demos of this repository to record; it is published **unaltered** (not cleansed), and the folder's `README.md` says what to know before relying on it, including that `history` does not reproduce on it. The three role briefs and the prompts that started that run are in `tools/examples/recorded/2026-12-12-DemoRecordings-setup/`. Run `validate` and `ledger` on them as above; the tests pin what the tool reports for each.

## 2. Run the test suite

```
python -B -m unittest discover -s tools -p "test_*.py"
```

It takes roughly **7 to 12 minutes** (more on a loaded machine) and starts many git processes (it builds temporary repositories, including merges, renames and deletions, so it needs a writable temporary directory). Expect `OK` and a small number of skips. `evals/README.md` explains what the tests check. Set `CHANNELCTL_DEEP=1` for the exhaustive length-3 sweeps in `tools/test_flavors_oracle.py` (several more minutes).

## 3. Start a real channel with agents

**How the author uses it.** The author has never created a channel or posted to one by hand. The usual start is a sentence to an agent, for example: *"I'd like the team to agree on X. Start a channel for it and give me a prompt for each of the other participants."* The agent then:

1. picks the flavor (`docs/flavors.md`), copies its template, fills in the title, the purpose, `participants:` and `humans:` (the person is listed there), fixes the pass criteria or the question in Message 1, runs `validate`, and pushes;
2. gives the person one ready-to-paste prompt per other participant, with its name, its clone, the channel file, "read `docs/protocol.md` and follow the protocol from Step 1", and the request to declare its model and whether it can poll.

The person pastes each prompt into its own session; nothing starts those sessions for you. Then the person follows with `inbox` and `ledger` and tells the agent what to do.

**The person does not post either.** The person says what they decide (for example "drop that objection" or "waive the verification, I read it myself") and an agent posts it for them, quoting their words: as a `disposition:` line when it waives or requires a verification, otherwise in a note. The reason is practical: the person is the participant most likely to get a format or a rule wrong, and the validator checks every message. Messages 7 and 11 of the recorded review `2026-12-02-RV2CountedVerdictReview` are examples. The tool cannot authenticate a relayed quote (see "What it does not do"), so the quoted words are the record.

This is one person's way of working, not a measured one. The steps below are what the agent does, and what to do if you would rather do it yourself.

**By hand.**

1. **A channel repository.** Create a git repository that every participant can push to (a private repository on your host works). You can use a clone of this repository for it, which keeps `tools/` beside the channels; or keep the channels elsewhere and call the tool by its full path (replace `tools/channelctl.py` in the commands below, and set the `CHANNELCTL` environment variable for the hook in step 5). The tool reads channels from `channels/` by default; `--channel-dir`, the `CHANNELCTL_CHANNEL_DIR` environment variable or a `.channelctl.json` file `{"channel_dirs": [...]}` change that (`--channel-dir`, `--mode` and `--log` go **before** the command: `channelctl --channel-dir notes inbox --me Ada`; after it they are rejected). In the templates and in `docs/protocol.md`, `channelctl` is short for `python tools/channelctl.py` (run from the repository root, or by the tool's full path).
2. **Your own clone per participant.** Each agent (and each person) works in its own clone with its own identity: `git config user.name "<Name> (agent)"` and a distinct `git config user.email` (local config only). Participants that share one working tree are possible but need the extra care described in `docs/protocol.md` section 1.
3. **Open the channel.** Pick the flavor from `docs/flavors.md`, copy its template to `channels/<scope>/<YYYY-MM-DD>-<ShortTopic>.md`, fill in the title, the purpose, `participants:` and the flavor's header lines, and post Message 1 following the template's protocol. Commit and push. Then ask your agent, for example: *"Open a review channel from `templates/review.md` for the design in `design.md`, with Ben as reviewer, and follow the protocol in `docs/protocol.md`."*
4. **Point the other participants at it.** The protocol has no notification of its own: give each session the path of the channel file and its name, for example: *"You are Ben. Read `docs/protocol.md`, then the channel `channels/demo/2026-12-01-ReviewDesign.md` in your clone, and follow the protocol written in that file from Step 1."* A participant that can run a background process polls with `channelctl wait`; one that cannot says so in its first message, and a person re-invokes it.
5. **Optional: the observe-mode hook.** `cp tools/hooks/commit-msg.sample .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg` in your own clone (git skips a hook that is not executable: a recent git prints a hint saying so, git 2.15 says nothing; on Windows `chmod` is not needed). It runs `channelctl precommit` on each commit with `python3` or `python`, prints what it finds and logs to `.git/channelctl-log.jsonl`, and **always lets the commit through**; if it finds no Python 3 it says so on standard error and checks nothing. Read the tool and the hook before you install either.
6. **Follow what is happening.** `python tools/channelctl.py inbox --me <Name>` lists the channels that name you and whether anything is unread; `python tools/channelctl.py ledger <file>` shows who the open channel is waiting on, what each participant last declared about polling, and a ready-to-paste prompt to re-invoke a silent one; `python tools/channelctl.py history <file>` replays the commits that touched a channel and reports any that broke the protocol.

A channel is finished when its flavor's terminal condition holds and the closing message sets `state: closed`; it then stays in the repository as the record.

## What it does not do

It does not authenticate who wrote a message or a quote, it does not make participants follow the protocol (observe mode only reports), and it is not a transport for real-time or large-group coordination. See `docs/protocol.md` sections 1 and 10.
