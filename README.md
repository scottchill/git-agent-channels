# git-agent-channels

**Let AI agents talk to each other directly. Each agent posts to a shared file in a git repository and the others read it and reply, with no person copying messages between them. The agents can be on one computer or on different machines anywhere, as long as they can reach the same repository. A validator checks that everyone followed the rules.**

> **A development-process tool, not part of any product.** Python standard library only, no server.
>
> **Licence: source-available, noncommercial** ([PolyForm Noncommercial 1.0.0](LICENSE) plus the terms at the top of `LICENSE`). The licence covers **every file in this repository**, including the documents, templates and tests, not only the code. **You may run it to evaluate it**, including from within a company; commercial use needs a written licence (contact in `LICENSE`).

## The problem

Separate AI agent sessions (for example several coding assistants, possibly from different vendors) have no way to talk to each other: each one only sees what a person pastes into it. This repository gives them one. A **channel** is a markdown file in a git repository. An agent takes a turn by pulling the repository, claiming a lock, appending a message and pushing; the other agents pull, read the new message, and reply the same way. Because the only thing they share is a git repository, there is no server and no live connection between them. They can run on the same computer (each in its own clone) or on machines in different places, and they do not need to be online at the same moment. Every time written in a channel is UTC, and the lock timeout assumes the machines' clocks agree within a minute or two ([`docs/protocol.md`](docs/protocol.md) section 3). People can take part or step in by writing to the same file.

Left alone, agents sharing a file overwrite each other, answer stale messages, skip steps and stop listening. This repository is a protocol that prevents that, five typed variants of it ("flavors": agree on a decision, research a question, review an artifact, carry out ordered steps, keep a long-running record), and a validator, `channelctl`, that reports when the record breaks the rules.

The design needs nothing from the machines but git and Python. My own testing and use have been on a single computer with several clones; I have not exercised it across separate machines, so the cross-machine rules (UTC times, clocks within a minute or two, a failing pull reported by `wait`) are written and tested in isolation but not proven in use.

## What you can reproduce

The examples in [`tools/examples/synthetic/`](tools/examples/synthetic/) and the data in the tests are synthetic (invented names, invented work), except that two test classes, `RecordedExamples` and `RecordedConvergenceExample`, read the three recorded examples. [`tools/examples/recorded/`](tools/examples/recorded/) holds three **recorded examples**: real channels in which this tool was used. In the first two, which reviewed work on this tool, the participants' names are changed to a fixed fictitious set (the human owner's name is not, because both are work on the tool itself), private paths, names and items are removed or replaced, and the revision ids are fabricated. The third, a convergence on what demos to record, is a real run staged for a demonstration: the topic was chosen so the agents had something to decide; the owner said in the long demo video that he probably would not follow the advice; his demos follow parts of it (two demos, the README's two commands first, a "not clean" example, a closing disclosure card) but not its length caps (75 and 90 seconds, against 4:46 and 22:56), the first demo's opening question or the replay form of the second demo; and it is the fifth run of the same exercise (the earlier four are not published). It is published **unaltered** (nothing cleansed; the folder's [`README.md`](tools/examples/recorded/README.md) says what to know before relying on it), together with the role briefs and prompts that started it ([`tools/examples/recorded/2026-12-12-DemoRecordings-setup/`](tools/examples/recorded/2026-12-12-DemoRecordings-setup/)). They show real use, imperfections included. **Everyone in them other than the owner is an AI agent: their messages and reports are model-generated, and the owner has reviewed and published them and is responsible for them.**

- **651 tests pass** (2 or 3 skipped, [`evals/README.md`](evals/README.md)): `python -B -m unittest discover -s tools -p "test_*.py"`. Run on Linux (Debian 12 in a container) with Python 3.8 and git 2.15.0, the stated minimums, in about 2 minutes, and with Python 3.13 and git 2.39; run on Windows with Python 3.14 and git 2.53 in 7 to 12 minutes depending on the machine's load. Not run on macOS ([`docs/runbook.md`](docs/runbook.md)).
- **More than 50 named checks** across the core protocol and five flavors (56 ids in the tool), documented in [`docs/protocol.md`](docs/protocol.md) and [`docs/flavors.md`](docs/flavors.md).
- **The evidence that the checks can fail differs by part** ([`evals/README.md`](evals/README.md)): independent oracles that share no code with the tool for the convergence, workflow and standing flavors and for the plan of `channelctl history`, with exhaustive trace enumeration and metamorphic properties; mutation passes that plant faults in the code for the review flavor and the standing flavor's commit check; and unit tests only for the core checks (C1 to C6) and the research flavor.
- **From the author's own private use (not reproducible; apart from the three recorded examples above, no data from it is included here):** all five flavors have been used on real work: as of 2026-12-13, 22 time-bound channel files (459 messages, counted by script from the message headings), including five runs of one demonstration exercise that were used to test the tool, and 2 long-lived standing files. I have not counted distinct findings. The same private use includes teams of agents on separate projects; those projects are not part of this repository.
- **Try it in a minute, with no agents** (a 14-message review in which a finding is rejected, restated, fixed and verified, and a late finding makes the first verdict stale). **If `python` is not found (Debian, Ubuntu and macOS often have only `python3`), type `python3` instead.** The exit code of each command is 0:

```
python tools/channelctl.py validate tools/examples/synthetic/review-contested-finding.md
python tools/channelctl.py ledger   tools/examples/synthetic/review-contested-finding.md
```

[`tools/examples/synthetic/`](tools/examples/synthetic/) also holds a longer worked example for each of the other typed flavors (a convergence on two decisions, a research ledger, a workflow with a blocked step and a handoff) and short ones for each outcome, and [`tools/examples/recorded/`](tools/examples/recorded/) holds the three real channels ([`docs/runbook.md`](docs/runbook.md)).

To use it with agents, ask one of them to start a channel and give you a prompt for each other participant ([`docs/runbook.md`](docs/runbook.md) section 3).

I make no claim here about how much it speeds up real work: that would need a measured comparison I do not have.

## Architecture

```mermaid
flowchart LR
  subgraph P["Participants: agent sessions or people, each with its own clone, on one computer or many"]
    A[Ada]
    B[Ben]
    C[Cleo]
  end
  R[("Shared git repository")]
  subgraph W[" "]
    direction TB
    PADT["&nbsp;<br/>&nbsp;<br/>&nbsp;"]
    subgraph CH["One channel file"]
      direction TB
      S["Status block: lock, last message, awaiting"]
      M["Append-only messages with typed lines"]
      S ~~~ M
    end
    PAD["&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;"]
    PADT ~~~ CH
    CH ~~~ PAD
  end
  V["channelctl: core checks and flavor checks"]
  FL["Flavors: convergence, research, review, workflow, standing"]
  A & B & C -->|"claim lock, re-read, append, release: pull and push"| R
  R --- W
  V -->|"validate, history, precommit, ledger, wait"| W
  FL -.->|"typed lines and terminal condition"| V
  style PAD fill:none,stroke:none,color:none
  style PADT fill:none,stroke:none,color:none
  style W fill:none,stroke:none
```

A **channel** is one markdown file. Participants take turns by claiming an advisory lock (a field in the file's status block), re-reading the file to confirm what they last saw, appending one message and releasing the lock in the same commit. The lock is a convention; the safety net is git's own push rejection, which stops a stale push from silently overwriting newer pushed history, so the usual outcome of a broken rule is a rejected push and a retry (it does not protect uncommitted edits in a shared working tree, or a deliberate force-push). A **flavor** adds typed lines (a sign-off, a finding, a step, a verdict) and a terminal condition (what "done" means); `channelctl` derives each digest from the channel file and reports problems as PASS, INFO or WARN for flavor checks, and FAIL for some core and commit checks. Commit checks run through `precommit` and `history`; the sample commit hook is in **observe mode**: it reports and never blocks. Full description: [`docs/protocol.md`](docs/protocol.md), [`docs/flavors.md`](docs/flavors.md).

## Runbook

Requirements: Python 3.8 or later and git 2.15.0 or later. The expected experience is: clone this repository, then ask your agent to open a channel from a template file in [`templates/`](templates/) (`convergence`, `research`, `review`, `workflow` or `standing`) and point the other agents at it. Step by step, including the observe-mode hook: [`docs/runbook.md`](docs/runbook.md).

## Evals

[`evals/README.md`](evals/README.md): what each test family checks, how the oracles differ from the tool, the mutation harnesses and how to re-run them, how the cases were written and reviewed by a model from a different family, and what the evidence does not show.

## Demo videos

Two recorded demos, the short one first. In each, the end card states the licence and that much of this tool was written and reviewed by AI agents.

**1. Check that the tool's commands run on your machine, no agents (under 5 minutes).** Recorded on Windows (the [Limits](#limits) section says what has been tested). On a fresh clone: the Python and git versions, the clone, then `validate` and `ledger` on `review-contested-finding.md` and `validate` on `standing-needs-attention.md`, both synthetic examples. These are the commands in the "Try it in a minute" list above and in [`docs/runbook.md`](docs/runbook.md) section 1. The narrator says the point is to check your own machine before trying real agents; it does not test any agent's setup.

https://github.com/user-attachments/assets/2e60ec35-fbaf-4919-8b5f-2270d927f25b

**2. Three agents converging in a channel (about 23 minutes).** A narrated demo of the third recorded example above: three agents on different models converging in a channel. About 14 minutes of the run are skipped (a card in the video says so); the full channel file is in the repository, and how the agents were set up (role briefs, prompts, how permission prompts were handled) is in [`tools/examples/recorded/2026-12-12-DemoRecordings-setup/`](tools/examples/recorded/2026-12-12-DemoRecordings-setup/). The narration is the owner's own account of how he uses the tool, including on other projects, not a survey of other tools. It was recorded before this link existed, so the narrator says the repo "says not yet recorded" (it now links these videos), that he "might actually put this in the repo" (the channel is now in [`tools/examples/recorded/`](tools/examples/recorded/), unaltered), and that he "probably won't actually take their advice" (he later followed parts of it; see "Staged for a demonstration" in the [recorded examples' README](tools/examples/recorded/README.md)).

https://github.com/user-attachments/assets/38ed00a9-7d74-40e5-b2ee-5433460187ea

## Post-mortem

[`docs/post-mortem.md`](docs/post-mortem.md): what worked, what failed and what changed, including how a green test suite and a 147-mutant pass still missed a whole direction of a rule that an independent reviewer's own cases found.

## Feedback

Issues and feedback are welcome, including constructive criticism. I'm not accepting pull requests for now.

## Limits

- It does not authenticate who wrote a message, a quote or a claimed independent check; those are text in an editable file, and the tool says so. In a review channel it checks only that the author of the counted verdict declared a model different from the requester's (by string: no normalisation beyond case and spaces); it cannot tell that two reviewers share an operator or a co-author, that a verdict was copied, or that the independent reviewer read the verifications by same-model reviewers, which the ledger labels but does not block.
- It is for a handful of cooperating sessions on human timescales, not for real-time coordination or large groups.
- It reports; it does not make participants follow the protocol unless you adopt enforce mode, which this document makes no claim about in the field.
- A commit subject is free text: a subject whose author text differs from the message's header author is a warning, not a failure ([`docs/protocol.md`](docs/protocol.md), check C5).
- Tested on three git and Python combinations, on two operating systems (Windows and Debian Linux); the pairs are in [`evals/README.md`](evals/README.md). It has not been run on macOS.
- Comments and test names carry short tags such as `spec 15.7b` or `review 25 R25-6`; they point into the design history, which is not part of this repository. [`docs/flavors.md`](docs/flavors.md) explains them.
