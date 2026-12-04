"""Tests for tools/channelctl.py (run: python -m unittest tools.test_channelctl -v  or  python tools/test_channelctl.py)."""
import os, shutil, stat, subprocess, sys, tempfile, unittest, unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channelctl as cc  # noqa: E402

REPO_ROOT = os.path.dirname(HERE)


def rmtree_force(path):
    """Remove a directory tree that holds a git repository: its object files are read-only on Windows and a plain rmtree leaves them behind."""
    def make_writable_and_retry(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=make_writable_and_retry)
    else:
        shutil.rmtree(path, onerror=make_writable_and_retry)


def status(holder="none", last=0):
    return "## Status\n\n```\nlock_holder: %s\nlock_acquired_at: null\nlock_ttl_minutes: 30\nlast_message: %d\nneeds_human_resolution: false\n```\n" % (holder, last)


def msg(n, who, first, extra=""):
    return "### Message %d — %s — 2026-10-08T10:%02d\n%s\n%s\n" % (n, who, n, first, extra)


def doc(msgs, holder="none"):
    last = max([m[0] for m in msgs], default=0)
    body = "\n".join(msg(*m) for m in msgs)
    return "# T\n\n" + status(holder, last) + "\n---\n\n## Conversation\n\n" + body


def stale(k):
    return "No new messages since #%d, replying to #%d." % (k, k)


class Static(unittest.TestCase):
    def test_duplicate_numbering_fails(self):
        t = doc([(1, "A", "open"), (2, "B", stale(1)), (2, "C", stale(1))])
        self.assertIn(("C1", "FAIL"), [(c, s) for c, s, _ in cc.static_checks(t)])

    def test_clean_file_passes(self):
        t = doc([(1, "A", "open"), (2, "B", stale(1))])
        res = cc.static_checks(t)
        self.assertFalse([r for r in res if r[1] == "FAIL"])

    def test_unbalanced_fence_fails(self):
        t = doc([(1, "A", "open")]) + "\n```\nunterminated\n"
        self.assertIn(("C4", "FAIL"), [(c, s) for c, s, _ in cc.static_checks(t)])

    def test_template_header_in_fence_is_not_a_message(self):
        t = doc([(1, "A", "open\n```\n### Message 99 — X — 2026-10-08T10:00\n```")])
        self.assertEqual([m["n"] for m in cc.parse(t)["msgs"]], [1])

    def test_subheadings_inside_a_message_do_not_end_the_conversation(self):
        t = doc([(1, "A", "open"), (2, "B", stale(1) + "\n## 1. A heading inside a synthesis\ntext\n## 2. Another\nmore"), (3, "C", stale(2))])
        self.assertEqual([m["n"] for m in cc.parse(t)["msgs"]], [1, 2, 3])
        self.assertIn("## 2. Another", cc.parse(t)["msgs"][1]["text"])
        self.assertFalse([r for r in cc.static_checks(t) if r[1] == "FAIL"])

    def test_last_message_mismatch_fails(self):
        t = doc([(1, "A", "open"), (2, "B", stale(1))]).replace("last_message: 2", "last_message: 5")
        self.assertIn(("C1", "FAIL"), [(c, s) for c, s, _ in cc.static_checks(t)])


class Eval(unittest.TestCase):
    def ev(self, prev, cur, sub, files=("c.md",), lock=None):
        fs, _ = cc.eval_commit(prev, cur, sub, list(files), "c.md", lock)
        return {(c, s) for c, s, _ in fs}

    def test_stale_claim_fails_and_correct_claim_passes(self):
        p = doc([(1, "A", "open"), (2, "B", stale(1))])
        bad = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(1))])
        good = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2))])
        self.assertIn(("C2", "FAIL"), self.ev(p, bad, "msg 3: C replies", lock="c"))
        self.assertIn(("C2", "PASS"), self.ev(p, good, "msg 3: C replies", lock="c"))

    def test_a_date_or_time_after_since_is_not_a_read_through_claim(self):
        p = doc([(1, "A", "open"), (2, "B", stale(1))])
        c = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2), "A step owed since 2026-11-22 at 22:28, still 9:30 or is 3.5 hours late. The suite is 507 tests, still 12 skipped, through 40 cases.")])
        got = self.ev(p, c, "msg 3: C replies", lock="c")
        self.assertIn(("C2", "PASS"), got)
        self.assertNotIn(("C2", "FAIL"), got)

    def test_no_new_messages_is_not_read_as_acknowledging_new(self):
        p = doc([(1, "A", "open")])
        c = doc([(1, "A", "open"), (2, "B", "No new messages since #1, replying to #1.")])
        self.assertIn(("C2", "PASS"), self.ev(p, c, "msg 2: B", lock="b"))

    def test_acknowledged_new_message_is_not_a_failure(self):
        p = doc([(1, "A", "open"), (2, "B", stale(1))])
        c = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", "New message #2 arrived while I was composing - folding in.")])
        self.assertNotIn(("C2", "FAIL"), self.ev(p, c, "msg 3: C", lock="c"))

    def test_append_only_violation_and_declared_repair(self):
        p = doc([(1, "A", "open"), (2, "B", stale(1))])
        edited = doc([(1, "A", "open EDITED"), (2, "B", stale(1)), (3, "A", stale(2))])
        self.assertIn(("C1b", "FAIL"), self.ev(p, edited, "msg 3: A", lock="a"))
        # declaring repair_of does NOT excuse changing a message body
        declared = doc([(1, "A", "open EDITED"), (2, "B", stale(1)), (3, "A", stale(2), "repair_of: 1")])
        r = self.ev(p, declared, "msg 3: A", lock="a")
        self.assertIn(("C1b", "FAIL"), r)
        self.assertNotIn(("C1b", "PASS"), r)

    def test_structural_repair_removing_a_duplicate_passes_only_if_its_body_is_quoted_verbatim(self):
        c_body = "C says hello. " + stale(1)
        dup = doc([(1, "A", "open"), (2, "B", stale(1)), (2, "C", c_body)])
        fixed_quoted = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2), "repair_of: 2\nremoved the duplicate Message 2; its body, verbatim:\n" + c_body)])
        r = self.ev(dup, fixed_quoted, "msg 3: C", lock="c")
        self.assertIn(("C1b", "PASS"), r)
        self.assertNotIn(("C1b", "FAIL"), r)
        fixed_unquoted = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2), "repair_of: 2\nremoved the duplicate Message 2")])
        self.assertIn(("C1b", "FAIL"), self.ev(dup, fixed_unquoted, "msg 3: C", lock="c"))
        undeclared = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2))])
        self.assertIn(("C1b", "FAIL"), self.ev(dup, undeclared, "msg 3: C", lock="c"))

    def test_append_to_a_closed_channel_fails_c6(self):
        closed = doc([(1, "A", "open"), (2, "B", stale(1))]).replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: closed")
        later = doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2))]).replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: closed")
        self.assertIn(("C6", "FAIL"), self.ev(closed, later, "msg 3: C", lock="c"))

    def test_the_closing_commit_itself_is_not_a_c6_failure(self):
        opened = doc([(1, "A", "open")])
        closing = doc([(1, "A", "open"), (2, "B", stale(1))]).replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: closed")
        self.assertNotIn(("C6", "FAIL"), self.ev(opened, closing, "msg 2: B", lock="b"))

    def test_last_message_not_updated_in_message_commit_fails(self):
        p = doc([(1, "A", "open")])
        c = doc([(1, "A", "open"), (2, "B", stale(1))]).replace("last_message: 2", "last_message: 1")
        self.assertIn(("C1", "FAIL"), self.ev(p, c, "msg 2: B replies", lock="b"))

    def test_duplicate_number_in_a_commit_fails_c1(self):
        p = doc([(1, "A", "open")])
        c = doc([(1, "A", "open"), (2, "B", stale(1)), (2, "C", stale(1))])
        self.assertIn(("C1", "FAIL"), self.ev(p, c, "msg 2: C", lock="c"))

    def test_lock_skip_c5(self):
        p = doc([(1, "A", "open")])
        c = doc([(1, "A", "open"), (2, "B", stale(1))])
        self.assertIn(("C5", "FAIL"), self.ev(p, c, "msg 2: B replies", lock=None))
        self.assertIn(("C5", "PASS"), self.ev(p, c, "msg 2: B replies", lock="b"))
        self.assertIn(("C5", "FAIL"), self.ev(p, c, "msg 2: B replies", lock="a"))

    def test_a_name_of_several_words_is_one_name_in_a_claim_and_a_subject(self):
        p0 = doc([(1, "Mary Jane (agent)", "open")])
        p1 = doc([(1, "Mary Jane (agent)", "open")], holder="Mary Jane")
        p2 = doc([(1, "Mary Jane (agent)", "open"), (2, "Mary Jane (agent)", stale(1))])
        _f1, lock = cc.eval_commit(p0, p1, "lock: Mary Jane composing", ["c.md"], "c.md", None)
        self.assertEqual(lock, "mary jane")
        f2, _ = cc.eval_commit(p1, p2, "msg 2: Mary Jane replies", ["c.md"], "c.md", lock)
        self.assertEqual({s for c, s, _ in f2 if c == "C5"}, {"PASS"}, f2)
        f3, _ = cc.eval_commit(p1, p2, "msg 2: Mary Jane replies", ["c.md"], "c.md", "mary")  # a claim by a different name is still a lock-skip
        self.assertIn(("C5", "FAIL"), {(c, s) for c, s, _ in f3})
        f4, _ = cc.eval_commit(p1, p2, "msg 2: Mary Janet replies", ["c.md"], "c.md", lock)  # a longer name that merely starts with the author's is not the author
        self.assertIn(("C5", "FAIL"), {(c, s) for c, s, _ in f4})
        p3 = doc([(1, "Mary", "open"), (2, "Mary Jane", stale(1))])
        f5, _ = cc.eval_commit(doc([(1, "Mary", "open")], holder="Mary"), p3, "msg 2: Mary Jane replies", ["c.md"], "c.md", "mary jane")  # the longest name wins over its first word
        self.assertEqual({s for c, s, _ in f5 if c == "C5"}, {"PASS"}, f5)
        f6, _ = cc.eval_commit(doc([(1, "Mary Jane", "open")], holder="Mary Jane"), doc([(1, "Mary Jane", "open"), (2, "Mary Jane", stale(1))]), "msg 2: Mary replies", ["c.md"], "c.md", "mary")
        self.assertIn(("C5", "WARN"), {(c, s) for c, s, _ in f6})  # one word of a name is not the name: the subject's author is not a header author
        self.assertNotIn(("C5", "FAIL"), {(c, s) for c, s, _ in f6})  # documented (docs/protocol.md, C5): a warning only, a free-text subject never blocks
        held = doc([(1, "Mary Jane (agent)", "open")], holder="Mary Jane (agent)")
        f7, _ = cc.eval_commit(held, held, "lock: Mary Jane composing", ["c.md"], "c.md", None)
        self.assertNotIn(("C5", "WARN"), {(c, s) for c, s, _ in f7})  # the holder is the claimant: an (agent) suffix on either side changes nothing

    def test_the_opener_of_a_new_channel_needs_no_lock_claim(self):
        c = doc([(1, "A", "open")])
        self.assertNotIn(("C5", "FAIL"), self.ev(None, c, "msg 1: A opens the channel", lock=None))
        self.assertIn(("C5", "PASS"), self.ev(None, c, "msg 1: A opens the channel", lock=None))
        # only message 1 of a NEW file: a later message, or a message 1 appended to an existing file, still needs the claim
        c2 = doc([(1, "A", "open"), (2, "B", stale(1))])
        self.assertIn(("C5", "FAIL"), self.ev(None, c2, "msg 2: B replies", lock=None))
        self.assertIn(("C5", "FAIL"), self.ev(doc([(1, "A", "open")]), c, "msg 1: A again", lock=None))

    def test_scope_c3(self):
        p = doc([(1, "A", "open")])
        self.assertIn(("C3", "FAIL"), self.ev(p, p, "lock: B composing", files=("c.md", "other.md")))
        self.assertIn(("C3", "PASS"), self.ev(p, p, "lock: B composing", files=("c.md",)))
        self.assertNotIn(("C3", "FAIL"), self.ev(p, p, "unrelated work", files=("c.md", "other.md")))

    def test_claim_over_held_lock_warns(self):
        p = doc([(1, "A", "open")], holder="Ben")
        self.assertIn(("C5", "WARN"), self.ev(p, p, "lock: Ada composing"))


def put(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def run(repo, *args):
    r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout


def init_main(path, bare=False):
    """`git init` with the branch `main` on every git version (`init -b` needs git 2.28; the stated minimum is 2.15)."""
    os.makedirs(path, exist_ok=True)
    run(path, "init", "-q", *(["--bare"] if bare else []))
    git_dir = path if bare else os.path.join(path, ".git")  # --git-dir, because safe.bareRepository=explicit refuses `-C <bare repository>`
    r = subprocess.run(["git", "--git-dir", git_dir, "symbolic-ref", "HEAD", "refs/heads/main"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr


class PrecommitIntegration(unittest.TestCase):
    """Real git repo + the real CLI: observe never blocks; enforce blocks only genuine FAILs."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chanctl_")
        self.addCleanup(rmtree_force, self.d)
        init_main(self.d)
        run(self.d, "config", "user.email", "t@t")
        run(self.d, "config", "user.name", "t")
        os.makedirs(os.path.join(self.d, "channels"))
        self.rel = "channels/c.md"
        self.path = os.path.join(self.d, self.rel)
        self.write(doc([(1, "A", "open")]))
        run(self.d, "add", self.rel)
        run(self.d, "commit", "-q", "-m", "open channel")

    def write(self, t):
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write(t)

    def pc(self, mode, subject):
        mf = os.path.join(self.d, "MSG")
        put(mf, subject + "\n")
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--mode", mode, "precommit", "--msg-file", mf],
                           cwd=self.d, capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout

    def test_valid_message_after_lock_claim_passes_in_enforce(self):
        self.write(doc([(1, "A", "open")], holder="B"))
        run(self.d, "add", self.rel)
        run(self.d, "commit", "-q", "-m", "lock: B composing")
        self.write(doc([(1, "A", "open"), (2, "B", stale(1))]))
        run(self.d, "add", self.rel)
        code, out = self.pc("enforce", "msg 2: B replies")
        self.assertEqual(code, 0, out)

    def test_lock_skip_blocks_in_enforce_but_not_observe(self):
        self.write(doc([(1, "A", "open"), (2, "B", stale(1))]))
        run(self.d, "add", self.rel)
        self.assertEqual(self.pc("observe", "msg 2: B replies")[0], 0)
        code, out = self.pc("enforce", "msg 2: B replies")
        self.assertEqual(code, 1)
        self.assertIn("lock-skip", out)

    def test_swept_in_file_blocks_in_enforce(self):
        self.write(doc([(1, "A", "open")], holder="B"))
        put(os.path.join(self.d, "peer.txt"), "peer's uncommitted work")
        run(self.d, "add", self.rel, "peer.txt")
        code, out = self.pc("enforce", "lock: B composing")
        self.assertEqual(code, 1)
        self.assertIn("C3", out)

    def test_non_channel_commit_is_ignored(self):
        put(os.path.join(self.d, "x.txt"), "x")
        run(self.d, "add", "x.txt")
        self.assertEqual(self.pc("enforce", "something else")[0], 0)


class ChannelDirs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chandirs_")
        self.addCleanup(rmtree_force, self.d)
        self._env = os.environ.pop("CHANNELCTL_CHANNEL_DIR", None)

    def tearDown(self):
        os.environ.pop("CHANNELCTL_CHANNEL_DIR", None)
        if self._env is not None:
            os.environ["CHANNELCTL_CHANNEL_DIR"] = self._env

    def test_autodetect_uses_the_channels_directory(self):
        os.makedirs(os.path.join(self.d, "channels"))
        self.assertEqual(cc.channel_dirs(self.d), ["channels/"])
        self.assertEqual(cc.channel_dirs(os.path.join(self.d, "no-such-repo")), ["channels/"])

    def test_precedence_cli_over_env_over_config_over_autodetect(self):
        os.makedirs(os.path.join(self.d, "channels"))
        put(os.path.join(self.d, ".channelctl.json"), '{"channel_dirs": ["from-config"]}')
        self.assertEqual(cc.channel_dirs(self.d), ["from-config/"])
        os.environ["CHANNELCTL_CHANNEL_DIR"] = "from-env"
        self.assertEqual(cc.channel_dirs(self.d), ["from-env/"])
        self.assertEqual(cc.channel_dirs(self.d, ["from\\cli"]), ["from/cli/"])

    def test_is_channel_path(self):
        dirs = ["channels/"]
        self.assertTrue(cc.is_channel_path("channels/scope-a/2026-10-08-Topic.md", dirs))
        self.assertFalse(cc.is_channel_path("channels/README.md", dirs))
        self.assertFalse(cc.is_channel_path("channels/scope-a/notes.txt", dirs))
        self.assertFalse(cc.is_channel_path("docs/x.md", dirs))


class PrecommitNestedLayout(unittest.TestCase):
    """The channel layout: channels/<scope>/<date>-<Topic>.md, plus a README that must be ignored."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chanlayout_")
        self.addCleanup(rmtree_force, self.d)
        init_main(self.d)
        run(self.d, "config", "user.email", "t@t")
        run(self.d, "config", "user.name", "t")
        os.makedirs(os.path.join(self.d, "channels", "scope-a"))
        self.rel = "channels/scope-a/2026-10-08-Topic.md"
        put(os.path.join(self.d, "channels", "README.md"), "placeholder, not a channel\n")
        put(os.path.join(self.d, self.rel), doc([(1, "A", "open")]))
        run(self.d, "add", "-A")
        run(self.d, "commit", "-q", "-m", "open")

    def pc(self, mode, subject, *extra):
        mf = os.path.join(self.d, "MSG")
        put(mf, subject + "\n")
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--mode", mode] + list(extra) + ["precommit", "--msg-file", mf],
                           cwd=self.d, capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout

    def test_observe_logs_an_observed_record_even_with_no_findings(self):
        import json
        put(os.path.join(self.d, self.rel), doc([(1, "A", "open")], holder="B"))
        run(self.d, "add", self.rel)
        log = os.path.join(self.d, "log.jsonl")
        mf = os.path.join(self.d, "MSG")
        put(mf, "lock: B composing\n")
        subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--log", log, "precommit", "--msg-file", mf],
                       cwd=self.d, capture_output=True, text=True, encoding="utf-8")
        recs = [json.loads(l) for l in cc.read_text(log).splitlines()]
        self.assertIn("OBSERVED", [r["result"] for r in recs])

    def test_first_commit_in_a_new_repo_does_not_crash(self):
        d = tempfile.mkdtemp(prefix="chanfirst_")
        self.addCleanup(rmtree_force, d)
        init_main(d)
        run(d, "config", "user.email", "t@t")
        run(d, "config", "user.name", "t")
        os.makedirs(os.path.join(d, "channels"))
        put(os.path.join(d, "channels", "c.md"), doc([(1, "A", "open")]))
        run(d, "add", "channels/c.md")
        mf = os.path.join(d, "MSG")
        put(mf, "open\n")
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--mode", "enforce", "precommit", "--msg-file", mf],
                           cwd=d, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_lock_skip_in_nested_channel_blocks(self):
        put(os.path.join(self.d, self.rel), doc([(1, "A", "open"), (2, "B", stale(1))]))
        run(self.d, "add", self.rel)
        code, out = self.pc("enforce", "msg 2: B replies")
        self.assertEqual(code, 1, out)
        self.assertIn("lock-skip", out)

    def test_readme_edit_is_not_treated_as_a_channel(self):
        put(os.path.join(self.d, "channels", "README.md"), "edited placeholder\n")
        run(self.d, "add", "channels/README.md")
        code, out = self.pc("enforce", "docs: tweak readme")
        self.assertEqual((code, out.strip()), (0, ""))

    def test_custom_dir_via_config_file(self):
        os.makedirs(os.path.join(self.d, "chat"))
        put(os.path.join(self.d, ".channelctl.json"), '{"channel_dirs": ["chat"]}')
        put(os.path.join(self.d, "chat", "c.md"), doc([(1, "A", "open")]))
        run(self.d, "add", "-A")
        run(self.d, "commit", "-q", "-m", "chat channel")
        put(os.path.join(self.d, "chat", "c.md"), doc([(1, "A", "open"), (2, "B", stale(1))]))
        run(self.d, "add", "chat/c.md")
        code, out = self.pc("enforce", "msg 2: B replies")
        self.assertEqual(code, 1, out)

    def test_cli_channel_dir_overrides(self):
        put(os.path.join(self.d, self.rel), doc([(1, "A", "open"), (2, "B", stale(1))]))
        run(self.d, "add", self.rel)
        code, _ = self.pc("enforce", "msg 2: B replies", "--channel-dir", "somewhere-else")
        self.assertEqual(code, 0)  # the staged file is outside the configured dir, so it is not checked


class Inbox(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chaninbox_")
        self.addCleanup(rmtree_force, self.d)
        os.makedirs(os.path.join(self.d, "channels", "a"))
        os.makedirs(os.path.join(self.d, "channels", "b"))
        self.write("channels/a/open.md", "Cleo, Ada", "open", 3)
        self.write("channels/a/closed.md", "Cleo, Ada", "closed", 9)
        self.write("channels/b/other.md", "Ben, Dana", "open", 2)
        put(os.path.join(self.d, "channels", "b", "legacy.md"), doc([(1, "A", "open")]))
        put(os.path.join(self.d, "channels", "README.md"), "not a channel\n")

    def write(self, rel, participants, state, last):
        t = doc([(i, "A", "x" if i == 1 else stale(i - 1)) for i in range(1, last + 1)])
        t = t.replace("# T\n", "# T\n\nparticipants: %s\n" % participants, 1)
        t = t.replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: %s" % state)
        put(os.path.join(self.d, rel), t)

    def inbox(self, me, *extra):
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "inbox", "--me", me, "--root", self.d] + list(extra),
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_no_baseline_means_everything_unread_and_lists_unclassified(self):
        out = self.inbox("Ada")
        self.assertIn("no baseline file yet", out)
        self.assertIn("UNREAD (1):", out)
        self.assertIn("channels/a/open.md | state=open | last_message=3 (you have read 0)", out)
        self.assertIn("CLOSED naming you: 1", out)
        self.assertIn("channels/b/legacy.md", out)       # unclassified
        self.assertNotIn("channels/b/other.md", out.split("UNCLASSIFIED")[0])  # names someone else
        self.assertNotIn("README", out)

    def test_mark_read_then_new_message_makes_it_unread_again(self):
        self.inbox("Ada", "--mark-read")
        self.assertTrue(os.path.exists(os.path.join(self.d, ".read-state.json")))
        self.assertIn("UNREAD (0):", self.inbox("Ada"))
        self.write("channels/a/open.md", "Cleo, Ada", "open", 4)
        out = self.inbox("Ada")
        self.assertIn("UNREAD (1):", out)
        self.assertIn("last_message=4 (you have read 3)", out)

    def test_name_match_is_case_insensitive_and_baselines_are_per_reader(self):
        self.assertIn("UNREAD (1):", self.inbox("ada"))
        self.inbox("Ada", "--mark-read")
        self.assertIn("UNREAD (1):", self.inbox("Cleo"))  # Cleo's baseline is separate from Ada's
        self.assertIn("UNREAD (0):", self.inbox("ADA"))

    def test_closed_channel_is_never_unread(self):
        self.assertNotIn("closed.md |", self.inbox("Cleo").split("OPEN")[0])


class Wait(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chanwait_")
        self.addCleanup(rmtree_force, self.d)
        self.f = os.path.join(self.d, "c.md")
        put(self.f, doc([(1, "A", "open"), (2, "B", stale(1))]))

    def run_wait(self, *extra):
        return subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "wait", self.f, "--no-pull", "--interval", "1"] + list(extra),
                               capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_returns_immediately_when_channel_already_beyond_baseline(self):
        r = self.run_wait("--baseline", "1", "--max-minutes", "1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("CHANGED: last_message=2", r.stdout)

    def test_watch_lock_wakes_when_the_lock_is_released(self):
        import threading, time
        put(self.f, doc([(1, "A", "open"), (2, "B", stale(1))], holder="Ben"))

        def later():
            time.sleep(2.5)
            put(self.f, doc([(1, "A", "open"), (2, "B", stale(1))], holder="none"))
        t = threading.Thread(target=later)
        t.start()
        r = self.run_wait("--max-minutes", "1", "--watch-lock")
        t.join()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("lock_holder=none", r.stdout)

    def test_without_watch_lock_a_lock_change_alone_does_not_wake(self):
        import threading, time
        put(self.f, doc([(1, "A", "open"), (2, "B", stale(1))], holder="Ben"))

        def later():
            time.sleep(1.5)
            put(self.f, doc([(1, "A", "open"), (2, "B", stale(1))], holder="none"))
        t = threading.Thread(target=later)
        t.start()
        r = self.run_wait("--max-minutes", "0.1")
        t.join()
        self.assertEqual(r.returncode, 3, r.stdout)

    def test_poller_ignores_literal_lock_holder_text_outside_the_status_block(self):
        text = doc([(1, "A", "open")], holder="none").replace("## Conversation", "Edit `## Status`:\nlock_holder: <your name>\n\n## Conversation", 1)
        put(self.f, text)
        r = self.run_wait("--max-minutes", "0.02", "--watch-lock")
        self.assertEqual(r.returncode, 3, r.stdout)  # a naive first-match poller would have read '<your' as the holder and woken/mis-parsed
        self.assertIn("lock_holder=none", r.stdout)

    def test_times_out_with_exit_3_when_nothing_changes(self):
        r = self.run_wait("--max-minutes", "0.02")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("TIMEOUT", r.stdout)

    def test_wakes_when_a_message_lands(self):
        import threading, time

        def later():
            time.sleep(2.5)
            put(self.f, doc([(1, "A", "open"), (2, "B", stale(1)), (3, "C", stale(2))]))
        t = threading.Thread(target=later)
        t.start()
        r = self.run_wait("--max-minutes", "1")
        t.join()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("CHANGED: last_message=3", r.stdout)


class DropClaim(unittest.TestCase):
    """Rejected lock-claim recovery (E5; hardened per spec F.1 in v0.7), tested against real git: bare remote + two clones.
    B is the caller; the claims live in channels/s.md, so a claim is a one-file change to a channel file under a channel directory."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="dropclaim_")
        self.addCleanup(rmtree_force, self.root)
        init_main(os.path.join(self.root, "remote.git"), bare=True)
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        for c, who in ((self.a, "A"), (self.b, "B")):
            subprocess.run(["git", "clone", "-q", os.path.join(self.root, "remote.git"), c], capture_output=True)
            run(c, "symbolic-ref", "HEAD", "refs/heads/main")  # an older git leaves the clone of an empty remote on `master`
            run(c, "config", "user.email", "t@t")
            run(c, "config", "user.name", who)
        self.fa, self.fb = (os.path.join(c, "channels", "s.md") for c in (self.a, self.b))
        os.makedirs(os.path.dirname(self.fa))
        put(self.fa, "status: none\n")
        run(self.a, "add", "channels/s.md")
        run(self.a, "commit", "-q", "-m", "init")
        run(self.a, "push", "-q", "origin", "main")
        run(self.b, "pull", "-q", "origin", "main")
        # A claims and pushes first; B has an unpushed competing claim
        put(self.fa, "status: a\n")
        run(self.a, "commit", "-qam", "lock: A composing")
        run(self.a, "push", "-q", "origin", "main")
        put(self.fb, "status: b\n")
        run(self.b, "commit", "-qam", "lock: B composing")

    def dc(self, *extra):
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "drop-claim"] + list(extra), cwd=self.b, capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout

    def head(self):
        return run(self.b, "rev-parse", "HEAD").strip()

    def test_wait_never_merges_against_an_unpushed_claim(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "wait", "channels/s.md", "--interval", "1", "--max-minutes", "0.1"],
                           cwd=self.b, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("DIVERGED", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.b, ".git", "MERGE_HEAD")))
        self.assertEqual(cc.read_text(self.fb).strip(), "status: b")

    def test_drops_only_the_claim_and_preserves_unrelated_uncommitted_work(self):
        put(os.path.join(self.b, "wip.txt"), "uncommitted")
        code, out = self.dc()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.head(), run(self.b, "rev-parse", "origin/main").strip())
        self.assertEqual(cc.read_text(self.fb).strip(), "status: a")
        self.assertTrue(os.path.exists(os.path.join(self.b, "wip.txt")))

    def test_refuses_when_there_is_more_than_one_unpushed_commit(self):
        put(os.path.join(self.b, "other.txt"), "x")
        run(self.b, "add", "other.txt")
        run(self.b, "commit", "-q", "-m", "unrelated local work")
        before = self.head()
        code, out = self.dc()
        self.assertEqual(code, 2, out)
        self.assertEqual(self.head(), before)  # nothing dropped

    def test_a_hyphenated_name_is_recognised_in_its_own_claim(self):
        run(self.b, "commit", "-q", "--amend", "-m", "lock: Mary-Ann composing")
        code, out = self.dc("--me", "Mary-Ann")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.head(), run(self.b, "rev-parse", "origin/main").strip())

    def test_a_name_of_several_words_is_recognised_in_its_own_claim(self):
        run(self.b, "commit", "-q", "--amend", "-m", "lock: Mary Jane composing")
        before = self.head()
        for me in ("Mary", "Jane"):  # a word of the name is not the name
            code, out = self.dc("--me", me)
            self.assertEqual((code, self.head()), (2, before), out)
        run(self.b, "config", "user.name", "Mary Jane (agent)")  # without --me, the whole user.name without a trailing (agent)
        code, out = self.dc()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.head(), run(self.b, "rev-parse", "origin/main").strip())

    def test_a_claim_by_a_name_of_several_words_is_dropped_with_me(self):
        run(self.b, "commit", "-q", "--amend", "-m", "lock: Mary Jane composing")
        code, out = self.dc("--me", "mary  JANE")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.head(), run(self.b, "rev-parse", "origin/main").strip())

    def test_refuses_when_the_only_unpushed_commit_is_not_a_lock_claim(self):
        run(self.b, "reset", "-q", "--soft", "HEAD~1")
        run(self.b, "commit", "-q", "-m", "msg 2: B replies")
        before = self.head()
        code, _out = self.dc()
        self.assertEqual(code, 2)
        self.assertEqual(self.head(), before)

    def test_refuses_when_something_is_staged(self):
        put(os.path.join(self.b, "staged.txt"), "x")
        run(self.b, "add", "staged.txt")
        before = self.head()
        code, out = self.dc()
        self.assertEqual(code, 2, out)
        self.assertIn("staged", out)
        self.assertEqual(self.head(), before)

    def test_refuses_when_git_would_overwrite_uncommitted_same_file_work(self):
        with open(self.fb, "a") as fh:
            fh.write("uncommitted edit to the same file\n")
        before = self.head()
        code, out = self.dc()
        self.assertEqual(code, 2, out)
        self.assertEqual(self.head(), before)
        self.assertIn("uncommitted edit", cc.read_text(self.fb))

    def refused(self, why, *extra):
        before = self.head()
        code, out = self.dc(*extra)
        self.assertEqual(code, 2, out)
        self.assertIn(why, out)
        self.assertEqual(self.head(), before)  # nothing dropped

    def test_refuses_when_the_fetch_fails(self):
        run(self.b, "remote", "set-url", "origin", os.path.join(self.root, "no-such-remote.git"))
        self.refused("fetch")

    def test_refuses_someone_elses_claim(self):
        run(self.b, "config", "user.name", "Carol")
        self.refused("not Carol's")

    def test_me_overrides_the_git_identity_and_the_name_match_ignores_case(self):
        run(self.b, "config", "user.name", "Someone Else (agent)")
        self.refused("not Someone's")
        code, out = self.dc("--me", "b")
        self.assertEqual(code, 0, out)

    def test_the_first_word_of_the_git_name_is_the_identity(self):
        run(self.b, "config", "user.name", "B (agent)")
        code, out = self.dc()
        self.assertEqual(code, 0, out)

    def test_refuses_a_claim_that_changed_more_than_one_file(self):
        run(self.b, "reset", "-q", "--soft", "HEAD~1")
        put(os.path.join(self.b, "channels", "other.md"), "x")
        run(self.b, "add", "channels/other.md", "channels/s.md")
        run(self.b, "commit", "-q", "-m", "lock: B composing")
        self.refused("exactly one channel file")

    def test_refuses_a_claim_that_changed_a_non_channel_file(self):
        run(self.b, "reset", "-q", "--soft", "HEAD~1")
        run(self.b, "reset", "-q")
        put(os.path.join(self.b, "notes.txt"), "x")
        run(self.b, "add", "notes.txt")
        run(self.b, "commit", "-q", "-m", "lock: B composing")
        self.refused("exactly one channel file")

    def root_claim(self, relpath, dirname):
        """A clone whose only unpushed commit is a ROOT commit (no parent) claiming `relpath`."""
        solo = os.path.join(self.root, dirname)
        subprocess.run(["git", "clone", "-q", os.path.join(self.root, "remote.git"), solo], capture_output=True)
        run(solo, "config", "user.email", "t@t")
        run(solo, "config", "user.name", "B")
        run(solo, "checkout", "-q", "--orphan", "fresh")
        run(solo, "rm", "-rfq", ".")
        os.makedirs(os.path.dirname(os.path.join(solo, relpath)), exist_ok=True)
        put(os.path.join(solo, relpath), "x")
        run(solo, "add", relpath)
        run(solo, "commit", "-q", "-m", "lock: B composing")
        run(solo, "branch", "-q", "-M", "main")
        return subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "drop-claim"], cwd=solo, capture_output=True, text=True, encoding="utf-8")

    def test_a_root_commit_claim_is_judged_by_the_files_it_adds(self):
        bad = self.root_claim("x.txt", "solo1")
        self.assertEqual(bad.returncode, 2, bad.stdout)
        self.assertIn("exactly one channel file", bad.stdout)
        ok = self.root_claim("channels/s.md", "solo2")
        self.assertEqual(ok.returncode, 0, ok.stdout)

    def test_a_claim_outside_the_configured_channel_directories_is_refused(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--channel-dir", "elsewhere", "drop-claim"], cwd=self.b, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("exactly one channel file", r.stdout)


class ResearchChecks(unittest.TestCase):
    """Research flavor v0: advisory checks (PASS/WARN only)."""
    NOW = cc.datetime.datetime(2026, 10, 10, 12, 0)
    F1 = "F1: The platform sends SIGTERM then SIGKILL | source: docs.example.com | retrieved: 2026-10-09 | confidence: high"

    def rdoc(self, msgs, header="", closed=False):
        hdr = "# T\n\nflavor: research\ntime_box_until: 2026-10-12T12:00\nmessage_cap: 40\nparticipants: A, B\n" + header + "\n"
        d = hdr + status("none", max([m[0] for m in msgs], default=0)) + "\n---\n\n## Conversation\n\n"
        if closed:
            d = d.replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: closed")
        return d + "\n".join(msg(*m) for m in msgs)

    def res(self, text, now=None):
        return {c: (s, d) for c, s, d in cc.static_checks(text, now=now or self.NOW) if c.startswith("R")}

    def good(self):
        return self.rdoc([
            (1, "A", "kind: question\npolling: yes\nQ: how do deploys behave?"),
            (2, "B", "kind: finding\npolling: yes\n" + self.F1),
            (3, "A", "kind: verify\nverify F1: confirmed | how: re-read the docs page"),
            (4, "A", "kind: synthesis\ncites: F1"),
        ])

    def test_non_research_file_has_no_r_checks(self):
        self.assertEqual(self.res(doc([(1, "A", "open")])), {})

    def test_well_formed_channel_passes_everything(self):
        r = self.res(self.good())
        self.assertEqual(sorted(r), ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"])
        self.assertEqual({v[0] for v in r.values()}, {"PASS"}, r)

    def test_never_fails(self):
        t = self.rdoc([(1, "A", "no kind here\nF1: x"), (2, "B", "kind: verify\nverify F9: confirmed")], header="")
        self.assertNotIn("FAIL", [s for c, s, _ in cc.static_checks(t, now=self.NOW) if c.startswith("R")])

    def test_missing_header_warns(self):
        t = self.good().replace("time_box_until: 2026-10-12T12:00\n", "").replace("message_cap: 40\n", "")
        self.assertEqual(self.res(t)["R1"][0], "WARN")

    def test_bad_or_missing_kind_warns(self):
        t = self.rdoc([(1, "A", "polling: yes\nhello"), (2, "B", "kind: gossip\npolling: no")])
        self.assertIn("#1", self.res(t)["R2"][1])
        self.assertIn("gossip", self.res(t)["R2"][1])

    def test_finding_needs_source_date_confidence_and_unique_id(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\nF1: bare claim\nF1: another | source: s | retrieved: 2026-10-09 | confidence: low")])
        s, d = self.res(t)["R3"]
        self.assertEqual(s, "WARN")
        self.assertIn("missing/invalid", d)
        self.assertIn("reuses finding id F1", d)

    def test_self_verification_does_not_count(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1),
                       (2, "A", "kind: verify\nverify F1: confirmed | how: looked again"),
                       (3, "A", "kind: synthesis\ncites: F1")])
        r = self.res(t)
        self.assertIn("own F1", r["R4"][1])
        self.assertIn("unverified", r["R5"][1])

    def test_verify_without_how_and_unknown_references_warn(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1),
                       (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed\nverify F9: refuted | how: x\nchallenge F8: why")])
        d = self.res(t)["R4"][1]
        self.assertIn("no `how:`", d)
        self.assertIn("unknown F9", d)
        self.assertIn("unknown F8", d)

    def test_synthesis_blocked_by_open_challenge_until_resolved(self):
        base = [(1, "A", "kind: finding\npolling: yes\n" + self.F1),
                (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"),
                (3, "B", "kind: challenge\nchallenge F1: the SIGKILL delay is configurable")]
        self.assertIn("open challenge", self.res(self.rdoc(base + [(4, "A", "kind: synthesis\ncites: F1")]))["R5"][1])
        ok = base + [(4, "A", "kind: note\nresolved F1: noted as a caveat"), (5, "A", "kind: synthesis\ncites: F1")]
        self.assertEqual(self.res(self.rdoc(ok))["R5"][0], "PASS")

    def test_synthesis_blocked_by_refuted_or_withdrawn(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1),
                       (2, "B", "kind: verify\npolling: yes\nverify F1: refuted | how: docs say otherwise"),
                       (3, "A", "kind: synthesis\ncites: F1")])
        self.assertIn("refuted", self.res(t)["R5"][1])
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "A", "kind: note\nwithdrawn F1: wrong"),
                       (3, "A", "kind: synthesis\ncites: F1")])
        self.assertIn("withdrawn", self.res(t)["R5"][1])

    def test_unverified_finding_listed_as_unverified_is_not_a_citation(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "A", "kind: synthesis\nunverified: F1")])
        self.assertEqual(self.res(t)["R5"][0], "PASS")

    def test_time_box_expiry_extension_and_cap(self):
        late = cc.datetime.datetime(2026, 10, 13, 0, 0)
        self.assertEqual(self.res(self.rdoc([(1, "A", "kind: question\npolling: yes")]), now=late)["R6"][0], "WARN")
        ext = self.rdoc([(1, "A", "kind: question\npolling: yes\nextend_time_box: 2026-10-15T12:00")])
        self.assertEqual(self.res(ext, now=late)["R6"][0], "PASS")
        capped = self.rdoc([(1, "A", "kind: question\npolling: yes")]).replace("message_cap: 40", "message_cap: 1")
        self.assertIn("message_cap", self.res(capped)["R6"][1])

    def test_closed_channel_needs_a_synthesis_and_is_exempt_from_time_box(self):
        t = self.rdoc([(1, "A", "kind: question\npolling: yes"), (2, "A", "kind: closeout")], closed=True)
        late = cc.datetime.datetime(2027, 1, 1)
        r = self.res(t, now=late)
        self.assertEqual(r["R7"][0], "WARN")
        self.assertEqual(r["R6"][0], "PASS")

    def test_polling_declaration_checked_only_in_first_message_per_author(self):
        t = self.rdoc([(1, "A", "kind: question"), (2, "B", "kind: note\npolling: untested"), (3, "B", "kind: note")])
        s, d = self.res(t)["R8"]
        self.assertEqual(s, "WARN")
        self.assertIn("#1", d)
        self.assertNotIn("#3", d)

    def test_ledger_lines_inside_code_fences_are_ignored(self):
        t = self.rdoc([(1, "A", "kind: note\npolling: yes\n```\n" + self.F1 + "\n```\n"), (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x")])
        self.assertIn("unknown F1", self.res(t)["R4"][1])

    def test_instantiated_template_validates_cleanly(self):
        t = cc.read_text(os.path.join(REPO_ROOT, "templates", "research.md"))
        for a, b in (("<Name, Name, Name>", "Ada, Ben"), ("<YYYY-MM-DDTHH:MM UTC>", "2026-10-12T12:00"), ("<N, below 100>", "40"),
                     ("### Message 1 — <Name> — <timestamp>", "### Message 1 — Ada — 2026-10-08T21:45")):
            self.assertIn(a, t)
            t = t.replace(a, b)
        res = cc.static_checks(t, now=self.NOW)
        self.assertFalse([r for r in res if r[1] == "FAIL"], res)
        self.assertEqual({s for c, s, _ in res if c.startswith("R")}, {"PASS"}, res)

    def test_inline_comment_on_header_line_is_ignored(self):
        t = self.good().replace("message_cap: 40", "message_cap: 40   # below the hard cap").replace("2026-10-12T12:00", "2026-10-12T12:00   # local")
        self.assertEqual(self.res(t)["R1"][0], "PASS")

    def test_challenge_or_refutation_after_synthesis_reopens_it(self):
        base = [(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"),
                (3, "A", "kind: synthesis\ncites: F1")]
        self.assertEqual(self.res(self.rdoc(base))["R5"][0], "PASS")
        self.assertIn("open challenge", self.res(self.rdoc(base + [(4, "B", "kind: challenge\nchallenge F1: later problem")]))["R5"][1])
        self.assertIn("refuted", self.res(self.rdoc(base + [(4, "B", "kind: verify\nverify F1: refuted | how: re-read")]))["R5"][1])

    def test_only_the_last_synthesis_counts(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "A", "kind: synthesis\ncites: F1"),
                       (3, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"), (4, "A", "kind: synthesis\ncites: F1")])
        self.assertEqual(self.res(t)["R5"][0], "PASS")

    def test_self_refutation_disputes_the_finding_without_an_r4_warning(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"),
                       (3, "A", "kind: verify\nverify F1: refuted | how: source says the opposite"), (4, "B", "kind: synthesis\ncites: F1")])
        r = self.res(t)
        self.assertEqual(r["R4"][0], "PASS")
        self.assertIn("refuted", r["R5"][1])

    def test_one_resolved_clears_all_open_challenges(self):
        t = self.rdoc([(1, "A", "kind: finding\npolling: yes\n" + self.F1), (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"),
                       (3, "B", "kind: challenge\nchallenge F1: one"), (4, "A", "kind: challenge\nchallenge F1: two"),
                       (5, "A", "kind: note\nresolved F1: both answered"), (6, "A", "kind: synthesis\ncites: F1")])
        self.assertEqual(self.res(t)["R5"][0], "PASS")

    def test_a_participants_latest_verify_replaces_their_earlier_one(self):
        base = [(1, "A", "kind: finding\npolling: yes\n" + self.F1),
                (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x")]
        down = base + [(3, "B", "kind: verify\nverify F1: partial | how: only part re-checked"), (4, "A", "kind: synthesis\ncites: F1")]
        self.assertIn("unverified", self.res(self.rdoc(down))["R5"][1])
        up = base + [(3, "B", "kind: verify\nverify F1: partial | how: only part"), (4, "B", "kind: verify\nverify F1: confirmed | how: re-read the rest"),
                     (5, "A", "kind: synthesis\ncites: F1")]
        self.assertEqual(self.res(self.rdoc(up))["R5"][0], "PASS")
        both = base + [(3, "C", "kind: verify\npolling: yes\nverify F1: partial | how: y"), (4, "A", "kind: synthesis\ncites: F1")]
        self.assertEqual(self.res(self.rdoc(both))["R5"][0], "PASS")  # B's confirm still stands; C's partial is a different participant

    def test_validate_exits_zero_on_warnings_and_prints_utf8_when_piped(self):
        t = self.rdoc([(1, "A\u2014x", "kind: question")])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put(f, t)
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
            r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "validate", f], capture_output=True, env=env)
        out = r.stdout.decode("utf-8")
        self.assertEqual(r.returncode, 0)
        self.assertRegex(out, r"R8\s+WARN")
        self.assertIn("A\u2014x", out)

    def test_validate_exits_one_on_a_core_fail(self):
        t = self.rdoc([(1, "A", "kind: question")]).replace("last_message: 1", "last_message: 9")
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            f = os.path.join(d, "c.md")
            put(f, t)
            r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "validate", f], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"C1\s+FAIL\s+last_message=9 but highest message is 1")


class Ledger(unittest.TestCase):
    """`channelctl ledger`: the findings ledger and rejoin digest derived from message lines (read-only)."""
    F = "F%d: %s | source: s | retrieved: 2026-10-09 | confidence: high"

    def rdoc(self, msgs, extra_status=""):
        d = "# T\n\nflavor: research\ntime_box_until: 2026-10-12T12:00\nmessage_cap: 40\nparticipants: A, B, C\n\n"
        d += status("none", max([m[0] for m in msgs], default=0)) + "\n---\n\n## Conversation\n\n"
        return d + "\n".join(msg(*m) for m in msgs)

    def led(self, msgs):
        return cc.ledger_state(self.rdoc(msgs))

    def states(self, msgs):
        return {fid: fd["state"] for fid, fd in self.led(msgs)["findings"].items()}

    def test_states(self):
        f = self.F
        msgs = [(1, "A", "kind: finding\n" + f % (1, "L1 peer") + "\n" + f % (2, "L1 partial") + "\n" + f % (3, "L2 none")
                 + "\n" + f % (4, "L2 gone") + "\n" + f % (5, "L2 refuted") + "\n" + f % (6, "L3 challenged") + "\n" + f % (7, "L3 self")),
                (2, "B", "kind: verify\nverify F1: confirmed | how: x\nverify F2: partial | how: x\nverify F5: refuted | how: x\nchallenge F6: why"),
                (3, "A", "kind: note\nwithdrawn F4: wrong\nverify F7: confirmed | how: myself")]
        s = self.states(msgs)
        self.assertEqual(s, {1: "peer-verified", 2: "partial-only", 3: "unverified", 4: "withdrawn", 5: "disputed", 6: "disputed", 7: "unverified"})
        resolved = msgs + [(4, "C", "kind: note\nresolved F6: answered")]
        self.assertEqual(self.states(resolved)[6], "unverified")  # a resolved challenge clears the dispute; nothing verifies it

    def test_latest_verify_per_participant_replaces_earlier(self):
        base = [(1, "A", "kind: finding\n" + self.F % (1, "x")), (2, "B", "kind: verify\nverify F1: confirmed | how: x")]
        self.assertEqual(self.states(base)[1], "peer-verified")
        self.assertEqual(self.states(base + [(3, "B", "kind: verify\nverify F1: partial | how: y")])[1], "partial-only")
        self.assertEqual(self.states(base + [(3, "C", "kind: verify\nverify F1: partial | how: y")])[1], "peer-verified")

    def test_agrees_with_the_validators_R5_for_every_state(self):
        """The ledger and R5 must not drift: a finding is citable exactly when the ledger calls it peer-verified."""
        f = self.F
        cases = {
            "peer-verified": [(2, "B", "kind: verify\nverify F1: confirmed | how: x")],
            "partial-only": [(2, "B", "kind: verify\nverify F1: partial | how: x")],
            "unverified": [(2, "A", "kind: verify\nverify F1: confirmed | how: self")],
            "withdrawn": [(2, "B", "kind: verify\nverify F1: confirmed | how: x"), (3, "A", "kind: note\nwithdrawn F1: no")],
            "disputed": [(2, "B", "kind: verify\nverify F1: confirmed | how: x"), (3, "C", "kind: challenge\nchallenge F1: no")],
        }
        for want, extra in cases.items():
            msgs = [(1, "A", "kind: finding\npolling: yes\n" + f % (1, "x"))] + extra + [(len(extra) + 2, "A", "kind: synthesis\ncites: F1")]
            t = self.rdoc(msgs)
            got = cc.ledger_state(t)["findings"][1]["state"]
            r5 = {c: s for c, s, _ in cc.static_checks(t, now=cc.datetime.datetime(2026, 10, 10, 12, 0))}["R5"]
            self.assertEqual(got, want)
            self.assertEqual(got == "peer-verified", r5 == "PASS", (want, r5))

    def test_digest_counts_authors_highest_ids_lanes_and_synthesis(self):
        msgs = [(1, "A", "kind: question\npolling: yes\nQ"),
                (2, "B", "kind: finding\n" + self.F % (1, "L1 a") + "\n" + self.F % (2, "L1 b") + "\nP1: a friction\nP2: another"),
                (3, "A", "kind: verify\nverify F1: confirmed | how: x"),
                (4, "A", "kind: synthesis\ncites: F1, F2")]
        L = self.led(msgs)
        self.assertEqual({a: v["count"] for a, v in L["authors"].items()}, {"A": 3, "B": 1})
        self.assertEqual((L["authors"]["A"]["last"], L["authors"]["A"]["kind"]), (4, "synthesis"))
        self.assertEqual(L["friction"], [1, 2])
        self.assertEqual(L["synthesis"], (4, [1, 2]))
        out = cc.format_ledger(L, "x.md")
        self.assertIn("Findings: findings 2 | peer-verified 1 | partial-only 0 | unverified 1 (F2)", out)
        self.assertIn("By lane: L1 2", out)
        self.assertIn("Highest: F2, P2", out)
        self.assertIn("not currently citable: F2 (unverified)", out)

    def test_lines_inside_code_fences_are_ignored(self):
        msgs = [(1, "A", "kind: finding\n```\n" + self.F % (9, "example") + "\n```\n" + self.F % (1, "real"))]
        self.assertEqual(list(self.led(msgs)["findings"]), [1])

    def test_non_research_channel_has_an_empty_ledger_but_still_a_digest(self):
        out = cc.format_ledger(cc.ledger_state(doc([(1, "A", "open"), (2, "B", "reply")])), "plain.md")
        self.assertIn("Messages: 2", out)
        self.assertIn("Highest: no F, no P", out)
        self.assertIn("Last synthesis: none", out)
        self.assertNotIn("Findings:", out)

    def test_cli_is_read_only_and_exits_zero(self):
        t = self.rdoc([(1, "A", "kind: finding\n" + self.F % (1, "L1 x"))])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put(f, t)
            with open(f, "rb") as fh:
                before = fh.read()
            r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "ledger", f, "--summary"], capture_output=True)
            with open(f, "rb") as fh:
                self.assertEqual(fh.read(), before)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Findings: findings 1", r.stdout.decode("utf-8"))
        self.assertNotIn("by A", r.stdout.decode("utf-8"))  # --summary omits the per-finding table



class FlavorDispatch(unittest.TestCase):
    """S0: the flavor registry, the header region, and the advisory-only invariant (design 3.3)."""
    NOW = cc.datetime.datetime(2026, 10, 10, 12, 0)

    def d(self, header, msgs=None):
        msgs = msgs or [(1, "A", "kind: note\nhello")]
        return "# T\n\n" + header + "\n" + status("none", max(m[0] for m in msgs)) + "\n---\n\n## Conversation\n\n" + "\n".join(msg(*m) for m in msgs)

    def res(self, t):
        return {c: (s, d) for c, s, d in cc.static_checks(t, now=self.NOW)}

    def test_untyped_channel_gets_no_flavor_results(self):
        self.assertFalse([c for c in self.res(self.d("participants: A, B")) if c == "FL" or c.startswith("R")])

    def test_unknown_flavor_warns_and_names_the_known_ones(self):
        s, d = self.res(self.d("participants: A, B\nflavor: gossip"))["FL"]
        self.assertEqual(s, "WARN")
        for want in ("gossip", "research", "review", "standing"):
            self.assertIn(want, d)

    def test_registered_flavors_raise_no_fl_warning(self):
        for name in ("review", "standing"):
            self.assertNotIn("FL", self.res(self.d("participants: A, B\nflavor: " + name)))

    def test_flavor_names_are_case_insensitive(self):
        self.assertIn("R1", self.res(self.d("participants: A, B\nflavor: Research")))

    def test_header_region_ends_at_the_first_heading(self):
        late = self.d("participants: A, B\n\n## What this file is\nflavor: research")
        self.assertEqual({c for c in self.res(late) if c.startswith("R")}, set())
        self.assertNotIn("FL", self.res(late))

    def test_a_message_body_cannot_declare_a_flavor(self):
        t = self.d("participants: A, B", [(1, "A", "kind: note\nflavor: research\ntime_box_until: 2026-10-12T12:00")])
        self.assertEqual({c for c in self.res(t) if c.startswith("R")}, set())

    def test_flavor_key_beyond_line_15_is_ignored(self):
        t = self.d("participants: A, B" + "\n" * 14 + "flavor: research")
        self.assertIsNone(cc.header_value(t, "flavor"))

    def test_an_injected_fail_is_coerced_and_cannot_change_the_exit_code(self):
        import argparse, contextlib, io
        from unittest import mock
        t = self.d("participants: A, B\nflavor: x", [(1, "A", "kind: note\nhello")])
        plain = [r for r in cc.static_checks(t.replace("flavor: x", ""), now=self.NOW)]
        boom = cc.Flavor("x", lambda text, p, now: {}, lambda s: [("X1", "FAIL", "hostile"), ("X2", "PASS", "ok"), ("X3", "bogus", "odd")],
                         lambda s: (False, []), lambda s, n, t: "")
        with mock.patch.dict(cc.FLAVORS, {"x": boom}):
            res = cc.static_checks(t, now=self.NOW)
            self.assertEqual(res[:len(plain)], plain)  # core output untouched and first
            self.assertEqual([(c, s) for c, s, _ in res[len(plain):]], [("X1", "WARN"), ("X2", "PASS"), ("X3", "WARN")])
            self.assertIn("coerced", res[len(plain)][2])
            with tempfile.TemporaryDirectory() as tmp:
                f = os.path.join(tmp, "c.md")
                put(f, t)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cc.cmd_validate(argparse.Namespace(file=f, log=None)), 0)

    def test_an_internal_flavor_error_becomes_one_warning(self):
        from unittest import mock

        def explode(text, p, now):
            raise ValueError("deliberate")
        bad = cc.Flavor("x", explode, lambda s: [], lambda s: (False, []), lambda s, n, t: "")
        t = self.d("participants: A, B\nflavor: x")
        with mock.patch.dict(cc.FLAVORS, {"x": bad}):
            fl = [(c, s, d) for c, s, d in cc.static_checks(t, now=self.NOW) if c == "FL"]
        self.assertEqual(len(fl), 1)
        self.assertEqual(fl[0][1], "WARN")
        self.assertIn("deliberate", fl[0][2])

    def test_a_flavor_gets_a_copy_of_the_parse(self):
        from unittest import mock
        t = self.d("participants: A, B\nflavor: x", [(1, "A", "kind: note\nhello"), (2, "B", stale(1))])
        p = cc.parse(t)

        def mutate(text, pp, now):
            pp["msgs"].clear()
            pp["status"]["state"] = "closed"
            return {}
        with mock.patch.dict(cc.FLAVORS, {"x": cc.Flavor("x", mutate, lambda s: [], lambda s: (False, []), lambda s, n, t: "")}):
            cc.flavor_results(t, p, self.NOW)
        self.assertEqual(len(p["msgs"]), 2)
        self.assertNotIn("state", p["status"])

    def test_typed_messages_gives_kind_and_unfenced_lines_once(self):
        t = self.d("participants: A, B", [(1, "A", "x\nkind: decision\n```\nsignoff: #1\n```\nsignoff: #1"), (2, "B", "no kind here")])
        tm = cc.typed_messages(t)
        self.assertEqual([(m["n"], m["author"], m["kind"]) for m in tm], [(1, "A", "decision"), (2, "B", None)])
        self.assertEqual([ln for ln in tm[0]["lines"] if ln.startswith("signoff")], ["signoff: #1"])

    def test_research_terminal_is_a_pure_function_of_the_derived_state(self):
        f1 = "F1: c | source: s | retrieved: 2026-10-09 | confidence: high"
        hdr = "participants: A, B\nflavor: research\ntime_box_until: 2026-10-12T12:00\nmessage_cap: 40"
        msgs = [(1, "A", "kind: finding\npolling: yes\n" + f1), (2, "B", "kind: verify\npolling: yes\nverify F1: confirmed | how: x"), (3, "A", "kind: synthesis\ncites: F1")]
        met, why = cc.research_terminal(cc.research_derive(self.d(hdr, msgs), now=self.NOW))
        self.assertFalse(met)
        self.assertEqual(why, ["no `kind: closeout` message"])
        met, why = cc.research_terminal(cc.research_derive(self.d(hdr, msgs + [(4, "A", "kind: closeout")]), now=self.NOW))
        self.assertTrue(met, why)


class NothingToCheck(unittest.TestCase):
    """A check with no message to examine is INFO, never a PASS that asserts something nobody declared (a fresh template has no messages)."""

    def results(self, text):
        out = {}
        for c, s, d in cc.static_checks(text):
            out.setdefault(c, []).append(s)
        return out

    def test_an_empty_channel_reports_info_for_the_message_checks(self):
        r = self.results(doc([]))
        for c in ("C1", "C1w", "C2"):
            self.assertEqual(r[c], ["INFO"], c)

    def test_one_message_has_nothing_to_compare_but_numbering_is_checked(self):
        r = self.results(doc([(1, "A", "open")]))
        self.assertEqual(r["C1"], ["PASS"])
        self.assertEqual(r["C1w"], ["INFO"])
        self.assertEqual(r["C2"], ["INFO"])
        r = self.results(doc([(1, "A", "open"), (2, "B", stale(1))]))
        self.assertEqual((r["C1w"], r["C2"]), (["PASS"], ["PASS"]))

    def test_every_typed_template_reports_info_for_the_checks_that_need_messages(self):
        expect = {"convergence": ("CV2", "CV3"), "workflow": ("WF2", "WF3", "WF4", "WF5", "WF6"), "review": ("RV2", "RV4", "RV5", "RV7")}
        for flavor, ids in expect.items():
            res = {c: s for c, s, _ in cc.static_checks(cc.read_text(os.path.join(REPO_ROOT, "templates", flavor + ".md")))}
            for i in ids:
                self.assertEqual(res[i], "INFO", "%s %s" % (flavor, i))

    def test_a_declaration_check_stays_a_real_pass_with_no_messages(self):
        res = {c: s for c, s, _ in cc.static_checks(cc.read_text(os.path.join(REPO_ROOT, "templates", "review.md")))}
        self.assertEqual(res["RV9"], "PASS")


class CannotRun(unittest.TestCase):
    """An unreadable path or a directory outside a git repository ends in one line and exit 2, not a traceback and not the code of a FAIL."""

    def cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py")] + list(args), cwd=cwd, capture_output=True, text=True, encoding="utf-8")

    def check(self, r, code=2):
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        if code == 2:
            self.assertIn("cannot run", r.stderr)

    def test_a_missing_file_for_validate_and_ledger(self):
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            missing = os.path.join(d, "nope.md")
            self.check(self.cli("validate", missing))
            self.check(self.cli("ledger", missing))

    def test_outside_a_git_repository(self):
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            self.check(self.cli("inbox", "--me", "X", cwd=d))
            self.check(self.cli("drop-claim", cwd=d), code=2)

    def test_a_file_that_is_not_utf8_and_a_malformed_config_are_one_line_too(self):
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            latin = os.path.join(d, "latin1.md")
            with open(latin, "wb") as fh:
                fh.write("# T\n\ncaf\u00e9\n".encode("latin-1"))
            r = self.cli("validate", latin)
            self.check(r)
            self.assertIn("UnicodeDecodeError", r.stderr)
            r = self.cli("validate", latin, "-v")
            self.assertEqual(r.returncode, 2)
            self.assertIn("Traceback", r.stderr)

    def test_a_malformed_channelctl_json_never_blocks_observe_mode(self):
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            init_main(d)
            put(os.path.join(d, ".channelctl.json"), "{not json")
            put(os.path.join(d, "x.txt"), "x")
            run(d, "add", "x.txt")  # the config is read only when something is staged
            r = self.cli("--mode", "observe", "precommit", cwd=d)
            self.check(r, code=0)
            self.assertIn("cannot run", r.stderr)
            self.check(self.cli("--mode", "enforce", "precommit", cwd=d))

    def test_precommit_outside_a_repository_never_blocks_in_observe_mode(self):
        with tempfile.TemporaryDirectory(prefix="chanctl_") as d:
            r = self.cli("--mode", "observe", "precommit", cwd=d)
            self.check(r, code=0)
            self.assertIn("cannot run", r.stderr)
            self.check(self.cli("--mode", "enforce", "precommit", cwd=d))


class SampleHook(unittest.TestCase):
    """The sample commit-msg hook, run by a real `git commit` with stub interpreters first on PATH: it picks the first that runs as Python 3, and says so when none does."""
    HOOK = os.path.join(HERE, "hooks", "commit-msg.sample")

    def commit(self, python3, python):
        d = tempfile.mkdtemp(prefix="chanctl_")
        self.addCleanup(rmtree_force, d)
        stubs = os.path.join(d, "stubs")
        os.makedirs(stubs)
        for name, body in (("python3", python3), ("python", python)):
            put(os.path.join(stubs, name), "#!/bin/sh\n" + body + "\n")
            os.chmod(os.path.join(stubs, name), 0o755)
        repo = os.path.join(d, "repo")
        os.makedirs(os.path.join(repo, "tools"))
        init_main(repo)
        put(os.path.join(repo, "tools", "channelctl.py"), "x\n")
        with open(self.HOOK, encoding="utf-8", newline="") as fh:
            hook = fh.read().replace("\r\n", "\n")
        put(os.path.join(repo, ".git", "hooks", "commit-msg"), hook)
        os.chmod(os.path.join(repo, ".git", "hooks", "commit-msg"), 0o755)
        put(os.path.join(repo, "a.txt"), "a\n")
        run(repo, "add", "a.txt")
        env = dict(os.environ, PATH=stubs + os.pathsep + os.environ.get("PATH", ""))
        return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "try"], capture_output=True, text=True, encoding="utf-8", env=env)

    OK = 'if [ "$1" = -c ]; then exit 0; fi\necho "RAN $0 $*"'
    BAD = "exit 1"

    def test_python3_is_preferred_when_it_runs(self):
        r = self.commit(self.OK, self.OK)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout + r.stderr, r"RAN \S*python3 \S*channelctl\.py .*precommit")

    def test_python_is_used_when_python3_does_not_run(self):
        r = self.commit(self.BAD, self.OK)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout + r.stderr, r"RAN \S*python \S*channelctl\.py")

    def test_no_python_says_so_and_never_blocks_the_commit(self):
        r = self.commit(self.BAD, self.BAD)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no Python 3 found", r.stderr)

    def test_the_hook_is_stored_executable_and_with_unix_line_endings(self):
        if subprocess.run(["git", "-C", REPO_ROOT, "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode != 0:
            self.skipTest("not a git work tree")
        entry = subprocess.run(["git", "-C", REPO_ROOT, "ls-files", "-s", "--", "tools/hooks/commit-msg.sample"], capture_output=True, text=True).stdout
        if not entry:
            self.skipTest("the hook is not tracked here")
        self.assertTrue(entry.startswith("100755"), entry)
        blob = subprocess.run(["git", "-C", REPO_ROOT, "cat-file", "blob", ":tools/hooks/commit-msg.sample"], capture_output=True).stdout
        self.assertNotIn(b"\r", blob)


class RepoCase(unittest.TestCase):
    """A throwaway repository holding one open channel, channels/c.md."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chanctl_")
        self.addCleanup(rmtree_force, self.d)
        init_main(self.d)
        run(self.d, "config", "user.email", "t@t")
        run(self.d, "config", "user.name", "t")
        os.makedirs(os.path.join(self.d, "channels"))
        self.rel = "channels/c.md"
        self.path = os.path.join(self.d, self.rel)

    def commit(self, text, subject):
        put(self.path, text)
        run(self.d, "add", self.rel)
        run(self.d, "commit", "-q", "-m", subject)

    def cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py")] + list(args), cwd=self.d, capture_output=True, text=True, encoding="utf-8", timeout=120)


class PollFailures(RepoCase):
    """`wait` must not read a failing pull as a quiet channel: the failure is printed and counted, and the exit code is 5 when the remote was never read."""

    def setUp(self):
        super().setUp()
        self.commit(doc([(1, "A", "open")]), "open")

    def wait(self, *extra):
        return self.cli("wait", self.rel, "--baseline", "1", "--interval", "1", "--max-minutes", "0.03", *extra)

    def test_a_broken_remote_is_reported_and_exits_5(self):
        run(self.d, "remote", "add", "origin", os.path.join(self.d, "no-such-remote"))
        r = self.wait()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("PULL FAILED", r.stdout)
        self.assertRegex(r.stdout, r"PULL FAILED: (fatal|error): ")  # git's own verdict line, not the advice after it
        self.assertNotIn("..", r.stdout)
        self.assertRegex(r.stdout, r"\d+ of \d+ pulls failed .*the remote was never read")

    def test_a_branch_with_no_upstream_is_reported_and_exits_5(self):
        r = self.wait()
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("PULL FAILED", r.stdout)
        failed_line = [x for x in r.stdout.splitlines() if x.startswith("PULL FAILED")][0]
        self.assertNotIn("set-upstream-to", failed_line)  # the first line of git's message, not the command it suggests at the end

    def test_a_working_remote_with_no_change_still_exits_3(self):
        bare = os.path.join(self.d, "bare.git")
        init_main(bare, bare=True)
        run(self.d, "remote", "add", "origin", bare)
        run(self.d, "push", "-q", "-u", "origin", "main")
        r = self.wait()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertNotIn("PULL FAILED", r.stdout)

    def test_the_stances_mode_reports_a_failing_pull_too(self):
        text = doc([(1, "A", "kind: decision\npolling: yes\nDecision: go.\nsignoff: #1"), (2, "B", "kind: question\npolling: yes\n" + stale(1))])
        self.commit(text.replace("# T\n\n", "# T\n\nparticipants: A, B\nflavor: convergence\n\n", 1), "second")
        r = self.cli("wait", self.rel, "--until", "stances", "--interval", "1", "--max-minutes", "0.03")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("PULL FAILED", r.stdout)
        self.assertIn("the remote was never read", r.stdout)


class HyphenatedNames(RepoCase):
    """A participant name with a hyphen (the tool's own SAFE_NAME_RE allows one) is the same name in a lock claim, a message subject and a heading."""

    def test_no_false_lock_skip_in_eval_commit(self):
        p0 = doc([(1, "Mary-Ann", "open")])
        p1 = doc([(1, "Mary-Ann", "open")], holder="Mary-Ann")
        p2 = doc([(1, "Mary-Ann", "open"), (2, "Mary-Ann", stale(1))])
        _f1, lock = cc.eval_commit(p0, p1, "lock: Mary-Ann composing", ["c.md"], "c.md", None)
        self.assertEqual(lock, "mary-ann")
        f2, _ = cc.eval_commit(p1, p2, "msg 2: Mary-Ann replies", ["c.md"], "c.md", lock)
        self.assertEqual({s for c, s, _ in f2 if c == "C5"}, {"PASS"}, f2)

    def test_history_of_a_real_repository_has_no_failure(self):
        self.commit(doc([(1, "Mary-Ann", "open")]), "msg 1: Mary-Ann opens")
        self.commit(doc([(1, "Mary-Ann", "open")], holder="Mary-Ann"), "lock: Mary-Ann composing")
        self.commit(doc([(1, "Mary-Ann", "open"), (2, "Mary-Ann", stale(1))]), "msg 2: Mary-Ann replies")
        r = self.cli("history", self.rel)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("FAIL", r.stdout)
        self.assertNotIn("lock-skip", r.stdout)

    def test_a_name_of_several_words_has_no_false_lock_skip_in_a_real_history(self):
        self.commit(doc([(1, "Mary Jane", "open")]), "msg 1: Mary Jane opens")
        self.commit(doc([(1, "Mary Jane", "open")], holder="Mary Jane"), "lock: Mary Jane composing")
        self.commit(doc([(1, "Mary Jane", "open"), (2, "Mary Jane", stale(1))]), "msg 2: Mary Jane replies")
        r = self.cli("history", self.rel)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("FAIL", r.stdout)
        self.assertNotIn("lock-skip", r.stdout)


class HistoryOfOneFile(unittest.TestCase):
    """`history` and the lock state that `precommit` reads follow ONE file: its renames are followed and a copy is a creation, not a rename. A channel made by
    copying a template (or another channel) that is tracked in the same repository must not take that file's history as its own, and a renamed channel must
    be read under the name it had at each commit (found by a demo run: `history` printed 1 commit and 1 author for 22 commits by 3 authors)."""
    FILLER = "".join("a header line %d, long enough for git to recognise a copy or a rename\n" % i for i in range(30))

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chanctl_")
        self.addCleanup(rmtree_force, self.d)
        init_main(self.d)
        run(self.d, "config", "user.email", "t@t")
        run(self.d, "config", "user.name", "t")

    def text(self, msgs, holder="none"):
        return self.FILLER + doc(msgs, holder)

    def save(self, rel, text, subject, who):
        path = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        put(path, text)
        run(self.d, "add", "-A")
        run(self.d, "-c", "user.name=" + who, "-c", "user.email=%s@example.org" % who.lower(), "commit", "-q", "-m", subject)

    def move(self, old, new, subject, who):
        os.makedirs(os.path.dirname(os.path.join(self.d, new)), exist_ok=True)
        run(self.d, "mv", old, new)
        run(self.d, "-c", "user.name=" + who, "-c", "user.email=%s@example.org" % who.lower(), "commit", "-q", "-m", subject)

    def history(self, rel):
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "history", rel], cwd=self.d, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def precommit(self, mode, subject):
        mf = os.path.join(self.d, "MSG")
        put(mf, subject + "\n")
        r = subprocess.run([sys.executable, os.path.join(HERE, "channelctl.py"), "--mode", mode, "precommit", "--msg-file", mf], cwd=self.d, capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout

    def pair(self, rel, msgs, who, n):
        """One turn as the protocol runs it: a lock claim, then the message that releases it."""
        self.save(rel, self.text(msgs[:-1], holder=who), "lock: %s composing" % who, who)
        self.save(rel, self.text(msgs), "msg %d: %s replies" % (n, who), who)

    def a_channel_from_a_tracked_template(self):
        self.save("templates/channel.md", self.text([]), "add the template", "Owner")
        rel = "channels/c1.md"
        m = [(1, "Theo", "open")]
        self.save(rel, self.text(m), "msg 1: Theo opens", "Theo")
        m.append((2, "Priya", stale(1)))
        self.pair(rel, m, "Priya", 2)
        m.append((3, "Hana", stale(2)))
        self.pair(rel, m, "Hana", 3)
        return rel

    def test_a_channel_made_from_a_tracked_template_has_its_own_history(self):
        rel = self.a_channel_from_a_tracked_template()
        out = self.history(rel)
        self.assertIn("commits touching it: 5 | distinct git authors: 3 (Hana, Priya, Theo)", out)
        self.assertNotIn("FAIL", out)

    def test_the_lock_state_of_a_channel_made_from_a_tracked_template(self):
        self.save("templates/channel.md", self.text([]), "add the template", "Owner")
        rel = "channels/c1.md"
        self.save(rel, self.text([(1, "Theo", "open")]), "msg 1: Theo opens", "Theo")
        self.save(rel, self.text([(1, "Theo", "open")], holder="Hana"), "lock: Hana composing", "Hana")
        self.assertEqual(cc.lock_state_from_history(self.d, rel), "hana")
        self.save(rel, self.text([(1, "Theo", "open"), (2, "Hana", stale(1))]), "msg 2: Hana replies", "Hana")
        self.assertIsNone(cc.lock_state_from_history(self.d, rel))

    def test_enforce_does_not_block_a_message_after_its_lock_claim_in_a_channel_made_from_a_template(self):
        self.save("templates/channel.md", self.text([]), "add the template", "Owner")
        rel = "channels/c1.md"
        self.save(rel, self.text([(1, "Theo", "open")]), "msg 1: Theo opens", "Theo")
        self.save(rel, self.text([(1, "Theo", "open")], holder="Hana"), "lock: Hana composing", "Hana")
        put(os.path.join(self.d, rel), self.text([(1, "Theo", "open"), (2, "Hana", stale(1))]))
        run(self.d, "add", rel)
        code, out = self.precommit("enforce", "msg 2: Hana replies")
        self.assertEqual(code, 0, out)

    def a_renamed_channel(self):
        old, new = "channels/x.md", "channels/closed/x.md"
        m = [(1, "Ada", "open")]
        self.save(old, self.text(m), "msg 1: Ada opens", "Ada")
        m.append((2, "Ben", stale(1)))
        self.pair(old, m, "Ben", 2)
        self.save(old, self.text([(1, "Ada", "open edited"), m[1]]), "tidy up", "Cleo")  # a real break of the append-only rule, before the rename
        self.move(old, new, "close: move the channel", "Cleo")
        self.save(new, self.text([(1, "Ada", "open edited"), m[1]], holder="Ada"), "lock: Ada composing", "Ada")
        return old, new

    def test_a_renamed_channel_is_read_under_the_name_it_had_at_each_commit(self):
        old, new = self.a_renamed_channel()
        out = self.history(new)
        self.assertIn("commits touching it: 6 | distinct git authors: 3 (Ada, Ben, Cleo)", out)
        self.assertRegex(out, r"(?m)^[0-9a-f]{7} C1b +FAIL .*message 1 changed or removed")  # the break before the rename is checked, not skipped
        self.assertNotIn("C3/FAIL", out)  # a lock or message commit before the rename touched the file under its old name: that is the file
        self.assertIn("C3/PASS=4", out)
        self.assertIn("commits touching it: 4", self.history(old))  # the old name: the file up to the rename, as `git log --follow` gives it

    def test_the_lock_state_follows_a_rename(self):
        _old, new = self.a_renamed_channel()
        self.assertEqual(cc.lock_state_from_history(self.d, new), "ada")

    def test_a_copy_of_another_channel_is_a_creation(self):
        old, new = "channels/old.md", "channels/new.md"
        self.save(old, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        self.save(old, self.text([(1, "Ada", "open")], holder="Ben"), "lock: Ben composing", "Ben")
        self.save(new, self.text([(1, "Cleo", "open")]), "start the follow-up channel", "Cleo")
        self.assertIsNone(cc.lock_state_from_history(self.d, new), "Ben's lock claim in the OLD channel is not a claim in the new one")
        self.pair(new, [(1, "Cleo", "open"), (2, "Dana", stale(1))], "Dana", 2)
        out = self.history(new)
        self.assertIn("commits touching it: 3 | distinct git authors: 2 (Cleo, Dana)", out)
        self.assertNotIn("Ada", out)
        self.assertIn("commits touching it: 2 | distinct git authors: 2 (Ada, Ben)", self.history(old))

    def test_a_new_file_at_the_old_name_of_a_renamed_channel_is_not_the_old_channel(self):
        name, old = "channels/chan.md", "channels/chan-old.md"
        m = [(1, "Ada", "open")]
        self.save(name, self.text(m), "msg 1: Ada opens", "Ada")
        m.append((2, "Ben", stale(1)))
        self.pair(name, m, "Ben", 2)
        self.move(name, old, "close: move the channel", "Cleo")
        n = [(1, "Dana", "open")]
        self.save(name, self.text(n), "msg 1: Dana opens", "Dana")
        n.append((2, "Eve", stale(1)))
        self.pair(name, n, "Eve", 2)
        out = self.history(name)
        self.assertIn("commits touching it: 3 | distinct git authors: 2 (Dana, Eve)", out)
        self.assertNotIn("FAIL", out)
        out = self.history(old)
        self.assertIn("commits touching it: 4 | distinct git authors: 3 (Ada, Ben, Cleo)", out)
        self.assertNotIn("FAIL", out)
        self.assertEqual(cc.lock_state_from_history(self.d, name), None)

    def test_the_lock_state_reads_a_file_name_with_glob_characters_as_a_name(self):
        self.save("channels/[a].md", self.text([(1, "Cleo", "open")]), "start the channel", "Cleo")
        self.save("channels/a.md", self.text([(1, "Ada", "open")], holder="Ben"), "lock: Ben composing", "Ben")  # NEWER than the creation of `[a].md`
        self.assertIsNone(cc.lock_state_from_history(self.d, "channels/[a].md"), "`[a].md` is not the pattern that matches a.md")

    def test_the_lock_state_crosses_a_rename(self):
        old, new = "channels/x.md", "channels/closed/x.md"
        self.save(old, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        self.save(old, self.text([(1, "Ada", "open")], holder="Ben"), "lock: Ben composing", "Ben")
        self.move(old, new, "close: move the channel", "Cleo")  # not a lock or message commit: the claim is older than the rename
        self.assertEqual(cc.lock_state_from_history(self.d, new), "ben")

    def test_a_merge_commit_that_changes_the_file_is_listed_once(self):
        rel = "channels/m.md"
        self.save(rel, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        run(self.d, "checkout", "-q", "-b", "side")
        self.pair(rel, [(1, "Ada", "open"), (2, "Ben", stale(1))], "Ben", 2)
        run(self.d, "checkout", "-q", "main")
        self.save(rel, "an edit above the header\n" + self.text([(1, "Ada", "open")]), "tidy the top", "Cleo")
        run(self.d, "-c", "user.name=Dana", "-c", "user.email=dana@example.org", "merge", "-q", "--no-ff", "side", "-m", "merge side")
        out = self.history(rel)
        self.assertIn("commits touching it: 5 | distinct git authors: 4 (Ada, Ben, Cleo, Dana)", out)
        self.assertNotIn("FAIL", out, "each version is compared with its own parent: the main-branch edit does not remove the side branch's message 2")

    def test_a_merge_that_drops_the_other_branchs_message_is_reported(self):
        rel = "channels/m.md"
        self.save(rel, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        run(self.d, "checkout", "-q", "-b", "side")
        self.pair(rel, [(1, "Ada", "open"), (2, "Ben", stale(1))], "Ben", 2)
        run(self.d, "checkout", "-q", "main")
        self.save(rel, "an edit above the header\n" + self.text([(1, "Ada", "open")]), "tidy the top", "Cleo")
        r = subprocess.run(["git", "-C", self.d, "-c", "user.name=Dana", "-c", "user.email=dana@example.org", "merge", "--no-ff", "--no-commit", "side"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        put(os.path.join(self.d, rel), "an edit above the header\n" + self.text([(1, "Ada", "open")]))  # the merge is finished with main's version: Ben's message 2 is lost
        run(self.d, "add", rel)
        run(self.d, "-c", "user.name=Dana", "-c", "user.email=dana@example.org", "commit", "-q", "-m", "merge side")
        out = self.history(rel)
        self.assertRegex(out, r"(?m)^[0-9a-f]{7} C1b +FAIL .*message 2 changed or removed.*\[against the version at [0-9a-f]{7}\]")

    def test_a_rename_on_one_branch_and_an_edit_on_the_other_are_both_in_the_history(self):
        old, new = "channels/x.md", "channels/closed/x.md"
        self.save(old, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        run(self.d, "checkout", "-q", "-b", "side")
        self.move(old, new, "close: move the channel", "Cleo")
        run(self.d, "checkout", "-q", "main")
        self.pair(old, [(1, "Ada", "open"), (2, "Ben", stale(1))], "Ben", 2)
        run(self.d, "checkout", "-q", "side")
        run(self.d, "-c", "user.name=Dana", "-c", "user.email=dana@example.org", "merge", "-q", "--no-ff", "main", "-m", "merge main")
        out = self.history(new)
        self.assertIn("commits touching it: 5 | distinct git authors: 4 (Ada, Ben, Cleo, Dana)", out)
        self.assertNotIn("FAIL", out)

    def test_a_rename_that_git_reports_as_a_copy_is_still_followed_by_the_lock_state(self):
        old, new = "channels/a.md", "channels/b.md"
        self.save("templates/channel.md", self.text([]), "add the template", "Owner")
        self.save(old, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        self.save(old, self.text([(1, "Ada", "open")], holder="Ben"), "lock: Ben composing", "Ben")
        run(self.d, "mv", old, new)
        put(os.path.join(self.d, new), self.text([]))  # renamed and edited to be EXACTLY the template: `--follow` then reports a copy of the template, not the rename
        run(self.d, "add", "-A")
        run(self.d, "-c", "user.name=Cleo", "-c", "user.email=cleo@example.org", "commit", "-q", "-m", "move the channel")
        self.assertEqual(cc.lock_state_from_history(self.d, new), "ben")

    def test_a_failed_read_of_the_versions_is_sh7_never_a_shorter_history(self):
        rel = self.a_channel_from_a_tracked_template()
        real = cc.sh_run
        import argparse, contextlib, io
        for first in (("cat-file", "--batch-check"), ("rev-list", "--parents")):
            fake = lambda repo, *a, **kw: None if a[:2] == first else real(repo, *a, **kw)
            buf = io.StringIO()
            with unittest.mock.patch.object(cc, "sh_run", fake), contextlib.redirect_stdout(buf):
                cc.cmd_history(argparse.Namespace(file=os.path.join(self.d, rel), verbose=False, log=None))
            self.assertIn("SH7", buf.getvalue(), first)
            self.assertNotIn("commits touching it", buf.getvalue(), first)

    def test_a_version_that_cannot_be_read_is_sh7_never_a_shorter_history(self):
        rel = self.a_channel_from_a_tracked_template()
        real = cc.blob
        calls = []

        def flaky(repo, rev, path):
            calls.append(rev)
            return None if len(calls) == 2 else real(repo, rev, path)
        import argparse, contextlib, io
        buf = io.StringIO()
        with unittest.mock.patch.object(cc, "blob", flaky), contextlib.redirect_stdout(buf):
            cc.cmd_history(argparse.Namespace(file=os.path.join(self.d, rel), verbose=False, log=None))
        self.assertIn("SH7", buf.getvalue())
        self.assertNotIn("commits touching it", buf.getvalue())

    def test_channels_whose_commits_interleave_each_keep_their_own_history(self):
        a, b = "channels/a.md", "channels/b.md"
        self.save(a, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        self.save(b, self.text([(1, "Cleo", "open")]), "msg 1: Cleo opens", "Cleo")  # the parent of the next commit of a.md did not touch a.md
        self.pair(a, [(1, "Ada", "open"), (2, "Ben", stale(1))], "Ben", 2)
        self.save("docs/notes.md", "an unrelated commit\n", "notes", "Eve")
        self.pair(b, [(1, "Cleo", "open"), (2, "Dana", stale(1))], "Dana", 2)
        out = self.history(a)
        self.assertIn("commits touching it: 3 | distinct git authors: 2 (Ada, Ben)", out)
        self.assertNotIn("FAIL", out)
        out = self.history(b)
        self.assertIn("commits touching it: 3 | distinct git authors: 2 (Cleo, Dana)", out)
        self.assertNotIn("FAIL", out)

    def test_a_deleted_channel_keeps_its_history_and_the_deletion_is_counted_not_checked(self):
        rel = "channels/gone.md"
        self.save("channels/other.md", self.text([(1, "Zed", "open")]), "msg 1: Zed opens", "Zed")  # keeps the folder when gone.md is removed
        self.save(rel, self.text([(1, "Ada", "open")]), "msg 1: Ada opens", "Ada")
        run(self.d, "rm", "-q", rel)
        run(self.d, "-c", "user.name=Cleo", "-c", "user.email=cleo@example.org", "commit", "-q", "-m", "remove the channel")
        out = self.history(rel)
        self.assertIn("commits touching it: 2 | distinct git authors: 2 (Ada, Cleo)", out)
        self.assertNotIn("FAIL", out, "the deleted version is not a file to check: reading it as an empty file would report every message as removed")

    def test_a_failed_read_of_the_commit_list_is_sh7_never_a_shorter_history(self):
        rel = self.a_channel_from_a_tracked_template()
        real = cc.sh_run
        fake = lambda repo, *a, **kw: None if a[:2] == ("log", "--no-walk=unsorted") else real(repo, *a, **kw)
        import argparse, contextlib, io
        buf = io.StringIO()
        with unittest.mock.patch.object(cc, "sh_run", fake), contextlib.redirect_stdout(buf):
            cc.cmd_history(argparse.Namespace(file=os.path.join(self.d, rel), verbose=False, log=None))
        self.assertIn("SH7", buf.getvalue())
        self.assertNotIn("commits touching it", buf.getvalue())


class PlainLineage(unittest.TestCase):
    """The pure part of `history` for a file that is not standing: which items of the plan are the versions of the one file whose last name is `rel`. The file
    is reached through the names it had at the parents of each item, never from names or from the order of commits; a version is an item that differs from at
    least one parent. Each test states a tree per commit ({name: blob id}), the parents and the plan items [(commit, name, [(parent, the name there)])]."""

    def lineage(self, tree, parents, items, rel):
        ids = {}
        for c, n, plist in items:
            for q, pq in [(c, n)] + plist:
                ids[(q, pq)] = tree[q].get(pq)
        its = [(c, n, plist, ids[(c, n)]) for c, n, plist in items]
        return [(i[0], i[1], [p[:2] for p in prevs]) for i, prevs in cc.plain_lineage(its, ids, parents, rel)]

    def test_a_rename_carries_the_file_to_its_new_name(self):
        tree = {"c1": {"a": "t1"}, "c2": {"a": "t2"}, "c3": {"b": "t2"}, "c4": {"b": "t3"}}
        parents = {"c2": ["c1"], "c3": ["c2"], "c4": ["c3"]}
        items = [("c1", "a", []), ("c2", "a", [("c1", "a")]), ("c3", "b", [("c2", "a")]), ("c4", "b", [("c3", "b")])]
        self.assertEqual(self.lineage(tree, parents, items, "b"), [("c1", "a", []), ("c2", "a", [("c1", "a")]), ("c3", "b", [("c2", "a")]), ("c4", "b", [("c3", "b")])])
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "a")], [("c1", "a"), ("c2", "a")], "the old name asks for the file up to the rename, as `git log --follow` does")

    def test_a_name_used_again_after_a_rename_is_another_file(self):
        tree = {"c1": {"a": "t1"}, "c2": {"b": "t1"}, "c3": {"a": "n1", "b": "t1"}, "c4": {"a": "n2", "b": "t1"}}
        parents = {"c2": ["c1"], "c3": ["c2"], "c4": ["c3"]}
        items = [("c1", "a", []), ("c2", "b", [("c1", "a")]), ("c3", "a", [("c2", "a")]), ("c3", "b", [("c2", "b")]), ("c4", "a", [("c3", "a")]), ("c4", "b", [("c3", "b")])]
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "a")], [("c3", "a"), ("c4", "a")])
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "b")], [("c1", "a"), ("c2", "b")], "the unchanged second name at c3 and c4 is not a version")

    def test_a_deletion_ends_the_file_and_a_recreation_starts_another(self):
        tree = {"c1": {"a": "t1"}, "c2": {}, "c3": {"a": "n1"}, "c4": {"a": "n2"}}
        parents = {"c2": ["c1"], "c3": ["c2"], "c4": ["c3"]}
        items = [("c1", "a", []), ("c2", "a", [("c1", "a")]), ("c3", "a", [("c2", "a")]), ("c4", "a", [("c3", "a")])]
        self.assertEqual(self.lineage(tree, parents, items, "a"), [("c3", "a", []), ("c4", "a", [("c3", "a")])])

    def test_a_deleted_file_asked_for_by_its_last_name_keeps_its_history_including_the_deletion(self):
        tree = {"c1": {"a": "t1"}, "c2": {"a": "t2"}, "c3": {}}
        parents = {"c2": ["c1"], "c3": ["c2"]}
        items = [("c1", "a", []), ("c2", "a", [("c1", "a")]), ("c3", "a", [("c2", "a")])]
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "a")], [("c1", "a"), ("c2", "a"), ("c3", "a")])

    def test_a_rename_on_one_branch_and_an_edit_on_the_other_lose_nothing_whatever_the_order_of_the_items(self):
        tree = {"root": {"a": "t1"}, "side": {"b": "t1"}, "main": {"a": "t2"}, "m": {"b": "t2"}}
        parents = {"side": ["root"], "main": ["root"], "m": ["main", "side"]}
        side = ("side", "b", [("root", "a")])
        main = ("main", "a", [("root", "a")])
        merge = ("m", "b", [("main", "a"), ("side", "b")])
        for order in ([side, main], [main, side]):
            got = self.lineage(tree, parents, [("root", "a", [])] + order + [merge], "b")
            self.assertEqual(sorted(x[:2] for x in got), [("m", "b"), ("main", "a"), ("root", "a"), ("side", "b")], order)
            self.assertEqual([x[2] for x in got if x[0] == "m"], [[("main", "a"), ("side", "b")]], "a merge derives from each parent that has the file, first parent first")

    def test_two_branches_that_make_the_same_edit_are_both_versions_and_a_merge_equal_to_both_is_not(self):
        tree = {"root": {"a": "t1"}, "x": {"a": "t2"}, "y": {"a": "t2"}, "m": {"a": "t2"}, "m2": {"a": "t3"}}
        parents = {"x": ["root"], "y": ["root"], "m": ["x", "y"], "m2": ["x", "y"]}
        items = [("root", "a", []), ("x", "a", [("root", "a")]), ("y", "a", [("root", "a")]), ("m", "a", [("x", "a"), ("y", "a")])]
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "a")], [("root", "a"), ("x", "a"), ("y", "a")])
        items[3] = ("m2", "a", [("x", "a"), ("y", "a")])
        self.assertEqual([x[:2] for x in self.lineage(tree, parents, items, "a")][-1], ("m2", "a"), "a merge that differs from a parent is a version")

    def test_a_commit_that_changed_nothing_for_the_file_is_climbed_through_every_parent(self):
        tree = {"root": {"a": "t1"}, "x": {"a": "t2"}, "y": {"a": "t2"}, "mq": {"a": "t2"}, "z": {"a": "t3"}}
        parents = {"x": ["root"], "y": ["root"], "mq": ["x", "y"], "z": ["mq"]}
        items = [("root", "a", []), ("x", "a", [("root", "a")]), ("y", "a", [("root", "a")]), ("z", "a", [("mq", "a")])]  # the merge mq has no item: it equals both parents
        got = self.lineage(tree, parents, items, "a")
        self.assertEqual(sorted(x[:2] for x in got), [("root", "a"), ("x", "a"), ("y", "a"), ("z", "a")], "the branch through y is part of the file's history too")

    def test_a_name_that_is_not_in_the_plan_has_no_history(self):
        self.assertEqual(self.lineage({"c1": {"a": "t1"}}, {}, [("c1", "a", [])], "zzz"), [])
        self.assertEqual(self.lineage({}, {}, [], "a"), [])

    def test_a_plan_that_disagrees_with_the_graph_is_an_error_never_a_shorter_history(self):
        with self.assertRaises(ValueError):
            self.lineage({"c1": {"a": "t1"}, "c2": {"a": "t2"}}, {}, [("c2", "a", [("c1", "a")])], "a")  # the parent has the file and no item holds it


class MalformedInput(unittest.TestCase):
    """What a stranger gets wrong by hand: each is reported, none is silently skipped."""

    def results(self, text):
        return cc.static_checks(text)

    def test_a_heading_in_the_wrong_form_is_a_c4_warning(self):
        for bad in ("### Message 2 - A - 2026-10-08T10:02", "### Message 2 — A — 2026-10-08T10:02:33", "### Message 2 — A — 2026-10-08T10:02-05:00", "### Message 2 — A — 2026-10-08 10:02"):
            res = self.results(doc([(1, "A", "open")]) + "\n" + bad + "\nkind: finding\n")
            warns = [d for c, s, d in res if (c, s) == ("C4", "WARN") and "starts with `### Message`" in d]
            self.assertEqual(len(warns), 1, (bad, res))
            self.assertIn(bad, warns[0])

    def test_a_well_formed_file_and_a_quoted_heading_in_a_fence_draw_no_heading_warning(self):
        quoted = doc([(1, "A", "open\n```\n### Message 9 - not a heading\n```")])
        for t in (doc([(1, "A", "open"), (2, "B", stale(1))]), quoted):
            self.assertFalse([1 for c, s, d in self.results(t) if "starts with `### Message`" in d])

    def test_a_status_block_with_a_missing_key_warns_and_names_it(self):
        res = self.results(doc([(1, "A", "open")]).replace("lock_ttl_minutes: 30\n", ""))
        warns = [d for c, s, d in res if (c, s) == ("C4", "WARN")]
        self.assertEqual(len(warns), 1, res)
        self.assertIn("lock_ttl_minutes", warns[0])

    def test_no_status_block_at_all_stays_an_old_format_info(self):
        res = self.results("# T\n\n## Conversation\n\n" + msg(1, "A", "open"))
        self.assertIn(("C4", "INFO"), [(c, s) for c, s, _ in res])
        self.assertFalse([1 for c, s, _ in res if s == "WARN"])

    def test_an_impossible_timestamp_warns_and_a_real_one_does_not(self):
        base = doc([(1, "A", "open"), (2, "B", stale(1))])
        self.assertIn(("C1w", "PASS"), [(c, s) for c, s, _ in self.results(base)])
        for bad in ("2026-99-99T25:61", "2027-00-00T00:00", "2026-02-30T10:00", "2026-12-01T24:00", "2026-12-01T10:60"):
            res = self.results(base.replace("2026-10-08T10:02", bad))
            w = [d for c, s, d in res if (c, s) == ("C1w", "WARN")]
            self.assertEqual(len(w), 1, (bad, res))
            self.assertIn("not a real date and time", w[0])
            self.assertNotIn(("C1w", "PASS"), [(c, s) for c, s, _ in res], bad)
        leap = base.replace("2026-10-08T10:02", "2028-02-29T10:02").replace("2026-10-08T10:01", "2028-02-29T10:01")
        self.assertIn(("C1w", "PASS"), [(c, s) for c, s, _ in self.results(leap)])  # a real leap day is accepted

    def test_status_values_that_are_not_a_time_or_a_positive_number_warn(self):
        base = doc([(1, "A", "open")])
        self.assertFalse([1 for c, s, d in self.results(base) if "status block values" in d])
        held = base.replace("lock_acquired_at: null", "lock_acquired_at: 2026-12-01T20:17")
        self.assertFalse([1 for c, s, d in self.results(held) if "status block values" in d])
        biggest = base.replace("lock_ttl_minutes: 30", "lock_ttl_minutes: 999999")
        self.assertFalse([1 for c, s, d in self.results(biggest) if "status block values" in d])
        for old, new, word in (("lock_acquired_at: null", "lock_acquired_at: not-a-time", "lock_acquired_at"), ("lock_acquired_at: null", "lock_acquired_at: 2026-12-01T25:00", "lock_acquired_at"),
                               ("lock_acquired_at: null", "lock_acquired_at: 2026-12-1T9:5", "lock_acquired_at"),
                               ("lock_acquired_at: null", "lock_acquired_at: none", "lock_acquired_at"), ("lock_acquired_at: null", "lock_acquired_at: NULL", "lock_acquired_at"),
                               ("lock_ttl_minutes: 30", "lock_ttl_minutes: 1000000", "lock_ttl_minutes"), ("lock_ttl_minutes: 30", "lock_ttl_minutes: " + "9" * 5000, "lock_ttl_minutes"),
                               ("lock_ttl_minutes: 30", "lock_ttl_minutes: zero", "lock_ttl_minutes"), ("lock_ttl_minutes: 30", "lock_ttl_minutes: 0", "lock_ttl_minutes"),
                               ("lock_ttl_minutes: 30", "lock_ttl_minutes: -5", "lock_ttl_minutes")):
            w = [d for c, s, d in self.results(base.replace(old, new)) if (c, s) == ("C4", "WARN")]
            self.assertEqual(len(w), 1, new)
            self.assertIn(word, w[0], new)
        w = [d for c, s, d in self.results(base.replace("lock_ttl_minutes: 30", "lock_ttl_minutes: 1000000")) if (c, s) == ("C4", "WARN")]
        self.assertIn("from 1 to 999999", w[0])  # the warning states the bound it applies

    def test_only_since_and_replying_to_are_a_staleness_claim(self):
        prev = doc([(1, "A", "open")])
        ok = doc([(1, "A", "open"), (2, "B", stale(1) + " On the list of open items this one is #9.")])
        f, _ = cc.eval_commit(prev, ok, "msg 2: B replies", ["c.md"], "c.md", "b")
        self.assertEqual({s for c, s, _ in f if c == "C2"}, {"PASS"}, f)
        wrong = doc([(1, "A", "open"), (2, "B", "No new messages since #5, replying to #5.")])
        f, _ = cc.eval_commit(prev, wrong, "msg 2: B replies", ["c.md"], "c.md", "b")
        self.assertIn(("C2", "FAIL"), [(c, s) for c, s, _ in f])
        loose = doc([(1, "A", "open"), (2, "B", "The highest message is #9 and nothing else changed.")])
        f, _ = cc.eval_commit(prev, loose, "msg 2: B replies", ["c.md"], "c.md", "b")
        self.assertNotIn("FAIL", [s for c, s, _ in f if c == "C2"])


class UtcClock(unittest.TestCase):
    def test_the_time_box_is_judged_against_utc_now(self):
        t = doc([(1, "A", "kind: question\npolling: yes")]).replace("# T\n\n", "# T\n\nparticipants: A, B\nflavor: research\ntime_box_until: 2026-10-12T12:00\nmessage_cap: 40\n\n", 1)
        for now, expired in ((cc.datetime.datetime(2026, 10, 12, 11, 59), False), (cc.datetime.datetime(2026, 10, 12, 12, 1), True)):
            with unittest.mock.patch.object(cc, "utc_now", return_value=now):
                res = {c: s for c, s, _ in cc.static_checks(t)}
            self.assertEqual(res["R6"], "WARN" if expired else "PASS", now)

    def test_utc_now_is_naive_and_utc(self):
        now = cc.utc_now()
        self.assertIsNone(now.tzinfo)
        ref = cc.datetime.datetime.now(cc.datetime.timezone.utc).replace(tzinfo=None)
        self.assertLess(abs((now - ref).total_seconds()), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
