"""Tests for the commit PLAN of the `standing` check built as ITEMS BY NAME (spec 15.7b rev 3, review 24; R15 of the build review, review 23).

Written BEFORE the code. One test row per row of the matrix (rows 1 to 35, with 11a and 11b), with the expected items written by hand from the definition;
then the invariants I13 to I23: an oracle that computes the plan from the lab's model alone (semantic file ids, no git diff, no shared code), each read
failing alone, process counts, the graph policy G1 to G4, suitability, chains of 52 and 200 renames, and the end-to-end results of the R15 cases.

Item = (commit, name, [(parent, the name at that parent)], standing). Hand-written expectations name commits by the lab's number (cid) and are mapped to
object ids by the lab. A first assertion compares the commits and names and a second the parent paths, so a run against the OLD plan (a list of
(commit, path) pairs) fails the row that way and not by a type error. Neutral names only."""
import argparse, collections, contextlib, io, os, shutil, subprocess, sys, tempfile, unittest, unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channelctl as cc  # noqa: E402
import standing_plan_lab as lab  # noqa: E402
import test_standing_commit_check as base  # noqa: E402


def chain(n, name):
    """n exact renames of one file: [(0, [], {name(0): tag}), (1, [0], {name(1): tag}), ...] and the expected items."""
    spec = [(i, [i - 1] if i else [], {name(i): "S:x"}) for i in range(n + 1)]
    want = [(0, name(0), [])] + [(i, name(i), [(i - 1, name(i - 1))]) for i in range(1, n + 1)]
    return spec, want


ROWS = {}  # id -> (spec, rel, want, head, plain want); want None = the plan is None


def row(rid, spec, rel, want, head=None, plain_want="same"):
    ROWS[rid] = (spec, rel, want, head, want if plain_want == "same" else plain_want)


row("1", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x+"})], "s", [(0, "s", []), (1, "s", [(0, "s")])])
row("2", [(0, [], {"s": "S:x@a.md,i.md", "a.md": "A0", "i.md": "I0"}), (1, [0], {"s": "S:x@a.md,i.md", "a.md": "A0+", "i.md": "I0+"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")])], plain_want=[(0, "s", [])])  # only the archive and the index changed at 1 (plain: no header names them)
row("3", [(0, [], {"old": "S:x"}), (1, [0], {"new": "S:x"})], "new", [(0, "old", []), (1, "new", [(0, "old")])])
row("4", [(0, [], {"old": "S:x"}), (1, [0], {"new": "S:x+"})], "new", [(0, "old", []), (1, "new", [(0, "old")])])
row("5", [(0, [], {"old": "S:x"}), (1, [0], {"new": "S:zz"})], "new", [(1, "new", [(0, "new")])])  # rewritten past git's threshold: a baseline
row("6", [(0, [], {"s": "x"}), (1, [0], {"s": "S:x+"})], "s", [(0, "s", []), (1, "s", [(0, "s")])])
row("7", [(0, [], {"s": "S:x"}), (1, [0], {"s": "x+"})], "s", [(0, "s", []), (1, "s", [(0, "s")])])
row("8", [(0, [], {"s": "S:x"}), (1, [0], {"o": "o1"})], "s", [(0, "s", []), (1, "s", [(0, "s")])])
row("9", [(0, [], {"s": "S:x"}), (1, [0], {"o": "o1"}), (2, [1], {"s": "S:x"})], "s", [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(1, "s")])])
row("10", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x+"}), (2, [0], {"s": "S:x++"}), (3, [1, 2], {"s": "S:x+++"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(0, "s")]), (3, "s", [(1, "s"), (2, "s")])])
row("11a", [(0, [], {"s": "x", "o": "o0"}), (1, [0], {"s": "S:x+", "o": "o0"}), (2, [0], {"s": "x", "o": "o2"}), (3, [2, 1], {"s": "x", "o": "o2"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (3, "s", [(2, "s"), (1, "s")])])  # R15 case 1: the merge equals the main parent and differs from the side parent
row("11b", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x+"}), (2, [0], {"s": "S:x++"}), (3, [1, 2], {"s": "x+++"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(0, "s")]), (3, "s", [(1, "s"), (2, "s")])])
row("12", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"s": "S:x", "o": "o1"}), (2, [0], {"s": "S:x", "o": "o2"}), (3, [1, 2], {"s": "S:x", "o": "o1"})], "s",
    [(0, "s", [])])  # nothing differs at the merge: nothing to check
row("13", [(0, [], {"o": "o0"}), (1, [0], {"s": "S:x", "o": "o0"}), (2, [0], {"o": "o2"}), (3, [2, 1], {"s": "S:x", "o": "o2"})], "s",
    [(1, "s", [(0, "s")]), (3, "s", [(2, "s"), (1, "s")])])
row("14", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"s": "S:x+", "o": "o1"}), (2, [0], {"s": "S:x", "o": "o2"}), (3, [1, 2], {"o": "o3"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (3, "s", [(1, "s"), (2, "s")])])
row("15", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"s": "S:x+", "o": "o0"}), (2, [0], {"s": "S:x", "o": "o2"}), (3, [2, 1], {"t": "S:x+", "o": "o2"})], "t",
    [(0, "s", []), (1, "s", [(0, "s")]), (3, "t", [(2, "s"), (1, "s")])])  # R15 case 2: a merge that renames
row("16", [(0, [], {"a": "S:x"}), (1, [0], {"a": "S:x+"}), (2, [0], {"b": "S:x"}), (3, [1, 2], {"a": "S:x++"})], "a",
    [(0, "a", []), (1, "a", [(0, "a")]), (2, "b", [(0, "a")]), (3, "a", [(1, "a"), (2, "b")])])
row("17", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x+"}), (2, [0], {"s": "S:x++"}), (3, [0], {"s": "S:x+++"}), (4, [1, 2, 3], {"s": "S:x++++"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(0, "s")]), (3, "s", [(0, "s")]), (4, "s", [(1, "s"), (2, "s"), (3, "s")])])
row("18", [(0, [], {"s": "S:x"})], "s", [(0, "s", [])])
row("19", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x+"}), (2, [0], {"s": "S:x++"})], "s", [(0, "s", []), (2, "s", [(0, "s")])], head=2)
row("20", [(0, [], {"s": "S:x"}), (1, [0], {"s": "S:x", "copy": "S:x"})], "copy", [(1, "copy", [(0, "copy")])])
row("21", [(0, [], {"s": "S:x"}), (1, [0], {"s": "L:tgt"})], "s", None)  # a type change involving a suitable object: the plan is None
row("22", [(0, [], {"s": "S:x"}), (1, [0], {"o": "o1"}), (2, [1], {"s": "unrelated"})], "s", [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(1, "s")])])
row("23", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"o": "o1"}), (2, [0], {"t": "S:x", "o": "o2"}), (3, [1, 2], {"t": "S:x", "o": "o3"})], "t",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "t", [(0, "s")]), (3, "t", [(1, "t"), (2, "t")])])  # R24-1
row("24", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"t": "S:x", "o": "o1"}), (2, [0], {"s": "S:x+", "t": "plain", "o": "o2"}), (3, [1, 2], {"t": "S:x", "o": "o3"})],
    "t", [(0, "s", []), (1, "t", [(0, "s")]), (2, "s", [(0, "s")]), (2, "t", [(0, "t")]), (3, "t", [(1, "t"), (2, "t")]), (3, "s", [(1, "s"), (2, "s")])])  # R24-2
row("29", [(0, [], {"s": "S:x@a1.md,i1.md", "a1.md": "A0", "i1.md": "I0"}), (1, [0], {"s": "S:x+@a2.md,i1.md", "a2.md": "A0", "i1.md": "I0"}),
           (2, [1], {"s": "S:x+@a2.md,i1.md", "a2.md": "A0+", "i1.md": "I0+"}), (3, [2], {"s": "S:x+@a2.md,i3.md", "a2.md": "A0+", "i3.md": "I0+"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(1, "s")]), (3, "s", [(2, "s")])], plain_want=[(0, "s", []), (1, "s", [(0, "s")])])  # the archive and the index repointed and renamed
row("31", [(0, [], {"old": "S:x"}), (1, [0], {"new": "S:x"}), (2, [1], {"new": "S:x", "old": "S:u"})], "new",
    [(0, "old", []), (1, "new", [(0, "old")]), (2, "new", [(1, "new")]), (2, "old", [(1, "old")])])  # an unrelated standing file recycles an old name
row("32", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"u": "S:x", "o": "o0"}), (2, [1], {"u": "S:zz", "o": "o0"}), (3, [0], {"s": "S:x+", "o": "o3"}),
           (4, [2, 3], {"s": "S:x+", "o": "o3"})], "s",
    [(0, "s", []), (1, "u", [(0, "s")]), (2, "u", [(1, "u")]), (3, "s", [(0, "s")]), (4, "s", [(2, "s"), (3, "s")]), (4, "u", [(2, "u"), (3, "u")])])  # R24-R2-1
row("36", [(0, [], {"s": "S:x", "o": "o0"}), (1, [0], {"s": "S:x", "o": "o1"}), (2, [0], {"s": "unrelated", "o": "o2"}), (3, [1, 2], {"t": "S:x", "o": "o3"})], "t",
    [(0, "s", []), (2, "s", [(0, "s")]), (3, "s", [(2, "s")]), (3, "t", [(1, "s"), (2, "t")])])  # the deletion item leaves out the parent that renamed s away
for kind, tag in (("directory", "DIR"), ("symlink", "L:tgt"), ("gitlink", "G"), ("oversized file", "BIG")):
    row("37-" + kind, [(0, [], {"s": tag}), (1, [0], {"s": "S:x"})], "s", None)  # review 25 R25-1: the REVERSE type change (an unsuitable object becomes a regular file) is a plan-wide None too
row("38", [(0, [], {"s": "S:x@a1.md,i.md", "a1.md": "A0", "i.md": "I0"}), (1, [0], {"s": "S:x@a1.md,i.md", "a2.md": "A0", "i.md": "I0"}),
           (2, [1], {"s": "S:x@a1.md,i.md", "a2.md": "A0+", "i.md": "I0"})], "s",
    [(0, "s", []), (1, "s", [(0, "s")]), (2, "s", [(1, "s")])], plain_want=[(0, "s", [])])  # review 25 M16: the archive was renamed and the header still names the old name: the edit of the new name is found only by S's closure under rename
for kind, tag in (("directory", "DIR"), ("symlink", "L:tgt"), ("gitlink", "G"), ("oversized file", "BIG")):
    row("39-" + kind, [(0, [], {"s": tag, "o": "o0"}), (1, [0], {"s": tag, "o": "o1"}), (2, [1], {"s": "S:x", "o": "o2"})], "s", None)  # review 25 R25-4: the unsuitable parent is OUTSIDE C (it only changed `o`)
    row("40-" + kind, [(0, [], {"o": "o0"}), (1, [0], {"s": "S:x", "o": "o1"}), (2, [0], {"s": tag, "o": "o2"}), (3, [1, 2], {"s": "S:x", "o": "o3"})], "s", None)  # R25-4: the SECOND parent of a merge is unsuitable
row("41-octopus", [(0, [], {"o": "o0"}), (1, [0], {"s": "S:x", "o": "o1"}), (2, [0], {"s": "S:x+", "o": "o2"}), (3, [0], {"s": "DIR", "o": "o3"}), (4, [1, 2, 3], {"s": "S:x", "o": "o4"})], "s", None)  # R25-4: the THIRD parent
row("42-oversized-rename", [(0, [], {"old": "BIG"}), (1, [0], {"new": "BIGNEAR"})], "new", None)  # R25-5: git pairs 5,000,001 bytes with 5,000,000 as `R099`; the parent path `old` is unsuitable
for kind, tag in (("directory", "DIR"), ("symlink", "L:tgt"), ("gitlink", "G"), ("oversized file", "BIG")):
    row("33-" + kind, [(0, [], {"s": "S:x"}), (1, [0], {"o": "o1"}), (2, [1], {"s": tag})], "s", [(0, "s", []), (1, "s", [(0, "s")])])  # R24-R2-2: no item at 2


class PlanBase(unittest.TestCase):
    def build(self, spec, head=None, plain=False, object_format=None):
        dag = lab.mk(spec, head, plain)
        repo, shas = lab.temp_repo(dag, object_format)
        self.addCleanup(lab.rm_tree, repo)
        return dag, repo, shas

    def ancestors(self, dag, c):
        seen, stack = set(), list(dag.commits[c].parents)
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack.extend(dag.commits[x].parents)
        return seen

    def check_plan(self, dag, shas, plan, want, why=""):
        if want is None:
            self.assertIsNone(plan, why + " expected a plan of None")
            return
        self.assertIsNotNone(plan, why + " the plan is None")
        inv = {v: k for k, v in shas.items()}
        self.assertEqual(sorted((inv[t[0]], t[1]) for t in plan), sorted((c, n) for c, n, _ in want), why + " ITEM COMMITS AND NAMES")
        items, standing = lab.plan_items(plan, shas)
        self.assertEqual(items, {(c, n, tuple(tuple(x) for x in p)) for c, n, p in want}, why + " ITEM PARENT PATHS")
        for (c, n), st in standing.items():
            self.assertEqual(st, lab.is_standing(dag.commits[c].tree.get(n)), why + " standing flag of %s at %d" % (n, c))
        order = [(inv[t[0]], t[1]) for t in plan]  # parents before children; names ascending within a commit
        for i, (ci, ni) in enumerate(order):
            for cj, nj in order[i + 1:]:
                self.assertNotIn(cj, self.ancestors(dag, ci), why + " order: %d listed before its ancestor %d" % (ci, cj))
                if cj == ci:
                    self.assertLess(ni, nj, why + " names of one commit ascend")

    def expect(self, spec, rel, want, head=None, plain=False, why=""):
        dag, repo, shas = self.build(spec, head, plain)
        self.check_plan(dag, shas, cc.sh_history_plan(repo, rel), want, why)
        return dag, repo, shas

    def calls_of(self, fn):
        calls, real = [], cc.sh_run

        def rec(repo, *a, **kw):
            calls.append((a, kw))
            return real(repo, *a, **kw)
        with unittest.mock.patch.object(cc, "sh_run", rec):
            out = fn()
        return out, calls


class MatrixRows(PlanBase):
    """Rows 1 to 24, 29, 31, 32 and 33 of the matrix, each with the file standing and (I22, the axes) plain."""
    def test_every_row_with_the_file_standing(self):
        for rid, (spec, rel, want, head, _plain) in ROWS.items():
            with self.subTest(row=rid):
                self.expect(spec, rel, want, head, why="row " + rid)

    def test_every_row_with_the_file_plain(self):
        for rid, (spec, rel, _want, head, plain_want) in ROWS.items():
            with self.subTest(row=rid):
                self.expect(spec, rel, plain_want, head, plain=True, why="row %s (plain)" % rid)

    def test_row_42_the_oracle_pairs_an_oversized_blob_like_git(self):
        dag, repo, shas = self.build(ROWS["42-oversized-rename"][0])
        items, standing, N = lab.oracle_plan(dag, "new")
        self.assertIsNone(items)  # git: R099 old -> new; the parent path `old` holds an oversized object: a type change
        self.assertEqual(N, {"new", "old"})
        self.assertIsNone(cc.sh_history_plan(repo, "new"))
        self.assertEqual(lab.records(dag.commits[0].tree, dag.commits[1].tree), [("R", "old", "new")])

    def test_row_30_a_side_name_that_is_also_a_standing_name_keeps_its_roles(self):
        spec = [(0, [], {"s.md": "S:x@a.md,i.md", "a.md": "S:y@s.md,i.md", "i.md": "I0"}), (1, [0], {"s.md": "S:x@a.md,i.md", "a.md": "S:y+@s.md,i.md", "i.md": "I0"}),
                (2, [1], {"s.md": "S:x+@a.md,i.md", "a.md": "S:y+@s.md,i.md", "i.md": "I0"})]
        self.expect(spec, "s.md", [(0, "s.md", []), (1, "s.md", [(0, "s.md")]), (2, "s.md", [(1, "s.md")])], why="row 30 (s.md)")  # a.md is a side file here: no items of its own
        self.expect(spec, "a.md", [(0, "a.md", []), (1, "a.md", [(0, "a.md")]), (2, "a.md", [(1, "a.md")])], why="row 30 (a.md)")  # and s.md is a side file of a.md

    def test_row_34_and_i21_a_chain_of_200_renames_with_190_character_names_plans_completely(self):
        spec, want = chain(200, lambda i: "n%03d-%s.md" % (i, "x" * 182))  # 201 names of 190 characters: the presence reads need batches
        self.assertTrue(all(len(n) == 190 for _, n, _ in want))
        self.expect(spec, want[-1][1], want, why="row 34")

    def test_row_27_and_i21_a_chain_of_52_renames_has_no_round_cap(self):
        spec, want = chain(52, lambda i: "r%02d.md" % i)
        self.expect(spec, want[-1][1], want, why="row 27")


class PolicyRows(PlanBase):
    """The graph policy G1 to G4 (rows 25, 26, 28, 35; invariant I20), each with its own test."""
    def test_row_25_a_rename_git_would_skip_is_found_with_l0_and_a_standard_error_line_is_a_failed_read(self):
        aux = {"q%d" % i: "plain%d" % i for i in range(1, 9)}
        spec = [(0, [], dict(aux, s="S:x")), (1, [0], dict({"t": "S:x+"}, **{"n%d" % i: "new%d" % i for i in range(1, 5)}, **{k: v for k, v in aux.items() if k > "q4"}))]
        dag, repo, shas = self.build(spec)
        subprocess.run(["git", "-C", repo, "config", "diff.renameLimit", "1"], check=True)
        skipped = subprocess.run(["git", "-C", repo, "diff-tree", "-M", "-r", "--name-status", shas[0], shas[1]], capture_output=True, text=True)
        self.assertIn("rename detection was skipped", skipped.stderr, "the setup must make plain -M skip it (git %s)" % subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip())
        plan = cc.sh_history_plan(repo, "t")
        self.check_plan(dag, shas, plan, [(0, "s", []), (1, "t", [(0, "s")])], "row 25 with -l0")
        with unittest.mock.patch.dict(os.environ, {"GIT_TRACE": "1"}):  # any line on standard error is a failed read, whatever git's exit code
            self.assertIsNone(cc.sh_history_plan(repo, "t"))
            self.assertIsNone(cc.sh_run(repo, "rev-parse", "HEAD"))
        self.assertTrue(cc.sh_run(repo, "rev-parse", "HEAD").strip())

    def test_row_26_a_shallow_repository_is_not_checkable(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        shallow = repo + "-shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file:///" + repo.replace("\\", "/"), shallow], check=True, capture_output=True)
        self.addCleanup(lab.rm_tree, shallow)
        self.assertIsNone(cc.sh_history_plan(shallow, "s"))
        why = []
        cc.sh_history_plan(shallow, "s", why)
        self.assertTrue(any("shallow" in w for w in why), why)

    def test_row_26_a_graft_file_is_not_checkable(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        self.assertIsNotNone(cc.sh_history_plan(repo, "s"))
        with open(os.path.join(repo, ".git", "info", "grafts"), "w") as fh:
            fh.write(shas[3] + "\n")  # the merge made a root
        why = []
        self.assertIsNone(cc.sh_history_plan(repo, "s", why))  # git 2.53 prints a deprecation hint on standard error for ANY graft file: G4 refuses it first
        self.assertTrue(any("graft" in w for w in why), why)
        subprocess.run(["git", "-C", repo, "config", "advice.graftFileDeprecated", "false"], check=True)  # without the hint G2's own test must refuse it
        why = []
        self.assertIsNone(cc.sh_history_plan(repo, "s", why))
        self.assertEqual(why, ["a graft file hides history"])

    def test_row_26_the_size_boundary_of_the_graft_file_is_empty_or_not(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        subprocess.run(["git", "-C", repo, "config", "advice.graftFileDeprecated", "false"], check=True)
        path = os.path.join(repo, ".git", "info", "grafts")
        for content, readable in ((b"", True), (b"\n", False)):  # G2: present and not empty; one byte is not empty
            with open(path, "wb") as fh:
                fh.write(content)
            why = []
            self.assertEqual(cc.sh_history_plan(repo, "s", why) is not None, readable, (content, why))
            self.assertEqual(why, [] if readable else ["a graft file hides history"])

    def test_row_26_a_replace_ref_does_not_hide_a_commit_from_the_check(self):
        w = base.world()
        silent = base.copy.deepcopy(w)
        silent["live"]["Ada"].pop(0)
        spec = [lab.Commit(0, [], {"s.md": lab.F("f", base.standing_text(w), 1)}), lab.Commit(1, [0], {"s.md": lab.F("f", base.standing_text(silent), 1)})]
        dag = lab.Dag(spec)
        repo, shas = lab.temp_repo(dag)
        self.addCleanup(lab.rm_tree, repo)
        self.assertIn("SH1", {c for _, res in cc.sh_history(repo, "s.md") for c, s, _ in res if s == "FAIL"})
        subprocess.run(["git", "-C", repo, "replace", shas[1], shas[0]], check=True)  # git now shows the first commit where the second is
        self.assertIn("SH1", {c for _, res in cc.sh_history(repo, "s.md") for c, s, _ in res if s == "FAIL"}, "the real objects are read (G3)")

    def test_row_28_g1_head_is_resolved_once_and_every_later_command_uses_the_id(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        real, seen = cc.sh_run, []

        def moving(repo_, *a, **kw):
            out = real(repo_, *a, **kw)
            seen.append(a)
            if len(seen) == 1:  # right after the first read, HEAD moves to a commit that changes the file
                subprocess.run(["git", "-C", repo, "update-ref", "HEAD", shas[1]], check=True)
            return out
        with unittest.mock.patch.object(cc, "sh_run", moving):
            plan = cc.sh_history_plan(repo, "s")
        self.check_plan(dag, shas, plan, ROWS["10"][2], "row 28: the plan of the pinned head")
        self.assertNotIn("HEAD", [x for a in seen[1:] for x in a], "after G1 no command names HEAD")
        self.assertIn("HEAD^{commit}", seen[0], "the first read resolves HEAD to an object id")

    def test_row_35_a_sha256_repository_uses_the_full_object_id(self):
        probe_dir = tempfile.mkdtemp(prefix="chanctl_")
        self.addCleanup(shutil.rmtree, probe_dir, True)
        probe = subprocess.run(["git", "init", "-q", "--object-format=sha256", probe_dir], capture_output=True)
        if probe.returncode != 0:
            self.skipTest("this git has no SHA-256 object format")
        dag, repo, shas = self.build(ROWS["10"][0], object_format="sha256")
        plan = cc.sh_history_plan(repo, "s")
        self.check_plan(dag, shas, plan, ROWS["10"][2], "row 35")
        self.assertEqual({len(t[0]) for t in plan}, {64})


class Batches(unittest.TestCase):
    """sh_batches: the presence reads send names to `ls-tree` in batches (spec 15.7b, R24-R2-3); each name counts its length plus one separator."""
    def test_boundaries_order_and_a_name_longer_than_the_limit(self):
        self.assertEqual(cc.sh_batches([]), [])
        self.assertEqual(cc.sh_batches(["a", "b"], 10), [["a", "b"]])
        self.assertEqual(cc.sh_batches(["aaaa", "bbbb"], 10), [["aaaa", "bbbb"]])  # 5 + 5 = 10 fits a limit of 10
        self.assertEqual(cc.sh_batches(["aaaa", "bbbb", "c"], 10), [["aaaa", "bbbb"], ["c"]])
        self.assertEqual(cc.sh_batches(["aaaaa", "bbbb"], 10), [["aaaaa"], ["bbbb"]])  # 6 + 5 = 11 does not
        self.assertEqual(cc.sh_batches(["x" * 25, "y"], 10), [["x" * 25], ["y"]])  # a longer single name goes alone, and starts nothing
        self.assertEqual(cc.sh_batches(["y", "x" * 25, "z"], 10), [["y"], ["x" * 25], ["z"]])
        self.assertEqual(cc.sh_batches(["a" * 9], 10), [["a" * 9]])
        self.assertEqual(cc.sh_batches(["a" * 10], 10), [["a" * 10]])
        self.assertEqual(cc.sh_batches(["a" * 8, "b", "c" * 7], 10), [["a" * 8], ["b", "c" * 7]])  # a batch after a flush starts empty: 2 + 8 = 10 fits

    def test_the_default_limit_splits_170_long_names_into_batches_of_at_most_8000_characters(self):
        names = ["n%04d-%s" % (i, "x" * 190) for i in range(170)]
        batches = cc.sh_batches(names)
        self.assertEqual([n for b in batches for n in b], names)
        self.assertEqual([len(b) for b in batches], [40, 40, 40, 40, 10])  # 196 characters and a separator each
        self.assertTrue(all(sum(len(n) for n in b) <= cc.SH_LS_BATCH for b in batches))


class Invariants(PlanBase):
    def test_i13_one_plan_object_per_history_run(self):
        dag, repo, shas = self.build([(0, [], {"s.md": "S:x"}), (1, [0], {"s.md": "S:x+"})])
        built, real = [], cc.sh_history_plan

        def counting(*a, **kw):
            built.append(a)
            return real(*a, **kw)
        buf = io.StringIO()
        with unittest.mock.patch.object(cc, "sh_history_plan", counting), contextlib.redirect_stdout(buf):
            cc.cmd_history(argparse.Namespace(file=os.path.join(repo, "s.md"), verbose=False, log=None))
        self.assertEqual(len(built), 1, "the dispatch and the check share one plan")
        self.assertIn("commits checked: 2", buf.getvalue())

    def test_i15_each_read_failing_alone_makes_the_plan_none(self):
        spec, rel, want, head, _ = ROWS["24"]
        dag, repo, shas = self.build(spec)
        plan, calls = self.calls_of(lambda: cc.sh_history_plan(repo, rel))
        self.check_plan(dag, shas, plan, want, "baseline run")
        real = cc.sh_run
        for i in range(len(calls)):
            state = {"n": -1}

            def failing(repo_, *a, _i=i, **kw):
                state["n"] += 1
                return None if state["n"] == _i else real(repo_, *a, **kw)
            with unittest.mock.patch.object(cc, "sh_run", failing):
                self.assertIsNone(cc.sh_history_plan(repo, rel), "read %d (%s) failing alone must make the plan None" % (i, " ".join(calls[i][0][:3])))

    def test_i15_every_plan_read_goes_through_sh_run_and_the_working_tree_changes_nothing(self):
        spec, rel, want, head, _ = ROWS["24"]
        dag, repo, shas = self.build(spec)
        real_run, spawned = subprocess.run, []

        def counting(*a, **kw):
            spawned.append(a)
            return real_run(*a, **kw)
        with unittest.mock.patch.object(subprocess, "run", counting):
            plan, calls = self.calls_of(lambda: cc.sh_history_plan(repo, rel))
        self.assertEqual(len(spawned), len(calls), "every git process of the plan is started by sh_run (a read that bypasses it escapes the failure injection)")
        for name in os.listdir(repo):
            if name != ".git":
                p = os.path.join(repo, name)
                os.remove(p)
        with open(os.path.join(repo, "t"), "w") as fh:
            fh.write("a dirty working tree\n")
        again = cc.sh_history_plan(repo, rel)
        self.check_plan(dag, shas, again, want, "after the working tree was changed")
        self.assertEqual(plan, again)

    def test_i16_the_cost_follows_the_file_history_not_the_history_of_the_repository(self):
        # the parent of an item is read once more (its kind) unless the parent is itself in C: so both histories put a filler commit before every file commit
        short = []
        for i in range(9):  # even commits change the file, odd ones only `o`
            short.append((i, [i - 1] if i else [], {"s": "S:" + "x" + "+" * (i // 2), "o": "o%d" % i}))
        touching = {0, 100, 200, 300, 399}
        long_, k = [], -1
        for i in range(400):
            if i in touching:
                k += 1
            long_.append((i, [i - 1] if i else [], {"s": "S:" + "x" + "+" * k, "o": "o%d" % i}))
        counts = []
        for spec in (short, long_):
            dag, repo, shas = self.build(spec)
            plan, calls = self.calls_of(lambda: cc.sh_history_plan(repo, "s"))
            self.assertEqual(len(plan), 5)
            counts.append(collections.Counter(a[0] for a, _ in calls))
        self.assertEqual(counts[0], counts[1], "the same reads for 9 commits and for 400 commits of which 5 touch the file")
        self.assertLessEqual(counts[1]["ls-tree"], 2 * 5)  # one presence read per item and at most one kind read per parent

    def test_i17_the_plan_is_deterministic(self):
        spec, rel, want, head, _ = ROWS["24"]
        dag, repo, shas = self.build(spec)
        self.assertEqual(cc.sh_history_plan(repo, rel), cc.sh_history_plan(repo, rel))

    def test_i23_a_type_change_involving_a_suitable_object_makes_the_plan_none_and_history_prints_one_sh7(self):
        for kind, tag in (("symlink", "L:tgt"), ("gitlink", "G"), ("directory", "DIR"), ("oversized file", "BIG")):
            with self.subTest(kind=kind):
                spec = [(0, [], {"s.md": "S:x"}), (1, [0], {"s.md": tag})]
                dag, repo, shas = self.build(spec)
                self.assertIsNone(cc.sh_history_plan(repo, "s.md"))
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    cc.cmd_history(argparse.Namespace(file=os.path.join(repo, "s.md"), verbose=False, log=None))
                self.assertEqual(buf.getvalue().count("SH7"), 2, buf.getvalue())  # the FAIL line and the summary
                self.assertIn("not checkable", buf.getvalue())

    def test_i23_the_deletion_of_an_unsuitable_object_gives_no_item(self):
        for tag in ("DIR", "L:tgt", "G", "BIG"):
            with self.subTest(tag=tag):
                spec = [(0, [], {"s": "S:x"}), (1, [0], {"o": "o1"}), (2, [1], {"s": tag}), (3, [2], {"o": "o3"})]
                self.expect(spec, "s", [(0, "s", []), (1, "s", [(0, "s")])], why="deleted " + tag)

    def test_sh_run_says_why_a_read_failed(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        prefix = "git wrote to standard error: "
        why = []
        with unittest.mock.patch.dict(os.environ, {"GIT_TRACE": "1"}):
            self.assertIsNone(cc.sh_run(repo, "rev-parse", "HEAD", why=why))
        self.assertEqual(len(why), 1)
        self.assertTrue(why[0].startswith(prefix))
        self.assertTrue(len(prefix) < len(why[0]) <= len(prefix) + 80, "a first line of standard error, cut at 80 characters (the trace line's length depends on the path of the repository)")
        real = subprocess.CompletedProcess
        for result, expect in ((real([], 2, b"", b""), ["git exited with status 2"]), (real([], 3, b"", b""), ["git exited with status 3"]), (real([], 0, b"out", b"\n"), [prefix + "(blank)"]), (real([], 1, b"", b""), None), (real([], 0, b"", b"x" * 200 + b"\nsecond line\n"), [prefix + "x" * 80])):
            with unittest.mock.patch.object(subprocess, "run", return_value=result):
                w = []
                got = cc.sh_run(repo, "rev-parse", "HEAD", why=w)
                self.assertEqual(w, expect or [])
                self.assertEqual(got is None, expect is not None)
        with unittest.mock.patch.object(subprocess, "run", side_effect=OSError("no git")):
            w = []
            self.assertIsNone(cc.sh_run(repo, "rev-parse", "HEAD", why=w))
            self.assertEqual(w, ["git could not be started"])
            self.assertIsNone(cc.sh_run(repo, "rev-parse", "HEAD"))  # no `why` list: nothing is appended and nothing crashes
        with unittest.mock.patch.object(subprocess, "run", side_effect=RuntimeError("a bug")):
            with self.assertRaises(RuntimeError):  # only a failure to START git is a failed read: a bug is not swallowed here (the plan reports it as an internal error)
                cc.sh_run(repo, "rev-parse", "HEAD")
            with self.assertRaises(RuntimeError):
                cc.sh_git_object(repo, "", "s")
        for exc in (OSError("no git"), ValueError("bad")):  # the object read treats these two as an unreadable object
            with unittest.mock.patch.object(subprocess, "run", side_effect=exc):
                self.assertEqual(cc.sh_git_object(repo, "", "s"), ("unreadable", "a read error"))

    def test_history_of_an_empty_repository_prints_zero_commits_and_does_not_raise(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            for name in ("s.md",):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = cc.cmd_history(argparse.Namespace(file=os.path.join(d, name), verbose=False, log=None))
                self.assertEqual(rc, 0)
                self.assertIn("commits touching it: 0", buf.getvalue())

    def test_a_failed_second_head_read_of_an_empty_plan_is_sh7_and_never_raises(self):
        import tempfile
        real = cc.sh_run
        fake = lambda repo_, *a, **kw: None if a == ("rev-parse", "--verify", "-q", "HEAD") else real(repo_, *a, **kw)  # only cmd_history's own read, not the plan's HEAD^{commit}
        dag, with_commits, shas = self.build(ROWS["3"][0])
        with tempfile.TemporaryDirectory() as empty:
            subprocess.run(["git", "init", "-q", empty], check=True)
            for repo, name in ((empty, "s.md"), (with_commits, "missing.md")):  # no commit at all, and commits but a file that was never there
                buf = io.StringIO()
                with unittest.mock.patch.object(cc, "sh_run", fake), contextlib.redirect_stdout(buf):
                    cc.cmd_history(argparse.Namespace(file=os.path.join(repo, name), verbose=False, log=None))
                self.assertIn("SH7", buf.getvalue(), buf.getvalue())
                self.assertIn("not checkable: git could not read HEAD", buf.getvalue())
                self.assertNotIn("commits touching it", buf.getvalue())

    def test_the_kind_of_an_outside_c_parent_is_read_for_that_one_name_only(self):
        dag, repo, shas = self.build([(0, [], {"n1": "S:x"}), (1, [0], {"n1": "S:x", "o": "o1"}), (2, [1], {"n2": "S:x"})])  # c1 only changes `o`: it is not in C
        plan, calls = self.calls_of(lambda: cc.sh_history_plan(repo, "n2"))
        self.assertEqual([(c, n) for c, n, *_ in plan], [(shas[0], "n1"), (shas[2], "n2")])
        reads = [a for a, _ in calls if a[0] == "ls-tree" and shas[1] in a]
        self.assertEqual(len(reads), 1, reads)  # once (cached), not once per name of N
        self.assertEqual(reads[0][reads[0].index("--") + 1:], ("n1",), "the parent's name only: the rename's old name")

    def test_generic_history_reads_a_commit_subject_that_contains_pipes(self):
        dag, repo, shas = self.build([(0, [], {"p.md": "plain"})])
        subprocess.run(["git", "-C", repo, "commit", "-q", "--amend", "-m", "a | b | c, with pipes in the subject"], check=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cc.cmd_history(argparse.Namespace(file=os.path.join(repo, "p.md"), verbose=False, log=None)), 0)
        self.assertIn("commits touching it: 1", buf.getvalue())

    def test_a_commit_message_is_read_once_per_commit_not_once_per_item(self):
        spec, rel, want, head, _ = ROWS["24"]  # the merge and the commit that holds two names each have two items
        dag, repo, shas = self.build(spec)
        _, calls = self.calls_of(lambda: cc.sh_history(repo, rel))
        reads = [a for a, _ in calls if a[:3] == ("log", "-1", "--format=%B")]
        self.assertEqual(len(reads), 4)  # four commits in the plan, six items
        self.assertEqual(len({a[3] for a in reads}), 4)

    def test_a_bug_in_the_plan_fails_closed_and_history_prints_sh7(self):
        dag, repo, shas = self.build([(0, [], {"s.md": "S:x"}), (1, [0], {"s.md": "S:x+"})])
        why = []
        with unittest.mock.patch.object(cc, "sh_name_status", side_effect=RuntimeError("boom")):
            self.assertIsNone(cc.sh_history_plan(repo, "s.md", why))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cc.cmd_history(argparse.Namespace(file=os.path.join(repo, "s.md"), verbose=False, log=None))
        self.assertEqual(why, ["internal error RuntimeError"])
        self.assertIn("not checkable", buf.getvalue())
        self.assertIn("internal error RuntimeError", buf.getvalue())

    def test_a_shallow_repository_reason_is_exact_and_an_unexpected_answer_is_cut_at_20_characters(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        shallow = repo + "-shallow2"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file:///" + repo.replace("\\", "/"), shallow], check=True, capture_output=True)
        self.addCleanup(lab.rm_tree, shallow)
        why = []
        self.assertIsNone(cc.sh_history_plan(shallow, "s", why))
        self.assertEqual(why, ["a shallow repository hides history"])
        real = cc.sh_run
        fake = lambda repo_, *a, **kw: ("x" * 30 + "\n") if "--is-shallow-repository" in a else real(repo_, *a, **kw)
        why = []
        with unittest.mock.patch.object(cc, "sh_run", fake):
            self.assertIsNone(cc.sh_history_plan(repo, "s", why))
        self.assertEqual(why, ["git answered %r for --is-shallow-repository" % ("x" * 20)])

    def test_a_malformed_tree_record_is_a_failed_read_not_an_absent_file(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        real = cc.sh_run
        for bad in ("100644 blob\ts\0", "100644 blob abc 12 s\0", "100644 blob abc 12\t\0", "100644 blob abc 12 extra\ts\0"):
            fake = lambda repo_, *a, _bad=bad, **kw: _bad if a and a[0] == "ls-tree" else real(repo_, *a, **kw)
            why = []
            with unittest.mock.patch.object(cc, "sh_run", fake):
                self.assertIsNone(cc.sh_history_plan(repo, "s", why), bad)
            self.assertEqual(why, ["git printed a tree record that cannot be read"], bad)

    def test_sh_history_gives_the_reason_in_its_sh7_line_and_in_the_callers_list(self):
        dag, repo, shas = self.build(ROWS["10"][0])
        shallow = repo + "-shallow3"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file:///" + repo.replace("\\", "/"), shallow], check=True, capture_output=True)
        self.addCleanup(lab.rm_tree, shallow)
        mine = []
        got = cc.sh_history(shallow, "s", None, mine)
        self.assertEqual(mine, ["a shallow repository hides history"])
        self.assertEqual(got[0][1][0][2], "not checkable: git could not read the history (a shallow repository hides history)")
        self.assertIn("(a shallow repository hides history)", cc.sh_history(shallow, "s")[0][1][0][2])

    def test_a_label_that_would_repeat_a_commit_prints_the_seven_characters_and_the_name(self):
        spec, rel, want, head, _ = ROWS["24"]
        dag, repo, shas = self.build(spec)
        labels = [h for h, _ in cc.sh_history(repo, rel)]
        two = {shas[2][:7] + ":s", shas[2][:7] + ":t", shas[3][:7] + ":s", shas[3][:7] + ":t"}
        self.assertEqual(sorted(labels), sorted(two | {shas[0][:7], shas[1][:7]}))

    def test_g3_and_g4_reach_sh_git_object_and_precommit(self):
        spec, rel, want, head, _ = ROWS["3"]
        dag, repo, shas = self.build(spec)
        with unittest.mock.patch.dict(os.environ, {"GIT_TRACE": "1"}):
            self.assertEqual(cc.sh_git_object(repo, shas[0], "old")[0], "unreadable")  # a line on standard error is a failed read here too
            got = cc.sh_precommit(repo, "m")
        self.assertEqual([[(c, s) for c, s, _ in res] for _, res in got], [[("SH7", "FAIL")]])
        _, calls = self.calls_of(lambda: cc.sh_precommit(repo, "m"))
        staged = [a for a, _ in calls if a[:2] == ("diff", "--cached")]
        self.assertTrue(staged and all("-l0" in a for a in staged), "precommit's rename-aware diff is exhaustive (G4)")


class RecordsParity(PlanBase):
    """R25-6 (review 25 round 3): the oracle's `records` is checked against REAL `git diff-tree -M -l0 -r --name-status -z` for every pair of object kinds
    (regular file, oversized regular file, symlink, gitlink, directory), at one path and as a rename, in both directions. One repository holds one pair of
    commits per scenario; the model's records of the same two trees must equal git's (as multisets of (status, old, new))."""
    KINDS = ("f", "big", "l", "g", "dir")

    @staticmethod
    def obj(kind, fid=1, near=False):
        if kind == "f":  # `near`: a regular file whose content is 99.99% that of the oversized file (git pairs the two as a rename)
            return lab.F("f", "x" * (lab.BIG_BYTES - 1) if near else "".join("f%s-%d\n" % (fid, k) for k in range(8)), fid)
        return {"big": lab.F("big", "", fid), "l": lab.F("l", "target-%s" % fid, fid), "g": lab.F("g", "1" * 40, fid), "dir": lab.F("dir", "", fid)}[kind]

    def scenarios(self):
        out = []
        for a in self.KINDS:
            for b in self.KINDS:
                if a != b:
                    out.append(("same path %s -> %s" % (a, b), {"s": self.obj(a)}, {"s": self.obj(b)}))
                near = {a, b} == {"f", "big"}
                out.append(("rename %s -> %s" % (a, b), {"old": self.obj(a, near=near)}, {"new": self.obj(b, near=near)}))
        out.append(("same path f edited", {"s": self.obj("f")}, {"s": lab.F("f", "edited\n", 1)}))
        out.append(("same path l retargeted", {"s": self.obj("l")}, {"s": lab.F("l", "other-target", 1)}))
        out.append(("same path g moved", {"s": self.obj("g")}, {"s": lab.F("g", "2" * 40, 1)}))
        # round 4 (R25-8, A03, A11): a symlink or a gitlink that is renamed AND changed is not a rename for git; directory leaves have one content, so they pair in path order whatever their ids
        out.append(("rename and retarget a symlink", {"old": lab.F("l", "a" * 100, 1)}, {"new": lab.F("l", "a" * 99 + "b", 1)}))
        out.append(("rename and move a gitlink", {"old": lab.F("g", "1" * 40, 1)}, {"new": lab.F("g", "2" * 40, 1)}))
        out.append(("one directory renamed, other ids", {"a": self.obj("dir", 1)}, {"b": self.obj("dir", 2)}))
        out.append(("two directories renamed, same ids", {"a": self.obj("dir", 1), "z": self.obj("dir", 2)}, {"b": self.obj("dir", 1), "y": self.obj("dir", 2)}))
        out.append(("two directories renamed, crossed ids", {"a": self.obj("dir", 1), "z": self.obj("dir", 2)}, {"b": self.obj("dir", 2), "y": self.obj("dir", 1)}))
        out.append(("a directory renamed while another stays", {"a": self.obj("dir", 1), "k": self.obj("dir", 2)}, {"b": self.obj("dir", 1), "k": self.obj("dir", 2)}))
        return out

    @staticmethod
    def parse(raw):
        tok, recs, i = raw.decode().split("\0"), [], 0
        while i < len(tok) and tok[i]:
            st = tok[i]
            if st[0] in "RC":
                recs.append((st[0], tok[i + 1], tok[i + 2]))
                i += 3
            else:
                recs.append((st[0], tok[i + 1], tok[i + 1]))
                i += 2
        return sorted(recs)

    def git_records(self, repo, *revs):
        return self.parse(subprocess.run(["git", "-C", repo, "diff-tree", "-M", "-l0", "-r", "--name-status", "-z", "--no-commit-id", "--root", *revs], capture_output=True, check=True).stdout)

    def test_records_equals_real_git_for_every_pair_of_object_kinds(self):
        scen = self.scenarios()
        commits = []
        for i, (_name, tq, tc) in enumerate(scen):
            commits += [lab.Commit(2 * i, [], tq, "q"), lab.Commit(2 * i + 1, [2 * i], tc, "c")]
        dag = lab.Dag(commits)
        repo, shas = lab.temp_repo(dag)
        self.addCleanup(lab.rm_tree, repo)
        for i, (name, tq, tc) in enumerate(scen):
            with self.subTest(scenario=name):
                self.assertEqual(sorted(lab.records(tq, tc)), self.git_records(repo, shas[2 * i], shas[2 * i + 1]))

    def test_records_of_a_root_commit_equals_real_git(self):
        dag = lab.Dag([lab.Commit(0, [], {"s": self.obj("f"), "d": self.obj("dir", 2)}, "root")])
        repo, shas = lab.temp_repo(dag)
        self.addCleanup(lab.rm_tree, repo)
        self.assertEqual(sorted(lab.records({}, dag.commits[0].tree)), self.git_records(repo, shas[0]))


class GeneratorReach(unittest.TestCase):
    """R25-7 (review 25 round 3): the reach of the generator's operations is shown from the model trees (`lab.witnesses`, parent against child deltas),
    never from the counters the generator keeps (`Dag.ops`: diagnostics only), so an operation that is counted but not performed is found."""
    def test_the_operations_the_generator_promises_are_these_twelve(self):
        self.assertEqual(lab.REACH_SEEDS, 100)  # the claim 'every operation is witnessed in 100 seeds' is this number
        self.assertEqual(lab.OPERATIONS, ("merge", "octopus", "edit", "add", "delete", "rename", "rename2", "type_symlink", "type_dir", "overwrite", "toggle", "reverse"))

    def test_every_operation_is_witnessed_in_the_trees_over_100_seeds(self):
        total = collections.Counter()
        for seed in range(lab.REACH_SEEDS):
            total.update(lab.witnesses(lab.gen_dag(seed)))
        for op in lab.OPERATIONS:
            self.assertGreater(total[op], 0, "no commit of 100 seeds shows %r in its trees: %s" % (op, dict(total)))

    def test_the_witness_of_each_operation_is_found_in_a_hand_built_pair_of_trees(self):
        f = lambda fid, body="a\n": lab.F("f", body, fid)
        std = lambda fid: lab.F("f", "flavor: standing\narchive: a.md\narchive_index: i.md\nz\n", fid)
        o = {lab.OTHER: lab.F("f", "o\n", 0)}
        cases = {
            "edit": ({"p": f(1)}, {"p": f(1, "b\n")}),
            "add": ({"p": f(1)}, {"p": f(1), "q": f(2)}),
            "delete": ({"p": f(1), "q": f(2)}, {"p": f(1)}),
            "rename": ({"p": f(1)}, {"q": f(1)}),
            "type_symlink": ({"p": f(1)}, {"p": lab.F("l", "t", 1)}),
            "type_dir": ({"p": f(1)}, {"p": lab.F("dir", "", 1)}),
            "overwrite": ({"p": f(1), "q": f(2)}, {"q": f(1)}),
            "toggle": ({"p": f(1, "z\n")}, {"p": std(1)}),
            "reverse": ({"p": lab.F("l", "t", 1)}, {"p": f(1)}),
        }
        for op, (tq, tc) in cases.items():
            with self.subTest(op=op):
                dag = lab.Dag([lab.Commit(0, [], dict(tq, **o)), lab.Commit(1, [0], dict(tc, **o))])
                self.assertEqual(lab.witnesses(dag)[op], 1, dict(lab.witnesses(dag)))
        two = lab.Dag([lab.Commit(0, [], dict({"p": f(1), "q": f(2)}, **o)), lab.Commit(1, [0], dict({"r": f(1), "s": f(2)}, **o))])
        self.assertEqual((lab.witnesses(two)["rename"], lab.witnesses(two)["rename2"]), (1, 1))
        swap = lab.Dag([lab.Commit(0, [], dict({"p": f(1), "q": f(2)}, **o)), lab.Commit(1, [0], dict({"r": f(1), "p": f(2)}, **o))])  # two renames in one commit: q onto the name p just left
        self.assertEqual(lab.witnesses(swap)["overwrite"], 0, "no file is destroyed: it is not an overwrite")
        merge = lab.Dag([lab.Commit(0, [], dict({"p": f(1)}, **o)), lab.Commit(1, [0], dict({"p": f(1)}, **o)), lab.Commit(2, [0], dict({"p": f(1)}, **o)), lab.Commit(3, [0, 1, 2], dict({"p": f(1)}, **o))])
        self.assertEqual(lab.witnesses(merge)["octopus"], 1)
        self.assertEqual(lab.witnesses(merge)["merge"], 0)


class OracleRuns(PlanBase):
    """I14 and I19: the plan against an oracle that computes it from the model's trees and semantic ids alone (random DAGs of lab.gen_dag)."""
    SEEDS = int(os.environ.get("STANDING_PLAN_SEEDS", "10"))

    def test_the_plan_equals_the_oracle_on_random_dags(self):
        checked = 0
        for seed in range(self.SEEDS):
            dag = lab.gen_dag(seed)
            repo, shas = lab.temp_repo(dag)
            self.addCleanup(lab.rm_tree, repo)
            names = sorted(n for n in dag.commits[dag.head].tree if n != lab.OTHER)
            for rel in names[:2]:
                with self.subTest(seed=seed, rel=rel):
                    items, standing, N = lab.oracle_plan(dag, rel)
                    plan = cc.sh_history_plan(repo, rel)
                    if items is None:
                        self.assertIsNone(plan, "a type change involving a suitable object")
                        continue
                    self.assertIsNotNone(plan)
                    got, got_standing = lab.plan_items(plan, shas)
                    self.assertEqual(got, items, "items (commit, name, parent paths)")
                    self.assertEqual(got_standing, standing)
                    inv = {v: k for k, v in shas.items()}
                    have = {(inv[t[0]], t[1]) for t in plan}
                    for c in sorted(dag.reachable()):  # I19: every event on a name of N maps to an item at that commit
                        for q in dag.commits[c].parents or [None]:
                            for st, o, nw in lab.records(dag.commits[q].tree if q is not None else {}, dag.commits[c].tree):
                                if st in ("A", "M", "T") and nw in N and dag.commits[c].tree[nw].kind == "f":
                                    self.assertIn((c, nw), have, "event %s %s at %d" % (st, nw, c))
                                if st == "D" and o in N and dag.commits[q].tree[o].kind == "f":
                                    self.assertIn((c, o), have, "event D %s at %d" % (o, c))
                                if st == "R" and (o in N or nw in N):
                                    self.assertTrue(o in N and nw in N, "N closes in both directions")
                                    self.assertIn((c, nw), have, "event R %s -> %s at %d" % (o, nw, c))
                    checked += 1
        self.assertGreater(checked, self.SEEDS // 2)


class EndToEnd(PlanBase):
    """What `history` prints for the R15 cases and the two merge cases of review 24 (real standing texts, the existing check unchanged)."""
    @staticmethod
    def std(w):
        return base.standing_text(w)

    def history(self, spec_commits):
        dag = lab.Dag(spec_commits)
        repo, shas = lab.temp_repo(dag)
        self.addCleanup(lab.rm_tree, repo)
        return dag, repo, shas

    def results_by_label(self, repo, rel):
        return {h: res for h, res in cc.sh_history(repo, rel)}

    def test_r15_case_1_a_merge_that_removes_the_header_one_parent_added_is_checked(self):
        w = base.world()
        short = base.copy.deepcopy(w)
        short["live"]["Ada"].pop(0)
        plain = base.standing_text(dict(short, flavor=False))
        F = lambda t: lab.F("f", t, 1)
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(plain), "o": F("o0")}), lab.Commit(1, [0], {"s.md": F(self.std(w)), "o": F("o0")}),
                                        lab.Commit(2, [0], {"s.md": F(plain), "o": F("o2")}), lab.Commit(3, [2, 1], {"s.md": F(plain), "o": F("o2")})])
        res = self.results_by_label(repo, "s.md")
        self.assertEqual(sorted(res), sorted(shas[c][:7] for c in (0, 1, 3)))
        merge = res[shas[3][:7]]
        self.assertIn(("SH6", "WARN"), {(c, s) for c, s, _ in merge}, merge)
        self.assertIn("SH1", {c for c, s, _ in merge if s == "FAIL"}, merge)

    def test_r15_case_2_a_merge_that_renames_strips_the_header_and_drops_a_row_is_checked_under_the_new_name(self):
        w = base.world()
        short = base.copy.deepcopy(w)
        short["live"]["Ada"].pop(0)
        old_plain = base.standing_text(dict(w, flavor=False))
        F = lambda t: lab.F("f", t, 1)
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(old_plain), "o": F("o0")}), lab.Commit(1, [0], {"s.md": F(self.std(w)), "o": F("o0")}),
                                        lab.Commit(2, [0], {"s.md": F(old_plain), "o": F("o2")}),
                                        lab.Commit(3, [2, 1], {"t.md": F(base.standing_text(dict(short, flavor=False))), "o": F("o2")})])
        res = self.results_by_label(repo, "t.md")
        merge = res[shas[3][:7]]
        self.assertIn(("SH6", "WARN"), {(c, s) for c, s, _ in merge}, merge)
        self.assertIn("SH1", {c for c, s, _ in merge if s == "FAIL"}, merge)
        self.assertTrue(cc.sh_ever_standing(repo, "t.md", cc.sh_history_plan(repo, "t.md")), "the identity of s.md was not lost")

    def test_r24_1_a_deletion_on_one_parent_is_seen_when_the_other_parent_renamed(self):
        w = base.world()
        F = lambda t: lab.F("f", t, 1)
        text = self.std(w)
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(text), "o": F("o0")}), lab.Commit(1, [0], {"o": F("o1")}), lab.Commit(2, [0], {"t.md": F(text), "o": F("o2")}),
                                        lab.Commit(3, [1, 2], {"t.md": F(text), "o": F("o3")})])
        res = self.results_by_label(repo, "t.md")
        self.assertIn(("SH6", "FAIL"), {(c, s) for h, r in res.items() if h.startswith(shas[1][:7]) for c, s, _ in r}, "the deletion at the first parent")
        merge = [r for h, r in res.items() if h.startswith(shas[3][:7])]
        self.assertTrue(merge and all(not any(s == "FAIL" for _, s, _ in r) for r in merge), "the merge keeps the file of its standing parent: no FAIL")

    def test_r24_2_a_rename_into_a_name_the_other_parent_holds_does_not_hide_the_loss_of_its_rows(self):
        w = base.world()
        more = base.append(w, "Ada", "a4")
        F = lambda t: lab.F("f", t, 1)
        text = self.std(w)
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(text), "o": F("o0")}), lab.Commit(1, [0], {"t.md": F(text), "o": F("o1")}),
                                        lab.Commit(2, [0], {"s.md": F(self.std(more)), "t.md": F("# an unrelated plain file\n" + "text line %d\n" * 12), "o": F("o2")}),
                                        lab.Commit(3, [1, 2], {"t.md": F(text), "o": F("o3")})])
        res = self.results_by_label(repo, "t.md")
        gone = [r for h, r in res.items() if h.startswith(shas[3][:7]) and h.endswith(":s.md")]
        self.assertTrue(gone, sorted(res))
        fails = {c for c, s, _ in gone[0] if s == "FAIL"}
        self.assertTrue({"SH6", "SH1"} <= fails, gone[0])  # the dropped file and its row, which only the other parent had

    def test_a_merge_that_renames_the_file_for_one_parent_and_drops_a_dissimilar_old_name_of_the_other_has_no_false_removed(self):
        w = base.world()
        F = lambda t: lab.F("f", t, 1)
        text = self.std(w)
        plain = "# a different plain file\n" + "".join("unrelated line %d\n" % i for i in range(30))
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(text), "o": F("o0")}), lab.Commit(1, [0], {"s.md": F(text), "o": F("o1")}),
                                        lab.Commit(2, [0], {"s.md": F(plain), "o": F("o2")}), lab.Commit(3, [1, 2], {"t.md": F(text), "o": F("o3")})])
        res = self.results_by_label(repo, "t.md")
        deletion = [r for h, r in res.items() if h == shas[3][:7] + ":s.md"]
        self.assertTrue(deletion, sorted(res))
        self.assertEqual({c for c, s, _ in deletion[0] if s == "FAIL"}, set(), "the rows are in t.md: the parent that renamed s away is checked by the item for t.md")
        self.assertEqual({c for h, r in res.items() if h == shas[3][:7] + ":t.md" for c, s, _ in r if s == "FAIL"}, set())

    def test_row_11b_a_merge_of_two_standing_parents_that_removes_the_header_prints_info_not_warn(self):
        w = base.world()
        F = lambda t: lab.F("f", t, 1)
        w1, w2 = base.append(w, "Ada", "a4"), base.append(w, "Ben", "b4")
        dag, repo, shas = self.history([lab.Commit(0, [], {"s.md": F(self.std(w))}), lab.Commit(1, [0], {"s.md": F(self.std(w1))}), lab.Commit(2, [0], {"s.md": F(self.std(w2))}),
                                        lab.Commit(3, [1, 2], {"s.md": F(base.standing_text(dict(base.append(w1, "Ben", "b4"), flavor=False)))})])
        merge = self.results_by_label(repo, "s.md")[shas[3][:7]]
        self.assertEqual({s for c, s, _ in merge if c == "SH6"}, {"INFO"}, merge)  # stated residual 15.6 (11): no WARN for the removed header


if __name__ == "__main__":
    unittest.main()
