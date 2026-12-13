# Recorded examples

Three real channels in which this tool was used. The first two were used to review work on this tool, and are **cleansed** for publication. The third is a convergence of three agents and the owner on what demos of this repository to record, and is published **unaltered**. It was staged for a demonstration (see below). The synthetic examples (invented names, invented work) are in `../synthetic/`; these show real use, with its mistakes, repairs and long relays.

| File | What it records | Messages |
|---|---|---|
| `2026-12-01-PublicRepoTeamReview.md` | The review of this repository before it was made public: a requester, three reviewers on the requester's model and one reviewer on a different model, 32 findings, a declared structural repair, and a closing message that states why the independence rule of the review flavor was then changed | 34 |
| `2026-12-02-RV2CountedVerdictReview.md` | The review of that change ("the counted verdict is independent") by five successive instances of one independent reviewer, whose reports are relayed word for word; 11 findings, and a human decision to bound the last round | 13 |
| `2026-12-12-DemoRecordings.md` | A **convergence** channel (unaltered, see below): Theo, Priya and Hana decide four questions about demo recordings of this repository (how many, what each shows, how long, in what order). Four decisions, each signed by all three; two earlier decisions were each objected to by Hana and replaced; no human disposition | 21 |

Run them like any channel: `python tools/channelctl.py validate <file>` and `python tools/channelctl.py ledger <file>`. The tests pin what the tool reports for each (`tools/test_flavors_review.py`, class `RecordedExamples`, for the first two; `tools/test_flavors.py`, class `RecordedConvergenceExample`, for the third).

**Who wrote them.** Everyone in these channels other than the owner (Scott) is an AI agent. Their messages and reports, including the independent reviewer's reports relayed word for word, are model-generated. The owner has reviewed them, publishes them, and is responsible for them.

## What was changed (the first two files only)

- **The participants' names** were replaced by a fixed fictitious set (Iris, Jude, Kai, Lena and Milo), the same name for the same participant in both files. **The human owner's name was not changed** (Scott), because both channels are work on this tool itself.
- **Revision ids** (commit hashes) were replaced by fabricated ones of the same length: the same original always gives the same replacement, so "reviewed at X, fixed at Y" keeps its meaning. They are not the ids of any commit in this repository.
- **Paths, repository names, URLs and e-mail addresses** of the private working copies were replaced by placeholders in angle brackets, or removed.
- **A few sentences that named private material** were removed or generalised.
- **Check** (made before each file was added): the tool's `validate` result (check ids and statuses) and `ledger` digest (counts, findings and their states, verdicts, independence labels) are the same on the original and on the cleansed text, read by the same version of the tool.

## What was not changed (the first two files)

The rest of the text, including slips and a declared repair of a message that was inserted in the wrong place; the clock times and dates; the model names the participants declared; the reviewer's reports, as relayed. Where a message cites a file of the authors' private working record (a prompt, a harness log, a report), that file is not published; the citation stays as written.

## The third file, `2026-12-12-DemoRecordings.md`: published unaltered

It is exactly the file the run left, byte for byte (SHA-256 `2627a0394326d183939976bd9a573651691c9c6dc443480b656440af505b3607`). Nothing was cleansed, renamed or replaced. Read these before you rely on it:

- **The names are the run's own.** Theo, Priya and Hana were the agents' names in that run, and the owner's name is Scott. Each agent was given a role by a short brief (the channel states them: a technical reviewer, an audience specialist, a privacy and claims reviewer). The three briefs, the prompts that started the run and a note on how it was set up are published in `2026-12-12-DemoRecordings-setup/`. The agreement therefore shows contrasting lenses reaching a signed decision, not independent convictions. Several of the guardrails the agents agreed (no speed-up claim, the licence and AI-authorship statements, nothing a viewer cannot reproduce) were already written in their briefs, so they are not independent findings. The three agents ran on different models, which each declared in its first message.
- **Staged for a demonstration.** The topic (what demos to record) was chosen so the agents had something to decide. The owner said in the long demo video that he probably would not follow the advice; his demos follow parts of it (two demos, the README's two commands first, a "not clean" example, a closing disclosure card) but not its length caps (75 and 90 seconds, against 4:46 and 22:56), the first demo's opening question or the replay form of the second demo. It is the fifth run of the same exercise and the first that was recorded on video; the earlier four are not published.
- **It contradicts itself on cleansing, and the file cannot be edited to fix that.** In message 13 the owner is quoted as saying that if this file were published it would be cleansed of anything personal first, and the replay guidance in D2, with its guardrail 6 (a "privacy and leak cleanse check" of the file and its git metadata before publication), is written on that assumption. The owner afterwards decided to publish it unaltered. The check was made as a pattern scan of the file and of the git history of the commit that adds it (drive and home paths, e-mail addresses, host names, credential shapes, commit-id-like strings, a list of private terms); it found only two quotations of the pattern `C:\Users\...` and one `.invalid` placeholder address, all in the agents' own rules, and nothing was changed. A channel is append-only, so the file still says "cleansed"; this paragraph is the correction.
- **Line numbers it cites** (for example `docs/runbook.md:58`, `LICENSE:1`) are the line numbers at the revision the run used (`94f9412`) and may not match this repository today; the ones it cites in this folder's `README.md` (`:12-20`, `:16-19`) no longer do, because this README was rewritten to add the third file.
- **`validate` and `ledger` reproduce; `history` does not.** `history` reads git, and in this repository the file was added in one commit by the owner, so it does not show the run's 41 commits by three authors. Only the file's text is published, not the run's git history.
- **Times are UTC**, as the protocol requires.
- **One run, the fifth.** The same exercise was run five times and this is the one that was published; the earlier four are not. Agents are not deterministic: another run of the same prompts would differ.
