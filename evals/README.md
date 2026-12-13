# Evals: what the tests check and how they were made

The checks in `tools/channelctl.py` are only worth something if they can be shown to fail when they should. This folder explains the evidence. **The test code itself lives in `tools/`** (the tests import `channelctl.py` as a sibling module, and the mutation harnesses copy the files they need), so this README is a guide, not a second copy.

Everything is synthetic: invented participants (Ada, Ben, Cleo, Dana), invented decisions, fixed random seeds. No network, no secrets.

## Run it

```
python -B -m unittest discover -s tools -p "test_*.py"      # about 7 to 12 minutes, more on a loaded machine
```

The last full run of this tree: **651 tests, 2 or 3 skipped**: two exhaustive sweeps that need `CHANNELCTL_DEEP=1` (always skipped), and, on a machine that lacks the capability, one conditional test (one needs permission to create symlinks, which Windows often withholds, and it skipped there; one needs a git able to create a SHA-256 repository, and it skipped on git 2.15.0). It ran on git 2.53 and Python 3.14 (Windows, 3 skipped), on git 2.15.0 and Python 3.8.20 (Linux, 3 skipped) and on git 2.39 and Python 3.13 (Linux, 2 skipped); see `docs/runbook.md` for what was and was not verified.

## The test families

| File | Tests | What it checks |
|---|---|---|
| `test_channelctl.py` | 160 | The core checks C1 to C6, channel-directory discovery, the commands (`precommit`, `inbox`, `wait` including a failing pull, `drop-claim`, `ledger`) including recovery after a rejected push in real temporary repositories, flavor dispatch, the research flavor, the templates, the sample hook run by a real `git commit`, hyphenated names and names of several words, malformed headings and Status blocks, impossible timestamps, the UTC clock, and the history of one file (a copy of a tracked template or of another channel is a creation, renames, a reused name, merges, deletions, interleaved channels, the lock state read by `precommit`) in real temporary repositories |
| `test_flavors.py` | 106 | The `convergence` and `workflow` flavors: every row of each rule table has a positive and a negative case, run cell by cell; the synthetic examples and templates (each valid example is clean and terminal, each single-defect variant yields exactly the expected warnings); and the third recorded example (`tools/examples/recorded/2026-12-12-DemoRecordings.md`, published unaltered: no WARN, terminal, the four live and two superseded decisions, only the recorded names, no drive path or real address) |
| `test_flavors_oracle.py` | 22 | Those two flavors against an independent oracle: bounded exhaustive trace enumeration, fixed-seed random traces, every permutation of the lines inside one message, perturbations of a closed channel, and the metamorphic properties M1 to M13 |
| `test_flavors_review.py` | 97 | The `review` flavor: every RV check has a positive and a negative case, the finding lifecycle is run cell by cell (a finding's state x who writes the line x what the line is), and RV2 (the author of the counted verdict is independent of the requester) is pinned by a decision matrix of verdict sequences, a table of which events are a reviewer's first act, a table of which `model:` lines are recognised, an oracle written from the raw message tuples and run on random traces, and checks that the docs, the template, the README and the limit text state the rule; and the two recorded examples (`tools/examples/recorded/`: no FAIL, terminal, the message, finding and verdict counts the ledger reports, and the names used) |
| `test_flavors_standing.py` | 101 | The `standing` flavor's static checks SG1 to SG7, a deliberately naive oracle, and invariants I1 to I7 on random traces |
| `test_standing_commit_check.py` | 119 | The two-snapshot commit check SH1 to SH8: declarations, declared repairs, merges, the fail-closed paths, invariants I8 to I11, and a naive oracle |
| `test_standing_plan.py` | 46 | The plan of `channelctl history`: which files to read in which commits, across merges, renames, deletions, recreations and objects of an unsuitable kind (see below) |

## The oracles

An oracle is a second, independent implementation of the rule, written so that it **shares no code with the tool**. A test runs both on the same input and fails when they disagree. The point is that a defect copied into the tool is unlikely to be copied into a differently-built oracle.

- **`oracle_cv` and `oracle_wf`** (`tools/flavor_testkit.py`): naive transcriptions of the convergence and workflow rule tables, used by `test_flavors_oracle.py`. They compute each decision's or step's state, readiness and the terminal predicate from the typed lines, and the tests compare those and the per-check counts.
- **`oracle_fail_set`** (`tools/test_standing_commit_check.py`): the set of SH checks that must FAIL for a pair of snapshots and a declaration, computed element by element with plain loops (no `Counter`, no scanner) from the rule's words. Tested against the tool's own result on constructed and random cases.
- **The plan oracle** (`tools/standing_plan_lab.py`): builds temporary repositories (merges, octopus merges, renames, deletions, recreations, type changes between regular files, symlinks, submodule entries and directories) with `git fast-import`, keeps an **in-memory model of every commit's tree in which each file has a semantic id**, and computes the expected plan from that model alone. It never calls git's diff, `rev-list` or `ls-tree`. The one rule it takes from git is the documented one for rename detection, and its model of git's own records is itself checked against real `git diff-tree` output for every pair of object kinds. The generator's reach is asserted too: every operation it promises (`OPERATIONS`) must be witnessed in the trees within a fixed number of seeds, so an operation silently dropped from the generator fails a test. `STANDING_PLAN_SEEDS` (default 10) sets how many random repositories the end-to-end comparison builds; 100 is used for the deeper run.

**Limit of an oracle.** It catches what the tool and the oracle do *differently*. What both do the same, because the same person misread the same rule, passes. That is why the metamorphic properties exist (properties of final traces that hold whatever the rule table says, for example: removing any single invalid event changes nothing; a note with no typed line changes no state; a valid objection by a roster member against a live decision always un-readies a ready channel) and why a different-model review is part of the method (below).

## The mutation harnesses

Passing tests prove little unless the suite would fail on a broken tool. Two harnesses plant faults and check:

- **`tools/review_mutation_pass.py`** for the `review` flavor and **`tools/standing_mutation_pass.py`** for the `standing` flavor and its commit check.
- Each copies the tool and the relevant tests into a scratch folder and, for every **single-token mutant** of the flavor's code (`and`/`or` swapped, a `not` dropped, `True`/`False` swapped, `==`/`!=`, `<`/`>=`, `>`/`<=`, `+`/`-`, an integer literal plus one, a vocabulary string changed, `continue` turned into `pass`), writes the mutant over the copy and runs the tests. A mutant is **killed** when the run fails or errors. A mutant that merely fails to compile is counted separately and is never evidence.
- **A survivor is read by hand.** Either it is an *equivalent mutant* (the change cannot alter behavior, and the reason is written down) or it exposes a test that passed for the wrong reason, and a case is added until the mutant is killed. Both are recorded. Run `python tools/review_mutation_pass.py --limit 20` (and the standing one) to see the method on a few mutants; a full pass is long (hours for the standing check, which is CPU-bound).

For scale, a pass recorded during development over the plan code had 147 mutants: 125 killed (six of them by hanging, stopped by hand), 22 survivors, of which 5 were equivalent and 17 were real test gaps (one a genuine fail-open: an unreadable git record read as "absent"). All 17 gaps were closed with new tests and the 5 equivalent mutants were explained. That report is not part of this repository; the harnesses are, so the passes can be re-run (the review harness mutates the review code only; the standing harness mutates the standing code and its commit check).

## How the cases were written and reviewed

1. **Table first.** For each flavor the rules were written as tables (state x event x actor). Writing the table is a review: a missing event is an empty cell, an ambiguity is a cell with two answers. Each cell became a positive and a negative test.
2. **Tests before code** for the plan of `history`: one test row per row of a matrix, with the expected results written by hand from the definition, run against the old code to show which rows fail, before the new code was written.
3. **A different-model review.** Designs and code were each given to a reviewer running on a model from a different family than the one that wrote them, in a review channel (`templates/review.md`: criteria fixed before any finding, independence declared, every blocking finding dispositioned and verified by the reviewer who raised it). The reviewer **wrote its own cases first**, then ran them, and ran its own mutants against the changed code.
4. **Every finding is a test.** A finding is closed by a test that reproduces it and fails on the old code. Tests that came from a finding name it in a comment (the tags are explained in `docs/flavors.md`).

**Why a review by a different model matters here.** A criteria table written by the reviewer who also grades against it looks maximally rigorous and omits whatever its author did not think of. So the criteria are fixed in advance and visible, and the cases the reviewer invents are kept with the report. In this project's history a suite that was green, with a mutation pass of 147 mutants, still missed one whole direction of a rule; the reviewer's own cases found it in minutes (`docs/post-mortem.md`).

## What the evidence does not show

- The tests prove the tool matches its rules and the oracles; they do not prove the rules are the right ones for your work.
- Independence of the reviewer who gives a review channel's counted verdict is **asserted**, not verified: the tool compares two declared strings, checks only that reviewer (the other reviewers and each verification they made are labelled in the ledger, not blocked), and cannot tell families, operators or whether the verdict was reached by reading.
- The suite has run on git 2.15.0 with Python 3.8.20 (the stated minimums) and on git 2.39 with Python 3.13, both on Debian 12 Linux in a container as a non-root user, and on git 2.53 with Python 3.14 on Windows. It has not run on macOS, and no other git or Python versions were run. The 2.15.0 floor for git also rests on the release documentation (the tool's options), and the 3.8 floor on a static analysis as well as the run.
