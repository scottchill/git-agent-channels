# Example: a standing channel that needs attention (flavor v0)

flavor: standing
participants: Ada, Ben
lifecycle: unbounded
archive_threshold: 2
archive: standing-needs-attention-archive.md
archive_index: standing-needs-attention-archive-index.md

## Updates from Ada

| Date | Update |
|------|--------|
| 2026-10-20 | One. |
| 2026-10-21 | Two. |
| 2026-10-22 | Three: Ada is over her threshold of two live entries, so an archiving pass is due. |

---

| 2026-10-23 | A row appended at the end of the section after a break: detached from the table, the symptom of an end-of-file append. |

## Updates from Ben

| Date | Update |
|------|--------|
| 2026-10-21 | A reply. |

---

*Last updated: 2026-10-01 by Ada (a stale footer: the newest entry is later)*
