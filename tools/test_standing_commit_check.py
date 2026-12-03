"""Tests for the two-snapshot commit check of the `standing` flavor (docs/flavors.md, "The commit check"; channelctl v0.12):
SH1 to SH8, the declarations, the declared repair, the merge form, the fail-closed paths, the executed invariants I8 to I11 and a deliberately naive ORACLE
(I10: separate code, no Counter, no scanner, element-by-element over plain Python data). Neutral names only: Ada, Ben, Cleo."""
import collections, copy, os, random, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channelctl as cc  # noqa: E402

ROSTER = ("Ada", "Ben")


def r(stamp, text, author=None):
    return (stamp, author, text)


def world(live=None, batches=(), index=(), author=False, roster=ROSTER, flavor=True, archive=True):
    live = {"Ada": [r("2026-11-01", "a1"), r("2026-11-02", "a2"), r("2026-11-03", "a3")],
            "Ben": [r("2026-11-01 09:00", "b1"), r("2026-11-02", "b2"), r("2026-11-03", "b3")]} if live is None else live
    return {"live": copy.deepcopy(live), "batches": copy.deepcopy(list(batches)), "index": copy.deepcopy(list(index)), "author": author,
            "roster": list(roster), "flavor": flavor, "archive": archive}


def row_line(t, party, with_author):
    stamp, author, text = t
    return "| %s | %s%s |" % (stamp, (author or party) + " | " if with_author else "", text)


def table(rows, party, with_author):
    hdr = "| Date | Author | Update |\n|---|---|---|" if with_author else "| Date | Update |\n|---|---|"
    return hdr + "\n" + "".join(row_line(t, party, with_author) + "\n" for t in rows)


def standing_text(w):
    h = ["# t", "flavor: standing" if w["flavor"] else "# no flavor line", "participants: " + ", ".join(w["roster"]), "lifecycle: unbounded"]
    if w["archive"]:
        h += ["archive: arch.md", "archive_index: idx.md"]
    out = "\n".join(h) + "\n\n"
    for party, rows in w["live"].items():
        out += "## Updates from %s\n\n%s\n---\n\n" % (party, table(rows, party, w["author"]))
    return out


def archive_text(w):
    out = "# archive\n\n"
    for party, heading, rows in w["batches"]:
        out += "## Updates from %s%s\n\n%s\n" % (party, " (%s)" % heading if heading else "", table(rows, party, w["author"]))
    return out


def index_text(w):
    return "# index\n\n| Date | Log | Summary |\n|---|---|---|\n" + "".join("| %s | %s | %s |\n" % x for x in w["index"])


def rev(w):
    if w is None:
        return {"standing": ("absent", ""), "archive": ("absent", ""), "index": ("absent", ""), "problems": [], "header_standing": False, "values": {}}
    return {"standing": ("text", standing_text(w)),
            "archive": ("text", archive_text(w)) if w["archive"] and w["batches"] else ("absent", ""),
            "index": ("text", index_text(w)) if w["archive"] and w["index"] else ("absent", ""),
            "problems": [], "header_standing": w["flavor"], "values": {}}


def check(w0, w1, msg="entry: Ada"):
    return cc.sh_commit_check(rev(w1), [rev(w0)] if w0 is not None else [], msg)


def by(res):
    out = collections.defaultdict(set)
    for c, s, _ in res:
        out[c].add(s)
    return out


def fails(res):
    return {c for c, s, _ in res if s == "FAIL"}


def archive_top(w, party, n, heading="archived 2026-11-22", index=True, prepend=False):
    """Move the party's top n live rows to a new archive batch with n index rows (the template's archiving pass)."""
    w = copy.deepcopy(w)
    moved, w["live"][party] = w["live"][party][:n], w["live"][party][n:]
    batch = (party, "%s, oldest %d of %d" % (heading, n, len(w["live"][party]) + n), moved)
    w["batches"] = [batch] + w["batches"] if prepend else w["batches"] + [batch]
    if index:
        w["index"] += [(t[0][:10], party, "summary of %s" % t[2]) for t in moved]
    return w


def append(w, party, text, stamp="2026-11-10", author=None):
    w = copy.deepcopy(w)
    w["live"][party].append(r(stamp, text, author))
    return w


class Walkthroughs(unittest.TestCase):
    """Spec 15.9: the real workflows, before the code."""

    def test_i_ordinary_append(self):
        res = check(world(), append(world(), "Ada", "a4"))
        self.assertEqual(fails(res), set())
        self.assertEqual({c for c, s, _ in res if s == "PASS"}, {"SH1", "SH2", "SH3", "SH4", "SH5", "SH6", "SH8"})

    def test_ii_archive_pass_by_another_party_is_maintenance(self):
        res = check(world(), archive_top(world(), "Ben", 2), "entry: Ada")
        self.assertEqual(fails(res), set())
        self.assertIn(("SH5", "PASS"), {(c, s) for c, s, _ in res})
        self.assertIn("no new row", [d for c, s, d in res if c == "SH5"][0])

    def test_iii_first_archive_pass_creates_archive_and_index(self):
        w0 = world(archive=False)
        w1 = archive_top(world(), "Ada", 2)
        self.assertEqual(fails(check(w0, w1)), set())

    def test_iv_stray_row_under_the_other_party_with_a_declared_writer(self):
        res = check(world(), append(world(), "Ben", "x"), "entry: Ada")
        self.assertEqual(fails(res), {"SH5"})

    def test_v_silent_delete_while_archiving(self):
        w1 = archive_top(world(), "Ben", 2)
        w1["batches"][0][2].pop()
        w1["index"].pop()
        res = check(world(), w1)
        self.assertIn("SH1", fails(res))

    def test_vi_backfit_needs_a_repair_line_and_both_writers(self):
        w0 = world()
        w1 = copy.deepcopy(w0)
        w1["live"]["Ada"] = w0["live"]["Ada"] + w0["live"]["Ben"][:2]  # two of Ben's rows end in Ada's table
        w1["live"]["Ben"] = w0["live"]["Ben"][2:] + [r("2026-11-22", "notice")]
        self.assertIn("SH1", fails(check(w0, w1)))  # Ben's rows left his table and are in no new archive batch
        res = check(w0, w1, "backfit\n\nstanding-repair: rows moved to the right table\nstanding-author: Ada\nstanding-author: Ben\n")
        self.assertEqual(fails(res), set(), res)
        res = check(w0, w1, "backfit\n\nstanding-repair: rows moved\nstanding-author: Ada\n")
        self.assertEqual(fails(res), {"SH5"})

    def test_vii_duplicate_appended_twice_and_under_both_parties(self):
        w = append(append(world(), "Ada", "dup"), "Ada", "dup")
        self.assertIn("SH8", fails(check(world(), w)))
        w = append(append(world(), "Ada", "dup"), "Ben", "dup")
        self.assertIn("SH8", fails(check(world(), w, "entry: Ada\nstanding-author: Ben")))

    def test_viii_header_deleted_and_a_row_dropped(self):
        w1 = world(flavor=False)
        w1["live"]["Ada"].pop(0)
        res = check(world(), w1)
        self.assertIn(("SH6", "WARN"), {(c, s) for c, s, _ in res})
        self.assertIn("SH1", fails(res))

    def test_ix_merge_of_two_appends_is_clean(self):
        a = append(world(), "Ada", "a4")
        b = append(world(), "Ben", "b4")
        both = append(a, "Ben", "b4")
        res = cc.sh_commit_check(rev(both), [rev(a), rev(b)], "Merge")
        self.assertEqual(fails(res), set(), res)
        self.assertEqual(by(res)["SH5"], {"PASS"})
        self.assertIn(("SH6", "INFO"), {(c, s) for c, s, _ in res})


class Rules(unittest.TestCase):
    """Spec 15.4: every row, positive and negative."""

    def f(self, w1, w0=None, msg="entry: Ada"):
        return fails(check(world() if w0 is None else w0, w1, msg))

    def test_sh1_delete_edit_and_the_positive(self):
        w = world()
        w["live"]["Ada"].pop(1)
        self.assertIn("SH1", self.f(w))
        w = world()
        w["live"]["Ada"][1] = r("2026-11-02", "a2 edited")
        self.assertIn("SH1", self.f(w))
        self.assertEqual(self.f(append(world(), "Ada", "x")), set())

    def test_sh2_edit_date_time_author_reorder_and_insert_above(self):
        for mutate in (lambda w: w["live"]["Ben"].__setitem__(0, r("2026-11-01 10:00", "b1")),   # the time of day
                       lambda w: w["live"]["Ada"].__setitem__(0, r("2026-11-01T00:00", "a1")),   # the T
                       lambda w: w["live"]["Ada"].__setitem__(0, r("2026-11-05", "a1")),
                       lambda w: w["live"]["Ada"].reverse(),
                       lambda w: w["live"]["Ada"].insert(0, r("2026-11-20", "new on top"))):
            w = world()
            mutate(w)
            self.assertTrue(self.f(w) & {"SH1", "SH2"}, mutate)
        w = world()
        w["live"]["Ada"][0], w["live"]["Ada"][1] = w["live"]["Ada"][1], w["live"]["Ada"][0]
        self.assertIn("SH2", self.f(w))

    def test_sh2_author_cell_edit(self):
        w0 = world(live={"Ada": [r("2026-11-01", "a1", "Ada")], "Ben": [r("2026-11-02", "b1", "Ben")]}, author=True)
        w1 = copy.deepcopy(w0)
        w1["live"]["Ada"][0] = r("2026-11-01", "a1", "Ben")
        self.assertTrue(self.f(w1, w0) & {"SH1", "SH2"})

    def test_sh3_a_move_is_a_move(self):
        w0 = world()
        copy_left = archive_top(w0, "Ada", 1)
        copy_left["live"]["Ada"].insert(0, w0["live"]["Ada"][0])
        self.assertTrue({"SH3", "SH8"} <= self.f(copy_left, w0))  # (a): the copy stays live
        nontop = copy.deepcopy(w0)
        row_ = nontop["live"]["Ada"].pop(1)
        nontop["batches"] = [("Ada", "archived 2026-11-22, oldest 1 of 3", [row_])]
        nontop["index"] = [("2026-11-02", "Ada", "s")]
        self.assertTrue({"SH3", "SH2"} & self.f(nontop, w0))  # (b): not the top row
        self.assertIn("SH3", self.f(archive_top(w0, "Ada", 2, index=False), w0))  # (c): no index rows
        extra_index = copy.deepcopy(w0)
        extra_index["index"] = [("2026-11-01", "Ada", "s")]
        self.assertIn("SH3", self.f(extra_index, w0))

    def test_sh3_positive_with_a_prepended_batch(self):
        w0 = archive_top(world(), "Ada", 1)
        w1 = archive_top(w0, "Ben", 1, prepend=True)
        self.assertEqual(self.f(w1, w0), set())

    def test_sh4_archive_and_index_are_immutable(self):
        w0 = archive_top(archive_top(world(), "Ada", 2), "Ben", 2)
        for label, mutate in (
                ("delete an archived row", lambda w: w["batches"][0][2].pop()),
                ("edit an archived row", lambda w: w["batches"][0][2].__setitem__(0, r("2026-11-01", "edited"))),
                ("swap the batches", lambda w: w["batches"].reverse()),
                ("delete an index row", lambda w: w["index"].pop(0)),
                ("edit an index row", lambda w: w["index"].__setitem__(0, ("2026-11-01", "Ada", "other summary"))),
                ("reorder the index", lambda w: w["index"].reverse()),
                ("move a row between batches", lambda w: w["batches"][1][2].append(w["batches"][0][2].pop()))):
            w = copy.deepcopy(w0)
            mutate(w)
            self.assertIn("SH4", self.f(w, w0), label)
        w = copy.deepcopy(w0)
        w["batches"].insert(1, ("Ada", "later", [r("2026-11-30", "new")]))
        self.assertNotIn("SH4", self.f(w, w0))

    def test_sh4_a_swap_of_an_old_batch_of_one_party_with_the_others(self):
        w0 = archive_top(archive_top(world(), "Ada", 2), "Ben", 2)
        w1 = copy.deepcopy(w0)
        w1["batches"][0], w1["batches"][1] = w1["batches"][1], w1["batches"][0]
        self.assertIn("SH4", self.f(w1, w0))

    def test_sh5_the_writer(self):
        w1 = append(world(), "Ada", "x")
        self.assertEqual(by(check(world(), w1, "entry: Ada"))["SH5"], {"PASS"})
        self.assertEqual(by(check(world(), w1, "no declaration"))["SH5"], {"WARN"})
        self.assertEqual(by(check(world(), w1, "entry: Ben"))["SH5"], {"FAIL"})
        self.assertEqual(by(check(world(), w1, "entry: Cleo"))["SH5"], {"FAIL"})
        both = append(w1, "Ben", "y")
        self.assertEqual(by(check(world(), both, "entry: Ada"))["SH5"], {"FAIL"})
        self.assertEqual(by(check(world(), both, "entry: Ada\nstanding-author: Ben"))["SH5"], {"PASS"})
        self.assertEqual(by(check(world(), world(), "no declaration"))["SH5"], {"PASS"})

    def test_sh5_a_wrong_party_row_is_a_warn_even_with_an_author_column(self):
        w0 = world(live={"Ada": [r("2026-11-01", "a1", "Ada")], "Ben": [r("2026-11-02", "b1", "Ben")]}, author=True)
        w1 = copy.deepcopy(w0)
        w1["live"]["Ben"].append(r("2026-11-10", "x", "Ben"))  # in Ben's table, Author cell says Ben, but Ada typed it
        self.assertEqual(by(check(w0, w1, "no declaration"))["SH5"], {"WARN"})

    def test_sh6_the_file(self):
        self.assertEqual(by(check(None, world()))["SH6"], {"INFO"})  # root commit: baseline
        self.assertEqual(by(check(world(flavor=False), world()))["SH6"], {"INFO"})  # the parent was not standing
        res = check(world(), None)
        self.assertEqual(by(res)["SH6"], {"FAIL"})
        self.assertIn("SH1", fails(res))  # every row is lost too
        self.assertEqual(by(check(world(), append(world(), "Ada", "x")))["SH6"], {"PASS"})

    def test_sh8_duplicates(self):
        w0 = archive_top(world(), "Ada", 1)
        copy_back = copy.deepcopy(w0)
        copy_back["live"]["Ben"].append(w0["batches"][0][2][0])  # an archived row pasted into the other party's table
        self.assertIn("SH8", self.f(copy_back, w0, "entry: Ada\nstanding-author: Ben"))
        swap = copy.deepcopy(world())
        swap["live"]["Ada"] = [swap["live"]["Ada"][1], swap["live"]["Ada"][1]]  # [x, y] archiving x and appending a twin of y
        self.assertIn("SH8", self.f(swap))
        dup_parent = world(live={"Ada": [r("2026-11-01", "same"), r("2026-11-01", "same")], "Ben": []})
        self.assertEqual(self.f(dup_parent, dup_parent), set())  # an existing duplicate keeps its count
        three = copy.deepcopy(dup_parent)
        three["live"]["Ada"].append(r("2026-11-01", "same"))
        self.assertIn("SH8", self.f(three, dup_parent))

    def test_sh8_index_duplicates(self):
        w0 = archive_top(world(), "Ada", 1)
        w1 = copy.deepcopy(w0)
        w1["index"].append(w1["index"][0])
        self.assertIn("SH8", self.f(w1, w0))

    def test_sh8_same_date_and_text_with_different_author_cells_are_distinct(self):
        w0 = world(live={"Ada": [r("2026-11-01", "same", "Ada")], "Ben": [r("2026-11-01", "same", "Ben")]}, author=True)
        self.assertEqual(self.f(w0, w0), set())
        w1 = copy.deepcopy(w0)
        w1["live"]["Ben"].append(r("2026-11-01", "same", "Ben"))
        self.assertIn("SH8", self.f(w1, w0))
        w2 = copy.deepcopy(w0)
        w2["live"]["Ada"].append(r("2026-11-05", "fresh", "Ada"))
        self.assertEqual(self.f(w2, w0), set())
        no_col = world(live={"Ada": [r("2026-11-01", "same")], "Ben": [r("2026-11-01", "same")]})
        self.assertEqual(self.f(no_col, no_col), set())  # the parent's own duplicate is not reported again

    def test_a_new_party_section_and_a_removed_one(self):
        w1 = world(roster=("Ada", "Ben", "Cleo"))
        w1["live"]["Cleo"] = [r("2026-11-09", "c1")]
        res = check(world(), w1, "entry: Cleo")
        self.assertEqual(fails(res), set())
        w2 = world()
        del w2["live"]["Ben"]
        self.assertIn("SH1", fails(check(world(), w2)))


class Declarations(unittest.TestCase):
    def test_forms(self):
        d = cc.sh_declarations("entry: Ada\n\nbody\nstanding-author: Ben\n# standing-author: Cleo\nstanding-repair: because")
        self.assertEqual((d["authors"], d["entry"], d["repair"]), (["Ben"], "Ada", "because"))
        d = cc.sh_declarations("subject\n\n  standing-author: Ada\nstanding-repair:   \n")
        self.assertEqual((d["authors"], d["entry"], d["repair"], d["repair_empty"]), ([], None, None, True))
        self.assertEqual(cc.sh_declarations("")["authors"], [])
        self.assertEqual(cc.sh_declarations("ENTRY:   ada  ")["entry"], "ada")

    def test_case_and_spacing_of_names_match_like_roster_names(self):
        w1 = append(world(), "Ada", "x")
        self.assertEqual(by(check(world(), w1, "entry:   ADA "))["SH5"], {"PASS"})
        self.assertEqual(by(check(world(), w1, "x\n\nstanding-author:  a d a"))["SH5"], {"FAIL"})

    def test_comment_lines_are_ignored_and_the_whole_message_is_read(self):
        w1 = append(world(), "Ben", "x")
        self.assertEqual(by(check(world(), w1, "entry: Ada\n# standing-author: Ben"))["SH5"], {"FAIL"})
        self.assertEqual(by(check(world(), w1, "entry: Ada\n\nlong body\nmore\nstanding-author: Ben"))["SH5"], {"PASS"})

    def test_an_empty_reason_is_not_a_repair(self):
        w0 = world()
        w1 = copy.deepcopy(w0)
        w1["live"]["Ada"].pop(0)
        res = check(w0, w1, "fix\nstanding-repair:")
        self.assertIn("SH1", fails(res))
        self.assertIn(("SH6", "WARN"), {(c, s) for c, s, _ in res})


class Repair(unittest.TestCase):
    MSG = "fix\nstanding-repair: structural repair\nstanding-author: Ada\nstanding-author: Ben"

    def test_breaks_and_the_legitimate_cross_party_move(self):
        w0 = world()
        gone = copy.deepcopy(w0)
        gone["live"]["Ada"].pop(0)
        self.assertIn("SH1", fails(check(w0, gone, self.MSG)))
        reworded = copy.deepcopy(w0)
        reworded["live"]["Ada"][0] = r("2026-11-01", "reworded")
        self.assertIn("SH1", fails(check(w0, reworded, self.MSG)))
        dup = copy.deepcopy(w0)
        dup["live"]["Ada"].append(w0["live"]["Ada"][0])
        self.assertIn("SH8", fails(check(w0, dup, self.MSG)))
        moved = copy.deepcopy(w0)
        moved["live"]["Ben"].append(moved["live"]["Ada"].pop(0))
        self.assertEqual(fails(check(w0, moved, self.MSG)), set())

    def test_adding_the_author_column_loses_nothing(self):
        w0 = world()
        w1 = world(live={"Ada": [r(t[0], t[2], "Ada") for t in w0["live"]["Ada"]], "Ben": [r(t[0], t[2], "Ben") for t in w0["live"]["Ben"]]}, author=True)
        self.assertTrue(fails(check(w0, w1)) >= {"SH1"})
        self.assertEqual(fails(check(w0, w1, self.MSG)), set())

    def test_repair_keeps_sh4_and_sh3c_and_a_new_row_needs_a_writer(self):
        w0 = archive_top(world(), "Ada", 1)
        broken = copy.deepcopy(w0)
        broken["batches"][0][2][0] = r("2026-11-01", "edited")
        self.assertIn("SH4", fails(check(w0, broken, self.MSG)))
        nomatch = archive_top(w0, "Ben", 1, index=False)
        self.assertIn("SH3", fails(check(w0, nomatch, self.MSG)))
        new_row = append(w0, "Ben", "fresh")
        self.assertEqual(by(check(w0, new_row, "fix\nstanding-repair: x\nstanding-author: Ada"))["SH5"], {"FAIL"})
        self.assertEqual(by(check(w0, new_row, "fix\nstanding-repair: x"))["SH5"], {"WARN"})


class Recheck(unittest.TestCase):
    """The cases of review 22's re-check (rounds 2 and 3)."""

    def test_cross_party_duplicate_pastes(self):
        w = append(append(world(), "Ada", "paste", "2026-11-12"), "Ben", "paste", "2026-11-12")
        self.assertIn("SH8", fails(check(world(), w, "entry: Ada\nstanding-author: Ben")))

    def test_a_row_copied_into_another_partys_table(self):
        w0 = world(live={"Ada": [r("2026-11-01", "a1", "Ada")], "Ben": [r("2026-11-02", "b1", "Ben")]}, author=True)
        same = copy.deepcopy(w0)
        same["live"]["Ben"].append(w0["live"]["Ada"][0])
        self.assertIn("SH8", fails(check(w0, same, "entry: Ada\nstanding-author: Ben")))
        other_author = copy.deepcopy(w0)
        other_author["live"]["Ben"].append(r("2026-11-01", "a1", "Ben"))  # a new row by Ben with Ada's date and text
        res = check(w0, other_author, "entry: Ben")
        self.assertEqual(fails(res), set())
        self.assertEqual(by(res)["SH5"], {"PASS"})

    def test_a_row_copied_from_the_archive_into_a_live_table(self):
        w0 = archive_top(world(), "Ada", 1)
        w1 = copy.deepcopy(w0)
        w1["live"]["Ben"].append(w0["batches"][0][2][0])
        self.assertIn("SH8", fails(check(w0, w1, "entry: Ada\nstanding-author: Ben")))

    def test_merge_relocation_and_author_edit(self):
        w0 = world(live={"Ada": [r("2026-11-01", "a1", "Ada")], "Ben": [r("2026-11-02", "b1", "Ben")]}, author=True)
        a = append(w0, "Ada", "a2", author="Ada")
        b = append(w0, "Ben", "b2", author="Ben")
        both = append(a, "Ben", "b2", author="Ben")
        self.assertEqual(fails(cc.sh_commit_check(rev(both), [rev(a), rev(b)], "Merge")), set())
        moved = copy.deepcopy(both)
        moved["live"]["Ben"].append(moved["live"]["Ada"].pop(0))  # a parent's row now sits in the other party's table
        self.assertIn("SH1", fails(cc.sh_commit_check(rev(moved), [rev(a), rev(b)], "Merge")))
        reauthored = copy.deepcopy(both)
        reauthored["live"]["Ada"][0] = r("2026-11-01", "a1", "Ben")
        self.assertIn("SH1", fails(cc.sh_commit_check(rev(reauthored), [rev(a), rev(b)], "Merge")))
        with_repair = cc.sh_commit_check(rev(reauthored), [rev(a), rev(b)], "Merge\nstanding-repair: re-attributed\nstanding-author: Ada\nstanding-author: Ben")
        self.assertEqual(fails(with_repair), set(), with_repair)

    def test_merge_other_rules(self):
        a = archive_top(world(), "Ada", 1)
        b = append(world(), "Ben", "b4")
        merged = archive_top(append(world(), "Ben", "b4"), "Ada", 1)
        self.assertEqual(fails(cc.sh_commit_check(rev(merged), [rev(a), rev(b)], "Merge")), set())
        lost_batch = copy.deepcopy(merged)
        lost_batch["batches"] = []
        lost_batch["index"] = []
        res = cc.sh_commit_check(rev(lost_batch), [rev(a), rev(b)], "Merge")
        self.assertTrue({"SH1", "SH4"} <= fails(res))
        twice = append(merged, "Ben", "b4")
        self.assertIn("SH8", fails(cc.sh_commit_check(rev(twice), [rev(a), rev(b)], "Merge")))
        wrong_party = append(merged, "Ben", "x")
        self.assertEqual(by(cc.sh_commit_check(rev(wrong_party), [rev(a), rev(b)], "Merge\nstanding-author: Ada"))["SH5"], {"FAIL"})

    def test_merge_with_one_standing_parent_is_a_normal_commit(self):
        a = append(world(), "Ada", "a4")
        res = cc.sh_commit_check(rev(a), [rev(world(flavor=False)), rev(world())], "entry: Ada")
        self.assertEqual(fails(res), set())
        self.assertEqual(by(res)["SH2"], {"PASS"})  # SH2 runs: not a merge form

    def test_the_header_loses_its_archive_keys_and_the_files_are_still_read(self):
        w0 = archive_top(world(), "Ada", 1)
        w1 = copy.deepcopy(w0)
        w1["archive"] = False  # the header no longer names the files
        res = cc.sh_commit_check(rev(w1), [rev(w0)], "entry: Ada")
        self.assertTrue(fails(res) & {"SH1", "SH4"}, res)


class Unreadable(unittest.TestCase):
    def test_every_unreadable_side_is_sh7_and_stops(self):
        w0, w1 = world(), append(world(), "Ada", "x")
        for slot in ("standing", "archive", "index"):
            c = rev(w1)
            c[slot] = ("unreadable", "a symlink")
            c["problems"].append("the %s is unreadable (a symlink)" % slot)
            res = cc.sh_commit_check(c, [rev(w0)], "entry: Ada")
            self.assertEqual({(i, s) for i, s, _ in res}, {("SH7", "FAIL")}, slot)
        p = rev(w0)
        p["problems"].append("the archive file is unreadable (larger than 5000000 bytes)")
        self.assertEqual({i for i, _, _ in cc.sh_commit_check(rev(w1), [p], "entry: Ada")}, {"SH7"})

    def test_an_unreadable_standing_parent_blocks_even_a_non_standing_view(self):
        p = rev(world())
        p["standing"] = ("unreadable", "a submodule")
        p["problems"].append("the standing file is unreadable (a submodule)")
        self.assertEqual({i for i, _, _ in cc.sh_commit_check(rev(world()), [p], "x")}, {"SH7"})

    def test_an_internal_error_is_sh7_fail_not_an_exception(self):
        bad = rev(world())
        bad["standing"] = ("text", None)  # a hostile shape the check does not expect
        res = cc.sh_commit_check(bad, [rev(world())], "entry: Ada")
        self.assertEqual({(i, s) for i, s, _ in res}, {("SH7", "FAIL")})
        self.assertIn("internal error", res[0][2])

    def test_a_missing_archive_with_the_key_declared_is_an_empty_list_not_unreadable(self):
        w0 = world()
        self.assertEqual(fails(check(w0, append(w0, "Ada", "x"))), set())


class SidePaths(unittest.TestCase):
    def test_section_two_rules(self):
        ok = cc.sh_side_path("ch/standing.md", "arch.md")
        self.assertEqual(ok, ("ch/arch.md", None))
        self.assertEqual(cc.sh_side_path("standing.md", "sub/../x.md")[0], None)
        for bad in ("", "  ", "../x.md", "/x.md", "\\x.md", "C:\\x.md", "a:b.md", "x\x00.md", "..", "///"):
            self.assertIsNone(cc.sh_side_path("ch/s.md", bad)[0], bad)
        self.assertEqual(cc.sh_side_path("ch/s.md", "a\\b.md")[0], "ch/a/b.md")


class LoaderRejections(unittest.TestCase):
    """sh_load_rev with an injected reader: header values, fallback to the parent's values, aliasing."""

    def reader(self, files):
        return lambda repo, rev_, path: files.get(path, ("absent", ""))

    def standing(self, extra):
        return ("text", "flavor: standing\nparticipants: Ada, Ben\n" + extra + "\n\n## Updates from Ada\n\n| Date | Update |\n|---|---|\n| 2026-11-01 | a |\n")

    def test_paths_and_fallback(self):
        files = {"s.md": self.standing("archive: a.md\narchive_index: i.md"), "a.md": ("text", "# a"), "i.md": ("text", "# i")}
        parent = cc.sh_load_rev("r", "p", "s.md", reader=self.reader(files))
        self.assertEqual((parent["problems"], parent["archive"][0], parent["index"][0]), ([], "text", "text"))
        files["s.md"] = self.standing("")  # the commit's header lacks both keys: the parent's values are used
        child = cc.sh_load_rev("r", "c", "s.md", fallback=parent["values"], reader=self.reader(files))
        self.assertEqual((child["problems"], child["archive"][0]), ([], "text"))
        files["s.md"] = ("text", "participants: Ada\n")  # not standing: the fallback values are still used (a removed flavor line cannot hide the files)
        hidden = cc.sh_load_rev("r", "c", "s.md", fallback=parent["values"], reader=self.reader(files))
        self.assertFalse(hidden["header_standing"])
        self.assertEqual(hidden["archive"][0], "text")

    def test_rejected_aliased_and_unreadable(self):
        for extra, why in (("archive: ../a.md\narchive_index: i.md", "rejected"), ("archive: s.md\narchive_index: i.md", "distinct"),
                           ("archive: A.md\narchive_index: a.md", "distinct"), ("archive:\narchive_index: i.md", "rejected")):
            files = {"s.md": self.standing(extra)}
            got = cc.sh_load_rev("r", "c", "s.md", reader=self.reader(files))
            self.assertTrue(any(why in x for x in got["problems"]), (extra, got["problems"]))
        files = {"s.md": self.standing("archive: a.md\narchive_index: i.md"), "a.md": ("unreadable", "a symlink"), "i.md": ("text", "")}
        self.assertTrue(cc.sh_load_rev("r", "c", "s.md", reader=self.reader(files))["problems"])
        files = {"s.md": ("unreadable", "larger than 5000000 bytes")}
        self.assertTrue(cc.sh_load_rev("r", "c", "s.md", reader=self.reader(files))["problems"])

    def test_no_archive_keys_means_two_empty_lists_and_one_key_means_one_empty_side(self):
        got = cc.sh_load_rev("r", "c", "s.md", reader=self.reader({"s.md": self.standing("")}))
        self.assertEqual((got["problems"], got["archive"], got["index"]), ([], cc.SH_ABSENT, cc.SH_ABSENT))
        got = cc.sh_load_rev("r", "c", "s.md", reader=self.reader({"s.md": self.standing("archive: a.md"), "a.md": ("text", "#")}))
        self.assertEqual((got["problems"], got["archive"][0], got["index"]), ([], "text", cc.SH_ABSENT))


# ── Invariants and the oracle ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def random_valid_trace(rng, steps=12):
    """Yield (w_before, w_after, declaration) for legitimate steps: appends, archive passes by either party, the first archive pass."""
    w, serial = world(archive=False), 0
    for _ in range(steps):
        before, party = copy.deepcopy(w), rng.choice(["Ada", "Ben"])
        if rng.random() < 0.35 and len(w["live"][party]) >= 2:
            n = rng.randint(1, len(w["live"][party]) - 1)
            w = archive_top(w, party, n, heading="archived 2026-11-%02d" % rng.randint(10, 28), prepend=rng.random() < 0.5)
            w["archive"] = True
            yield before, w, "entry: %s" % rng.choice(["Ada", "Ben"])
        else:
            serial += 1
            w = append(w, party, "n%d" % serial, stamp="2026-12-%02d" % (1 + serial % 28))
            yield before, w, "entry: %s" % party


class Invariants(unittest.TestCase):
    def test_i8_random_valid_traces_pass_at_every_step(self):
        for seed in range(40):
            rng = random.Random(seed)
            for w0, w1, msg in random_valid_trace(rng):
                res = check(w0, w1, msg)
                self.assertEqual(fails(res), set(), (seed, res))

    OPERATORS = {
        "delete a live row": (lambda w: w["live"]["Ada"].pop(0), {"SH1", "SH2"}),
        "edit a live row": (lambda w: w["live"]["Ada"].__setitem__(1, r("2026-11-02", "edited")), {"SH1", "SH2"}),
        "edit a date cell": (lambda w: w["live"]["Ada"].__setitem__(0, r("2026-11-09", "a1")), {"SH1", "SH2"}),
        "edit the time of day": (lambda w: w["live"]["Ben"].__setitem__(0, r("2026-11-01 09:01", "b1")), {"SH1", "SH2"}),
        "insert above an old row": (lambda w: w["live"]["Ada"].insert(0, r("2026-11-20", "top")), {"SH2"}),
        "reorder two old rows": (lambda w: w["live"]["Ada"].reverse(), {"SH2"}),
        "append an exact duplicate": (lambda w: w["live"]["Ada"].append(w["live"]["Ada"][0]), {"SH8"}),
    }

    def test_i9_each_mutation_operator_fails_the_right_check(self):
        for label, (op, expected) in self.OPERATORS.items():
            w = world()
            op(w)
            self.assertTrue(fails(check(world(), w)) & expected, label)
        base = archive_top(archive_top(world(), "Ada", 2), "Ben", 1)
        operators = {
            "archive with the copy left live": (lambda w: w["live"]["Ada"].insert(0, w["batches"][0][2][0]), {"SH3", "SH8"}),
            "delete an archived row": (lambda w: w["batches"][0][2].pop(), {"SH4"}),
            "edit an archived row": (lambda w: w["batches"][0][2].__setitem__(0, r("2026-11-01", "e")), {"SH4"}),
            "delete an index row": (lambda w: w["index"].pop(), {"SH4"}),
            "reorder the batches": (lambda w: w["batches"].reverse(), {"SH4"}),
            "index row with no move": (lambda w: w["index"].append(("2026-11-30", "Ada", "x")), {"SH3"}),
            "move between batches": (lambda w: w["batches"][1][2].append(w["batches"][0][2].pop()), {"SH4"}),
        }
        for label, (op, expected) in operators.items():
            w = copy.deepcopy(base)
            op(w)
            self.assertTrue(fails(check(base, w)) & expected, label)
        for label, kw in (("remove the flavor line and a row", dict(flavor=False)),):
            w = world(**kw)
            w["live"]["Ada"].pop(0)
            self.assertIn("SH1", fails(check(world(), w)), label)

    def test_i9_archive_without_an_index_row_and_a_non_top_row(self):
        self.assertIn("SH3", fails(check(world(), archive_top(world(), "Ada", 2, index=False))))

    def test_i10_oracle_agrees_with_the_check_on_random_pairs(self):
        rng = random.Random(7)
        agreed = 0
        for _ in range(400):
            w0 = random_world(rng)
            w1 = random_edit(rng, w0)
            decl = random_decl(rng)
            got = fails(cc.sh_commit_check(rev(w1), [rev(w0)], decl_message(decl)))
            want = oracle_fail_set(w0, w1, decl)
            self.assertEqual(got, want, (decl, w0, w1))
            agreed += 1
        self.assertEqual(agreed, 400)

    def test_i11_hostile_input_never_raises_and_finishes(self):
        hostile = ["", "\x00\x01\x02" * 50, " " * 5000 + "| 2026-11-01 | x |", "```\n## Updates from Ada\n| 2026-11-01 | x |", "~~~\n```\n~~~",
                   "\ufeffflavor: standing\n## Updates from Ada\n| Date | Update |\n|---|---|\n| 2026-11-01 | a |\r\n", "| 2026-11-01 | " + "x" * 200000 + " |",
                   "flavor: standing\n" + "## Updates from Ada\n" * 500]
        for h in hostile:
            for slot in ("standing", "archive", "index"):
                c = rev(world())
                c[slot] = ("text", h)
                res = cc.sh_commit_check(c, [rev(world())], "entry: Ada")
                self.assertTrue(res and all(len(x) == 3 for x in res))
        big = "flavor: standing\nparticipants: Ada, Ben\n\n## Updates from Ada\n\n| Date | Update |\n|---|---|\n" + "| 2026-11-01 | row |\n" * 120000
        c, p = rev(world()), rev(world())
        c["standing"] = ("text", big)
        self.assertTrue(cc.sh_commit_check(c, [p], "entry: Ada"))


def random_world(rng):
    parties = ["Ada", "Ben"]
    live = {p: [r("2026-11-%02d" % rng.randint(1, 20), rng.choice("abc") + str(rng.randint(0, 2))) for _ in range(rng.randint(0, 4))] for p in parties}
    w = world(live=live)
    for p in parties:
        if len(w["live"][p]) >= 2 and rng.random() < 0.4:
            w = archive_top(w, p, rng.randint(1, len(w["live"][p]) - 1), heading="h%d" % rng.randint(0, 3), prepend=rng.random() < 0.5)
    return w


def random_edit(rng, w0):
    w = copy.deepcopy(w0)
    for _ in range(rng.randint(0, 3)):
        op = rng.choice(["append", "delete", "edit", "swap", "archive", "dup", "idx_del", "batch_edit", "batch_rev", "idx_add", "noop"])
        p = rng.choice(["Ada", "Ben"])
        L = w["live"][p]
        if op == "append":
            L.append(r("2026-12-%02d" % rng.randint(1, 20), rng.choice("abcd") + str(rng.randint(0, 2))))
        elif op == "delete" and L:
            L.pop(rng.randrange(len(L)))
        elif op == "edit" and L:
            L[rng.randrange(len(L))] = r("2026-11-%02d" % rng.randint(1, 20), rng.choice("abc") + str(rng.randint(0, 2)))
        elif op == "swap" and len(L) >= 2:
            i, j = rng.sample(range(len(L)), 2)
            L[i], L[j] = L[j], L[i]
        elif op == "archive" and len(L) >= 2:
            w = archive_top(w, p, rng.randint(1, len(L) - 1), heading="n%d" % rng.randint(0, 9), index=rng.random() < 0.8, prepend=rng.random() < 0.5)
        elif op == "dup" and L:
            L.append(L[rng.randrange(len(L))])
        elif op == "idx_del" and w["index"]:
            w["index"].pop(rng.randrange(len(w["index"])))
        elif op == "batch_edit" and w["batches"] and w["batches"][0][2]:
            w["batches"][0][2][0] = r("2026-11-%02d" % rng.randint(1, 20), "z")
        elif op == "batch_rev" and len(w["batches"]) >= 2:
            w["batches"].reverse()
        elif op == "idx_add":
            w["index"].append(("2026-11-%02d" % rng.randint(1, 20), rng.choice(["Ada", "Ben"]), "s"))
    return w


def random_decl(rng):
    return {"authors": rng.sample(["Ada", "Ben", "Cleo"], rng.randint(0, 2)), "repair": rng.choice([None, None, "because"])}


def decl_message(d):
    return "x\n" + "".join("standing-author: %s\n" % a for a in d["authors"]) + ("standing-repair: %s\n" % d["repair"] if d["repair"] else "")


def oracle_fail_set(w0, w1, decl):
    """The FAIL set by the spec's words, element by element: no Counter, no scanner, no shared code with the check. Rows are (stamp, author, text)."""
    repair = decl["repair"] is not None

    def key(t):
        return (t[0], t[2]) if repair else t

    def count(seq, x):
        n = 0
        for y in seq:
            if y == x:
                n += 1
        return n

    def pooled(w):
        out = []
        for p in w["live"]:
            out += [key(t) for t in w["live"][p]]
        for b in w["batches"]:
            out += [key(t) for t in b[2]]
        return out

    fail = set()
    old_b, new_b = w0["batches"], w1["batches"]
    pos, newb = 0, []
    for b in new_b:
        if pos < len(old_b) and b == old_b[pos]:
            pos += 1
        else:
            newb.append(b)
    sh4 = pos != len(old_b)
    old_i, new_i = w0["index"], w1["index"]
    pos, newi = 0, []
    for x in new_i:
        if pos < len(old_i) and x == old_i[pos]:
            pos += 1
        else:
            newi.append(x)
    sh4 = sh4 or pos != len(old_i)
    if sh4:
        fail.add("SH4")
    parties = set(w0["live"]) | set(w1["live"]) | {b[0] for b in old_b + new_b}
    p0, p1 = pooled(w0), pooled(w1)
    if repair:
        for x in p0:
            if count(p1, x) < count(p0, x):
                fail.add("SH1")
        pdates = [t[0][:10] for b in newb for t in b[2]]
        idates = [x[0] for x in newi]
        for d in set(pdates) | set(idates):
            if count(pdates, d) != count(idates, d):
                fail.add("SH3")
    else:
        for p in parties:
            l0, l1 = w0["live"].get(p, []), w1["live"].get(p, [])
            newrows = [t for b in newb if b[0] == p for t in b[2]]
            m = 0
            leftover = []  # one entry per row that left the live table
            for t in l0:
                if count(l0, t) > count(l1, t) and count(leftover, t) < count(l0, t) - count(l1, t):
                    leftover.append(t)
                    m += 1
            for t in leftover:
                if count(newrows, t) < count(leftover, t):
                    fail.add("SH1")
            for t in newrows:
                if count(leftover, t) < count(newrows, t):
                    fail.add("SH3")
            if m and any(count(l0[:m], t) != count(leftover, t) for t in l0[:m] + leftover):
                fail.add("SH3")
            keep = len(l0) - m
            if l1[:keep] != l0[m:]:
                fail.add("SH2")
        pdates = [(b[0], t[0][:10]) for b in newb for t in b[2]]
        idates = [(x[1], x[0]) for x in newi]
        for d in set(pdates) | set(idates):
            if count(pdates, d) != count(idates, d):
                fail.add("SH3")
    for x in p1:
        if count(p1, x) > max(1, count(p0, x)):
            fail.add("SH8")
    for x in new_i:
        if count(new_i, x) > max(1, count(old_i, x)):
            fail.add("SH8")
    # SH5: a new row (beyond the parent's count) in a party's live table whose party is not declared
    declared = [a.casefold() for a in decl["authors"]]
    roster = [x.casefold() for x in w1["roster"]]
    changed = []
    for p in w1["live"]:
        for t in w1["live"][p]:
            if count(p0, key(t)) == 0 and p.casefold() not in changed:
                changed.append(p.casefold())
    if declared and (any(d not in roster for d in declared) or any(c not in declared for c in changed)):
        fail.add("SH5")
    return fail


class GitBase(unittest.TestCase):
    """A temporary repository and helpers (spec 15.7, 15.10)."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = self._tmp.name
        self.g("init", "-q")
        self.g("config", "user.name", "Test")
        self.g("config", "user.email", "t@example.invalid")
        self.g("config", "core.autocrlf", "false")
        self.g("config", "commit.gpgsign", "false")
        self.w = world()

    def tearDown(self):
        self._tmp.cleanup()

    def g(self, *args, check=True):
        import subprocess
        p = subprocess.run(["git", "-C", self.repo] + list(args), capture_output=True, text=True, encoding="utf-8")
        if check and p.returncode != 0:
            raise AssertionError("git %s: %s" % (" ".join(args), p.stderr))
        return p.stdout

    def write(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def commit(self, msg, w=None, standing="s.md"):
        w = self.w if w is None else w
        self.w = w
        self.write(standing, standing_text(w))
        if w["archive"] and w["batches"]:
            self.write("arch.md", archive_text(w))
        if w["archive"] and w["index"]:
            self.write("idx.md", index_text(w))
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg)
        return self.g("rev-parse", "HEAD").strip()

    def run_history(self, rel="s.md"):
        return cc.sh_history(self.repo, rel)


class GitWiring(GitBase):
    def test_git_object_reads_mode_and_size_first(self):
        self.commit("root")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "s.md")[0], "text")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "nope.md"), ("absent", ""))
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "no/such/dir.md"), ("absent", ""))
        self.assertEqual(cc.sh_git_object(self.repo, "", "s.md")[0], "text")
        self.assertEqual(cc.sh_git_object(self.repo, "", "nope.md"), ("absent", ""))
        self.assertEqual(cc.sh_git_object(self.repo, "no-such-rev", "s.md")[0], "unreadable")
        sha = self.g("hash-object", "-w", "s.md").strip() if False else self.g("rev-parse", "HEAD:s.md").strip()
        self.g("update-index", "--add", "--cacheinfo", "120000,%s,link.md" % sha)
        self.g("update-index", "--add", "--cacheinfo", "160000,%s,sub.md" % self.g("rev-parse", "HEAD").strip())
        self.assertEqual(cc.sh_git_object(self.repo, "", "link.md"), ("unreadable", "a symlink"))
        self.assertEqual(cc.sh_git_object(self.repo, "", "sub.md"), ("unreadable", "a submodule"))
        self.g("commit", "-q", "-m", "special modes")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "link.md"), ("unreadable", "a symlink"))
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "sub.md"), ("unreadable", "a submodule"))
        self.write("dir/x.md", "x")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "dir")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "dir")[0], "unreadable")

    def test_git_object_refuses_a_large_file_before_reading_it(self):
        self.write("big.md", "x" * (cc.SG_MAX_FILE_BYTES + 10))
        self.g("add", "-A")
        self.assertEqual(cc.sh_git_object(self.repo, "", "big.md")[0], "unreadable")
        self.g("commit", "-q", "-m", "big")
        got = cc.sh_git_object(self.repo, "HEAD", "big.md")
        self.assertEqual(got[0], "unreadable")
        self.assertIn("larger", got[1])

    def test_git_object_never_reads_the_working_tree(self):
        self.commit("root")
        self.write("s.md", "changed in the working tree only")
        self.assertNotIn("changed in the working tree", cc.sh_git_object(self.repo, "HEAD", "s.md")[1])
        self.assertNotIn("changed in the working tree", cc.sh_git_object(self.repo, "", "s.md")[1])

    def test_literal_pathspec_a_glob_in_a_name_is_not_a_pattern(self):
        self.commit("root")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "*.md"), ("absent", ""))
        self.assertEqual(cc.sh_git_object(self.repo, "", "s.m?"), ("absent", ""))

    def test_history_over_a_real_sequence(self):
        self.commit("root")
        self.commit("entry: Ada", append(self.w, "Ada", "a4"))
        self.commit("entry: Ben", archive_top(self.w, "Ben", 2))
        silent = copy.deepcopy(self.w)
        silent["live"]["Ada"].pop(0)
        self.commit("entry: Ada", silent)
        res = self.run_history()
        verdicts = [by(x[1]) for x in res]
        self.assertEqual(len(res), 4)
        self.assertEqual(verdicts[0]["SH6"], {"INFO"})
        self.assertEqual(fails(res[1][1]), set())
        self.assertEqual(fails(res[2][1]), set())
        self.assertIn("SH1", fails(res[3][1]))

    def test_history_follows_a_rename_and_checks_it_unchanged(self):
        self.commit("root")
        self.commit("entry: Ada", append(self.w, "Ada", "a4"))
        self.g("mv", "s.md", "t.md")
        self.g("commit", "-q", "-m", "rename")
        res = self.run_history("t.md")
        self.assertEqual(len(res), 3)
        self.assertEqual(fails(res[2][1]), set(), res[2])
        self.assertEqual(by(res[2][1])["SH1"], {"PASS"})

    def test_history_includes_an_archive_only_commit(self):
        self.commit("root")
        self.commit("entry: Ben", archive_top(self.w, "Ben", 2))
        self.write("arch.md", archive_text(self.w).replace("b1", "b1 edited"))
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "tidy the archive")
        res = self.run_history()
        self.assertEqual(len(res), 3)
        self.assertIn("SH4", fails(res[2][1]))

    def test_history_walks_an_archive_that_was_repointed(self):
        self.commit("root")
        self.commit("entry: Ben", archive_top(self.w, "Ben", 2))
        old_arch = archive_text(self.w)
        w = copy.deepcopy(self.w)
        self.write("arch2.md", old_arch)
        self.write("s.md", standing_text(w).replace("archive: arch.md", "archive: arch2.md"))
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "repoint the archive, rows copied")
        self.write("arch.md", "# the old archive, now unrelated\n")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "touch the old archive only")
        res = self.run_history()
        self.assertEqual(len(res), 4)  # the old archive's own commits are found from the earlier header
        self.assertEqual(fails(res[2][1]), set(), res[2])

    def test_precommit_staged_cases(self):
        self.commit("root")
        self.write("other.md", "not a standing file")
        self.g("add", "other.md")
        self.assertEqual(cc.sh_precommit(self.repo, "entry: Ada"), [])  # an unrelated staged file: no output
        self.g("reset", "-q")
        w1 = append(self.w, "Ada", "a4")
        self.write("s.md", standing_text(w1))
        self.g("add", "s.md")
        got = cc.sh_precommit(self.repo, "entry: Ada")
        self.assertEqual([p for p, _ in got], ["s.md"])
        self.assertEqual(fails(got[0][1]), set())
        got = cc.sh_precommit(self.repo, "entry: Ben")  # the whole message is read, the wrong declared writer fails
        self.assertEqual(fails(got[0][1]), {"SH5"})
        self.g("commit", "-q", "-m", "entry: Ada")
        self.w = w1

    def test_precommit_main_file_staged_only(self):
        self.commit("root")
        self.commit("entry: Ben", archive_top(self.w, "Ben", 2))
        silent = copy.deepcopy(self.w)
        silent["live"]["Ada"].pop(0)
        self.write("s.md", standing_text(silent))
        self.g("add", "s.md")
        got = cc.sh_precommit(self.repo, "entry: Ada")
        self.assertIn("SH1", fails(got[0][1]))

    def test_precommit_archive_only_and_index_only(self):
        self.commit("root")
        self.commit("entry: Ben", archive_top(self.w, "Ben", 2))
        self.write("arch.md", archive_text(self.w).replace("b1", "b1 edited"))
        self.g("add", "arch.md")
        got = cc.sh_precommit(self.repo, "x")
        self.assertEqual([p for p, _ in got], ["s.md"])
        self.assertIn("SH4", fails(got[0][1]))
        self.g("reset", "-q")
        self.write("arch.md", archive_text(self.w))
        self.write("idx.md", index_text(self.w).replace("summary of", "other words for"))
        self.g("add", "idx.md")
        self.assertIn("SH4", fails(cc.sh_precommit(self.repo, "x")[0][1]))

    def test_precommit_rename_of_the_standing_file(self):
        self.commit("root")
        self.g("mv", "s.md", "t.md")
        got = cc.sh_precommit(self.repo, "rename")
        self.assertEqual([p for p, _ in got], ["t.md"])
        self.assertEqual(fails(got[0][1]), set(), got)

    def test_precommit_first_commit_has_no_head(self):
        self.write("s.md", standing_text(self.w))
        self.g("add", "s.md")
        got = cc.sh_precommit(self.repo, "root")
        self.assertEqual([p for p, _ in got], ["s.md"])
        self.assertEqual(by(got[0][1])["SH6"], {"INFO"})

    def test_a_merge_commit_in_history_uses_the_merge_form(self):
        self.commit("root")
        base = self.w
        self.g("checkout", "-q", "-b", "side")
        self.commit("entry: Ben", append(base, "Ben", "b4"))
        self.g("checkout", "-q", "-")
        self.commit("entry: Ada", append(base, "Ada", "a4"))
        self.g("merge", "-q", "--no-commit", "side", check=False)
        merged = append(append(base, "Ada", "a4"), "Ben", "b4")
        self.write("s.md", standing_text(merged))
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "Merge side")
        res = self.run_history()
        self.assertEqual(fails(res[-1][1]), set(), res[-1])
        self.assertIn(("SH6", "INFO"), {(c, s) for c, s, _ in res[-1][1]})


class MutationReadings(unittest.TestCase):
    """Cases added after the mutation pass: each pins behaviour a survivor showed was unpinned (see the harness README)."""

    def test_name_status_parsing(self):
        out = "M\0a.md\0R100\0old.md\0new.md\0A\0x.md\0D\0gone.md\0"
        self.assertEqual(cc.sh_name_status(out), [("M", "a.md", "a.md"), ("R", "old.md", "new.md"), ("A", "x.md", "x.md"), ("D", "gone.md", "gone.md")])
        self.assertEqual(cc.sh_name_status(""), [])
        self.assertEqual(cc.sh_name_status(None), [])
        self.assertEqual(cc.sh_name_status("R100\0only-one\0"), [])  # a truncated record is dropped, never read past the end

    def test_side_paths_keep_only_well_formed_ones(self):
        text = "flavor: standing\narchive: ../x.md\narchive_index: idx.md\n"
        self.assertEqual(cc.sh_side_paths("d/s.md", text), ["d/idx.md"])
        self.assertEqual(cc.sh_side_paths("d/s.md", "participants: A\narchive: a.md\n"), [])  # not a standing header

    def test_is_standing(self):
        self.assertFalse(cc.sh_is_standing(None))
        self.assertTrue(cc.sh_is_standing("flavor: Standing\n"))
        self.assertFalse(cc.sh_is_standing("flavor: review\n"))

    def test_repair_sh3c_pools_by_the_calendar_date_even_for_a_timed_row(self):
        w0 = world()  # Ben's first row is "2026-11-01 09:00"
        w1 = archive_top(w0, "Ben", 1)
        res = check(w0, w1, "fix\nstanding-repair: archive pass with a repair line\nstanding-author: Ada\nstanding-author: Ben")
        self.assertEqual(fails(res), set(), res)
        self.assertEqual(by(res)["SH3"], {"PASS"})

    def test_merge_index_row_edit_with_the_same_log_key_is_sh4(self):
        a = archive_top(world(), "Ada", 1)
        b = append(world(), "Ben", "b4")
        merged = archive_top(append(world(), "Ben", "b4"), "Ada", 1)
        edited = copy.deepcopy(merged)
        d, log, summary = edited["index"][0]
        edited["index"][0] = (d, log, summary + " (edited)")
        self.assertIn("SH4", fails(cc.sh_commit_check(rev(edited), [rev(a), rev(b)], "Merge")))

    def test_merge_with_a_repair_line_reports_it(self):
        a, b = append(world(), "Ada", "a4"), append(world(), "Ben", "b4")
        both = append(a, "Ben", "b4")
        res = cc.sh_commit_check(rev(both), [rev(a), rev(b)], "Merge\nstanding-repair: merge repair\nstanding-author: Ada")
        self.assertEqual(fails(res), set(), res)
        self.assertIn(("SH6", "INFO"), {(c, s) for c, s, _ in res if "declared repair" in _})

    def test_dates_helper(self):
        rows = [("2026-11-0%d 09:00" % d, None, "x") for d in (1, 2, 3, 4)]
        self.assertEqual(cc.sh_dates(rows), "2026-11-01, 2026-11-02, 2026-11-03, ...")
        self.assertEqual(cc.sh_dates(rows[:3]), "2026-11-01, 2026-11-02, 2026-11-03")

    def test_declared_repair_prints_its_statuses(self):
        w0 = world()
        moved = copy.deepcopy(w0)
        moved["live"]["Ben"].append(moved["live"]["Ada"].pop(0))
        res = check(w0, moved, "fix\nstanding-repair: re-filed\nstanding-author: Ada\nstanding-author: Ben")
        got = {(c, s) for c, s, _ in res}
        self.assertTrue({("SH1", "PASS"), ("SH2", "INFO"), ("SH6", "INFO"), ("SH6", "PASS"), ("SH3", "PASS"), ("SH8", "PASS")} <= got, got)

    def test_a_parents_existing_duplicate_index_row_is_not_reported_again(self):
        w0 = archive_top(world(), "Ada", 1)
        w0["index"].append(w0["index"][0])
        self.assertEqual(fails(check(w0, w0)), set())
        three = copy.deepcopy(w0)
        three["index"].append(w0["index"][0])
        self.assertIn("SH8", fails(check(w0, three)))

    def test_merge_statuses_and_index_rules(self):
        a = archive_top(world(), "Ada", 1)
        b = append(world(), "Ben", "b4")
        merged = archive_top(append(world(), "Ben", "b4"), "Ada", 1)
        res = cc.sh_commit_check(rev(merged), [rev(a), rev(b)], "Merge")
        self.assertEqual({(c, s) for c, s, _ in res if c in ("SH1", "SH4", "SH5", "SH8")}, {("SH1", "PASS"), ("SH4", "PASS"), ("SH5", "PASS"), ("SH8", "PASS")})
        index_only = copy.deepcopy(merged)
        index_only["index"] = []  # the batches are kept, the index rows are lost
        self.assertIn("SH4", fails(cc.sh_commit_check(rev(index_only), [rev(a), rev(b)], "Merge")))
        batches_only = copy.deepcopy(merged)
        batches_only["batches"] = []
        self.assertIn("SH4", fails(cc.sh_commit_check(rev(batches_only), [rev(a), rev(b)], "Merge")))
        dup_index = copy.deepcopy(merged)
        dup_index["index"].append(merged["index"][0])
        self.assertIn("SH8", fails(cc.sh_commit_check(rev(dup_index), [rev(a), rev(b)], "Merge")))
        parent_dup = copy.deepcopy(a)
        parent_dup["index"].append(a["index"][0])
        keeps = copy.deepcopy(parent_dup)
        self.assertEqual(fails(cc.sh_commit_check(rev(keeps), [rev(parent_dup), rev(a)], "Merge")), set())  # the largest parent count is the bound

    def test_declared_names_are_checked_against_the_participants_line(self):
        w0 = world(roster=("Ada",))
        w1 = append(w0, "Ben", "x")  # Ben has a section but is not a participant
        self.assertEqual(by(check(w0, w1, "entry: Ben"))["SH5"], {"FAIL"})

    def test_a_party_with_only_an_archive_batch_is_still_a_party(self):
        w0 = world()
        w1 = copy.deepcopy(w0)
        w1["batches"] = [("Cleo", "archived 2026-11-22, oldest 1 of 1", [r("2026-11-05", "c1")])]
        w1["index"] = [("2026-11-05", "Cleo", "s")]
        self.assertIn("SH3", fails(check(w0, w1, "entry: Ada")))

    def test_a_removed_declaration_does_not_also_pass_sh6(self):
        w1 = world(flavor=False)
        self.assertEqual(by(check(world(), w1))["SH6"], {"WARN"})
        self.assertEqual(by(check(world(), None))["SH6"], {"FAIL"})

    def test_loader_marks_a_standing_header(self):
        files = {"s.md": ("text", "flavor: standing\nparticipants: A, B\n")}
        got = cc.sh_load_rev("r", "c", "s.md", reader=lambda repo, rev_, path: files.get(path, ("absent", "")))
        self.assertTrue(got["header_standing"])
        self.assertFalse(cc.sh_load_rev("r", "c", "t.md", reader=lambda repo, rev_, path: files.get(path, ("absent", "")))["header_standing"])


class GitReadings(GitBase):
    """More temporary-repository cases from the mutation pass."""
    def test_index_path_that_is_a_directory_is_absent(self):
        self.commit("root")
        self.write("dir/x.md", "x")
        self.g("add", "dir/x.md")
        self.assertEqual(cc.sh_git_object(self.repo, "", "dir"), ("absent", ""))

    def test_unmerged_index_path_is_unreadable(self):
        self.commit("root")
        sha = self.g("rev-parse", "HEAD:s.md").strip()
        info = "".join("100644 %s %d\tconflict.md\n" % (sha, stage) for stage in (1, 2, 3))
        import subprocess
        subprocess.run(["git", "-C", self.repo, "update-index", "--index-info"], input=info.encode(), check=True)
        got = cc.sh_git_object(self.repo, "", "conflict.md")
        self.assertEqual(got[0], "unreadable")
        self.assertIn("unmerged", got[1])

    def test_history_rename_keeps_the_old_name_checks(self):
        self.commit("root")
        self.commit("entry: Ada", append(self.w, "Ada", "a4"))
        self.g("mv", "s.md", "t.md")
        self.g("commit", "-q", "-m", "rename")
        res = self.run_history("t.md")
        self.assertEqual(by(res[1][1])["SH1"], {"PASS"})  # read at the OLD name
        self.assertEqual(by(res[2][1])["SH1"], {"PASS"})

    def test_precommit_rename_runs_the_row_checks(self):
        self.commit("root")
        self.g("mv", "s.md", "t.md")
        got = cc.sh_precommit(self.repo, "rename")
        self.assertEqual(by(got[0][1])["SH1"], {"PASS"})
        self.assertEqual(by(got[0][1])["SH6"], {"PASS"})

    def test_precommit_with_several_staged_entries(self):
        self.commit("root")
        w1 = append(self.w, "Ada", "a4")
        self.write("s.md", standing_text(w1))
        self.write("new.md", "unrelated")
        self.write("other/readme.md", "x")
        self.g("add", "-A")
        got = cc.sh_precommit(self.repo, "entry: Ada")
        self.assertEqual([p for p, _ in got], ["s.md"])
        self.assertEqual(fails(got[0][1]), set())


class PassFiveReadings(unittest.TestCase):
    """Pass 5 (the pure-function mutants): the batch heading is part of a batch's identity (spec 15.2); the merge form's roster fallback is the FIRST
    parent's (15.4a); the row counts printed in a FAIL are right (a wrong number misleads the person reading it)."""
    def _with_text(self, w, extra_header="", footer=""):
        rv = rev(w)
        text = standing_text(w).replace("lifecycle: unbounded", "lifecycle: unbounded" + extra_header, 1) + footer
        rv["standing"] = ("text", text)
        return rv

    def test_r3_r4_a_stale_footer_and_an_overdue_archive_are_shown_at_commit_time_as_warn_never_fail(self):
        w0 = world()
        w1 = append(w0, "Ada", "a4", stamp="2026-12-01")
        foot = "\n*Last updated: 2026-11-03*\n"
        res = cc.sh_commit_check(self._with_text(w1, footer=foot), [self._with_text(w0, footer=foot)], "entry: Ada")
        self.assertEqual(fails(res), set())
        self.assertIn("at commit time: the footer is stale", [d for c, s, d in res if c == "SG6" and s == "WARN"][0])
        res = cc.sh_commit_check(self._with_text(w1, extra_header="\narchive_threshold: 3"), [self._with_text(w0, extra_header="\narchive_threshold: 3")], "entry: Ada")
        self.assertEqual(fails(res), set())
        self.assertIn("archive due", [d for c, s, d in res if c == "SG4" and s == "WARN"][0])
        quiet = cc.sh_commit_check(self._with_text(w1), [self._with_text(w0)], "entry: Ada")  # no footer, default threshold: nothing to say
        self.assertFalse({c for c, s, _ in quiet if c in ("SG4", "SG6") and s == "WARN"})

    def test_r11_removing_the_flavor_header_does_not_silence_the_commit_time_advisories(self):
        w0 = world()
        w1 = append(w0, "Ada", "a4", stamp="2026-12-01")
        foot = "\n*Last updated: 2026-11-03*\n"
        p = self._with_text(w0, footer=foot)
        c = self._with_text(w1, footer=foot)
        c["standing"] = ("text", c["standing"][1].replace("flavor: standing", "# flavor removed", 1))
        c["header_standing"] = False
        res = cc.sh_commit_check(c, [p], "entry: Ada")
        self.assertIn("SH6", {i for i, _, _ in res})  # the removal itself is reported
        self.assertTrue([d for i, s, d in res if i == "SG6" and s == "WARN"])
        none_standing = self._with_text(w0, footer=foot)
        none_standing["header_standing"] = False  # neither side standing: nothing to advise about
        self.assertEqual(cc.sh_commit_time_warnings(c, [none_standing]), [])

    def test_r3_r4_an_unreadable_commit_adds_no_advisories(self):
        p = rev(world())
        p["problems"] = ["x"]
        got = cc.sh_commit_check(self._with_text(world(), footer="\n*Last updated: 2020-01-01*\n"), [p], "x")
        self.assertEqual({i for i, _, _ in got}, {"SH7"})

    def test_an_edited_archive_batch_heading_is_an_edit_of_the_batch(self):
        w0 = archive_top(world(), "Ben", 2)
        w1 = copy.deepcopy(w0)
        party, heading, rows = w1["batches"][0]
        w1["batches"][0] = (party, heading.replace("of 3", "of 9"), rows)
        self.assertNotEqual(w0["batches"][0][1], w1["batches"][0][1])
        self.assertIn("SH4", fails(check(w0, w1)))
        self.assertEqual(fails(check(w0, w0)), set())

    def test_the_merge_roster_fallback_is_the_first_parents(self):
        a = world(roster=("Ada", "Ben"))
        b = world(roster=("Ada", "Ben", "Cleo"))
        merged = world(live={"Ada": a["live"]["Ada"], "Ben": a["live"]["Ben"], "Cleo": [r("2026-11-10", "c1")]}, roster=())
        res = cc.sh_commit_check(rev(merged), [rev(a), rev(b)], "Merge\nstanding-author: Cleo")
        self.assertEqual(by(res)["SH5"], {"FAIL"})
        self.assertIn("not a participant", [d for c, s, d in res if c == "SH5"][0])

    def test_a_repair_names_how_many_rows_are_gone(self):
        w0 = world(live={"Ada": [r("2026-11-01", "a1"), r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        w1 = world(live={"Ada": [r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        res = check(w0, w1, "fix\nstanding-repair: x\nstanding-author: Ada\nstanding-author: Ben")
        self.assertIn("declared repair: 1 row(s) are no longer present", [d for c, s, d in res if c == "SH1" and s == "FAIL"][0])

    def test_a_duplicate_names_how_many_rows_it_added(self):
        w0 = world()
        w1 = copy.deepcopy(w0)
        w1["live"]["Ada"] += [w0["live"]["Ada"][0]] * 2
        res = check(w0, w1, "entry: Ada")
        self.assertIn("duplicate row(s): 2 row(s) now appear more often", [d for c, s, d in res if c == "SH8" and s == "FAIL"][0])

    def test_a_merge_names_how_many_rows_are_missing_or_repeated(self):
        dup = world(live={"Ada": [r("2026-11-01", "a1"), r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        one = world(live={"Ada": [r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        res = cc.sh_commit_check(rev(one), [rev(dup), rev(one)], "Merge")
        self.assertIn("merge: 1 row(s) of a parent are missing", [d for c, s, d in res if c == "SH1" and s == "FAIL"][0])
        a = world()
        triple = copy.deepcopy(a)
        triple["live"]["Ada"] += [a["live"]["Ada"][0]] * 2
        res = cc.sh_commit_check(rev(triple), [rev(a), rev(a)], "Merge")
        self.assertIn("merge: duplicate row(s): 2 row(s) appear more often", [d for c, s, d in res if c == "SH8" and s == "FAIL"][0])


    def test_a_merge_names_the_parent_that_lost_something(self):
        a = world()
        arch = archive_top(world(), "Ada", 1)
        res = cc.sh_commit_check(rev(a), [rev(arch), rev(a)], "Merge")  # parent 1 has the archive, the merge has none
        self.assertIn("of parent 1 is not kept whole", [d for c, s, d in res if c == "SH4" and s == "FAIL"][0])
        res = cc.sh_commit_check(rev(a), [rev(a), rev(arch)], "Merge")
        self.assertIn("of parent 2 is not kept whole", [d for c, s, d in res if c == "SH4" and s == "FAIL"][0])
        one = world(live={"Ada": [r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        dup = world(live={"Ada": [r("2026-11-01", "a1"), r("2026-11-01", "a1")], "Ben": [r("2026-11-01", "b1")]})
        for parents, label in (([dup, one], "parent 1, Ada"), ([one, dup], "parent 2, Ada")):
            res = cc.sh_commit_check(rev(one), [rev(p) for p in parents], "Merge")
            self.assertIn("per party: " + label, [d for c, s, d in res if c == "SH1" and s == "FAIL"][0])

    def test_sh4_says_which_side_of_the_archive_broke(self):
        w0 = archive_top(world(), "Ben", 2)
        edited_batch = copy.deepcopy(w0)
        edited_batch["batches"][0][2][0] = r("2026-11-01 09:00", "b1 edited")
        edited_index = copy.deepcopy(w0)
        edited_index["index"][0] = (edited_index["index"][0][0], edited_index["index"][0][1], "another summary")
        both = copy.deepcopy(edited_batch)
        both["index"] = edited_index["index"]
        for w1, phrase in ((edited_batch, "(an archive batch)"), (edited_index, "(an index row)"), (both, "(an archive batch and an index row)")):
            sh4 = [d for c, s, d in check(w0, w1) if c == "SH4" and s == "FAIL"]
            self.assertEqual(len(sh4), 1, phrase)
            self.assertIn(phrase, sh4[0])


class BuildReviewReadings(GitBase):
    """Review 23 (the build review, by a different model): R1, R2, R5, R6, R7 and R8, each pinned the way the reviewer asked."""
    def _write_all(self, w, header=None):
        text = standing_text(w)
        self.write("s.md", text.replace("flavor: standing", header, 1) if header else text)
        if w["archive"] and w["batches"]:
            self.write("arch.md", archive_text(w))
        if w["archive"] and w["index"]:
            self.write("idx.md", index_text(w))

    def test_r1_precommit_finds_a_standing_header_in_every_form_the_parser_accepts(self):
        for header in ("Flavor: Standing", "FLAVOR:   STANDING", "  flavor: standing", "**flavor**: standing"):
            with self.subTest(header=header):
                self.assertEqual(cc.header_raw(standing_text(world()).replace("flavor: standing", header, 1), "flavor").lower(), "standing")
                self.g("reset", "-q", check=False)
                self._write_all(world(), header)
                self.g("add", "s.md")
                got = cc.sh_precommit(self.repo, "root")  # no commit yet: a baseline, but the file IS checked
                self.assertEqual([p for p, _ in got], ["s.md"])
                self.assertEqual(by(got[0][1])["SH6"], {"INFO"})

    def test_r1_an_archive_only_edit_under_a_mixed_case_header_is_checked(self):
        w0 = archive_top(world(), "Ben", 2)
        self._write_all(w0, "Flavor: Standing")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "root")
        self.write("arch.md", archive_text(w0).replace("b1", "b1 edited"))
        self.g("add", "arch.md")
        got = cc.sh_precommit(self.repo, "x")
        self.assertEqual([p for p, _ in got], ["s.md"])
        self.assertIn("SH4", fails(got[0][1]))

    def test_r1_a_flavor_line_outside_the_header_is_not_a_standing_file(self):
        self.write("doc.md", "# a document\n" + "text\n" * 20 + "flavor: standing\n")
        self.g("add", "doc.md")
        self.assertEqual(cc.sh_precommit(self.repo, "x"), [])

    def test_r2_a_failed_head_read_is_not_a_baseline(self):
        import unittest.mock
        self.commit("root")
        silent = copy.deepcopy(self.w)
        silent["live"]["Ada"].pop(0)
        self.write("s.md", standing_text(silent))
        self.g("add", "s.md")
        real = cc.sh_run
        with unittest.mock.patch.object(cc, "sh_run", lambda repo, *a, **kw: None if a[:2] == ("rev-parse", "--verify") else real(repo, *a, **kw)):
            got = cc.sh_precommit(self.repo, "entry: Ada")
        self.assertEqual([[(c, s) for c, s, _ in res] for _, res in got], [[("SH7", "FAIL")]])
        self.assertIn("SH1", fails(cc.sh_precommit(self.repo, "entry: Ada")[0][1]))  # the same commit, HEAD readable: the loss is found

    def test_r5_what_history_checks_is_decided_by_git_objects_not_the_working_tree(self):
        self.write("t.md", "# a plain channel\nsome text\n")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "plain")
        self.write("t.md", "flavor: standing\n# a plain channel\nsome text\n")  # not staged, not committed
        self.assertFalse(cc.sh_ever_standing(self.repo, "t.md"))
        for header in ("flavor: standing", "Flavor: Standing"):
            self.write("t.md", header + "\n# a standing channel\n")
            self.g("add", "-A")
            self.g("commit", "-q", "-m", "now standing")
            self.assertTrue(cc.sh_ever_standing(self.repo, "t.md"), header)
            self.write("t.md", "# no longer\n")
            self.g("add", "-A")
            self.g("commit", "-q", "-m", "flavor removed")
            self.assertTrue(cc.sh_ever_standing(self.repo, "t.md"), "removed flavor is still checked")
            self.g("rm", "-q", "-f", "t.md")
            self.write("t.md", "# plain again\n")
            self.g("add", "-A")
            self.g("commit", "-q", "-m", "plain again")
        self.assertFalse(cc.sh_ever_standing(self.repo, "never.md"))

    def test_r9_a_flavor_line_in_a_message_body_is_not_a_header_and_a_rename_after_the_header_was_removed_is_followed(self):
        self.write("p.md", "# a plain file\n\n## Notes\n\nflavor: standing\n")  # a flavor line, but not in the header
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "plain with a body line")
        self.assertFalse(cc.sh_ever_standing(self.repo, "p.md"))
        body = "".join("line %d of a file with enough text to be similar across a rename\n" % i for i in range(30))
        self.write("s.md", "flavor: standing\n" + body)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "standing")
        self.write("s.md", body)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "plain")
        self.g("mv", "s.md", "t.md")
        self.g("commit", "-q", "-m", "rename")
        self.assertTrue(cc.sh_ever_standing(self.repo, "t.md"))  # the header was added under the old name, before it was removed and the file renamed
        self.assertFalse(cc.sh_ever_standing(self.repo, "p.md"))

    def test_r14_a_file_name_with_glob_characters_is_a_name_not_a_pattern(self):
        self.write("[x].md", standing_text(world()))
        self.write("x.md", "# an unrelated plain file\n")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "both")
        self.write("x.md", "# an unrelated plain file, edited\n")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "only the plain file changes")
        plan = cc.sh_history_plan(self.repo, "[x].md")
        self.assertEqual(len(plan), 1)  # the commit that touched only x.md is not part of the history of [x].md
        self.assertEqual(len(cc.sh_history(self.repo, "[x].md")), 1)
        self.assertTrue(cc.sh_ever_standing(self.repo, "[x].md"))

    def test_r12_a_standing_header_introduced_by_a_merge_commit_is_found(self):
        body = "".join("line %d of a plain file\n" % i for i in range(30))
        self.write("s.md", body)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "plain")
        self.g("checkout", "-q", "-b", "side")
        self.write("s.md", body.replace("line 29 of", "line 29 EDITED on side, of"))
        self.g("commit", "-q", "-am", "side edit")
        self.g("checkout", "-q", "-")
        self.write("s.md", body.replace("line 1 of", "line 1 EDITED on main, of"))
        self.g("commit", "-q", "-am", "main edit")
        self.g("merge", "-q", "--no-commit", "side")
        with open(os.path.join(self.repo, "s.md"), encoding="utf-8", newline="") as fh:
            merged = fh.read()
        self.write("s.md", "flavor: standing\n" + merged)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "Merge side, adds the standing header")
        self.assertEqual(len(self.g("rev-list", "--parents", "-n", "1", "HEAD").split()), 3)  # a real merge commit
        self.assertTrue(cc.sh_ever_standing(self.repo, "s.md"))

    def test_r13_a_rename_with_the_header_removed_is_still_checked(self):
        self.commit("root")
        silent = copy.deepcopy(self.w)
        silent["live"]["Ada"].pop(0)
        self.g("mv", "s.md", "t.md")
        self.write("t.md", standing_text(silent).replace("flavor: standing", "# no flavor", 1))
        self.g("add", "-A")
        got = cc.sh_precommit(self.repo, "rename and drop")
        self.assertEqual([p for p, _ in got], ["t.md"])
        self.assertIn("SH1", fails(got[0][1]))
        self.assertIn("SH6", {c for c, s, _ in got[0][1] if s == "WARN"})  # the removal itself is reported

    def test_r10_history_fails_closed_when_it_cannot_tell_whether_the_file_was_standing(self):
        import argparse, contextlib, io, unittest.mock
        self.commit("root")
        real = cc.sh_run
        fake = lambda repo, *a, **kw: None if a[:2] == ("rev-list", "--parents") else real(repo, *a, **kw)
        with unittest.mock.patch.object(cc, "sh_run", fake):
            self.assertIsNone(cc.sh_ever_standing(self.repo, "s.md"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cc.cmd_history(argparse.Namespace(file=os.path.join(self.repo, "s.md"), verbose=False, log=None))
        self.assertIn("SH7", buf.getvalue())
        self.assertIn("not checkable", buf.getvalue())

    def test_r5_cmd_history_ignores_a_working_tree_flavor_line(self):
        import argparse, contextlib, io
        self.write("t.md", "# a plain channel\nsome text\n")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "plain")
        self.write("t.md", "flavor: standing\n# a plain channel\nsome text\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cc.cmd_history(argparse.Namespace(file=os.path.join(self.repo, "t.md"), verbose=False, log=None))
        self.assertTrue(buf.getvalue().startswith("channel:"), buf.getvalue())

    def test_r6_history_reads_a_declaration_that_is_only_in_the_message_body(self):
        self.commit("root")
        w1 = append(self.w, "Ada", "a4")
        self.commit("update\n\nstanding-author: Ada", w1)
        moved = copy.deepcopy(w1)
        moved["live"]["Ben"].append(moved["live"]["Ada"].pop(0))
        self.commit("backfit\n\nstanding-repair: rows moved to the right table\nstanding-author: Ada\nstanding-author: Ben", moved)
        res = self.run_history()
        self.assertEqual(by(res[1][1])["SH5"], {"PASS"})  # a subject of "update" declares nothing: only the body does
        self.assertEqual(fails(res[2][1]), set(), res[2])

    def test_r7_a_file_of_exactly_the_size_cap_is_readable_and_one_byte_more_is_not(self):
        self.write("cap.md", "x" * cc.SG_MAX_FILE_BYTES)
        self.write("over.md", "x" * (cc.SG_MAX_FILE_BYTES + 1))
        self.g("add", "-A")
        self.assertEqual(cc.sh_git_object(self.repo, "", "cap.md")[0], "text")
        self.assertEqual(cc.sh_git_object(self.repo, "", "over.md")[0], "unreadable")
        self.g("commit", "-q", "-m", "caps")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "cap.md")[0], "text")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "over.md")[0], "unreadable")

    def test_r8_the_repair_sh3_message_says_dates_not_party_date_pairs(self):
        w0 = world()
        w1 = archive_top(w0, "Ben", 2, index=False)
        plain = [d for c, s, d in check(w0, w1, "entry: Ben") if c == "SH3" and s == "FAIL"]
        repair = [d for c, s, d in check(w0, w1, "fix\nstanding-repair: x\nstanding-author: Ben") if c == "SH3" and s == "FAIL"]
        self.assertIn("(party, date) pair(s)", plain[0])
        self.assertIn("date(s) (declared repair: parties pooled)", repair[0])
        self.assertNotIn("(party, date)", repair[0])


class NameStatusReadings(unittest.TestCase):
    """Pass 4: sh_name_status on `-z` records that are cut short or have an empty path (git always terminates them; a hostile or broken read may not)."""
    def test_a_final_record_without_its_terminating_nul_is_kept(self):
        self.assertEqual(cc.sh_name_status("R100\0old\0new"), [("R", "old", "new")])
        self.assertEqual(cc.sh_name_status("M\0a.md"), [("M", "a.md", "a.md")])
        self.assertEqual(cc.sh_name_status("M\0a.md\0R100\0old\0new\0"), [("M", "a.md", "a.md"), ("R", "old", "new")])

    def test_a_cut_short_record_ends_the_list_without_raising(self):
        self.assertEqual(cc.sh_name_status("R100\0old"), [])
        self.assertEqual(cc.sh_name_status("R100"), [])
        self.assertEqual(cc.sh_name_status("M"), [])
        self.assertEqual(cc.sh_name_status("M\0a.md\0R100\0old"), [("M", "a.md", "a.md")])

    def test_an_empty_path_ends_the_list(self):
        self.assertEqual(cc.sh_name_status("R100\0\0new\0"), [])
        self.assertEqual(cc.sh_name_status("R100\0old\0\0"), [])
        self.assertEqual(cc.sh_name_status("M\0\0"), [])
        self.assertEqual(cc.sh_name_status(None), [])


class PassFourReadings(GitBase):
    """Pass 4 (the git-suite mutants): each test pins behaviour a survivor showed was unpinned, and the fail-closed git reads (spec 15.3 step 1)."""
    def test_sh_run_tells_no_output_from_a_failed_command(self):
        self.assertEqual(cc.sh_run(self.repo, "rev-parse", "--verify", "-q", "HEAD"), "")  # exit 1, no commit yet: an empty answer
        self.assertIsNone(cc.sh_run(self.repo, "log", "no-such-ref"))  # a real failure (exit 128): None
        self.commit("root")
        self.assertEqual(len(cc.sh_run(self.repo, "rev-parse", "--verify", "-q", "HEAD").strip()), 40)

    def test_a_path_with_a_trailing_slash_is_absent_not_its_contents(self):
        self.commit("root")
        self.write("dir/x.md", "x")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "dir")
        self.assertEqual(cc.sh_git_object(self.repo, "HEAD", "dir/"), ("absent", ""))

    def test_an_index_path_unmerged_in_two_stages_is_unreadable(self):
        self.commit("root")
        sha = self.g("rev-parse", "HEAD:s.md").strip()
        import subprocess
        for name, stages in (("addadd.md", (2, 3)), ("delmod.md", (1, 2))):
            info = "".join("100644 %s %d\t%s\n" % (sha, stage, name) for stage in stages)
            subprocess.run(["git", "-C", self.repo, "update-index", "--index-info"], input=info.encode(), check=True)
            got = cc.sh_git_object(self.repo, "", name)
            self.assertEqual(got[0], "unreadable", name)
            self.assertIn("unmerged", got[1])

    def test_history_reads_the_whole_commit_message_and_prints_a_seven_character_hash(self):
        self.commit("root")
        sha = self.commit("entry: Ben", append(self.w, "Ada", "a4"))  # Ada's row under a declared writer Ben
        res = self.run_history()
        self.assertEqual(fails(res[-1][1]), {"SH5"})
        self.assertEqual([len(h) for h, _ in res], [7, 7])
        self.assertEqual(res[-1][0], sha[:7])

    def test_history_an_unrelated_rename_does_not_move_the_standing_files_parent_path(self):
        self.commit("root")
        self.write("u.md", "".join("line %d of an unrelated file with enough text to be similar\n" % i for i in range(30)))
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "add u")
        silent = copy.deepcopy(self.w)
        silent["live"]["Ada"].pop(0)
        self.write("s.md", standing_text(silent))
        self.g("mv", "u.md", "v.md")  # sorts after s.md in diff-tree's output
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "entry: Ada")
        res = self.run_history()
        self.assertIn("SH1", fails(res[-1][1]))

    def test_precommit_and_history_fail_closed_when_git_cannot_be_read(self):
        import tempfile
        with tempfile.TemporaryDirectory() as not_a_repo:
            got = cc.sh_precommit(not_a_repo, "x")
            self.assertEqual(len(got), 1)
            self.assertEqual([(c, s) for c, s, _ in got[0][1]], [("SH7", "FAIL")])
            got = cc.sh_history(not_a_repo, "s.md")
            self.assertEqual(len(got), 1)
            self.assertEqual([(c, s) for c, s, _ in got[0][1]], [("SH7", "FAIL")])

    def test_history_of_a_repository_with_no_commit_is_empty_not_a_failure(self):
        self.assertEqual(cc.sh_history(self.repo, "s.md"), [])

    def _history_with_one_read_failing(self, failing):
        """sh_history over a two-commit repository in which every git read for which `failing(args)` is true returns None (a failed read)."""
        import unittest.mock
        real = cc.sh_run
        with unittest.mock.patch.object(cc, "sh_run", lambda repo, *args, **kw: None if failing(args) else real(repo, *args, **kw)):
            return cc.sh_history(self.repo, "s.md")

    def test_history_fails_closed_when_any_one_listing_read_fails(self):
        self.commit("root")
        self.commit("entry: Ada", append(self.w, "Ada", "a4"))
        for name, failing in (("HEAD", lambda a: "HEAD^{commit}" in a),
                              ("the shallow test", lambda a: "--is-shallow-repository" in a),
                              ("the graft path", lambda a: "--git-path" in a),
                              ("the revision list", lambda a: a[:2] == ("rev-list", "--parents")),
                              ("the candidate list", lambda a: a[:2] == ("rev-list", "--full-history")),
                              ("an edge", lambda a: a[0] == "diff-tree"),
                              ("a presence read", lambda a: a[0] == "ls-tree"),
                              ("an object read", lambda a: a[0] == "cat-file")):
            got = self._history_with_one_read_failing(failing)
            self.assertEqual([[(c, s) for c, s, _ in res] for _, res in got], [[("SH7", "FAIL")]], name)

    def test_history_fails_closed_for_a_commit_whose_own_message_read_fails(self):
        self.commit("root")
        self.commit("entry: Ada", append(self.w, "Ada", "a4"))
        shas = self.g("rev-list", "--reverse", "HEAD").split()
        got = self._history_with_one_read_failing(lambda a: a[:3] == ("log", "-1", "--format=%B"))
        self.assertEqual([h for h, _ in got], [x[:7] for x in shas])
        self.assertEqual([[(c, s) for c, s, _ in res] for _, res in got], [[("SH7", "FAIL")]] * 2)


if __name__ == "__main__":
    unittest.main()
