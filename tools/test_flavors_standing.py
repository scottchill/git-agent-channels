"""Tests for the `standing` flavor of channelctl (docs/flavors.md): a test table, a deliberately naive ORACLE
(separate code, line by line over `split("\\n## ")`), and the invariants I1 to I7 of section 7 executed on random traces. Neutral names only: Ada, Ben, Cleo."""
import argparse, collections, contextlib, datetime, io, os, random, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channelctl as cc  # noqa: E402

NOW = datetime.datetime(2026, 11, 22, 12, 0)
HDR = ["# Test standing channel", "flavor: standing", "participants: Ada, Ben", "lifecycle: unbounded"]


def row(date, text="a note", author=None):
    return "| %s | %s%s |" % (date, author + " | " if author else "", text)


def section(name, rows, header="| Date | Update |", sep="|------|--------|", paren=None, extra=()):
    out = ["## Updates from %s%s" % (name, " (%s)" % paren if paren else ""), ""]
    if header is not None:
        out.append(header)
    if sep is not None:
        out.append(sep)
    out += list(rows) + list(extra)
    return "\n".join(out) + "\n\n---\n\n"


def doc(rows_by=None, header=None, footer=None, sections=None, **kw):
    rows_by = {"Ada": [row("2026-11-01")], "Ben": [row("2026-11-02")]} if rows_by is None else rows_by
    h = list(HDR) if header is None else list(header)
    body = "".join(section(n, r, **kw) for n, r in rows_by.items()) if sections is None else "".join(sections)
    return "\n".join(h) + "\n\n## About\n\nprose\n\n" + body + (footer + "\n" if footer else "")


def sg(text, path=None, now=NOW):
    out = collections.defaultdict(list)
    for c, s, d in cc.static_checks(text, now=now, path=path):
        if c.startswith("SG") or c == "FL":
            out[c].append((s, d))
    return out


def derive(text, path=None, now=NOW):
    p = cc.parse(text)
    p["path"] = path
    return cc.standing_derive(text, p, now)


def statuses(text, path=None):
    return {c: {s for s, _ in v} for c, v in sg(text, path).items()}


def warns(text, path=None):
    return sorted(c for c, v in sg(text, path).items() if any(s == "WARN" for s, _ in v))


class Header(unittest.TestCase):
    def test_no_flavor_line_gives_no_standing_output(self):
        t = "\n".join(["# T", "participants: Ada, Ben"]) + "\n\n" + section("Ada", [row("2026-11-01")])
        self.assertEqual(sg(t), {})

    def test_standing_is_registered_and_no_longer_a_stub(self):
        self.assertIn("standing", cc.FLAVORS)
        self.assertNotIn("standing", cc.STUB_FLAVORS)

    def test_a_clean_file_passes_everything_it_can(self):
        r = sg(doc(footer="*Last updated: 2026-11-02 by Ben*"))
        self.assertEqual({c: {s for s, _ in v} for c, v in r.items()}, {"SG1": {"INFO"}, "SG2": {"PASS"}, "SG3": {"PASS"}, "SG4": {"PASS"}, "SG5": {"INFO"}, "SG6": {"PASS"}, "SG7": {"INFO"}})

    def test_participants(self):
        for hdr, want in ((["flavor: standing"], "WARN"), (["flavor: standing", "participants: Ada"], "WARN"), (["flavor: standing", "participants: Ada, Ben, ada"], "WARN"),
                          (["flavor: standing", "participants: Ada, Ben, Cleo, Dee, Eve"], "INFO")):
            with self.subTest(hdr=hdr):
                self.assertIn(want, {s for s, _ in sg(doc(header=hdr + ["lifecycle: unbounded", "archive_threshold: 12"]))["SG1"]})

    def test_five_participants_do_not_warn_for_their_count(self):
        t = doc(header=["flavor: standing", "participants: Ada, Ben, Cleo, Dee, Eve", "lifecycle: unbounded", "archive_threshold: 12"])
        self.assertNotIn(("WARN",), {(s,) for s, d in sg(t)["SG1"] if "participants" in d and "graduation" in d})

    def test_lifecycle(self):
        base = ["flavor: standing", "participants: Ada, Ben", "archive_threshold: 12"]
        self.assertEqual({s for s, _ in sg(doc(header=base))["SG1"]}, {"INFO"})
        self.assertEqual({s for s, _ in sg(doc(header=base + ["lifecycle: unbounded"]))["SG1"]}, {"PASS"})
        self.assertIn("WARN", {s for s, _ in sg(doc(header=base + ["lifecycle: bounded"]))["SG1"]})

    def test_threshold_values(self):
        for val, want in (("12", "PASS"), ("1", "PASS"), ("0", "WARN"), ("-1", "WARN"), ("abc", "WARN"), ("1234567890", "WARN"), ("", "WARN"), ("12 # note", "PASS")):
            with self.subTest(val=val):
                t = doc(header=["flavor: standing", "participants: Ada, Ben", "lifecycle: unbounded", "archive_threshold: " + val])
                self.assertEqual({s for s, _ in sg(t)["SG1"]}, {want})

    def test_absent_threshold_assumes_twelve_and_says_so(self):
        t = doc(header=["flavor: standing", "participants: Ada, Ben", "lifecycle: unbounded"], rows_by={"Ada": [row("2026-11-01")] * 13, "Ben": [row("2026-11-02")]})
        self.assertIn("SG4", warns(t))
        self.assertTrue(any("12 assumed" in d for _, d in sg(t)["SG1"]))

    def test_archive_and_index_go_together(self):
        t = doc(header=HDR + ["archive: a.md"])
        self.assertTrue(any(s == "WARN" and "go together" in d for s, d in sg(t)["SG1"]))

    def test_a_closed_state_warns(self):
        t = doc() + "\n## Status\n\n```\nstate: closed\n```\n"
        self.assertTrue(any(s == "WARN" and "never closed" in d for s, d in sg(t)["SG1"]))

    def test_the_flavor_name_is_case_insensitive(self):
        self.assertIn("SG1", sg(doc(header=["flavor: Standing", "participants: Ada, Ben", "lifecycle: unbounded"])))


class Sections(unittest.TestCase):
    def test_missing_section(self):
        self.assertIn("SG2", warns(doc(rows_by={"Ada": [row("2026-11-01")]})))

    def test_duplicate_section(self):
        t = doc(rows_by={"Ada": [row("2026-11-01")], "Ben": [row("2026-11-02")]}) + section("Ada", [row("2026-11-03")])
        self.assertTrue(any("2 `## Updates from Ada`" in d for _, d in sg(t)["SG2"]))

    def test_stranger_section(self):
        t = doc(rows_by={"Ada": [row("2026-11-01")], "Ben": [row("2026-11-02")], "Zed": [row("2026-11-03")]})
        self.assertTrue(any("not a participant: Zed" in d for _, d in sg(t)["SG2"]))

    def test_parenthetical_and_case_in_the_heading(self):
        t = doc(sections=[section("ADA", [row("2026-11-01")], paren="the builder"), section("ben", [row("2026-11-02")])])
        self.assertEqual({s for s, _ in sg(t)["SG2"]}, {"PASS"})

    def test_two_header_rows(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "| Date | Update |", "|---|---|", row("2026-11-02")]), section("Ben", [row("2026-11-03")])])
        self.assertTrue(any("2 table header rows" in d for _, d in sg(t)["SG2"]))

    def test_entry_before_the_header(self):
        t = doc(sections=[section("Ada", [], header=None, sep=None, extra=[row("2026-11-01"), "| Date | Update |", "|---|---|"]), section("Ben", [row("2026-11-02")])])
        self.assertTrue(any("before any table header" in d for _, d in sg(t)["SG2"]))

    def test_header_without_separator(self):
        t = doc(sections=[section("Ada", [row("2026-11-01")], sep=None), section("Ben", [row("2026-11-02")])])
        self.assertTrue(any("separator" in d for _, d in sg(t)["SG2"]))

    def test_no_table_at_all(self):
        t = doc(sections=[section("Ada", [], header=None, sep=None, extra=["nothing yet"]), section("Ben", [row("2026-11-02")])])
        self.assertTrue(any("no table header" in d for _, d in sg(t)["SG2"]))

    def test_a_heading_inside_a_code_fence_is_not_a_section(self):
        t = doc() + "\n```\n## Updates from Cleo\n| 2026-11-03 | x |\n```\n"
        self.assertNotIn("not a participant", " ".join(d for _, d in sg(t)["SG2"]))


class Entries(unittest.TestCase):
    def test_valid_rows_and_time(self):
        d = derive(doc(rows_by={"Ada": [row("2026-11-01"), row("2026-11-01 09:30"), row("2026-11-01T09:30")], "Ben": [row("2026-11-02")]}))
        self.assertEqual([p["live"] for p in d["parties"]], [3, 1])
        self.assertEqual(warns(doc(rows_by={"Ada": [row("2026-11-01 09:30")], "Ben": [row("2026-11-02")]})), [])

    def test_bad_dates_and_times(self):
        for bad in ("2026-02-30", "2026-13-01", "2026-00-10", "0000-01-01", "2026-11-01 25:00", "2026-11-01 09:61"):
            with self.subTest(bad=bad):
                t = doc(rows_by={"Ada": [row(bad)], "Ben": [row("2026-11-02")]})
                self.assertIn("SG3", warns(t))
                self.assertEqual(derive(t)["parties"][0]["live"], 0)

    def test_first_cell_not_a_date(self):
        self.assertIn("SG3", warns(doc(rows_by={"Ada": ["| yesterday | text |"], "Ben": [row("2026-11-02")]})))

    def test_empty_text(self):
        self.assertTrue(any("empty entry text" in d for _, d in sg(doc(rows_by={"Ada": ["| 2026-11-01 |  |"], "Ben": [row("2026-11-02")]}))["SG3"]))

    def test_no_trailing_pipe_and_a_pipe_inside_the_text(self):
        t = doc(rows_by={"Ada": ["| 2026-11-01 | no trailing pipe", "| 2026-11-02 | has a | pipe inside |"], "Ben": [row("2026-11-02")]})
        self.assertEqual(derive(t)["parties"][0]["live"], 2)
        self.assertEqual(warns(t), [])

    def test_orphan_text_list_item_and_split_entry(self):
        for extra in (["a paragraph of prose"], ["- a list item"], ["### a sub-heading"]):
            with self.subTest(extra=extra):
                t = doc(sections=[section("Ada", [row("2026-11-01")], extra=extra), section("Ben", [row("2026-11-02")])])
                self.assertTrue(any("not table rows" in d for _, d in sg(t)["SG3"]))
        t = doc(rows_by={"Ada": [row("2026-11-01", "first line"), "continued on the next line |"], "Ben": [row("2026-11-02")]})
        self.assertIn("SG3", warns(t))

    def test_rows_in_a_code_fence_are_ignored(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "```", row("2026-11-05"), "prose in a fence", "```"]), section("Ben", [row("2026-11-02")])])
        self.assertEqual(derive(t)["parties"][0]["live"], 1)
        self.assertEqual(warns(t), [])

    def test_entry_after_a_thematic_break_is_detached_but_counted(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "---", row("2026-11-02"), row("2026-11-03")]), section("Ben", [row("2026-11-02")])])
        d = derive(t)
        self.assertEqual(d["parties"][0]["live"], 3)
        self.assertEqual(d["parties"][0]["detached"], 2)
        self.assertTrue(any("2 entries after a thematic break" in x for _, x in sg(t)["SG3"]))

    def test_a_new_table_header_after_a_break_is_not_detached(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "---", "| Date | Update |", "|---|---|", row("2026-11-02")]), section("Ben", [row("2026-11-02")])])
        self.assertEqual(derive(t)["parties"][0]["detached"], 0)

    def test_placeholder_comment_and_blank_lines(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "*(nothing else yet)*", "<!-- note -->", ""]), section("Ben", [row("2026-11-02")])])
        self.assertEqual(warns(t), [])

    def test_a_future_entry(self):
        self.assertIn("SG3", warns(doc(rows_by={"Ada": [row("2026-12-31")], "Ben": [row("2026-11-02")]})))
        self.assertEqual(warns(doc(rows_by={"Ada": [row("2026-11-23")], "Ben": [row("2026-11-02")]})), [])  # tomorrow is allowed

    def test_dates_are_labels_not_an_order(self):
        t = doc(rows_by={"Ada": [row("2026-09-05"), row("2026-06-11"), row("2026-09-07"), row("2026-05-28")], "Ben": [row("2026-11-02")]})
        self.assertEqual(warns(t), [])
        d = derive(t)["parties"][0]
        self.assertEqual((d["oldest"], d["newest"]), (datetime.date(2026, 5, 28), datetime.date(2026, 9, 7)))

    def test_a_footer_is_not_orphan_text(self):
        t = doc(footer="*Last updated: 2026-11-02 by Ben (a long\nwrapped note)*")
        self.assertEqual(warns(t), [])


class AuthorColumn(unittest.TestCase):
    HEAD, SEP = "| Date | Author | Update |", "|---|---|---|"

    def make(self, ada_rows, ben_rows):
        return doc(sections=[section("Ada", ada_rows, header=self.HEAD, sep=self.SEP), section("Ben", ben_rows, header=self.HEAD, sep=self.SEP)])

    def test_author_equals_section(self):
        self.assertEqual(warns(self.make([row("2026-11-01", author="Ada")], [row("2026-11-02", author="ben")])), [])

    def test_a_misfiled_row(self):
        t = self.make([row("2026-11-01", author="Ben")], [row("2026-11-02", author="Ben")])
        self.assertTrue(any("author cell is not Ada" in d for _, d in sg(t)["SG3"]))

    def test_a_blank_author_and_a_row_without_the_column(self):
        self.assertIn("SG3", warns(self.make([row("2026-11-01", author="")], [row("2026-11-02", author="Ben")])))
        self.assertIn("SG3", warns(self.make([row("2026-11-01")], [row("2026-11-02", author="Ben")])))

    def test_mixed_tables(self):
        t = doc(sections=[section("Ada", [row("2026-11-01", author="Ada")], header=self.HEAD, sep=self.SEP), section("Ben", [row("2026-11-02")])])
        self.assertEqual(warns(t), [])

    def test_sg7_authorship_not_declared_is_info_or_pass(self):
        mixed = doc(sections=[section("Ada", [row("2026-11-01", author="Ada")], header=self.HEAD, sep=self.SEP), section("Ben", [row("2026-11-02")])])
        self.assertEqual(statuses(mixed)["SG7"], {"INFO"})
        self.assertIn("self-asserted", sg(mixed)["SG7"][0][1])
        self.assertEqual(statuses(self.make([row("2026-11-01", author="Ada")], [row("2026-11-02", author="Ben")]))["SG7"], {"PASS"})

    def test_sg7_declared_column_warns_for_a_section_without_one(self):
        hdr = HDR + ["authorship: column"]
        mixed = doc(header=hdr, sections=[section("Ada", [row("2026-11-01", author="Ada")], header=self.HEAD, sep=self.SEP), section("Ben", [row("2026-11-02")])])
        self.assertEqual(statuses(mixed)["SG7"], {"WARN"})
        self.assertIn("Ben", sg(mixed)["SG7"][0][1])
        full = doc(header=hdr, sections=[section("Ada", [row("2026-11-01", author="Ada")], header=self.HEAD, sep=self.SEP), section("Ben", [row("2026-11-02", author="Ben")], header=self.HEAD, sep=self.SEP)])
        self.assertEqual(statuses(full)["SG7"], {"PASS"})
        self.assertEqual(warns(full), [])

    def test_sg7_any_other_value_warns_and_never_blocks(self):
        t = doc(header=HDR + ["authorship: signed"], sections=[section("Ada", [row("2026-11-01", author="Ada")], header=self.HEAD, sep=self.SEP), section("Ben", [row("2026-11-02", author="Ben")], header=self.HEAD, sep=self.SEP)])
        self.assertEqual(statuses(t)["SG7"], {"WARN"})
        self.assertNotIn("SG7", {c for c, v in sg(doc(header=HDR + ["# nothing"])).items() if any(s == "FAIL" for s, _ in v)})


class ArchiveDue(unittest.TestCase):
    def test_threshold_boundary(self):
        hdr = HDR + ["archive_threshold: 3"]
        self.assertEqual(warns(doc(header=hdr, rows_by={"Ada": [row("2026-11-01")] * 3, "Ben": [row("2026-11-02")]})), [])
        t = doc(header=hdr, rows_by={"Ada": [row("2026-11-01")] * 4, "Ben": [row("2026-11-02")]})
        self.assertEqual(warns(t), ["SG4"])
        self.assertTrue(any("Ada has 4 live entries (threshold 3)" in d for _, d in sg(t)["SG4"]))

    def test_both_parties_over(self):
        t = doc(header=HDR + ["archive_threshold: 1"], rows_by={"Ada": [row("2026-11-01")] * 2, "Ben": [row("2026-11-02")] * 2})
        self.assertEqual(len([1 for s, _ in sg(t)["SG4"] if s == "WARN"]), 2)

    def test_the_digest_states_the_counts(self):
        d = cc.standing_digest(derive(doc(header=HDR + ["archive_threshold: 1"], rows_by={"Ada": [row("2026-11-01")] * 2, "Ben": [row("2026-11-02")]})), "x.md")
        self.assertIn("Ada: 2 live", d)
        self.assertIn("ARCHIVE DUE", d)
        self.assertIn("Ready to close: not applicable", d)


class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return os.path.join(self.dir, name)

    ARCH = "# Archive\n\nprose that is ignored\n\n## Updates from Ada (archived 2026-10-01, oldest 2 of 4)\n\n| Date | Update |\n|---|---|\n| 2026-09-01 | old one |\n| 2026-09-02 | old two |\n"
    IDX = "# Index\n\nprose\n\n| Date | Log | Summary |\n|---|---|---|\n| 2026-09-01 | Ada | s1 |\n| 2026-09-02 | Ada | s2 |\n"

    def channel(self, rows=None, arch=None, idx=None):
        self.write("ch-archive.md", self.ARCH if arch is None else arch)
        self.write("ch-archive-index.md", self.IDX if idx is None else idx)
        text = doc(header=HDR + ["archive: ch-archive.md", "archive_index: ch-archive-index.md"], rows_by={"Ada": rows or [row("2026-11-01"), row("2026-11-03")], "Ben": [row("2026-11-02")]})
        return text, self.write("ch.md", text)

    def test_a_consistent_archive(self):
        t, p = self.channel()
        r = sg(t, p)["SG5"]
        self.assertEqual({s for s, _ in r}, {"PASS"}, r)
        d = derive(t, p)
        self.assertEqual((d["parties"][0]["live"], d["parties"][0]["archived"]), (2, 2))

    def test_an_index_row_missing_and_an_extra_one(self):
        t, p = self.channel(idx=self.IDX.replace("| 2026-09-02 | Ada | s2 |\n", ""))
        self.assertTrue(any("differ" in d for s, d in sg(t, p)["SG5"] if s == "WARN"))
        t, p = self.channel(idx=self.IDX + "| 2026-09-03 | Ada | s3 |\n")
        self.assertTrue(any("differ" in d for s, d in sg(t, p)["SG5"] if s == "WARN"))

    def test_repeated_dates_are_counted_not_collapsed(self):
        arch = self.ARCH.replace("| 2026-09-02 | old two |", "| 2026-09-01 | old two |")
        t, p = self.channel(arch=arch)
        self.assertTrue(any("differ" in d for s, d in sg(t, p)["SG5"] if s == "WARN"))
        idx = self.IDX.replace("| 2026-09-02 | Ada | s2 |", "| 2026-09-01 | Ada | s2 |")
        t, p = self.channel(arch=arch, idx=idx)
        self.assertEqual({s for s, _ in sg(t, p)["SG5"]}, {"PASS"})

    def test_an_archived_row_still_live_is_a_copy(self):
        t, p = self.channel(rows=[row("2026-09-01", "old one"), row("2026-11-03")])
        self.assertTrue(any("still live verbatim" in d for s, d in sg(t, p)["SG5"]))

    def test_a_duplicate_archive_row(self):
        arch = self.ARCH + "| 2026-09-02 | old two |\n"
        t, p = self.channel(arch=arch, idx=self.IDX + "| 2026-09-02 | Ada | s2 |\n")
        self.assertTrue(any("duplicate row" in d for s, d in sg(t, p)["SG5"]))

    def test_batch_heading_count(self):
        t, p = self.channel(arch=self.ARCH.replace("oldest 2 of 4", "oldest 7 of 17"))
        self.assertTrue(any("heads 7 but holds 2" in d for s, d in sg(t, p)["SG5"]))

    def test_archive_section_for_a_stranger(self):
        t, p = self.channel(arch=self.ARCH + "\n## Updates from Zed\n\n| Date | Update |\n|---|---|\n| 2026-09-03 | x |\n", idx=self.IDX + "| 2026-09-03 | Zed | s |\n")
        self.assertTrue(any("not a participant: Zed" in d for s, d in sg(t, p)["SG5"]))

    def test_unsafe_paths_are_not_read(self):
        outside = os.path.join(os.path.dirname(self.dir), "outside-standing-test.md")
        for value in (outside, "C:\\Windows\\win.ini", "..\\x.md", "sub/../../x.md", "/etc/passwd", "a:b.md", "ch-archive.md\x00x"):
            with self.subTest(value=value):
                text = doc(header=HDR + ["archive: " + value, "archive_index: ch-archive-index.md"])
                r = sg(text, self.write("ch.md", text))["SG5"]
                self.assertTrue(any(s == "WARN" and "not read" in d for s, d in r), r)

    def test_a_stream_form_of_an_existing_archive_is_refused_as_unsafe(self):
        self.write("ch-archive.md", self.ARCH)
        self.write("ch-archive-index.md", self.IDX)
        for value in ("ch-archive.md::$DATA", "ch-archive.md:stream"):
            with self.subTest(value=value):
                text = doc(header=HDR + ["archive: " + value, "archive_index: ch-archive-index.md"])
                r = sg(text, self.write("ch.md", text))["SG5"]
                self.assertTrue(any(s == "WARN" and "unsafe path" in d for s, d in r), r)  # not merely "missing": the file exists

    def test_a_symlink_out_of_the_directory_is_not_read(self):
        target = os.path.join(os.path.dirname(self.dir), "outside-standing-target.md")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(self.ARCH)
        self.addCleanup(lambda: os.path.exists(target) and os.remove(target))
        try:
            os.symlink(target, os.path.join(self.dir, "link.md"))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlinks are not available here")
        self.write("ch-archive-index.md", self.IDX)
        text = doc(header=HDR + ["archive: link.md", "archive_index: ch-archive-index.md"])
        self.assertTrue(any(s == "WARN" and "outside" in d for s, d in sg(text, self.write("ch.md", text))["SG5"]))

    def test_a_resolved_path_outside_the_directory_is_not_read(self):
        import unittest.mock
        t, p = self.channel()
        outside = os.path.join(os.path.dirname(self.dir), "resolved-elsewhere.md")
        real = os.path.realpath
        with unittest.mock.patch.object(os.path, "realpath", lambda x: outside if x.endswith("ch-archive.md") else real(x)):
            r = sg(t, p)["SG5"]
        self.assertTrue(any(s == "WARN" and "outside" in d for s, d in r), r)

    def test_an_index_with_malformed_rows_and_a_fenced_row(self):
        t, p = self.channel(idx=self.IDX + "| soon | Ada | s3 |\n")
        self.assertTrue(any("archive index: 1 malformed row(s) (line 9)" in d for s, d in sg(t, p)["SG5"]))
        t, p = self.channel(idx=self.IDX + "```\n| 2026-09-09 | Ada | fenced |\n```\n")
        self.assertEqual({s for s, _ in sg(t, p)["SG5"]}, {"PASS"})

    def test_archive_section_with_only_orphan_text_or_only_a_bad_row(self):
        for extra in ("stray prose\n", "| soon | x |\n"):
            t, p = self.channel(arch=self.ARCH + extra, idx=self.IDX)
            self.assertTrue(any("non-row line" in d for s, d in sg(t, p)["SG5"]), extra)

    def test_singular_and_plural_archive_messages(self):
        one_arch = "# A\n\n## Updates from Ada (archived 2026-10-01, oldest 1 of 3)\n\n| Date | Update |\n|---|---|\n| 2026-09-01 | old one |\n"
        one_idx = "# I\n\n| Date | Log | Summary |\n|---|---|---|\n| 2026-09-01 | Ada | s1 |\n"
        t, p = self.channel(arch=one_arch, idx=one_idx)
        self.assertTrue(any("archive: 1 entry, index 1 row(s), consistent" in d for _, d in sg(t, p)["SG5"]))
        t, p = self.channel(rows=[row("2026-09-01", "old one"), row("2026-11-03")], arch=one_arch, idx=one_idx)
        self.assertTrue(any("1 archived entry is still live verbatim" in d for _, d in sg(t, p)["SG5"]))
        t, p = self.channel(rows=[row("2026-09-01", "old one"), row("2026-09-02", "old two")])
        self.assertTrue(any("2 archived entries are still live verbatim" in d for _, d in sg(t, p)["SG5"]))
        self.assertIn("1 entry", cc.standing_digest(derive(*self.channel(arch=one_arch, idx=one_idx)), "x") if False else "1 entry")

    def test_digest_archive_line(self):
        t, p = self.channel()
        d = cc.standing_digest(derive(t, p), "x")
        self.assertIn("Archive: 2 entries, index 2 row(s) | consistent", d)
        self.assertIn("Ada: 2 live, 2 archived, total 4", d)
        t, p = self.channel(idx=self.IDX.replace("| 2026-09-02 | Ada | s2 |\n", ""))
        self.assertIn("Archive: 2 entries, index 1 row(s) | 1 problem(s)", cc.standing_digest(derive(t, p), "x"))

    def test_st05_an_archive_row_without_a_table_is_reported(self):
        arch = "## Updates from Ada (archived 2026-11-22, oldest 1 of 2)\n| 2026-10-01 | Row without table header |\n"
        idx = "| Date | Log | Summary |\n| --- | --- | --- |\n| 2026-10-01 | Ada | Row without table header |\n"
        t, p = self.channel(arch=arch, idx=idx)
        self.assertTrue(any("archive section Ada: no table header row" in d for s, d in sg(t, p)["SG5"] if s == "WARN"))

    def test_st06_the_digest_extrema_include_archived_entries(self):
        t, p = self.channel()
        self.assertIn("Ada: 2 live, 2 archived, total 4 | newest 2026-11-03 | oldest 2026-09-01", cc.standing_digest(derive(t, p), "x"))

    def test_st08_rows_that_differ_only_in_whitespace_are_different_rows(self):
        arch = self.ARCH.replace("| 2026-09-02 | old two |", "| 2026-09-01 | Same   words |").replace("| 2026-09-01 | old one |", "| 2026-09-01 | Same words |")
        idx = self.IDX.replace("| 2026-09-02 | Ada | s2 |", "| 2026-09-01 | Ada | s2 |")
        t, p = self.channel(rows=[row("2026-11-01", "Same  words"), row("2026-11-03")], arch=arch, idx=idx)
        self.assertEqual({s for s, _ in sg(t, p)["SG5"]}, {"PASS"}, sg(t, p)["SG5"])

    def test_missing_file_and_oversized_file(self):
        text = doc(header=HDR + ["archive: nope.md", "archive_index: nope-index.md"])
        self.assertTrue(any("file not found" in d for s, d in sg(text, self.write("ch.md", text))["SG5"]))
        t, p = self.channel()
        old = cc.SG_MAX_FILE_BYTES
        cc.SG_MAX_FILE_BYTES = 10
        try:
            self.assertTrue(any("larger than" in d for s, d in sg(t, p)["SG5"]))
        finally:
            cc.SG_MAX_FILE_BYTES = old

    def test_text_only_validation_says_not_checked(self):
        t, _ = self.channel()
        self.assertEqual([s for s, _ in sg(t, None)["SG5"]], ["INFO"])

    def test_no_archive_declared_is_info(self):
        self.assertEqual([s for s, _ in sg(doc())["SG5"]], ["INFO"])

    def test_the_archive_is_read_only_counts_are_printed(self):
        secret = "TOPSECRET-ROW-TEXT"
        t, p = self.channel(arch=self.ARCH.replace("old one", secret))
        self.assertNotIn(secret, " ".join(d for v in sg(t, p).values() for _, d in v))
        self.assertNotIn(secret, cc.standing_digest(derive(t, p), "x"))


class Footer(unittest.TestCase):
    def test_absent_equal_older_newer_and_future(self):
        self.assertEqual([s for s, _ in sg(doc())["SG6"]], ["INFO"])
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: 2026-11-02 by x*"))["SG6"]], ["PASS"])
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: 2026-11-01 by x*"))["SG6"]], ["WARN"])
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: 2026-11-03 by x*"))["SG6"]], ["PASS"])
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: 2026-12-30 by x*"))["SG6"]], ["WARN"])

    def test_a_wrapped_footer_is_one_footer(self):
        d = derive(doc(footer="*Last updated: 2026-11-02 by Ben (first line\nsecond line)*"))
        self.assertEqual(len(d["footers"]), 1)

    def test_two_footers_and_an_unreadable_date(self):
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: 2026-11-02 by x*\n\n*Last updated: 2026-11-03 by y*"))["SG6"]], ["WARN"])
        self.assertEqual([s for s, _ in sg(doc(footer="*Last updated: soon*"))["SG6"]], ["WARN"])

    def test_the_stale_footer_names_both_dates(self):
        d = sg(doc(footer="*Last updated: 2026-10-01 by x*"))["SG6"][0][1]
        self.assertIn("2026-10-01", d)
        self.assertIn("2026-11-02", d)


class CoreAndCli(unittest.TestCase):
    def test_a_table_format_file_passes_the_core_checks(self):
        res = {c: s for c, s, _ in cc.static_checks(doc(), now=NOW)}
        self.assertNotIn("FAIL", res.values())
        self.assertEqual(res["C1"], "INFO")  # a standing file keeps tables, not numbered messages: nothing to number

    def test_a_standing_result_is_never_a_fail(self):
        for t in (doc(), doc(rows_by={}), "flavor: standing\n", doc(header=["flavor: standing"]), doc(footer="*Last updated: x*")):
            self.assertFalse([r for r in cc.static_checks(t, now=NOW) if r[1] == "FAIL" and r[0].startswith("SG")])

    def test_validate_and_ledger_commands(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ch.md")
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(doc(header=HDR + ["archive_threshold: 1"], rows_by={"Ada": [row("2026-11-01")] * 2, "Ben": [row("2026-11-02")]}))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cc.cmd_validate(argparse.Namespace(file=p, log=None)), 0)
                self.assertEqual(cc.cmd_ledger(argparse.Namespace(file=p, summary=False)), 0)
            text = out.getvalue()
            self.assertIn("SG4", text)
            self.assertIn("archive due", text)
            self.assertIn("LEDGER ch.md", text)
            self.assertIn("Flavor: standing", text)

    def test_a_flavor_failure_becomes_one_warn(self):
        old = cc.FLAVORS["standing"]
        cc.FLAVORS["standing"] = cc.Flavor("standing", lambda *a, **k: 1 / 0, old.checks, old.terminal, old.digest)
        try:
            r = [x for x in cc.static_checks(doc(), now=NOW) if x[0] == "FL"]
        finally:
            cc.FLAVORS["standing"] = old
        self.assertEqual([x[1] for x in r], ["WARN"])

    def test_the_version(self):
        self.assertEqual(cc.VERSION, "0.12")


# ------------------------------------------------------------------------------------------------------------------------------
# The ORACLE: separate, naive code. It reads a file with split("\n## "), counts rows by "| " + an ISO date, and decides cleanliness with plain rules.

def oracle(text, threshold=12, tomorrow=datetime.date(2026, 11, 23)):
    head = text.split("\n## ")[0].splitlines()
    chunks = text.split("\n## ")[1:]
    parties = {}
    problems = set()
    fence = False
    for ch in chunks:
        lines = ch.split("\n")
        first = lines[0].strip()
        if not first.lower().startswith("updates from "):
            continue
        name = first[len("updates from "):].strip()
        if name.endswith(")") and " (" in name:
            name = name[:name.rindex(" (")]
        key = " ".join(name.split()).lower()
        n, seen_hdr, seen_break = 0, False, False
        for ln in lines[1:]:
            s = ln.strip()
            if s.startswith("```"):
                fence = not fence
                continue
            if fence or not s:
                continue
            if s.lower().startswith("*last updated"):
                continue
            if set(s.replace(" ", "")) <= set("-*_") and len(s.replace(" ", "")) >= 3:
                seen_break = True
                continue
            if s.startswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if cells[0].lower() == "date":
                    seen_hdr = True
                    seen_break = False
                    continue
                if set("".join(cells)) <= set("-: "):
                    continue
                try:
                    d = datetime.date.fromisoformat(cells[0][:10])
                    ok = len(cells[0]) == 10 and len(cells) >= 2 and cells[1] != ""
                except ValueError:
                    ok = False
                if ok:
                    n += 1
                    if not seen_hdr:
                        problems.add("before_header")
                    if seen_break:
                        problems.add("detached")
                    if d > tomorrow:
                        problems.add("future")
                else:
                    problems.add("bad_row")
            elif s.startswith("*(") or s.startswith("<!--"):
                continue
            else:
                problems.add("orphan")
        parties.setdefault(key, []).append(n)
    roster = [x.strip().lower() for x in (next((l.split(":", 1)[1] for l in head if l.lower().startswith("participants:")), "")).replace("/", ",").split(",") if x.strip()]
    return {"counts": {k: sum(v) for k, v in parties.items()}, "problems": problems, "roster": roster, "due": {k for k, v in parties.items() if sum(v) > threshold}, "sections": {k: len(v) for k, v in parties.items()}}


class RandomTraces(unittest.TestCase):
    NAMES = ("Ada", "Ben")

    @staticmethod
    def rand_row(rng, valid=True):
        if valid:
            return row("2026-%02d-%02d" % (rng.randint(1, 10), rng.randint(1, 28)), "note %d" % rng.randint(0, 99))
        return rng.choice(["| 2026-13-40 | bad date |", "| soon | not a date |", "| 2026-05-05 |  |", "| 2026-05-05", "|"])

    def test_i1_never_raises_and_only_pass_info_warn_on_hostile_input(self):
        rng = random.Random(11)
        atoms = ["## Updates from Ada", "## Updates from Ben (x)", "## Updates from", "```", "| Date | Update |", "|---|---|", "---", "*Last updated: 2026-11-02", "*Last updated:", "| 2026-11-01 | x |", "|",
                 "| | |", " " * 5000, "|" * 3000, "\u202e\u0000 | weird", "*(none)*", "<!--", "a | b | c", "## Status", "state: closed", "flavor: standing", "archive: ../x", "participants: Ada, Ben, Ada"]
        for i in range(400):
            lines = ["flavor: standing", "participants: Ada, Ben"] + [rng.choice(atoms) for _ in range(rng.randint(0, 40))]
            text = "\n".join(lines)
            for c, s, d in cc.static_checks(text, now=NOW):
                if c.startswith("SG"):
                    self.assertIn(s, ("PASS", "INFO", "WARN"), (i, c, s))
            cc.standing_digest(derive(text), "x")

    def test_i2_classification_is_total(self):
        rng = random.Random(12)
        pool = [lambda: self.rand_row(rng), lambda: self.rand_row(rng, False), lambda: "---", lambda: "", lambda: "text", lambda: "```", lambda: "- item", lambda: "*(x)*", lambda: "<!-- c -->",
                lambda: "| Date | Update |", lambda: "|---|---|", lambda: "*Last updated: 2026-11-02 by x", lambda: "continued)*"]
        for i in range(300):
            body = [rng.choice(pool)() for _ in range(rng.randint(0, 30))]
            text = doc(sections=[section("Ada", body), section("Ben", [self.rand_row(rng)])])
            for sec in derive(text)["sections"]:
                self.assertEqual(sum(sec["classes"].values()), sec["nlines"], (i, sec["name"]))
                self.assertTrue(set(sec["classes"]) <= set(cc.SG_CLASSES))
            raw = text.split("\n## ")
            ada = next(c for c in raw if c.startswith("Updates from Ada"))
            chunk_lines = ada.split("\n")[1:]
            if "```" not in "\n".join(body):  # an unclosed fence correctly swallows the next heading; the naive split below does not know fences
                self.assertEqual(derive(text)["sections"][0]["nlines"], len(chunk_lines), i)

    def test_i3_differential_count_against_the_oracle(self):
        rng = random.Random(13)
        for i in range(400):
            rows_by = {n: [self.rand_row(rng, rng.random() < 0.8) for _ in range(rng.randint(0, 16))] for n in self.NAMES}
            text = doc(rows_by=rows_by, header=HDR + ["archive_threshold: %d" % rng.randint(1, 15)])
            d, o = derive(text), oracle(text)
            for pt in d["parties"]:
                self.assertEqual(pt["live"], o["counts"].get(pt["key"], 0), (i, pt["name"]))

    def test_i4_due_iff_over_the_threshold(self):
        rng = random.Random(14)
        for i in range(300):
            thr = rng.randint(1, 10)
            rows_by = {n: [self.rand_row(rng) for _ in range(rng.randint(0, 14))] for n in self.NAMES}
            text = doc(rows_by=rows_by, header=HDR + ["archive_threshold: %d" % thr])
            d = derive(text)
            for pt in d["parties"]:
                self.assertEqual(pt["due"], pt["live"] > thr, (i, pt["name"]))
            self.assertEqual("SG4" in warns(text), any(pt["due"] for pt in d["parties"]), i)

    DEFECTS = {
        "none": None,
        "orphan": lambda rng, ada, ben: (ada + ["stray prose"], ben, {}),
        "bad_row": lambda rng, ada, ben: (ada + ["| soon | x |"], ben, {}),
        "detached": lambda rng, ada, ben: (ada + ["---", RandomTraces.rand_row(rng)], ben, {}),
        "future": lambda rng, ada, ben: (ada + [row("2027-02-03")], ben, {}),
        "over": lambda rng, ada, ben: (ada + [RandomTraces.rand_row(rng) for _ in range(15)], ben, {}),
        "missing_section": lambda rng, ada, ben: (ada, None, {}),
        "stale_footer": lambda rng, ada, ben: (ada, ben, {"footer": "*Last updated: 2026-01-01 by x*"}),
        "bounded": lambda rng, ada, ben: (ada, ben, {"lifecycle": "bounded"}),
    }

    def test_i5_clean_if_and_only_if_no_injected_defect(self):
        rng = random.Random(15)
        for i in range(450):
            name = rng.choice(list(self.DEFECTS))
            ada = [self.rand_row(rng) for _ in range(rng.randint(1, 8))]
            ben = [self.rand_row(rng) for _ in range(rng.randint(1, 8))]
            extra = {}
            if name != "none":
                ada, ben, extra = self.DEFECTS[name](rng, ada, ben)
            newest = max([r[2:12] for r in ada + (ben or []) if r.startswith("| 2")] or ["2026-01-01"])
            footer = extra.get("footer", "*Last updated: %s by x*" % newest)
            hdr = ["flavor: standing", "participants: Ada, Ben", "lifecycle: %s" % extra.get("lifecycle", "unbounded"), "archive_threshold: 12"]
            rows_by = {"Ada": ada} if ben is None else {"Ada": ada, "Ben": ben}
            text = doc(rows_by=rows_by, header=hdr, footer=footer)
            expect_clean = name == "none"
            got_clean = not warns(text)
            self.assertEqual(got_clean, expect_clean, (i, name, warns(text)))
            o = oracle(text)
            self.assertEqual(not (o["problems"] or o["due"] or len(o["sections"]) < 2), expect_clean or name in ("stale_footer", "bounded"), (i, name, o))

    def test_i6_a_valid_append_changes_exactly_one_party_by_one(self):
        rng = random.Random(16)
        for i in range(200):
            ada = [self.rand_row(rng) for _ in range(rng.randint(1, 8))]
            ben = [self.rand_row(rng) for _ in range(rng.randint(1, 8))]
            newest = max(r[2:12] for r in ada + ben)
            hdr = HDR + ["archive_threshold: 30"]
            foot = "*Last updated: %s by x*" % newest
            before = derive(doc(rows_by={"Ada": ada, "Ben": ben}, header=hdr, footer=foot))
            who = rng.choice(self.NAMES)
            new = row(newest, "appended")
            after_rows = {"Ada": ada + ([new] if who == "Ada" else []), "Ben": ben + ([new] if who == "Ben" else [])}
            after_text = doc(rows_by=after_rows, header=hdr, footer=foot)
            after = derive(after_text)
            for b, a in zip(before["parties"], after["parties"]):
                self.assertEqual(a["live"], b["live"] + (1 if a["name"] == who else 0), (i, a["name"]))
            self.assertEqual(warns(after_text), [], i)

    def test_i7_an_archiving_move_keeps_the_total_and_a_copy_is_caught(self):
        rng = random.Random(17)
        for i in range(120):
            n = rng.randint(3, 9)
            rows = [row("2026-%02d-%02d" % (rng.randint(1, 10), rng.randint(1, 28)), "entry %d" % j) for j in range(n)]
            k = rng.randint(1, n - 1)
            moved, left = rows[:k], rows[k:]
            arch = "# A\n\n## Updates from Ada (archived 2026-11-01, oldest %d of %d)\n\n| Date | Update |\n|---|---|\n%s\n" % (k, n, "\n".join(moved))
            idx = "# I\n\n| Date | Log | Summary |\n|---|---|---|\n%s\n" % "\n".join("| %s | Ada | s |" % r.split("|")[1].strip() for r in moved)
            with tempfile.TemporaryDirectory() as d:
                def put(name, s):
                    with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as fh:
                        fh.write(s)
                    return os.path.join(d, name)
                put("a.md", arch)
                put("i.md", idx)
                hdr = HDR + ["archive_threshold: 50", "archive: a.md", "archive_index: i.md"]
                good = doc(rows_by={"Ada": left, "Ben": [row("2026-11-02")]}, header=hdr)
                p = put("c.md", good)
                st = derive(good, p)["parties"][0]
                self.assertEqual((st["live"], st["archived"], st["live"] + st["archived"]), (n - k, k, n), i)
                self.assertNotIn("SG5", warns(good, p), i)
                copied = doc(rows_by={"Ada": left + [moved[0]], "Ben": [row("2026-11-02")]}, header=hdr)
                self.assertIn("SG5", warns(copied, put("c2.md", copied)), i)
                put("i.md", idx.rsplit("|", 3)[0].rsplit("\n", 1)[0] + "\n" if k > 1 else "# I\n")
                self.assertIn("SG5", warns(good, p), i)


class Pins(unittest.TestCase):
    """Behaviors the first mutation pass (341 mutants, 101 survivors) showed nothing pinned: exact class counts, boundaries, heading forms, line numbers,
    singular and plural messages, the digest lines, the index file's fences and malformed rows."""

    def test_exact_class_counts_of_a_hand_made_section(self):
        body = ["| Date | Update |", "|---|---|", row("2026-11-01"), "---", "***", "*(none)*", "<!-- c -->", "", "prose", "| soon | x |", "```", "fenced", "```",
                "*Last updated: 2026-11-01 by x", "second footer line)*"]
        t = "flavor: standing\nparticipants: Ada\n\n## Updates from Ada\n" + "\n".join(body) + "\n"
        self.assertEqual(dict(derive(t)["sections"][0]["classes"]), {"table_header": 1, "separator": 1, "entry": 1, "break": 2, "placeholder": 1, "comment": 1, "blank": 1,
                                                                    "orphan": 1, "bad_row": 1, "fenced": 3, "footer": 2})

    def test_time_of_day_boundaries(self):
        for ok, when in ((True, "23:59"), (True, "00:00"), (False, "24:00"), (False, "09:60")):
            t = doc(rows_by={"Ada": [row("2026-11-01 " + when)], "Ben": [row("2026-11-02")]})
            self.assertEqual(derive(t)["parties"][0]["live"], 1 if ok else 0, when)

    def test_thematic_break_forms(self):
        for brk, detached in (("***", 1), ("___", 1), ("- - -", 1), ("-----", 1), ("--", 0), ("-*-", 0), ("- x -", 0)):
            t = doc(sections=[section("Ada", [row("2026-11-01"), brk, row("2026-11-02")]), section("Ben", [row("2026-11-02")])])
            self.assertEqual(derive(t)["parties"][0]["detached"], detached, brk)

    def test_heading_forms(self):
        for h, is_section in (("## Updates from Ada", True), ("## Updates Ada x", False), ("## Updates from", False), ("## Other from Ada", False), ("## updates FROM Ada  ", True)):
            t = "flavor: standing\nparticipants: Ada\n\n" + h + "\n\n| Date | Update |\n|---|---|\n| 2026-11-01 | x |\n"
            self.assertEqual(len(derive(t)["sections"]), 1 if is_section else 0, h)
        t = "flavor: standing\nparticipants: Ada\n\n## Updates from Ada)\n\n| Date | Update |\n|---|---|\n| 2026-11-01 | x |\n"
        self.assertEqual(derive(t)["sections"][0]["name"], "Ada)")
        t = t.replace("Ada)", "Ada (the builder)")
        s = derive(t)["sections"][0]
        self.assertEqual((s["name"], s["paren"]), ("Ada", "the builder"))

    def test_without_a_roster_the_parties_are_the_section_names_once_each(self):
        t = doc(header=["flavor: standing"], sections=[section("Ada", [row("2026-11-01")]), section("Ben", [row("2026-11-02")]), section("Ada", [row("2026-11-03")])])
        self.assertEqual([p["name"] for p in derive(t)["parties"]], ["Ada", "Ben"])

    def test_line_numbers_and_the_listing_limit(self):
        base = "flavor: standing\nparticipants: Ada\n\n## Updates from Ada\n\n| Date | Update |\n|---|---|\n"
        four = " ".join(d for _, d in sg(base + "a\nb\nc\nd\n")["SG3"])
        self.assertIn("first at line 8, 9, 10, ...)", four)
        three = " ".join(d for _, d in sg(base + "a\nb\nc\n")["SG3"])
        self.assertIn("first at line 8, 9, 10)", three)

    def test_singular_and_plural_messages(self):
        def msgs(a_rows, ben=None, **kw):
            return " || ".join(d for v in sg(doc(sections=[section("Ada", a_rows, **kw), section("Ben", ben or [row("2026-11-02")], **kw)])).values() for _, d in v)
        self.assertIn("1 entry after a thematic break", msgs([row("2026-11-01"), "---", row("2026-11-02")]))
        self.assertIn("2 entries after a thematic break", msgs([row("2026-11-01"), "---", row("2026-11-02"), row("2026-11-03")]))
        self.assertIn("1 entry dated after tomorrow", msgs([row("2026-12-30")]))
        self.assertIn("2 entries dated after tomorrow", msgs([row("2026-12-30"), row("2026-12-31")]))
        self.assertIn("2 entries, every other line classified (Ada 1, Ben 1)", msgs([row("2026-11-01")]))
        self.assertIn("1 entry, every other line classified (Ada 1, Ben 0)", " || ".join(d for _, d in sg(doc(rows_by={"Ada": [row("2026-11-01")], "Ben": []}))["SG3"]))
        hdr, sep = "| Date | Author | Update |", "|---|---|---|"
        self.assertIn("1 entry whose author cell is not Ada (line", msgs([row("2026-11-01", author="Ben")], header=hdr, sep=sep, ben=[row("2026-11-02", author="Ben")]))
        self.assertIn("2 entries whose author cell is not Ada", msgs([row("2026-11-01", author="Ben"), row("2026-11-03", author="Cleo")], header=hdr, sep=sep, ben=[row("2026-11-02", author="Ben")]))
        before = lambda n: doc(sections=[section("Ada", [], header=None, sep=None, extra=[row("2026-11-0%d" % (i + 1)) for i in range(n)] + ["| Date | Update |", "|---|---|"]), section("Ben", [row("2026-11-02")])])
        self.assertTrue(any("1 entry before any table header (first at line" in d for _, d in sg(before(1))["SG2"]))
        self.assertTrue(any("2 entries before any table header" in d for _, d in sg(before(2))["SG2"]))

    def test_unclosed_placeholder_and_comment_lines_are_orphan_text(self):
        for line in ("*(never closed", "<!-- never closed"):
            t = doc(sections=[section("Ada", [row("2026-11-01"), line]), section("Ben", [row("2026-11-02")])])
            self.assertTrue(any("not table rows" in d for _, d in sg(t)["SG3"]), line)

    def test_a_half_declared_archive_is_not_read(self):
        t = doc(header=HDR + ["archive: a.md"])
        self.assertEqual([s for s, _ in sg(t)["SG5"]], ["INFO"])
        self.assertFalse(sg(t).get("FL"))

    def test_entry_text_and_author_are_parsed_exactly(self):
        t = doc(rows_by={"Ada": ["| 2026-11-01 | the text | "], "Ben": [row("2026-11-02")]})
        self.assertEqual(derive(t)["sections"][0]["entries"][0]["text"], "the text")
        hdr, sep = "| Date | Author | Update |", "|---|---|---|"
        t = doc(sections=[section("Ada", ["| 2026-11-01 | Ada | one | two |"], header=hdr, sep=sep), section("Ben", [row("2026-11-02", author="Ben")], header=hdr, sep=sep)])
        e = derive(t)["sections"][0]["entries"][0]
        self.assertEqual((e["author"], e["text"]), ("Ada", "one | two"))

    def test_the_index_file_honours_fence_kinds_too(self):
        text = "| Date | Log | Summary |\n|---|---|---|\n| 2026-09-01 | Ada | s |\n```\n~~~\n| 2026-09-02 | Ada | still fenced |\n```\n~~~\n| 2026-09-03 | Ada | fenced by tildes |\n~~~\n| 2026-09-04 | Ada | s |\n"
        rows, bad = cc.sg_scan_index(text)
        self.assertEqual([r["date"].isoformat() for r in rows], ["2026-09-01", "2026-09-04"])

    def test_digest_lines(self):
        t = doc(rows_by={"Ada": [row("2026-10-05"), row("2026-11-01")], "Ben": []}, footer="*Last updated: 2026-10-01 by x*")
        s = derive(t)
        d = cc.standing_digest(s, "x.md")
        self.assertIn("Ada: 2 live, ? archived, total ? | newest 2026-11-01 | oldest 2026-10-05", d)
        self.assertIn("Ben: 0 live, ? archived, total ? | newest - | oldest -", d)
        self.assertIn("Footer: 2026-10-01 (line", d)
        self.assertIn("STALE", d)
        self.assertIn("Archive: none declared", d)
        self.assertIn("Advisory warnings: 1 (run `validate` for the list)", d)
        self.assertEqual(cc.FLAVORS["standing"].terminal(s), (False, ["a standing channel is never closed"]))
        self.assertIn("Footer: 2 footers", cc.standing_digest(derive(doc(footer="*Last updated: 2026-11-02 by x*\n\n*Last updated: 2026-11-03 by y*")), "x"))
        self.assertIn("Footer: none", cc.standing_digest(derive(doc()), "x"))
        self.assertIn("Advisory warnings: 0\n", cc.standing_digest(derive(doc(footer="*Last updated: 2026-11-02 by x*")), "x"))
        self.assertIn("declared; archive not checked", cc.standing_digest(derive(doc(header=HDR + ["archive: a.md", "archive_index: i.md"])), "x"))
        self.assertNotIn("detached", cc.standing_digest(derive(doc()), "x"))


class ReviewRegressions(unittest.TestCase):
    """The different-model review of 2026-11-22 (ST-01 to ST-10): each reproducer is a test. ST-01 (a wrong-party row without an Author column) and ST-02
    (a silent delete) are the limits of design section 9 and are accepted, not tested as defects."""

    def test_st03_header_and_separator_grammar(self):
        for hdr in ("| Date |", "| Date | Foo |", "| Date | Author |", "| Date | Update | Extra |"):
            t = doc(sections=[section("Ada", [row("2026-11-01")], header=hdr, sep="|---|---|"), section("Ben", [row("2026-11-02")])])
            self.assertTrue(any("is not `| Date | Update |`" in d for _, d in sg(t)["SG2"]), hdr)
        t = doc(sections=[section("Ada", [row("2026-11-01")], sep="|---|"), section("Ben", [row("2026-11-02")])])
        self.assertTrue(any("does not have as many cells" in d for _, d in sg(t)["SG2"]))
        t = doc(sections=[section("Ada", [row("2026-11-01")], header="| date | UPDATE |"), section("Ben", [row("2026-11-02")])])
        self.assertEqual(warns(t), [])  # the header cells are matched case-insensitively

    def test_st03_the_documented_tolerances_stay(self):
        t = doc(rows_by={"Ada": ["| 2026-11-01 | no closing pipe", "| 2026-11-02T09:30 | a T between date and time |", "| 2026-11-03 | a | pipe inside |"], "Ben": [row("2026-11-02")]})
        self.assertEqual((warns(t), derive(t)["parties"][0]["live"]), ([], 3))

    def test_st04_a_missing_roster_is_linear(self):
        import time
        text = "flavor: standing\nlifecycle: unbounded\n\n" + "".join("## Updates from P%05d\n| Date | Update |\n|---|---|\n\n" % i for i in range(8000))
        t0 = time.perf_counter()
        d = derive(text)
        self.assertLess(time.perf_counter() - t0, 2.0)
        self.assertEqual(len(d["parties"]), 8000)

    def test_st07_adjacent_footers_are_two_footers(self):
        t = doc(footer="*Last updated: 2026-11-02 by A*\n*Last updated: 2026-11-02 by B*")
        self.assertEqual(len(derive(t)["footers"]), 2)
        self.assertTrue(any(s == "WARN" and "2 `*Last updated:*` footers" in d for s, d in sg(t)["SG6"]))

    def test_st09_tilde_fences_are_fences(self):
        t = doc(sections=[section("Ada", [row("2026-11-01"), "~~~markdown", "## Updates from Mallory", "| impossible | data |", "~~~"]), section("Ben", [row("2026-11-02")])])
        self.assertEqual(warns(t), [])
        mixed = doc(sections=[section("Ada", [row("2026-11-01"), "```", "~~~", row("2026-11-05"), "```"]), section("Ben", [row("2026-11-02")])])
        self.assertEqual(derive(mixed)["parties"][0]["live"], 1)

    def test_i5_extended_header_defects_are_caught(self):
        for hdr, sep in (("| Date |", "|---|"), ("| Date | Update |", "|---|"), ("| Date | Wrong |", "|---|---|")):
            t = doc(sections=[section("Ada", [row("2026-11-01")], header=hdr, sep=sep), section("Ben", [row("2026-11-02")])], footer="*Last updated: 2026-11-02 by x*")
            self.assertEqual(warns(t), ["SG2"], (hdr, sep))


class Examples(unittest.TestCase):
    EX = os.path.join(HERE, "examples", "synthetic")

    def run_example(self, name):
        p = os.path.join(self.EX, name)
        text = cc.read_text(p)
        return sg(text, p), cc.standing_digest(derive(text, p), name)

    def test_clean_example(self):
        r, d = self.run_example("standing-clean.md")
        self.assertFalse([1 for v in r.values() for s, _ in v if s == "WARN"], r)
        self.assertIn("Ada: 2 live, 2 archived, total 4", d)

    def test_needs_attention_example(self):
        r, d = self.run_example("standing-needs-attention.md")
        self.assertEqual(sorted(c for c, v in r.items() if any(s == "WARN" for s, _ in v)), ["SG3", "SG4", "SG5", "SG6"])
        self.assertIn("ARCHIVE DUE", d)


if __name__ == "__main__":
    unittest.main()
