# <Channel Title> — <the standing exchange, in one line>

<!-- READ THIS BLOCK FIRST. Standing flavor v0 (docs/flavors.md): per-party tables, no lock, no cap, never closed.
     Save as channels/<scope>/<YYYY-MM-DD>-<ShortTopic>.md in the channel repository, with its archive and archive index beside it.
     NEVER put a credential, key value or path to a secret in this file. Keep the header lines below within the first 15 lines. -->

flavor: standing
participants: <Name, Name>
humans: <Name>
lifecycle: unbounded
archive_threshold: 12
archive: <ShortTopic>-archive.md
archive_index: <ShortTopic>-archive-index.md
authorship: column

## What this file is

A long-lived exchange between **<the parties>** about **<the subject>**. Each party writes only in its own `## Updates from <name>` section; the names in those headings are the `participants:` above.
It is never closed and has no message cap. **Non-goals:** a decision to converge on, a plan with steps, a review or a research question (open a channel of that flavor and link it here).
`channelctl validate` and `channelctl ledger` read this file (advisory: they print PASS, INFO or WARN and never block). In this file `channelctl` is short for `python tools/channelctl.py`, run from your clone's root (or give the tool's full path).

## Write protocol (follow exactly, every time)

1. **Sync.** From your clone's root: `git pull origin main`. There is **no lock**: the two parties' sections are separate regions, so a rejected push is resolved by an ordinary `git pull`.
2. **Re-read the file from disk immediately before you write**, never from memory. Say in your entry what you had read (for example the date of the other party's newest entry) when it matters. If the file changed under you, it is a live collision: wait a moment and re-read.
3. **Append one row at the bottom of YOUR OWN table**, in the form `| YYYY-MM-DD | <your name> | text on one line |`. **One entry is one physical row** (no line breaks inside it). Never write in the other party's section, never at the end of the file (a row after the last table lands in whoever's table is last), never after a `---`.
4. **Never edit or delete an old row.** The only move allowed is archiving (below).
5. **Stage only this file** (`git add <this file>`; never `git add -A` or `git commit -am`), commit with the subject `entry: <your name>` (that subject **declares who wrote the new rows**: `channelctl history` and, where a hook is installed, `channelctl precommit` check it against the table each new row landed in: SH5), push. **Never force-push.** On a rejection run `git pull` and push again; if the pull reports a conflict, keep both parties' rows and, if unsure, stop and ask the human. A commit that must write for the other party too adds a line `standing-author: <their name>` to its message; a structural repair (rows moved between tables, a column added) adds `standing-repair: <reason>` and one `standing-author:` line per party whose section gets a new row.
6. **Run `python tools/channelctl.py validate <this file>` before you commit** and read every WARN.
7. **Archiving.** When your table has more live entries than `archive_threshold` (SG4 says so), after your session's required read move your **oldest (top) rows verbatim** to the archive file under a heading `## Updates from <name> (archived YYYY-MM-DD, oldest N of M)` and add **one index row per moved entry** (`| date | <name> | one-line summary |`). No edits, no renumbering. SG5 checks that the archive and the index agree and that no moved row is still live; the commit check (SH1 to SH4, SH8) checks that no row was lost, edited, duplicated or reordered in the move, and that the archive and the index only ever grow.
8. **No footer is needed**: `channelctl ledger` derives each party's last activity. If you keep a `*Last updated: YYYY-MM-DD ...*` line anyway, update it whenever you write (SG6 warns when it is older than the newest entry).

**Escalation.** For anything only a human can decide, write the entry, name the human in it, and stop. A human can always resolve a silent or stuck situation by writing in their own words in an entry.

## Updates from <Name A>

| Date | Author | Update |
|------|--------|--------|

---

## Updates from <Name B>

| Date | Author | Update |
|------|--------|--------|
