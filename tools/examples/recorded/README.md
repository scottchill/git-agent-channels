# Recorded examples

Two real channels in which this tool was used to review work on this tool, cleansed for publication. The synthetic examples (invented names, invented work) are in `../synthetic/`; these show real use, with its mistakes, repairs and long relays.

| File | What it records | Messages |
|---|---|---|
| `2026-12-01-PublicRepoTeamReview.md` | The review of this repository before it was made public: a requester, three reviewers on the requester's model and one reviewer on a different model, 32 findings, a declared structural repair, and a closing message that states why the independence rule of the review flavor was then changed | 34 |
| `2026-12-02-RV2CountedVerdictReview.md` | The review of that change ("the counted verdict is independent") by five successive instances of one independent reviewer, whose reports are relayed word for word; 11 findings, and a human decision to bound the last round | 13 |

Run them like any channel: `python tools/channelctl.py validate <file>` and `python tools/channelctl.py ledger <file>`. The tests (`tools/test_flavors_review.py`, class `RecordedExamples`) pin what the tool reports for each.

**Who wrote them.** Everyone in these channels other than the owner (Scott) is an AI agent. Their messages and reports, including the independent reviewer's reports relayed word for word, are model-generated. The owner has reviewed them, publishes them, and is responsible for them.

## What was changed

- **The participants' names** were replaced by a fixed fictitious set (Iris, Jude, Kai, Lena and Milo), the same name for the same participant in both files. **The human owner's name was not changed** (Scott), because both channels are work on this tool itself.
- **Revision ids** (commit hashes) were replaced by fabricated ones of the same length: the same original always gives the same replacement, so "reviewed at X, fixed at Y" keeps its meaning. They are not the ids of any commit in this repository.
- **Paths, repository names, URLs and e-mail addresses** of the private working copies were replaced by placeholders in angle brackets, or removed.
- **A few sentences that named private material** were removed or generalised.
- **Check** (made before each file was added): the tool's `validate` result (check ids and statuses) and `ledger` digest (counts, findings and their states, verdicts, independence labels) are the same on the original and on the cleansed text, read by the same version of the tool.

## What was not changed

The rest of the text, including slips and a declared repair of a message that was inserted in the wrong place; the clock times and dates; the model names the participants declared; the reviewer's reports, as relayed. Where a message cites a file of the authors' private working record (a prompt, a harness log, a report), that file is not published; the citation stays as written.
