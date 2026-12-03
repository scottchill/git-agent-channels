"""Table tests for the `review` flavor (docs/flavors.md): every RV check has a positive and a negative case, and the
finding lifecycle (the representation the review's yield called for) is run cell by cell: a finding's state x who writes the line x what the line is.
Neutral names: Ada (requester), Ben and Cleo (reviewers); human Dana; outsider Zed."""
import os, random, re, subprocess, sys, tempfile, unittest

from flavor_testkit import *  # noqa: F401,F403
from flavor_testkit import cc, channel, rv, diag_ids, diag_text

PY = sys.executable
TOOL = os.path.join(HERE, "channelctl.py")


def M(author, kind, *lines):
    return (author, kind, list(lines))


def fl(fid="F1", sev="major", blk="yes", disp=None, how=None, vby=None, **extra):
    parts = ["finding: %s" % fid, "severity: %s" % sev, "blocking: %s" % blk]
    if disp:
        parts.append("disposition: %s" % disp)
    if how:
        parts.append("how: %s" % how)
    if vby:
        parts.append("verified_by: %s" % vby)
    parts += ["%s: %s" % kv for kv in extra.items()]
    return " | ".join(parts)


REQ = M("Ada", "request", "model: m-one", "artifact: the doc | rev: r1", "criterion: C1 | text: one", "criterion: C2 | text: two")
OPEN = [M("Ben", "finding", "model: m-two", fl())]
FIXED = OPEN + [M("Ada", "response", fl(disp="fixed", how="did it"))]
VERIFIED = FIXED + [M("Ben", "verify", fl(disp="fixed", how="re-read it", vby="Ben"))]
ACCEPTED = OPEN + [M("Ada", "response", fl(disp="accepted"))]
REJECTED = OPEN + [M("Ada", "response", fl(disp="rejected(not in scope)"))]
VERDICT = M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")
CLOSE = M("Ada", "closeout", "")


def run(msgs, **kw):
    return rv([REQ] + list(msgs), **kw)


def derive_text(text):
    return cc.review_derive(text)


class FindingLifecycle(unittest.TestCase):
    """RV6: the state x writer x line table. Each row is one cell; a refused line is a no-op naming the class it was refused as."""

    # (name, prelude, author, kind, line, refused-class or None, extra check on the state)
    ROWS = [
        ("create by a reviewer", [], "Ben", "finding", fl(), None, lambda s: s["findings"]["F1"]["disposition"] is None),
        ("create by the requester", [], "Ada", "finding", fl(), "CREATE", None),
        ("create with a disposition", [], "Ben", "finding", fl(disp="fixed", how="x"), "CREATE", None),
        ("create with verified_by", [], "Ben", "finding", fl(vby="Ben"), "CREATE", None),
        ("respond fixed", OPEN, "Ada", "response", fl(disp="fixed", how="did it"), None, lambda s: s["findings"]["F1"]["disposition"][0] == "fixed"),
        ("respond accepted", OPEN, "Ada", "response", fl(disp="accepted"), None, lambda s: s["findings"]["F1"]["disposition"][0] == "accepted"),
        ("respond rejected with a reason", OPEN, "Ada", "response", fl(disp="rejected(not in scope)"), None, lambda s: s["findings"]["F1"]["disposition"] == ("rejected", "not in scope")),
        ("respond with no disposition", OPEN, "Ada", "response", fl(), "RESPOND", None),
        ("respond changing severity", OPEN, "Ada", "response", fl(sev="minor", disp="fixed", how="x"), "RESPOND", None),
        ("respond changing blocking", OPEN, "Ada", "response", fl(blk="no", disp="accepted"), "RESPOND", None),
        ("revise severity by a reviewer", OPEN, "Ben", "finding", fl(sev="minor"), None, lambda s: s["findings"]["F1"]["severity"] == "minor" and s["findings"]["F1"]["changes"]),
        ("revise with a disposition", OPEN, "Ben", "finding", fl(disp="fixed", how="x"), "REVISE", None),
        ("verify an open finding", OPEN, "Ben", "verify", fl(disp="fixed", how="x", vby="Ben"), "VERIFY", None),
        ("verify a fixed finding", FIXED, "Ben", "verify", fl(disp="fixed", how="re-read it", vby="Ben"), None, lambda s: s["findings"]["F1"]["verified"]),
        ("verify by another reviewer", FIXED, "Cleo", "verify", fl(disp="fixed", how="re-read it", vby="Cleo"), "VERIFY", None),
        ("revise by another reviewer", OPEN, "Cleo", "finding", fl(sev="minor"), "REVISE", None),
        ("revise by the finding's author clears a verification", VERIFIED, "Ben", "finding", fl(blk="no", disp=None), None,
         lambda s: not s["findings"]["F1"]["verified"] and not s["findings"]["F1"]["ready"]),
        ("revise of where/note only keeps a verification", VERIFIED, "Ben", "finding", fl(where="line 3"), None, lambda s: s["findings"]["F1"]["verified"] and s["findings"]["F1"]["ready"]),
        ("verify by the requester", FIXED, "Ada", "verify", fl(disp="fixed", how="x", vby="Ada"), "VERIFY", None),
        ("verified_by another name", FIXED, "Ben", "verify", fl(disp="fixed", how="x", vby="Cleo"), "VERIFY", None),
        ("verify restating another severity", FIXED, "Ben", "verify", fl(sev="minor", disp="fixed", how="x", vby="Ben"), "VERIFY", None),
        ("verify restating another disposition", FIXED, "Ben", "verify", fl(disp="accepted", vby="Ben"), "VERIFY", None),
        ("verify an accepted finding", ACCEPTED, "Ben", "verify", fl(disp="fixed", how="x", vby="Ben"), "VERIFY", None),
        ("verify a rejected finding", REJECTED, "Ben", "verify", fl(disp="fixed", how="x", vby="Ben"), "VERIFY", None),
        ("re-respond clears a verification", VERIFIED, "Ada", "response", fl(disp="fixed", how="did it again"), None, lambda s: not s["findings"]["F1"]["verified"] and not s["findings"]["F1"]["ready"]),
        ("re-respond changes the disposition", REJECTED, "Ada", "response", fl(disp="fixed", how="changed my mind"), None, lambda s: s["findings"]["F1"]["disposition"][0] == "fixed"),
    ]

    def test_every_cell(self):
        for name, prelude, who, kind, line, refused, check in self.ROWS:
            s = run(list(prelude) + [M(who, kind, line)])
            text = diag_text(s, "RV6")
            if refused:
                self.assertIn("refused as %s" % refused, text, name)
            else:
                self.assertEqual(text, "", name)
                self.assertEqual(diag_ids(s).get("RV5", 0), 0, name)
                self.assertTrue(check(s), name)

    def test_a_refused_line_changes_nothing(self):
        before = run(list(FIXED))["findings"]["F1"]
        after = run(list(FIXED) + [M("Ada", "verify", fl(disp="fixed", how="x", vby="Ada"))])["findings"]["F1"]
        for k in ("disposition", "verified", "verified_by", "severity", "blocking", "how"):
            self.assertEqual(before[k], after[k], k)

    def test_a_blocking_flag_raised_later_makes_the_finding_blocking(self):
        s = run(list(OPEN) + [M("Ben", "finding", fl(blk="no")), M("Ben", "finding", fl(blk="yes"))])
        self.assertTrue(s["findings"]["F1"]["blocking"])
        s = run(list(OPEN) + [M("Ben", "finding", fl(blk="no"))])
        self.assertFalse(s["findings"]["F1"]["blocking"])
        self.assertTrue(s["findings"]["F1"]["blocking_ever"])

    def test_a_malformed_finding_line_is_refused_with_the_expected_form(self):
        for line, want in ((fl(sev="huge"), "severity 'huge'"), (fl(blk="maybe"), "blocking 'maybe'"), (fl(disp="done"), "disposition 'done'"),
                           ("finding: F1 | severity: major | blocking: yes | disposition: rejected", "a rejection needs a reason"),
                           (fl(disp="fixed"), "fixed without `how:`"), (fl(vby=" "), "`verified_by:` is empty"), ("finding F1 severity major", "expected `finding:")):
            s = run([M("Ben", "finding", line)])
            self.assertIn(want, diag_text(s, "RV5"), line)
            self.assertEqual(s["findings"], {}, line)

    def test_a_finding_from_outside_the_roster_is_refused(self):
        s = run([M("Zed", "finding", fl())])
        self.assertIn("is not on the roster", diag_text(s, "RV5"))
        self.assertEqual(s["findings"], {})

    def test_a_repeated_key_and_a_reason_field_are_read(self):
        s = run(list(OPEN) + [M("Ada", "response", "finding: F1 | severity: major | blocking: yes | disposition: rejected | reason: out of scope")])
        self.assertEqual(s["findings"]["F1"]["disposition"], ("rejected", "out of scope"))
        s = run([M("Ben", "finding", "finding: F1 | severity: major | severity: minor | blocking: yes")])
        self.assertIn("a field is repeated: severity", diag_text(s, "RV5"))


class HumanDispositions(unittest.TestCase):
    def disp(self, quote=True, human="Dana", who="Ada", target="F1", outcome="waived"):
        q = ' | quote: "go ahead"' if quote else ""
        return M(who, "note", "disposition: %s | outcome: %s | human: %s%s" % (target, outcome, human, q))

    def test_a_waiver_after_the_fix_makes_the_finding_ready(self):
        s = run(list(FIXED) + [self.disp()])
        F = s["findings"]["F1"]
        self.assertEqual((F["verified"], F["waived"], F["ready"]), (False, True, True))
        self.assertEqual(len(s["dispositions"]), 1)

    def test_a_waiver_posted_before_the_latest_response_is_stale(self):
        s = run(list(FIXED) + [self.disp(), M("Ada", "response", fl(disp="fixed", how="reworked"))])
        F = s["findings"]["F1"]
        self.assertEqual((F["waived"], F["ready"]), (False, False))

    def test_required_cancels_a_waiver(self):
        s = run(list(FIXED) + [self.disp(), self.disp(outcome="required")])
        self.assertEqual((s["findings"]["F1"]["waived"], s["findings"]["F1"]["ready"]), (False, False))

    def test_refusals_name_the_failed_condition(self):
        base = list(FIXED)
        for d, want in ((self.disp(quote=False), "relayed without a non-empty `quote:`"), (self.disp(human="Zed"), "Zed is not declared in `humans:`"),
                        (self.disp(target="F9"), "unknown finding F9"), (self.disp(outcome="maybe"), "is not waived|required")):
            s = run(base + [d])
            self.assertIn(want, diag_text(s, "RV6"), d)
            self.assertEqual(s["dispositions"], [], d)
        s = run(base + [self.disp(quote=False, who="Dana")])
        self.assertEqual(len(s["dispositions"]), 1)   # the human's own message needs no quote

    def test_a_disposition_without_humans_is_refused_and_warns_at_rv1(self):
        s = run(list(FIXED) + [self.disp()], humans=None)
        self.assertIn("no `humans:`", diag_text(s, "RV1"))
        self.assertEqual(s["dispositions"], [])

    def test_a_waiver_does_not_make_an_unfixed_finding_ready(self):
        s = run(list(OPEN) + [self.disp()])
        self.assertEqual((s["findings"]["F1"]["waived"], s["findings"]["F1"]["ready"]), (True, False))
        self.assertEqual(s["blocking_nodisp"], ["F1"])


class Declarations(unittest.TestCase):
    def test_rv1_roster_cap_and_humans(self):
        self.assertIn("no `participants:` roster", diag_text(run([], roster=None), "RV1"))
        self.assertIn("duplicate names", diag_text(run([], roster="Ada, ada, Ben"), "RV1"))
        self.assertEqual(diag_text(run([], cap="x"), "RV1") != "", True)
        self.assertEqual(diag_text(run([], cap="40"), "RV1"), "")
        self.assertEqual(diag_text(run([]), "RV1"), "")

    def test_rv2_independence(self):
        # Revision of the old test: RV2 used to check EVERY reviewer; it now checks the requester and the author of the counted verdict only (design note, RV2).
        self.assertEqual(diag_text(run(OPEN), "RV2"), "")
        same = rv([M("Ada", "request", "model: M-One", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-one", fl())])
        self.assertEqual(diag_text(same, "RV2"), "")      # a finding author on the requester's model is labelled in the digest, not reported here
        self.assertEqual(diag_text(rv([M("Ada", "request", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "finding", fl())]), "RV2"), "")
        self.assertEqual(diag_text(rv([M("Ada", "request", "model: <the model>", "artifact: a | rev: r", "criterion: C1 | text: t")]), "RV2"), "")  # nothing to assess yet
        v = "verdict: PASS | criteria_met: C1"
        self.assertIn("same model", diag_text(rv([M("Ada", "request", "model: M-One", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", "model: m-one", v)]), "RV2"))
        self.assertIn("Ben declared no `model:`", diag_text(rv([M("Ada", "request", "model: m-one", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", v)]), "RV2"))
        self.assertIn("Ada declared no `model:`", diag_text(rv([M("Ada", "request", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", "model: m-two", v)]), "RV2"))
        # a verdict author is assessed
        s = run(VERIFIED + [M("Cleo", "verdict", "model: m-one", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
        self.assertIn("Cleo", diag_text(s, "RV2"))

    def test_a_supplied_now_is_kept_in_the_state(self):
        t = cc.datetime.datetime(2026, 11, 2, 12, 0)
        self.assertEqual(cc.review_derive(channel("review", [REQ]), now=t)["now"], t)

    def test_the_requester_cannot_be_a_reviewer(self):
        s = run([M("Ada", "finding", fl())])
        self.assertIn("cannot raise findings", diag_text(s, "RV6"))
        self.assertEqual(s["reviewers"], [])
        s = run(OPEN + [M("Ada", "verdict", "verdict: FAIL | criteria_met: - | criteria_unmet: C1,C2")])
        self.assertIn("the requester cannot give the verdict", diag_text(s, "RV7"))
        self.assertIsNone(s["verdict"])

    def test_rv3_preregistration(self):
        self.assertIn("no `kind: request` message", diag_text(rv([M("Ben", "finding", fl())]), "RV3"))
        self.assertIn("declares no `criterion:`", diag_text(rv([M("Ada", "request", "artifact: a | rev: r")]), "RV3"))
        self.assertIn("has no `artifact:`", diag_text(rv([M("Ada", "request", "criterion: C1 | text: t")]), "RV3"))
        self.assertIn("names no `rev:`", diag_text(rv([M("Ada", "request", "artifact: a", "criterion: C1 | text: t")]), "RV3"))
        self.assertEqual(diag_text(run([]), "RV3"), "")
        # a criterion added by a later request is ignored: the criteria are fixed in the first one
        s = run(OPEN + [M("Ada", "request", "criterion: C3 | text: later")])
        self.assertEqual([c["id"] for c in s["criteria"]], ["C1", "C2"])
        self.assertIn("criterion C3 is ignored", diag_text(s, "RV3"))
        # an artifact line outside a request is ignored; a duplicate criterion is refused
        self.assertIn("outside the first `kind: request`", diag_text(run([M("Ben", "note", "artifact: x | rev: y")]), "RV3"))
        self.assertIn("declared twice", diag_text(rv([M("Ada", "request", "artifact: a | rev: r", "criterion: C1 | text: t", "criterion: C1 | text: u")]), "RV5"))
        # a finding before the request means the criteria were not fixed first
        s = rv([M("Ben", "finding", fl()), M("Ada", "request", "artifact: a | rev: r", "criterion: C1 | text: t")])
        self.assertIn("raised before the first request", diag_text(s, "RV3"))

    def test_rv4_kinds(self):
        self.assertIn("'chat'", diag_text(run([M("Ben", "chat", "hello")]), "RV4"))
        for k in ("request", "finding", "response", "verify", "verdict", "closeout", "note"):
            self.assertEqual(diag_text(run([M("Ben", k, "hello")]), "RV4"), "", k)
        self.assertEqual(diag_text(run([M("Ben", None, "hello")]), "RV4"), "")

    def test_the_first_request_is_the_requester_and_a_later_request_does_not_move_it(self):
        s = run(OPEN + [M("Ben", "request", "model: m-two", "artifact: b | rev: r2")])
        self.assertEqual(s["requester"], "Ada")


class Verdict(unittest.TestCase):
    def verdict(self, line, prelude=FIXED + [M("Ben", "verify", fl(disp="fixed", how="re-read it", vby="Ben"))]):
        return run(list(prelude) + [M("Ben", "verdict", line)])

    def test_a_consistent_pass_after_fixes(self):
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")
        self.assertEqual(diag_text(s, "RV7"), "")
        self.assertEqual(s["verdict"]["value"], "PASS-AFTER-FIXES")

    def test_the_verdict_must_cover_every_criterion_once(self):
        self.assertIn("does not address criteria C2", diag_text(self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1"), "RV7"))
        self.assertIn("both met and unmet", diag_text(self.verdict("verdict: FAIL | criteria_met: C1,C2 | criteria_unmet: C2"), "RV7"))
        self.assertIn("did not fix: C9", diag_text(self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2,C9"), "RV7"))

    def test_pass_with_an_unmet_criterion_or_an_open_blocking_finding_is_inconsistent(self):
        self.assertIn("with unmet criteria (C2)", diag_text(self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1 | criteria_unmet: C2"), "RV7"))
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2", prelude=OPEN)
        self.assertIn("blocking finding F1 has no disposition", diag_text(s, "RV7"))
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2", prelude=ACCEPTED)
        self.assertIn("is accepted, not fixed", diag_text(s, "RV7"))

    def test_fail_may_leave_blocking_findings_open(self):
        s = self.verdict("verdict: FAIL | criteria_met: C2 | criteria_unmet: C1", prelude=OPEN)
        self.assertEqual(diag_text(s, "RV7"), "")

    def test_pass_versus_pass_after_fixes_follows_whether_a_blocking_finding_was_ever_raised(self):
        self.assertIn("a pass after fixes is PASS-AFTER-FIXES", diag_text(self.verdict("verdict: PASS | criteria_met: C1,C2"), "RV7"))
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2", prelude=[])
        self.assertIn("that is PASS", diag_text(s, "RV7"))
        self.assertEqual(diag_text(self.verdict("verdict: PASS | criteria_met: C1,C2", prelude=[]), "RV7"), "")
        # a finding downgraded to non-blocking was still raised as blocking: a PASS is then not accurate
        s = self.verdict("verdict: PASS | criteria_met: C1,C2", prelude=OPEN + [M("Ben", "finding", fl(blk="no"))])
        self.assertIn("PASS although blocking findings were raised", diag_text(s, "RV7"))

    def test_a_malformed_or_unknown_verdict_is_refused(self):
        for line in ("verdict: MAYBE | criteria_met: C1,C2", "verdict: PASS | criteria_met: C1;C2", "verdict PASS"):
            s = self.verdict(line)
            self.assertIsNone(s["verdict"], line)
            self.assertTrue(diag_text(s, "RV5"), line)

    def test_an_omitted_criteria_list_is_an_empty_list_that_rv7_then_checks(self):
        s = self.verdict("verdict: PASS | note: looks fine")
        self.assertEqual((s["verdict"]["met"], s["verdict"]["unmet"]), ([], []))
        self.assertIn("does not address criteria C1, C2", diag_text(s, "RV7"))
        s = self.verdict("verdict: FAIL | criteria_unmet: C1,C2")
        self.assertEqual(diag_text(s, "RV7"), "")

    def test_a_verdict_that_contradicts_the_criteria_or_findings_blocks_readiness(self):
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1")
        self.assertFalse(s["ready_to_close"])
        self.assertTrue(any("inconsistent" in r for r in s["reasons"]))
        s = self.verdict("verdict: PASS | criteria_met: C1,C2")        # a pass after a blocking finding is PASS-AFTER-FIXES
        self.assertFalse(s["ready_to_close"])
        s = self.verdict("verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")
        self.assertTrue(s["ready_to_close"])
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: FAIL | criteria_unmet: C1,C2")])   # a FAIL is consistent and ends the review
        self.assertTrue(s["ready_to_close"])
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1"), M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
        self.assertTrue(s["ready_to_close"])   # the last counted verdict is the one that is checked

    def test_the_last_counted_verdict_wins(self):
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: FAIL | criteria_met: C2 | criteria_unmet: C1"), M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
        self.assertEqual(s["verdict"]["value"], "PASS-AFTER-FIXES")

    def test_a_verdict_from_outside_the_roster_is_not_counted(self):
        s = run(VERIFIED + [M("Zed", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
        self.assertIsNone(s["verdict"])
        self.assertIn("not on the roster", diag_text(s, "RV7"))


class Closing(unittest.TestCase):
    READY = VERIFIED + [VERDICT]

    def test_ready_and_terminal(self):
        s = run(self.READY + [CLOSE], closed=True)
        self.assertEqual((s["ready_to_close"], s["terminal"], s["diag"]), (True, True, []))

    def test_ready_but_not_closed_is_not_terminal(self):
        s = run(self.READY)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, False))
        self.assertEqual(diag_text(s, "RV8"), "")

    def test_each_prerequisite_blocks_readiness(self):
        cases = [("no verdict", VERIFIED, "no counted verdict"), ("a blocking finding without a disposition", OPEN + [VERDICT], "no disposition: F1"),
                 ("a blocking finding fixed but not verified", FIXED + [VERDICT], "neither verified nor waived: F1")]
        for name, msgs, want in cases:
            s = run(msgs)
            self.assertFalse(s["ready_to_close"], name)
            self.assertTrue(any(want in r for r in s["reasons"]), (name, s["reasons"]))
        self.assertFalse(rv([]) ["ready_to_close"])
        self.assertFalse(run(self.READY, needs="3")["ready_to_close"])
        self.assertFalse(run(self.READY, omit=("lock_ttl_minutes",))["ready_to_close"])

    def test_a_waiver_stands_in_for_the_verification(self):
        s = run(FIXED + [M("Ada", "note", 'disposition: F1 | outcome: waived | human: Dana | quote: "ok"'), VERDICT])
        self.assertTrue(s["ready_to_close"])

    def test_non_blocking_findings_do_not_gate_the_close(self):
        s = run([M("Ben", "finding", "model: m-two", fl(blk="no"))] + [M("Ben", "verdict", "verdict: PASS | criteria_met: C1,C2")])
        self.assertTrue(s["ready_to_close"])

    def test_a_non_blocking_finding_fixed_and_never_verified_does_not_gate_the_close(self):
        nb = [M("Ben", "finding", fl("F2", sev="minor", blk="no")), M("Ada", "response", fl("F2", sev="minor", blk="no", disp="fixed", how="did it"))]
        s = run(VERIFIED + nb + [VERDICT])
        self.assertTrue(s["ready_to_close"], s["reasons"])
        s = run(FIXED + nb + [VERDICT])  # the blocking one unverified still gates, and only it is named
        reasons = " ".join(s["reasons"])
        self.assertFalse(s["ready_to_close"])
        self.assertIn("F1", reasons)
        self.assertNotIn("F2", reasons)

    def test_rv8_closing_states(self):
        s = run(self.READY + [CLOSE])                       # a closeout without state: closed
        self.assertIn("closeout message without `state: closed`", diag_text(s, "RV8"))
        s = run(self.READY, closed=True)                    # state: closed without a closeout
        self.assertIn("`state: closed` without a closeout", diag_text(s, "RV8"))
        s = run(VERIFIED + [CLOSE], closed=True)            # closing, not ready (no verdict)
        self.assertIn("not ready to close", diag_text(s, "RV8"))
        s = run(self.READY + [M("Zed", "closeout", "")], closed=True)
        self.assertIn("no closeout is authored by a roster member", diag_text(s, "RV8"))
        self.assertFalse(s["terminal"])

    def test_rv9_message_cap(self):
        self.assertIn("reached message_cap 2", diag_text(run(OPEN, cap=2), "RV9"))
        self.assertEqual(diag_text(run(OPEN, cap=3), "RV9"), "")
        self.assertEqual(diag_text(run(self.READY + [CLOSE], cap=3, closed=True), "RV9"), "")


class PollingAndDigest(unittest.TestCase):
    def test_owed_and_polling_gap(self):
        s = run(OPEN)
        self.assertEqual(s["owed"], [("Ada", ["a disposition for blocking finding F1"])])
        self.assertIn("RV10", diag_ids(s))
        self.assertIn("Ada", s["gaps"])
        polled = run([M("Ada", "request", "model: m-one", "polling: yes", "artifact: the doc | rev: r1", "criterion: C1 | text: one")] + OPEN, roster="Ada, Ben")
        self.assertEqual(diag_text(polled, "RV10"), "")
        s = run(FIXED)
        self.assertEqual(s["owed"], [("Ben", ["verification of the fix of F1"])])
        self.assertEqual(run(VERIFIED)["owed"], [])
        s = run(OPEN + [M("Ada", "response", fl(disp="accepted"))])
        self.assertEqual(s["owed"], [])
        self.assertEqual(run(OPEN, closed=True)["owed"], [])
        s = run(OPEN)
        self.assertTrue(s["owed"])

    def test_a_non_blocking_open_finding_is_not_owed(self):
        self.assertEqual(run([M("Ben", "finding", "model: m-two", fl(blk="no"))])["owed"], [])

    def test_the_digest_states_the_assertion_limit_and_reports_each_part(self):
        s = run(FIXED)
        d = cc.review_digest(s, "x.md")
        for want in ("LEDGER x.md", "Request: #1 by Ada", "Pre-registered criteria", "Declared models (an assertion)", "F1 major blocking | fixed, NOT VERIFIED", "Blocking fixed but not verified: F1",
                     "Verdict: none counted", "Ready to close: no", "Terminal: no", "ASSERTED", "Needs attention"):
            self.assertIn(want, d)
        self.assertNotIn("F1 major", cc.review_digest(s, "x.md", table=False))

    def test_the_digest_says_that_a_non_blocking_fixed_finding_gates_nothing(self):
        nb = [M("Ben", "finding", fl("F2", sev="minor", blk="no")), M("Ada", "response", fl("F2", sev="minor", blk="no", disp="fixed", how="did it"))]
        d = cc.review_digest(run(VERIFIED + nb + [VERDICT]), "x.md")
        self.assertIn("F2 minor non-blocking | fixed, not verified (non-blocking: gates nothing)", d)
        self.assertIn("fixed 2 (verified or waived 1)", d)
        self.assertIn("Ready to close: yes", d)
        self.assertIn("F1 major blocking | fixed, NOT VERIFIED", cc.review_digest(run(FIXED + nb + [VERDICT]), "x.md"))  # a blocking one keeps the loud label

    def test_the_digest_without_a_request(self):
        self.assertIn("Request: none", cc.review_digest(rv([]), "x.md"))

    def test_the_summary_is_the_full_digest_without_the_findings_table(self):
        # R3: a class, not one line: whatever the state, `--summary` drops ONLY the per-finding table lines (and names the non-independent verifications on one line)
        with open(os.path.join(HERE, "examples", "synthetic", "review-pass-after-fixes-and-closed.md"), encoding="utf-8") as fh:
            terminal = cc.review_derive(fh.read())
        many = [REQ, M("Cleo", "finding", "model: m-one", fl("F2"), fl("F10"), fl("F1")), M("Ada", "response", fl("F2", disp="fixed", how="x"), fl("F10", disp="fixed", how="x"), fl("F1", disp="fixed", how="x")),
                M("Cleo", "verify", fl("F2", disp="fixed", how="r", vby="Cleo"), fl("F10", disp="fixed", how="r", vby="Cleo"), fl("F1", disp="fixed", how="r", vby="Cleo")),
                M("Ben", "verdict", "model: m-two", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")]
        states = [terminal, run([]), run(OPEN), run(FIXED), run(VERIFIED), run(ACCEPTED), run(REJECTED), run(VERIFIED + [VERDICT]), rv(many, closed=True), rv([])]
        table_line = re.compile(r"^F\d+ \S+ (blocking|non-blocking) \| ")
        for n, s in enumerate(states):
            full, summary = cc.review_digest(s, "x.md").splitlines(), cc.review_digest(s, "x.md", table=False).splitlines()
            self.assertEqual([re.sub(r"(Verifications by .*: \d+ of \d+) \(.*\)$", r"\1", x) for x in summary], [x for x in full if not table_line.match(x)], n)
            self.assertTrue(any(x.startswith("Terminal: ") for x in summary), n)
            self.assertTrue(any(x.startswith("Ready to close: ") for x in summary), n)
        self.assertIn("Terminal: yes", cc.review_digest(terminal, "x.md", table=False))


class Advisory(unittest.TestCase):
    def test_review_and_standing_are_registered_and_raise_no_fl_warning(self):
        self.assertIn("review", cc.FLAVORS)
        self.assertNotIn("review", cc.STUB_FLAVORS)
        for flavor in ("standing",):
            self.assertEqual([r for r in cc.static_checks(channel(flavor, [M("Ada", "note", "x")])) if r[0] == "FL"], [])
        res = cc.static_checks(channel("review", [REQ, M("Ben", "finding", "model: m-two", fl())]), now=cc.datetime.datetime(2026, 11, 2))
        self.assertTrue([r for r in res if r[0].startswith("RV")])
        self.assertFalse([r for r in res if r[1] == "FAIL" and r[0].startswith("RV")])

    def test_no_review_result_is_ever_a_fail_and_random_traces_never_crash(self):
        rng = random.Random(7)
        lines = [fl(), fl(sev="minor", blk="no"), fl(disp="fixed", how="x"), fl(disp="accepted"), fl(disp="rejected(r)"), fl(vby="Ben", disp="fixed", how="x"), fl("F2"),
                 "verdict: PASS | criteria_met: C1,C2", "verdict: FAIL | criteria_met: - | criteria_unmet: C1,C2", "verdict: ?", "disposition: F1 | outcome: waived | human: Dana",
                 "criterion: C3 | text: x", "artifact: b | rev: z", "finding F1", "model: m-one", "polling: yes", "text"]
        kinds = ["request", "finding", "response", "verify", "verdict", "closeout", "note", None, "bogus"]
        for _ in range(300):
            msgs = [(rng.choice(("Ada", "Ben", "Cleo", "Zed")), rng.choice(kinds), [rng.choice(lines) for _ in range(rng.randint(0, 3))]) for _ in range(rng.randint(1, 7))]
            if rng.random() < 0.8:
                msgs.insert(0, ("Ada", "request", ["model: m-one", "artifact: a | rev: r", "criterion: C1 | text: t", "criterion: C2 | text: u"]))
            t = channel("review", msgs, closed=rng.random() < 0.3)
            res = cc.static_checks(t, now=cc.datetime.datetime(2026, 11, 1))
            self.assertFalse([r for r in res if r[0][:2] in ("RV", "FL") and r[1] == "FAIL"], t)
            self.assertFalse([r for r in res if r[0] == "FL"], t)   # no internal failure
            s = cc.review_derive(t)
            cc.review_digest(s, "x.md")
            for F in s["findings"].values():
                self.assertEqual(F["ready"], bool(F["disposition"] and F["disposition"][0] == "fixed" and (F["verified"] or F["waived"])))
            self.assertEqual(s["terminal"], bool(s["ready_to_close"] and s["closeout"] and s["closed_state"]))

    def test_ledger_runs_read_only_through_the_cli_and_validate_exits_zero(self):
        t = channel("review", [REQ] + OPEN + [M("Ada", "response", fl(disp="fixed", how="did it"))])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            with open(f, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(t)
            with open(f, "rb") as fh:
                before = fh.read()
            r = subprocess.run([PY, TOOL, "ledger", f], capture_output=True, text=True, encoding="utf-8")
            r2 = subprocess.run([PY, TOOL, "validate", f], capture_output=True, text=True, encoding="utf-8")
            with open(f, "rb") as fh:
                self.assertEqual(fh.read(), before)
        self.assertEqual((r.returncode, r2.returncode), (0, 0), r2.stdout)
        for want in ("LEDGER c.md", "Blocking fixed but not verified: F1", "Terminal: no", "ASSERTED"):
            self.assertIn(want, r.stdout)
        self.assertIn("RV10", r2.stdout)


class BoundariesAndStoredFields(unittest.TestCase):
    """Cases added after the first mutation pass (tools/review_mutation_pass.py): each one kills survivors that showed a check passing for the wrong reason."""

    def test_the_model_declaration_window_is_the_first_eight_non_blank_lines(self):
        pad = ["pad %d" % i for i in range(6)]    # the `kind:` line counts: kind + 6 + model is the eighth non-blank line
        tm = cc.typed_messages(channel("review", [M("Ben", "note", *(pad + ["model: m-two"]))]))
        self.assertEqual(cc.model_declared(tm), {cc.nk("Ben"): ("m-two", 1)})
        tm = cc.typed_messages(channel("review", [M("Ben", "note", *(pad + ["", "x", "model: m-two"]))]))
        self.assertEqual(cc.model_declared(tm), {})
        tm = cc.typed_messages(channel("review", [M("Ben", "note", "model: <the model>")]))
        self.assertEqual(cc.model_declared(tm), {})

    def test_the_disposition_value_needs_its_closing_parenthesis_and_its_prefix(self):
        for bad in ("rejected(no close", "fixed)", "rejected()", "rejected( )"):
            s = run(OPEN + [M("Ada", "response", "finding: F1 | severity: major | blocking: yes | disposition: %s | how: x" % bad)])
            self.assertIn("is not fixed|accepted|rejected", diag_text(s, "RV5"), bad)
        self.assertEqual(cc.review_disposition("rejected(a (nested) reason)"), ("rejected", "a (nested) reason"))
        self.assertEqual(cc.review_disposition("Fixed"), ("fixed", None))
        self.assertIsNone(cc.review_disposition("rejected", None))

    def test_disposition_lines_alone_trigger_the_humans_warning_not_other_typed_lines(self):
        self.assertEqual(diag_text(run(OPEN, humans=None), "RV1"), "")
        self.assertIn("no `humans:`", diag_text(run(OPEN + [M("Ada", "note", "disposition: F1 | outcome: waived | human: Dana")], humans=None), "RV1"))

    def test_an_empty_or_unusable_head_is_malformed(self):
        for kind, line in (("request", "artifact: | rev: x"), ("verdict", "verdict: | criteria_met: C1,C2"), ("finding", "finding: 1bad | severity: major | blocking: yes"),
                           ("request", "criterion: bad id | text: t"), ("note", "disposition: | outcome: waived | human: Dana")):
            s = run([M("Ben", kind, line)])
            self.assertTrue(diag_text(s, "RV5"), line)
        s = run([M("Ben", "verdict", "verdict: | criteria_met: C1,C2")])
        self.assertIsNone(s["verdict"])
        s = run([M("Ben", "note", "disposition: F1")])
        self.assertIn("`disposition: <finding id> | outcome:", diag_text(s, "RV5"))
        self.assertEqual(diag_text(s, "RV6"), "")      # refused as malformed, not also as an unknown finding

    def test_a_stray_artifact_line_is_not_recorded(self):
        s = run([M("Ben", "note", "artifact: x | rev: y")])
        self.assertEqual([a["what"] for a in s["artifacts"]], ["the doc"])

    def test_a_bad_criteria_list_and_a_bad_value_give_different_reasons(self):
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1;C2")])
        self.assertIn("not a comma-separated list of ids", diag_text(s, "RV5"))
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: MAYBE | criteria_met: C1,C2")])
        self.assertIn("'MAYBE' is not PASS|PASS-AFTER-FIXES|FAIL", diag_text(s, "RV5"))

    def test_the_verdict_note_and_the_counted_disposition_are_kept(self):
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2 | note: C1 held after the fix")])
        self.assertEqual(s["verdict"]["note"], "C1 held after the fix")
        self.assertIsNone(run(VERIFIED + [VERDICT])["verdict"]["note"])
        s = run(FIXED + [M("Dana", "note", "disposition: F1 | outcome: waived | human: Dana")])
        self.assertTrue(s["dispositions"][0]["authored"])
        self.assertIn("(authored)", cc.review_digest(s, "x.md"))
        s = run(FIXED + [M("Ada", "note", 'disposition: F1 | outcome: waived | human: Dana | quote: "ok"')])
        self.assertFalse(s["dispositions"][0]["authored"])
        self.assertIn("relayed by Ada in #", cc.review_digest(s, "x.md"))

    def test_a_verification_restates_blocking_and_carries_a_disposition(self):
        for line in (fl(blk="no", disp="fixed", how="x", vby="Ben"), "finding: F1 | severity: major | blocking: yes | verified_by: Ben | how: x"):
            s = run(FIXED + [M("Ben", "verify", line)])
            self.assertIn("refused as VERIFY", diag_text(s, "RV6"), line)
            self.assertFalse(s["findings"]["F1"]["verified"], line)
        s = run(ACCEPTED + [M("Ben", "verify", fl(disp="fixed", how="x", vby="Ben"))])
        self.assertIn("(F1 is accepted)", diag_text(s, "RV6"))
        s = run(OPEN + [M("Ben", "verify", fl(disp="fixed", how="x", vby="Ben"))])
        self.assertIn("(F1 is not dispositioned)", diag_text(s, "RV6"))

    def test_where_note_and_how_are_stored_and_kept_when_a_later_line_omits_them(self):
        s = run([M("Ben", "finding", fl(where="line 4", note="why"))])
        F = s["findings"]["F1"]
        self.assertEqual((F["where"], F["note"]), ("line 4", "why"))
        s = run([M("Ben", "finding", fl()), M("Ben", "finding", fl(where="line 9"))])
        self.assertEqual((s["findings"]["F1"]["where"], s["findings"]["F1"]["note"]), ("line 9", None))
        s = run([M("Ben", "finding", fl(where="line 4", note="why")), M("Ben", "finding", fl())])
        self.assertEqual((s["findings"]["F1"]["where"], s["findings"]["F1"]["note"]), ("line 4", "why"))
        s = run([M("Ben", "finding", fl(note="why")), M("Ben", "finding", fl(note="and more"))])
        self.assertEqual(s["findings"]["F1"]["note"], "and more")
        s = run(OPEN + [M("Ada", "response", fl(disp="fixed", how="did it"))])
        self.assertEqual(s["findings"]["F1"]["how"], "did it")
        s = run(OPEN + [M("Ada", "response", fl(disp="accepted"))])
        self.assertIsNone(s["findings"]["F1"]["how"])

    def test_a_revision_of_blocking_alone_is_recorded_and_labelled(self):
        s = run(OPEN + [M("Ben", "finding", fl(blk="no"))])
        self.assertEqual(s["findings"]["F1"]["changes"], ["#3 by Ben: major blocking -> major non-blocking"])
        s = run([M("Ben", "finding", fl(blk="no")), M("Ben", "finding", fl(blk="yes"))])
        self.assertEqual(s["findings"]["F1"]["changes"], ["#3 by Ben: major non-blocking -> major blocking"])
        s = run(OPEN + [M("Ben", "finding", fl())])
        self.assertEqual(s["findings"]["F1"]["changes"], [])
        self.assertIn("changed: #3 by Ben: major blocking -> minor blocking", cc.review_digest(run(OPEN + [M("Ben", "finding", fl(sev="minor"))]), "x.md"))

    def test_independence_messages_name_who_and_what(self):
        v = "verdict: PASS | criteria_met: C1"
        s = rv([M("Ada", "request", "model: m-one", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", v)])
        self.assertIn("Ben declared no `model:`", diag_text(s, "RV2"))
        self.assertNotIn("Ada declared", diag_text(s, "RV2"))
        s = rv([M("Ada", "request", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", "model: m-two", v)])
        self.assertIn("Ada declared no `model:`", diag_text(s, "RV2"))
        self.assertNotIn("Ben declared", diag_text(s, "RV2"))
        s = rv([M("Ada", "request", "model: m-one", "artifact: a | rev: r", "criterion: C1 | text: t"), M("Ben", "verdict", "model: M-ONE", v)])
        self.assertIn("declare the same model (m-one)", diag_text(s, "RV2"))
        self.assertIn("the counted verdict #2 is Ben's", diag_text(s, "RV2"))

    def test_an_empty_channel_has_not_reached_a_cap_of_one_and_the_info_line_follows_rv6(self):
        self.assertEqual(diag_text(rv([], cap=1), "RV9"), "")
        res = cc.review_results(run(OPEN))
        self.assertEqual([c for c, _, _ in res][:7], ["RV1", "RV2", "RV3", "RV4", "RV5", "RV6", "RV6"])
        self.assertEqual((res[5][1], res[6][1]), ("PASS", "INFO"))

    def test_the_digest_lines_for_a_terminal_review_and_for_an_empty_one(self):
        with open(os.path.join(HERE, "examples", "synthetic", "review-pass-after-fixes-and-closed.md"), encoding="utf-8") as fh:
            s = cc.review_derive(fh.read())
        d = cc.review_digest(s, "x.md").splitlines()
        want = ["Request: #1 by Ada | artifact: upload-retry-design.md rev 4f2a9c1 (#1)",
                "Declared models (an assertion): Ada model-one; Ben model-two",
                "Findings: 2 | blocking 1 | open 0 | fixed 1 (verified or waived 1) | accepted 0 | rejected 1",
                "F2 minor non-blocking | rejected(the diagram follows the naming used elsewhere in the project) | by Ben",
                "Blocking with no disposition: none", "Blocking fixed but not verified: none", "Ready to close: yes", "Terminal: yes"]
        for w in want:
            self.assertIn(w, d)
        self.assertTrue(any(x.startswith("Pre-registered criteria (fixed in #1): C1 Every retry path terminates") for x in d))
        self.assertTrue(any(x.startswith("Verdict: PASS-AFTER-FIXES by Ben (#5) | met C1,C2,C3 | unmet - | C2 and C3") for x in d))
        d = cc.review_digest(cc.review_derive(channel("review", [M("Ben", "finding", fl())])), "x.md")
        for w in ("Request: none", "Declared models (an assertion): none", "Findings: 1 | blocking 1 | open 1 | fixed 0 (verified or waived 0) | accepted 0 | rejected 0", "Blocking with no disposition: F1"):
            self.assertIn(w, d)
        for state, line in ((ACCEPTED, "accepted 1 | rejected 0"), (REJECTED, "accepted 0 | rejected 1")):
            self.assertIn(line, cc.review_digest(run(state), "x.md"))
        self.assertIn("Request: #1 by Ada | artifact: the doc rev r1 (#1)", cc.review_digest(run([]), "x.md"))
        self.assertIn("artifact: none named", cc.review_digest(rv([M("Ada", "request", "criterion: C1 | text: t")]), "x.md"))
        self.assertIn("Pre-registered criteria (fixed in #1): none", cc.review_digest(rv([M("Ada", "request", "artifact: a | rev: r")]), "x.md"))


class ReviewNineteenRegressions(unittest.TestCase):
    """Review 19 (a reviewer model other than the author's; reproductions of its findings). Each of these once reported ready or terminal for a channel that must not be."""

    def terminal(self, msgs, **kw):
        s = rv(msgs + [CLOSE], closed=True, **kw)
        return s["ready_to_close"], s["terminal"]

    def test_a_finding_before_the_request_or_an_artifact_without_a_revision_is_not_terminal(self):
        early = [M("Ben", "finding", "model: m-two", fl(blk="no")), M("Ada", "request", "model: m-one", "artifact: A | rev: r1", "criterion: C1 | text: t"),
                 M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        self.assertEqual(self.terminal(early), (False, False))
        norev = [M("Ada", "request", "model: m-one", "artifact: A", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-two", fl(blk="no")),
                 M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        self.assertEqual(self.terminal(norev), (False, False))
        ok = [M("Ada", "request", "model: m-one", "artifact: A | rev: r1", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-two", fl(blk="no")),
              M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        self.assertEqual(self.terminal(ok), (True, True))

    def test_a_review_whose_independence_is_not_established_is_not_terminal(self):
        body = lambda rm, bm: [M("Ada", "request", *(["model: %s" % rm] if rm else []), "artifact: A | rev: r1", "criterion: C1 | text: t"),
                               M("Ben", "verdict", *(["model: %s" % bm] if bm else []), "verdict: PASS | criteria_met: C1")]
        self.assertEqual(self.terminal(body("same", "SAME")), (False, False))
        self.assertEqual(self.terminal(body(None, "m-two")), (False, False))
        self.assertEqual(self.terminal(body("m-one", None)), (False, False))
        self.assertEqual(self.terminal(body("m-one", "m-two")), (True, True))

    def test_only_the_first_model_declaration_counts(self):
        msgs = [M("Ada", "request", "model: m-one", "artifact: A | rev: r1", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-one", fl(blk="no")),
                M("Ben", "note", "model: m-two"), M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        s = rv(msgs)
        self.assertEqual(s["models"][cc.nk("Ben")][0], "m-one")
        self.assertIn("same model", diag_text(s, "RV2"))
        self.assertIn("only the first `model:` declaration counts", diag_text(s, "RV2"))
        self.assertEqual(self.terminal(msgs), (False, False))
        honest = [msgs[0], M("Ben", "finding", "model: m-two", fl(blk="no")), M("Ben", "note", "model: M-TWO"), msgs[3]]      # a repeat of the same value is not a change
        self.assertEqual(diag_text(rv(honest), "RV2"), "")
        changed = [msgs[0], M("Ben", "finding", "model: m-two", fl(blk="no")), M("Ben", "note", "model: m-three"), msgs[3]]  # a different later value is ignored and reported
        s = rv(changed)
        self.assertEqual(s["models"][cc.nk("Ben")][0], "m-two")
        self.assertEqual(self.terminal(changed), (False, False))

    def test_another_reviewer_can_neither_revise_nor_verify_a_finding_they_did_not_raise(self):
        base = [REQ, M("Ben", "finding", "model: m-two", fl())]
        s = rv(base + [M("Cleo", "finding", "model: m-one", fl(blk="no"))])
        self.assertIn("only the finding's author (Ben) may revise it", diag_text(s, "RV6"))
        self.assertTrue(s["findings"]["F1"]["blocking"])
        self.assertEqual(s["reviewers"], ["Ben"])
        s = rv(base + [M("Ada", "response", fl(disp="fixed", how="x")), M("Cleo", "verify", fl(disp="fixed", how="x", vby="Cleo"))])
        self.assertIn("only the finding's author (Ben) may verify its fix", diag_text(s, "RV6"))
        self.assertFalse(s["findings"]["F1"]["verified"])

    def test_a_revision_of_severity_or_blocking_voids_the_verification_and_the_waiver(self):
        for cert in (VERIFIED, FIXED + [M("Dana", "note", "disposition: F1 | outcome: waived | human: Dana")]):
            s = run(cert + [M("Ben", "finding", fl(blk="no")), M("Ben", "finding", fl())])
            self.assertTrue(s["findings"]["F1"]["blocking"])
            self.assertFalse(s["findings"]["F1"]["ready"], cert is VERIFIED)
            self.assertEqual(s["blocking_unverified"], ["F1"])
            s2 = run(cert + [M("Ben", "finding", fl(sev="minor", blk="no")), M("Ben", "finding", fl()), M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
            self.assertFalse(s2["ready_to_close"])
        # re-verified after the change: ready again
        s = run(VERIFIED + [M("Ben", "finding", fl(blk="no")), M("Ben", "finding", fl()), M("Ben", "verify", fl(disp="fixed", how="again", vby="Ben")), VERDICT])
        self.assertTrue(s["ready_to_close"])

    def test_artifacts_come_only_from_the_first_request(self):
        s = run(OPEN + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2"), M("Ada", "request", "artifact: B | rev: r2")])
        self.assertEqual([a["what"] for a in s["artifacts"]], ["the doc"])
        self.assertIn("outside the first `kind: request`", diag_text(s, "RV3"))

    def test_a_verdict_that_predates_a_later_change_is_stale(self):
        late = VERIFIED + [VERDICT, M("Ben", "finding", "model: m-two", fl("F2", blk="no"))]
        s = run(late)
        self.assertFalse(s["ready_to_close"])
        self.assertIn("changed after the verdict", diag_text(s, "RV7"))
        s = run(VERIFIED + [VERDICT, M("Ada", "note", "disposition: F1 | outcome: waived | human: Dana | quote: \"x\"")])
        self.assertFalse(s["ready_to_close"])                                  # a counted human disposition after the verdict
        s = run(late + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2")])
        self.assertTrue(s["ready_to_close"])                                   # a later verdict restores it
        s = run(VERIFIED + [VERDICT, M("Ben", "finding", fl(where="line 4"))])
        self.assertTrue(s["ready_to_close"])                                   # where/note edits and ignored lines are not changes
        s = run(VERIFIED + [VERDICT, M("Ben", "finding", "finding: F9 | severity: huge | blocking: no")])
        self.assertTrue(s["ready_to_close"])

    def test_a_criterion_listed_twice_in_a_verdict_is_reported(self):
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C1,C2")])
        self.assertIn("more than once: C1", diag_text(s, "RV7"))
        self.assertFalse(s["ready_to_close"])
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: FAIL | criteria_unmet: C1,C2,C2")])
        self.assertIn("more than once: C2", diag_text(s, "RV7"))

    def test_a_model_declared_after_acting_as_a_reviewer_does_not_establish_independence(self):
        late = [M("Ada", "request", "model: m-one", "artifact: A | rev: r1", "criterion: C1 | text: t"), M("Ben", "finding", fl(blk="no")),
                M("Ben", "note", "model: m-two"), M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        s = rv(late)
        self.assertIn("declared `model:` in #3, after acting in #2", diag_text(s, "RV2"))
        self.assertEqual(self.terminal(late), (False, False))
        same_message = [late[0], M("Ben", "finding", "model: m-two", fl(blk="no")), late[3]]        # the declaration may share the message of the first action
        self.assertEqual(self.terminal(same_message), (True, True))
        before_acting = [late[0], M("Ben", "note", "model: m-two"), M("Ben", "finding", fl(blk="no")), late[3]]
        self.assertEqual(self.terminal(before_acting), (True, True))
        verdict_first = [late[0], M("Ben", "verdict", "verdict: PASS | criteria_met: C1"), M("Ben", "note", "model: m-two")]
        self.assertFalse(rv(verdict_first)["ready_to_close"])
        late_requester = [M("Ada", "request", "artifact: A | rev: r1", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-two", fl(blk="no")),
                          M("Ada", "note", "model: m-one"), M("Ben", "verdict", "verdict: PASS | criteria_met: C1")]
        self.assertIn("Ada declared `model:` in #3, after acting in #1", diag_text(rv(late_requester), "RV2"))
        self.assertFalse(rv(late_requester)["ready_to_close"])

    def test_a_changed_declaration_by_an_unrelated_author_does_not_block_a_sound_review(self):
        sound = [M("Ada", "request", "model: m-one", "artifact: A | rev: r1", "criterion: C1 | text: t"), M("Ben", "finding", "model: m-two", fl(blk="no")),
                 M("Ben", "verdict", "verdict: PASS | criteria_met: C1"), M("Cleo", "note", "model: z1"), M("Cleo", "note", "model: z2"), M("Zed", "note", "model: q1"), M("Zed", "note", "model: q2")]
        s = rv(sound)
        self.assertEqual(diag_text(s, "RV2"), "")
        self.assertTrue(s["ready_to_close"])
        involved = sound[:3] + [M("Ben", "note", "model: m-three")]
        self.assertIn("Ben declared 'm-three' in #4", diag_text(rv(involved), "RV2"))
        by_requester = sound[:3] + [M("Ada", "note", "model: m-nine")]
        self.assertIn("Ada declared 'm-nine' in #4", diag_text(rv(by_requester), "RV2"))
        self.assertFalse(rv(by_requester)["ready_to_close"])

    def test_a_very_long_criteria_list_is_checked_in_linear_time(self):
        import time
        ids = ",".join("C%d" % i for i in range(30000))
        t0 = time.time()
        s = run(VERIFIED + [M("Ben", "verdict", "verdict: FAIL | criteria_unmet: %s" % ids)])
        self.assertLess(time.time() - t0, 2.0)
        self.assertNotIn("more than once", diag_text(s, "RV7"))
        self.assertEqual(cc.dup_ids(["a", "b", "a", "c", "b", "a"]), ["a", "b"])

    def test_ready_never_coexists_with_an_independence_precondition_failure_on_random_traces(self):
        """The invariant, executed rather than re-read: ready_to_close implies no RV2 report, no early finding, no artifact without a revision, no verdict-consistency report."""
        rng = random.Random(19)
        lines = [fl(), fl(blk="no"), fl(sev="minor", blk="no"), fl(disp="fixed", how="x"), fl(disp="accepted"), fl(vby="Ben", disp="fixed", how="x"), fl("F2", blk="no"),
                 "verdict: PASS | criteria_met: C1,C2", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2", "verdict: FAIL | criteria_unmet: C1,C2", "verdict: PASS | criteria_met: C1,C1,C2",
                 "disposition: F1 | outcome: waived | human: Dana", "artifact: b | rev: z", "model: m-two", "model: m-one", "model: m-three"]
        kinds = ["request", "finding", "response", "verify", "verdict", "closeout", "note"]
        ready = 0
        for _ in range(1500):
            msgs = [(rng.choice(("Ada", "Ben", "Cleo")), rng.choice(kinds), [rng.choice(lines) for _ in range(rng.randint(1, 3))]) for _ in range(rng.randint(2, 9))]
            seen = set()
            for k, (who, kind, body) in enumerate(msgs):      # most authors declare their model in their first message, so the property is exercised
                if who not in seen and who != "Ada" and rng.random() < 0.85:
                    msgs[k] = (who, kind, ["model: m-two" if who == "Ben" else "model: m-three"] + body)
                seen.add(who)
            first = ("Ada", "request", ["model: m-one", "artifact: a | rev: r", "criterion: C1 | text: t", "criterion: C2 | text: u"])
            msgs.insert(rng.choice((0, 0, 0, 1)), first)
            s = cc.review_derive(channel("review", msgs, closed=rng.random() < 0.5))
            if not s["ready_to_close"]:
                continue
            ready += 1
            self.assertFalse([d for i, d in s["diag"] if i == "RV2"], msgs)
            self.assertFalse([d for i, d in s["diag"] if i == "RV3" and ("before the first request" in d or "names no `rev:`" in d)], msgs)
            self.assertFalse([d for i, d in s["diag"] if i == "RV7" and "not counted" not in d], msgs)
            self.assertTrue(s["verdict"] and all(F["ready"] for F in s["findings"].values() if F["blocking"] and F["disposition"] and F["disposition"][0] == "fixed"), msgs)
        self.assertGreater(ready, 20)   # the property is exercised, not vacuous


_RAQ = lambda model="m1": M("Ada", "request", *(["model: %s" % model] if model else []), "artifact: a | rev: r", "criterion: C1 | text: one")
_FNB = lambda who, *pre: M(who, "finding", *pre, fl(blk="no"))
_VD = lambda who, *pre, text="verdict: PASS | criteria_met: C1": M(who, "verdict", *pre, text)
_NOTE = lambda who, *lines: M(who, "note", *lines)
_ROSTER = "Ada, Ben, Cleo, Dan"


def _rv2(msgs, **kw):
    s = rv(msgs, roster=_ROSTER, **kw)
    return s, {c: st for c, st, _ in cc.review_results(s)}["RV2"]


class CountedVerdictIndependence(unittest.TestCase):
    """RV2 (design note `rv2-independent-verdict`, revisions 1 to 3): the review is not ready to close unless the author of the CURRENT COUNTED verdict (the last one) is
    independent of the requester; every other reviewer is only labelled in the digest. G, O and S rows are the note's decision matrix, FA rows its first-act table. Ada requests
    (`m1`); Ben, Cleo and Dan review; Zed is not on the roster."""

    PADS = ["pad %d" % i for i in range(7)]

    def rows(self):
        a, b, c, d, z = "Ada", "Ben", "Cleo", "Dan", "Zed"
        base = [_RAQ(), _FNB(b, "model: m2"), _VD(b)]
        return [
            ("G1 independent", [_RAQ(), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G2 same model", [_RAQ(), _FNB(b, "model: m1"), _VD(b)], "WARN", False, "same model"),
            ("G3 case variant of the same model", [_RAQ(), _FNB(b, "model: M1"), _VD(b)], "WARN", False, "same model"),
            ("G4 no declaration", [_RAQ(), _FNB(b), _VD(b)], "WARN", False, "Ben declared no `model:`"),
            ("G5 declared after the first finding", [_RAQ(), _FNB(b), _NOTE(b, "model: m2"), _VD(b)], "WARN", False, "declared `model:` in #3, after acting in #2"),
            ("G6 declared in the message of the first act, after its typed line", [_RAQ(), M(b, "finding", fl(blk="no"), "model: m2"), _VD(b)], "PASS", True, None),
            ("G7 a different later declaration", [_RAQ(), _FNB(b, "model: m2"), _NOTE(b, "model: m3"), _VD(b)], "WARN", False, "only the first `model:` declaration counts"),
            ("G8 a repeat is not a change", [_RAQ(), _FNB(b, "model: m2"), _NOTE(b, "model: M2"), _VD(b)], "PASS", True, None),
            ("G9 the first declaration is the same model", [_RAQ(), _FNB(b, "model: m1"), _NOTE(b, "model: m2"), _VD(b)], "WARN", False, "same model"),
            ("G10 the declaration is outside the first eight lines", [_RAQ(), M(b, "finding", *(self.PADS + ["model: m2", fl(blk="no")])), _VD(b)], "WARN", False, "Ben declared no `model:`"),
            ("G11 a placeholder is not a declaration", [_RAQ(), _FNB(b, "model: <the model>"), _VD(b)], "WARN", False, "Ben declared no `model:`"),
            ("G12 the requester declared nothing", [_RAQ(None), _FNB(b, "model: m2"), _VD(b)], "WARN", False, "Ada declared no `model:`"),
            ("G13 the requester declared after her request", [_RAQ(None), _FNB(b, "model: m2"), _NOTE(a, "model: m1"), _VD(b)], "WARN", False, "Ada declared `model:` in #3, after acting in #1"),
            ("G14 the requester changed her declaration", base + [_NOTE(a, "model: m9")], "WARN", False, "Ada declared 'm9' in #4"),
            ("G15 the requester's declaration is a placeholder", [_RAQ("<the model>"), _FNB(b, "model: m2"), _VD(b)], "WARN", False, "Ada declared no `model:`"),
            ("G16 no counted verdict", [_RAQ(), _FNB(b, "model: m2")], "INFO", False, None),
            ("G17 no counted verdict, the requester declared late", [_RAQ(None), _FNB(b, "model: m2"), _NOTE(a, "model: m1")], "WARN", False, "Ada declared `model:` in #3, after acting in #1"),
            ("G18 only the requester gives a verdict", [_RAQ(), _FNB(b, "model: m2"), _VD(a)], "INFO", False, None),
            ("G19 only an outsider gives a verdict", [_RAQ(), _FNB(b, "model: m2"), _VD(z, "model: m2")], "INFO", False, None),
            ("G20 surrounding spaces are trimmed", [_RAQ(), _FNB(b, "model:   m2   "), _VD(b)], "PASS", True, None),
            ("G21 a trailing space does not make the same model different", [_RAQ(), _FNB(b, "model: m1 "), _VD(b)], "WARN", False, "same model"),
            ("G22a no hyphen normalisation", [_RAQ("claude-sonnet-5.5"), _FNB(b, "model: claude-sonnet-5-5"), _VD(b)], "PASS", True, None),
            ("G22b no Unicode normalisation", [_RAQ("m1"), _FNB(b, "model: \uff4d1"), _VD(b)], "PASS", True, None),
            ("G23a two different model lines in one message", [_RAQ(), M(b, "finding", "model: m2", "a", "b", "c", "model: m3", fl(blk="no")), _VD(b)], "WARN", False, "only the first `model:` declaration counts"),
            ("G23b two identical model lines in one message", [_RAQ(), M(b, "finding", "model: m2", "a", "b", "c", "model: M2", fl(blk="no")), _VD(b)], "PASS", True, None),
            ("G24 the first request is not Message 1 and the requester declared before it", [_NOTE(c, "hello"), _NOTE(a, "model: m1"), _RAQ(None), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G25 the declaration is only in a later request", [_RAQ(None), _FNB(b, "model: m2"), M(a, "request", "model: m1"), _VD(b)], "WARN", False, "Ada declared `model:` in #3, after acting in #1"),
            ("G26 Unicode case folding is applied (a sharp s and SS are the same name)", [_RAQ("stra\u00dfe"), _FNB(b, "model: STRASSE"), _VD(b)], "WARN", False, "same model"),
            ("G27 a counted verdict with no request: nothing to compare with", [_FNB(b, "model: m2"), _VD(b)], "WARN", False, "no `kind: request` message names a requester"),
            ("G28 the requester's verdict BEFORE her request is not counted", [M(a, "verdict", "model: m1", "verdict: PASS | criteria_met: C1"), _RAQ(), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G29 the requester's pre-request verdict is the only one", [M(a, "verdict", "model: m1", "verdict: PASS | criteria_met: C1"), _RAQ(), _FNB(b, "model: m2")], "INFO", False, None),
            ("G30 a request author's heading name has surrounding spaces and is still the requester",
             [M(" Ada ", "request", "model: m1", "artifact: a | rev: r", "criterion: C1 | text: one"), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G31 a tab-padded request heading name is still the requester",
             [M("\tAda\t", "request", "model: m1", "artifact: a | rev: r", "criterion: C1 | text: one"), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G32 a no-break-space-padded request heading name is still the requester",
             [M("\u00a0Ada\u00a0", "request", "model: m1", "artifact: a | rev: r", "criterion: C1 | text: one"), _FNB(b, "model: m2"), _VD(b)], "PASS", True, None),
            ("G33 a tab-padded model value is trimmed", [_RAQ(), _FNB(b, "model:\tm2\t"), _VD(b)], "PASS", True, None),
            ("G34 a tab-padded requester model is the same model", [_RAQ("\tm1\t"), _FNB(b, "model: m1"), _VD(b)], "WARN", False, "same model"),
            ("O1 a same-model reviewer raises and verifies; an independent one gives the verdict",
             [_RAQ(), _FNB(c, "model: m1"), M(a, "response", fl(blk="no", disp="fixed", how="x")), M(c, "verify", fl(blk="no", disp="fixed", how="re-read", vby="Cleo")), _VD(b, "model: m2")], "PASS", True, None),
            ("O2 another reviewer declared nothing", [_RAQ(), _FNB(c), _VD(b, "model: m2")], "PASS", True, None),
            ("O3 another reviewer changed her declaration", [_RAQ(), _FNB(c, "model: m1"), _NOTE(c, "model: m5"), _VD(b, "model: m2")], "PASS", True, None),
            ("O4 another reviewer declared late", [_RAQ(), _FNB(c), _NOTE(c, "model: m1"), _VD(b, "model: m2")], "PASS", True, None),
            ("O5a a replaced reviewer changes a declaration", base + [_VD(d, "model: m3"), _NOTE(b, "model: m4")], "PASS", True, None),
            ("O5b the same, but the current verdict is by a same-model reviewer", base + [_VD(c, "model: m1"), _NOTE(b, "model: m4")], "WARN", False, "Ada and Cleo declare the same model"),
            ("S1 a later same-model verdict replaces the counted one", base + [_VD(c, "model: m1")], "WARN", False, "the counted verdict #4 is Cleo's"),
            ("S2 a later same-model FAIL replaces it", base + [_VD(c, "model: m1", text="verdict: FAIL | criteria_unmet: C1")], "WARN", False, "the counted verdict #4 is Cleo's"),
            ("S3 an independent verdict after a same-model one", [_RAQ(), _FNB(c, "model: m1"), _VD(c), _VD(b, "model: m2")], "PASS", True, None),
            ("S5 two independent reviewers", base + [_VD(d, "model: m3")], "PASS", True, None),
            ("S6 a later verdict by the requester is not counted", base + [_VD(a)], "PASS", True, None),
            ("S7 a later note by a same-model reviewer", base + [_NOTE(c, "model: m1")], "PASS", True, None),
            ("S8 the requester changes her declaration after the verdict", base + [_NOTE(a, "model: m9")], "WARN", False, "Ada declared 'm9' in #4"),
            ("S9 the same independent reviewer twice", base + [_VD(b)], "PASS", True, None),
            ("S12 a later verdict by an outsider is not counted", base + [_VD(z, "model: m2")], "PASS", True, None),
            ("S13 two verdict lines in one message: the later wins", [_RAQ(), _FNB(b, "model: m2"), M(b, "verdict", "verdict: FAIL | criteria_unmet: C1", "verdict: PASS | criteria_met: C1")], "PASS", True, None),
        ]

    def test_the_decision_matrix(self):
        for name, msgs, status, ready, need in self.rows():
            s, st = _rv2(msgs)
            self.assertEqual((st, s["ready_to_close"]), (status, ready), name)
            if need:
                self.assertIn(need, diag_text(s, "RV2"), name)
            if need and name.startswith("O5b"):
                self.assertNotIn("Ben declared", diag_text(s, "RV2"), name)

    def test_names_and_models_are_trimmed_of_every_kind_of_whitespace(self):
        # K11: the trimming is a class (any whitespace the language strips), not the space character: a tab, a no-break space and an em space are pads too
        for pad in (" ", "\t", "\u00a0", "\u2003", " \t\u00a0 "):
            req = M(pad + "Ada" + pad, "request", "model:" + pad + "m1" + pad, "artifact: a | rev: r", "criterion: C1 | text: one")
            s, st = _rv2([req, _FNB("Ben", "model:" + pad + "m2" + pad), _VD("Ben")])
            self.assertEqual((st, s["ready_to_close"], s["independence"][cc.nk("Ben")]), ("PASS", True, "independent"), repr(pad))
            s, st = _rv2([req, _FNB("Ben", "model: m2"), _VD(pad + "Ben" + pad)])       # a padded verdict author is the roster member
            self.assertEqual((st, s["ready_to_close"], s["verdict"]["author"]), ("PASS", True, pad + "Ben" + pad), repr(pad))
            s, st = _rv2([req, _FNB("Ben", "model: m2"), _VD("Ben"), _VD(pad + "Ada" + pad)])     # the padded requester's own verdict is still not counted
            self.assertEqual((s["verdict"]["author"], s["ready_to_close"]), ("Ben", True), repr(pad))
            s, st = _rv2([req, _FNB("Ben", "model:" + pad + "M1" + pad), _VD("Ben")])      # padded and re-cased: the same model as the requester
            self.assertEqual((st, s["ready_to_close"]), ("WARN", False), repr(pad))
            self.assertEqual(cc.nk(pad + "Ada" + pad), "ada")

    def test_rv2_is_info_not_pass_while_nothing_is_counted(self):
        res = {c: (st, t) for c, st, t in cc.review_results(_rv2([_RAQ(), _FNB("Ben", "model: m2")])[0])}
        self.assertEqual(res["RV2"], ("INFO", "no counted verdict yet: independence is assessed when one exists"))
        self.assertEqual({c: st for c, st, _ in cc.review_results(_rv2([_RAQ(), _FNB("Ben", "model: m2"), _VD("Ben")])[0])}["RV2"], "PASS")

    def test_who_the_current_verdict_author_is(self):
        base = [_RAQ(), _FNB("Ben", "model: m2"), _VD("Ben")]
        for msgs in (base + [_VD("Ada")], base + [_VD("Zed", "model: m2")]):
            self.assertEqual(_rv2(msgs)[0]["verdict"]["author"], "Ben")
        s = _rv2([_RAQ(), _FNB("Ben", "model: m2"), M("Ben", "verdict", "verdict: FAIL | criteria_unmet: C1", "verdict: PASS | criteria_met: C1")])[0]
        self.assertEqual((s["verdict"]["author"], s["verdict"]["value"], len(s["verdicts"])), ("Ben", "PASS", 2))
        # K2: the requester's own verdict is not counted even when it comes BEFORE her request
        s = _rv2([M("Ada", "verdict", "model: m1", "verdict: PASS | criteria_met: C1"), _RAQ(), _FNB("Ben", "model: m2")])[0]
        self.assertEqual((s["verdict"], s["verdicts"]), (None, []))
        self.assertIn("the requester cannot give the verdict", diag_text(s, "RV7"))
        s = _rv2([M("ADA", "verdict", "model: m1", "verdict: PASS | criteria_met: C1"), _RAQ(), _FNB("Ben", "model: m2")])[0]     # the requester's name compared case-insensitively
        self.assertEqual((s["verdict"], s["verdicts"]), (None, []))
        s = _rv2([M("Ada", "verdict", "model: m1", "verdict: PASS | criteria_met: C1"), _RAQ(), _FNB("Ben", "model: m2"), _VD("Ben")])[0]
        self.assertEqual([v["author"] for v in s["verdicts"]], ["Ben"])
        # a finding by the eventual requester before her request stays accepted (RV3 reports it and blocks), and she is labelled as the requester
        s = _rv2([_FNB("Ada", "model: m1"), _RAQ(), _VD("Ben", "model: m2")])[0]
        self.assertEqual(s["independence"][cc.nk("Ada")], "NOT independent: is the requester")
        self.assertIn("raised before the first request", diag_text(s, "RV3"))
        self.assertFalse(s["ready_to_close"])
        s = _rv2([_FNB("ADA", "model: m1"), _RAQ(), _VD("Ben", "model: m2")])[0]      # the same, the requester's name spelt in another case
        self.assertEqual(s["independence"][cc.nk("Ada")], "NOT independent: is the requester")

    def test_staleness_and_independence_compose(self):
        base = [_RAQ(), _FNB("Ben", "model: m2"), _VD("Ben")]
        seq = [(_FNB("Cleo", "model: m1"), "PASS", False), (_VD("Cleo"), "WARN", False), (_VD("Ben"), "PASS", True)]
        msgs = list(base)
        self.assertEqual((_rv2(msgs)[1], _rv2(msgs)[0]["ready_to_close"]), ("PASS", True))
        for n, (m, status, ready) in enumerate(seq):
            msgs.append(m if m[1] != "finding" else M("Cleo", "finding", "model: m1", fl("F2", blk="no")))
            s, st = _rv2(msgs)
            self.assertEqual((st, s["ready_to_close"]), (status, ready), n)

    def test_each_kind_of_ledger_event_stales_an_independent_verdict_and_a_new_one_readies_it(self):
        pre = [_RAQ(), _FNB("Ben", "model: m2"), M("Ada", "response", fl(blk="no", disp="fixed", how="x")), _VD("Ben")]
        events = [("a new finding", M("Cleo", "finding", "model: m1", fl("F2", blk="no")), True),
                  ("a response", M("Ada", "response", fl(blk="no", disp="fixed", how="again")), True),
                  ("a verification", M("Ben", "verify", fl(blk="no", disp="fixed", how="re-read", vby="Ben")), True),
                  ("a revision of severity", M("Ben", "finding", fl(sev="minor", blk="no")), True),
                  ("a counted human disposition", M("Ada", "note", 'disposition: F1 | outcome: required | human: Dana | quote: "go on"'), True),
                  ("a revision of where only", M("Ben", "finding", fl(blk="no", where="line 3")), False)]
        for name, ev, stale in events:
            s, st = _rv2(pre + [ev])
            self.assertEqual((st, s["ready_to_close"]), ("PASS", not stale), name)
            self.assertEqual(s["ready_to_close"] or "RV7" in {i for i, _ in s["diag"]}, True, name)
            s, st = _rv2(pre + [ev, _VD("Ben")])
            self.assertEqual((st, s["ready_to_close"]), ("PASS", True), name)

    def test_alternating_verdicts_with_ledger_changes(self):
        seq = [_RAQ(), _FNB("Ben", "model: m2"), _VD("Ben"), _VD("Cleo", "model: m1"), _VD("Ben"), M("Cleo", "finding", fl("F2", blk="no")), _VD("Cleo"),
               M("Ada", "response", fl("F2", blk="no", disp="fixed", how="x")), _VD("Ben")]
        want = {3: ("PASS", True), 4: ("WARN", False), 5: ("PASS", True), 6: ("PASS", False), 7: ("WARN", False), 8: ("WARN", False), 9: ("PASS", True)}
        for k, (status, ready) in want.items():
            s, st = _rv2(seq[:k])
            self.assertEqual((st, s["ready_to_close"]), (status, ready), k)

    def test_a_later_same_model_verdict_after_closing_is_recomputed_not_frozen(self):
        ok = [_RAQ(), _FNB("Ben", "model: m2"), _VD("Ben"), M("Ada", "closeout", "done")]
        s, st = _rv2(ok, closed=True)
        self.assertEqual((st, s["ready_to_close"], s["terminal"]), ("PASS", True, True))
        s, st = _rv2(ok + [_VD("Cleo", "model: m1")], closed=True)
        self.assertEqual((st, s["ready_to_close"], s["terminal"]), ("WARN", False, False))

    FIRST_ACT = [   # (name, messages up to the event, the first-act message number or None when the event is not a first act); then Ben declares and gives a valid verdict
        ("FA1 an accepted CREATE", [_RAQ(), _FNB("Ben")], 2),
        ("FA2 an accepted CREATE before the first request", [_FNB("Ben"), _RAQ()], 1),
        ("FA3 a counted verdict", [_RAQ(), _VD("Ben")], 2),
        ("FA4 a counted verdict before the first request", [_VD("Ben"), _RAQ()], 1),
        ("FA5 an accepted REVISE after the CREATE does not move the first act", [_RAQ(), _FNB("Ben"), _NOTE("Ben", "model: m2"), M("Ben", "finding", fl(sev="minor", blk="no"))], 2),
        ("FA6a a refused CREATE (carries a disposition)", [_RAQ(), M("Ben", "finding", fl(disp="fixed", how="x", blk="no"))], None),
        ("FA6b a refused CREATE (invalid severity)", [_RAQ(), M("Ben", "finding", fl(sev="huge", blk="no"))], None),
        ("FA7 a refused REVISE (another reviewer's finding)", [_RAQ(), _FNB("Cleo", "model: m1"), M("Ben", "finding", fl(sev="minor", blk="no"))], None),
        ("FA8 a refused VERIFY (the finding is not fixed)", [_RAQ(), _FNB("Cleo", "model: m1"), M("Ben", "verify", fl(blk="no", disp="fixed", how="x", vby="Ben"))], None),
        ("FA9 a malformed verdict", [_RAQ(), M("Ben", "verdict", "verdict: MAYBE | criteria_met: C1")], None),
        ("FA10 a note and a second request", [_RAQ(), _NOTE("Ben", "just a note"), M("Ben", "request", "another request")], None),
        ("FA10b a counted human disposition relayed by a reviewer", [_RAQ(), _FNB("Cleo", "model: m1"), M("Ben", "note", 'disposition: F1 | outcome: required | human: Dana | quote: "go on"')], None),
    ]

    def test_the_declaration_recognition_table(self):
        pads = lambda k: ["pad %d" % i for i in range(k)]
        rows = [("DP1 the eighth non-blank line", pads(6) + ["model: m2"], "PASS"), ("DP2 the ninth", pads(7) + ["model: m2"], "WARN"),
                ("DP3 blank lines do not consume the window", [""] * 8 + ["model: m2"], "PASS"),
                ("DP4a upper-case key", ["MODEL: m2"], "PASS"), ("DP4b a space before the colon", ["model : m2"], "PASS"),
                ("DP5a any angle-bracket placeholder", ["model: <alternate model>"], "WARN"), ("DP5b an empty placeholder", ["model: <>"], "WARN"),
                ("DP5c an angle bracket inside a value", ["model: m<2"], "PASS"), ("DP5d an unclosed placeholder", ["model: <unfinished"], "WARN"),
                ("DP6 an indented key", ["  model: m2"], "WARN"), ("DP7a no value", ["model:"], "WARN"), ("DP7b a blank value", ["model:   "], "WARN")]
        for name, lines, want in rows:
            s, st = _rv2([_RAQ(), M("Ben", "finding", *(lines + [fl(blk="no")])), _VD("Ben")])
            self.assertEqual(st, want, name)
            self.assertEqual(s["ready_to_close"], want == "PASS", name)
        for name, lines, want in rows:      # the same window and recognition rules apply to a message whose first act is a verdict
            s, st = _rv2([_RAQ(), M("Ben", "verdict", *(lines + ["verdict: PASS | criteria_met: C1"]))])
            self.assertEqual((st, s["ready_to_close"]), (want, want == "PASS"), name + " (a verdict message)")

    def test_the_first_act_table(self):
        for name, pre, first in self.FIRST_ACT:
            has_declared = any(m[0] == "Ben" and "model: m2" in m[2] for m in pre)
            msgs = list(pre) + ([] if has_declared else [_NOTE("Ben", "model: m2")]) + [_VD("Ben")]
            s, st = _rv2(msgs)
            text = diag_text(s, "RV2")
            if first is None:
                self.assertEqual((st, text), ("PASS", ""), name)
            else:
                self.assertIn("after acting in #%d" % first, text, name)
                self.assertEqual(st, "WARN", name)
        # FA12: declared before any event, or in the message of the first act
        s, st = _rv2([_RAQ(), _NOTE("Ben", "model: m2"), _FNB("Ben"), _VD("Ben")])
        self.assertEqual((st, s["ready_to_close"]), ("PASS", True))

    def test_the_digest_labels_every_reviewer_and_each_verification(self):
        msgs = [_RAQ(), M("Cleo", "finding", "model: m1", fl("F1")), M("Ben", "finding", "model: m2", fl("F2")), M("Ben", "finding", fl("F3")),
                M("Ada", "response", fl("F1", disp="fixed", how="x"), fl("F2", disp="fixed", how="y"), fl("F3", disp="fixed", how="z")),
                M("Cleo", "verify", fl("F1", disp="fixed", how="re-read", vby="Cleo")), M("Ben", "verify", fl("F2", disp="fixed", how="re-read", vby="Ben"), fl("F3", disp="fixed", how="re-read", vby="Ben")),
                M("Ben", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1")]
        s = rv(msgs, roster=_ROSTER)
        d = cc.review_digest(s, "x.md")
        for want in ("Independence (an assertion; RV2 checks only the counted verdict's author): counted verdict by Ben: independent",
                     "Reviewers: Ben independent; Cleo NOT independent: same model as the requester (m1)",
                     "F1 major blocking | fixed, verified by Cleo (asserted; NOT independent: same model as the requester (m1)) | by Cleo",
                     "F2 major blocking | fixed, verified by Ben (asserted) | by Ben",
                     "Verifications by a reviewer who is not independent of the requester: 1 of 3", "Ready to close: yes"):
            self.assertIn(want, d)
        self.assertNotIn("Counted verdicts in order", d)
        s = rv(msgs + [M("Cleo", "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1")], roster=_ROSTER)
        d = cc.review_digest(s, "x.md")
        self.assertIn("counted verdict by Cleo: NOT independent: same model as the requester (m1)", d)
        self.assertIn("Counted verdicts in order (the last is the counted verdict): #8 Ben PASS-AFTER-FIXES (independent); #9 Cleo PASS-AFTER-FIXES (NOT independent: same model as the requester (m1))", d)
        self.assertIn("Ready to close: no", d)
        self.assertIn("no counted verdict yet", cc.review_digest(rv([_RAQ(), _FNB("Ben", "model: m2")], roster=_ROSTER), "x.md"))

    def test_every_label_names_its_reason(self):
        lab = lambda msgs, who: _rv2(msgs)[0]["independence"][cc.nk(who)]
        self.assertEqual(lab([_RAQ(), _FNB("Ben"), _VD("Ben")], "Ben"), "NOT independent: declared no model")
        self.assertEqual(lab([_RAQ(None), _FNB("Ben", "model: m2"), _VD("Ben")], "Ben"), "NOT independent: the requester declared no model")
        self.assertEqual(lab([_RAQ(None), _FNB("Ben"), _VD("Ben")], "Ben"), "NOT independent: declared no model; the requester declared no model")
        self.assertEqual(lab([_RAQ(), _FNB("Ben"), _NOTE("Ben", "model: m2"), _VD("Ben")], "Ben"), "NOT independent: declared its model in #3, after acting in #2")
        self.assertEqual(lab([_RAQ(), _FNB("Ben", "model: m2"), _NOTE("Ben", "model: m3")], "Ben"), "NOT independent: declaration changed in #3 (the first counts)")
        self.assertEqual(lab([_RAQ(), _FNB("Ben", "model: m2"), _NOTE("Ada", "model: m9")], "Ben"), "NOT independent: the requester's declaration changed in #3 (the first counts)")
        self.assertEqual(lab([_FNB("Ben", "model: m2"), _VD("Ben")], "Ben"), "NOT independent: no requester (no `kind: request` message)")
        self.assertEqual(lab([_RAQ(None), _FNB("Ben", "model: m2"), _NOTE("Ada", "model: m1")], "Ben"), "NOT independent: the requester declared its model in #3, after the first request #1")

    def test_the_verification_count_the_reviewers_line_the_verdict_history_and_the_summary(self):
        a, b, c, d = "Ada", "Ben", "Cleo", "Dan"
        base = [_RAQ(), M(c, "finding", "model: m1", fl("F1")), M(b, "finding", "model: m2", fl("F2")), M(b, "finding", fl("F3", blk="no")), M(b, "finding", fl("F4", blk="no")),
                M(a, "response", fl("F1", disp="fixed", how="x"), fl("F2", disp="fixed", how="y"), fl("F3", blk="no", disp="accepted"))]
        msgs = base + [M(c, "verify", fl("F1", disp="fixed", how="re-read", vby="Cleo")), M(b, "verify", fl("F2", disp="fixed", how="re-read", vby="Ben")),
                       M(d, "verdict", "model: m3", "verdict: PASS-AFTER-FIXES | criteria_met: C1"), M(b, "verdict", "verdict: PASS-AFTER-FIXES | criteria_met: C1")]
        s = rv(msgs, roster=_ROSTER)
        full, summary = cc.review_digest(s, "x.md"), cc.review_digest(s, "x.md", table=False)
        # four findings, three dispositioned, two verified (one by a non-independent reviewer): the denominator is the VERIFIED findings
        self.assertIn("Verifications by a reviewer who is not independent of the requester: 1 of 2\n", full + "\n")
        self.assertIn("Verifications by a reviewer who is not independent of the requester: 1 of 2 (F1 Cleo)", summary)   # K3: the summary names which
        self.assertNotIn("1 of 2 (F1", full)
        # a verdict-only reviewer (Dan) is a reviewer; the verdict history follows the LEDGER order, not the alphabet
        self.assertIn("Reviewers: Ben independent; Cleo NOT independent: same model as the requester (m1); Dan independent", full)
        self.assertIn("Counted verdicts in order (the last is the counted verdict): #9 Dan PASS-AFTER-FIXES (independent); #10 Ben PASS-AFTER-FIXES (independent)", full)
        # when no verification is by a non-independent reviewer the line still says so (0 of N)
        only_b = [_RAQ(), M(b, "finding", "model: m2", fl("F2")), M(a, "response", fl("F2", disp="fixed", how="y")), M(b, "verify", fl("F2", disp="fixed", how="re-read", vby="Ben"))]
        self.assertIn("Verifications by a reviewer who is not independent of the requester: 0 of 1", cc.review_digest(rv(only_b, roster=_ROSTER), "x.md"))
        self.assertNotIn("Verifications by", cc.review_digest(rv([_RAQ(), _FNB(b, "model: m2")], roster=_ROSTER), "x.md"))      # nothing verified: no line
        # K5: several non-independent verifications are ALL named, in string order of their ids (F1, F10, F2), whatever the order they were raised or verified in
        many = [_RAQ(), M(c, "finding", "model: m1", fl("F2"), fl("F10"), fl("F1")),
                M(a, "response", fl("F2", disp="fixed", how="x"), fl("F10", disp="fixed", how="x"), fl("F1", disp="fixed", how="x")),
                M(c, "verify", fl("F2", disp="fixed", how="r", vby="Cleo"), fl("F10", disp="fixed", how="r", vby="Cleo"), fl("F1", disp="fixed", how="r", vby="Cleo")),
                M(b, "verdict", "model: m2", "verdict: PASS-AFTER-FIXES | criteria_met: C1")]
        self.assertIn("Verifications by a reviewer who is not independent of the requester: 3 of 3 (F1 Cleo; F10 Cleo; F2 Cleo)", cc.review_digest(rv(many, roster=_ROSTER), "x.md", table=False))
        # K6: the summary keeps the Needs-attention block of an open review (the open blocking finding is owed to Ada)
        open_review = rv([_RAQ(), M("Ben", "finding", "model: m2", fl("F1"))], roster=_ROSTER)
        for table in (True, False):
            d = cc.review_digest(open_review, "x.md", table=table)
            self.assertIn("Needs attention", d, table)
            self.assertIn("Ada | owes: a disposition for blocking finding F1", d, table)

    # ---- invariants, executed on random traces against an oracle written from the raw message tuples (it shares no code with model_declared or review_derive) ----
    @staticmethod
    def trace(rng):
        pool = ("m1", "m1", "m2", "m2", "m3", "M1", "M2", " m2 ", "<the model>")
        msgs = [("Ada", "request", ([] if rng.random() < 0.1 else ["model: %s" % rng.choice(("m1", "m1", "m2"))]) + ["artifact: a | rev: r", "criterion: C1 | text: t"])]
        fid = 0
        for _ in range(rng.randint(1, 9)):
            who, kind = rng.choice(("Ben", "Ben", "Cleo", "Cleo", "Dan", "Zed", "Ada")), rng.choice(("finding", "verdict", "verdict", "note", "response"))
            lines = ["model: %s" % rng.choice(pool)] if rng.random() < 0.6 else []
            if kind == "finding":
                fid += 1
                lines.append(fl("F%d" % fid, blk="no"))
            elif kind == "verdict":
                lines.append("verdict: PASS | criteria_met: C1")
            msgs.append((who, kind, lines))
        return msgs

    @staticmethod
    def oracle(msgs):
        """(author of the current counted verdict or None, RV2 blocks, ready to close) from the tuples alone: Ada is the requester and requested in message 1; Ben, Cleo and Dan
        are the reviewers; a finding line by one of them is an accepted CREATE, a verdict line by one of them is counted; no other ledger event occurs."""
        norm = lambda v: v.strip().casefold()
        declared, changed, first_act, verdicts, last_create = {}, set(), {}, [], 0
        for n, (who, kind, lines) in enumerate(msgs, 1):
            for ln in lines:
                if ln.startswith("model: ") and not ln[7:].strip().startswith("<"):
                    if who not in declared:
                        declared[who] = (ln[7:], n)
                    elif norm(declared[who][0]) != norm(ln[7:]):
                        changed.add(who)
            for ln in lines:
                if who in ("Ben", "Cleo", "Dan") and ln.startswith("finding: "):
                    first_act.setdefault(who, n)
                    last_create = n
                if who in ("Ben", "Cleo", "Dan") and ln.startswith("verdict: "):
                    first_act.setdefault(who, n)
                    verdicts.append((n, who))
        rm = declared.get("Ada")
        blocks = bool(rm and rm[1] > 1) or "Ada" in changed
        if not verdicts:
            return None, blocks, False
        n, x = verdicts[-1]
        xm = declared.get(x)
        blocks = blocks or x in changed or bool(xm and x in first_act and xm[1] > first_act[x]) or not rm or not xm or (norm(rm[0]) == norm(xm[0]))
        return x, blocks, (not blocks) and not last_create > n

    def test_ready_is_exactly_the_oracle_and_rv2_reports_exactly_what_blocks(self):
        rng, ready, blocked = random.Random(20261202), 0, 0
        for _ in range(4000):
            msgs = self.trace(rng)
            s = rv(msgs, roster=_ROSTER)
            who, blocks, ready_ = self.oracle(msgs)
            rv2 = [d for i, d in s["diag"] if i == "RV2"]
            self.assertEqual(bool(rv2), blocks, msgs)                      # I1: RV2 reports exactly what blocks
            self.assertEqual(s["ready_to_close"], ready_, msgs)            # I2: ready is exactly the oracle
            if who is not None:                                            # I5: the label and the gate are one predicate
                self.assertEqual(s["independence"][cc.nk(who)] == "independent", not blocks, msgs)
                self.assertEqual(s["verdict"]["author"], who, msgs)
            ready += ready_
            blocked += blocks
        self.assertGreater(ready, 150)        # the properties are exercised, not vacuous
        self.assertGreater(blocked, 400)

    def test_other_reviewers_declarations_never_change_readiness_or_the_rv2_report(self):
        rng, changed = random.Random(7), 0
        for _ in range(2500):
            msgs = self.trace(rng)
            who, _blocks, _ready = self.oracle(msgs)
            s0 = rv(msgs, roster=_ROSTER)
            alt = []
            for a, k, lines in msgs:
                if a not in ("Ada", who):
                    lines = [("model: zz%d" % rng.randint(0, 3)) if ln.startswith("model: ") and rng.random() < 0.7 else ln for ln in lines if not (ln.startswith("model: ") and rng.random() < 0.2)]
                alt.append((a, k, lines))
            s1 = rv(alt, roster=_ROSTER)
            changed += alt != msgs
            self.assertEqual((s1["ready_to_close"], [d for i, d in s1["diag"] if i == "RV2"]), (s0["ready_to_close"], [d for i, d in s0["diag"] if i == "RV2"]), (msgs, alt))
        self.assertGreater(changed, 800)


class RuleStatedInProse(unittest.TestCase):
    """The rule is stated in the RV2 result, the limit text, the flavor document, the template and the README: each says the author of the counted verdict is the one checked and
    that other reviewers are labelled, and none restores the old every-reviewer gate (a stale statement of a rule is a defect this project has had before)."""

    @staticmethod
    def text(*parts):
        with open(os.path.join(HERE, os.pardir, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_the_rv2_result_and_the_limit_text_state_the_rule(self):
        self.assertEqual(cc.RV_OK["RV2"], "the counted verdict is by a reviewer whose declared model differs from the requester's")
        for want in ("checks only the counted verdict's author", "labelled, not blocked", "vouches for the ledger it covers", "cannot check that they read it",
                     "does not normalise the strings beyond case and surrounding spaces", "cannot tell model families, vendors, sessions or operators apart"):
            self.assertIn(want, cc.REVIEW_LIMIT)

    def test_the_documents_state_the_rule_and_none_restores_the_old_gate(self):
        flavors, template, readme = self.text("docs", "flavors.md"), self.text("templates", "review.md"), self.text("README.md")
        for name, t in (("docs/flavors.md", flavors), ("templates/review.md", template), ("README.md", readme)):
            self.assertIsNone(re.search(r"every reviewer", t, re.I), name)
        for want in ("current counted verdict", "replaces the counted verdict", "labels each reviewer", "this is an assertion"):
            self.assertIn(want, flavors)
        for want in ("current counted verdict", "replaces it", "labelled in the ledger, not checked"):
            self.assertIn(want, template)
        self.assertIn("the author of the counted verdict", readme)
        self.assertIn("which the ledger labels but does not block", readme)


    def test_every_stated_limit_is_in_every_place_that_states_it(self):
        flavors, template, readme = self.text("docs", "flavors.md"), self.text("templates", "review.md"), self.text("README.md")
        # K10: the whole sentences are pinned, not fragments of them: a fragment survives a rewording that claims a capability the tool does not have
        self.assertEqual(cc.REVIEW_LIMIT,
                         "The independence of the counted verdict's author is ASSERTED: the tool compares two declared names and two declared model strings and cannot tell model "
                         "families, vendors, sessions or operators apart, and it does not normalise the strings beyond case and surrounding spaces. It checks only the counted verdict's author: "
                         "a verification by a reviewer on the requester's model is labelled, not blocked, so the independent reviewer who gives the verdict vouches for the ledger it covers, and "
                         "the tool cannot check that they read it, that a co-author or a reviewer under the same operator is independent, or that a verdict was not copied. A verification and a human "
                         "disposition are recorded assertions too (the tool cannot authenticate an author or a quote), and `participants:` and `humans:` are editable file headers. "
                         "The conditions above are reported, not enforced.")
        rows = [("docs/flavors.md", flavors, (
                    "Other reviewers' declarations are not checked: the ledger labels each reviewer, and each verification of a fix, as independent of the requester or not. "
                    "The tool compares two declared strings (case and surrounding spaces ignored, nothing else normalised); it cannot tell model families, sessions or operators apart, "
                    "and it cannot tell whether the independent reviewer read the ledger the verdict covers, so this is an assertion.",
                    "it must come no later than the message in which the participant first acts")),
                ("templates/review.md", template, (
                    "A review is not ready to close unless the **current counted verdict** (the last one) is by a reviewer whose declared model differs from the requester's; "
                    "a later verdict by a reviewer on the requester's model replaces it, so an independent reviewer's verdict must come after it. "
                    "Other reviewers' declarations are labelled in the ledger, not checked.",
                    "it must come no later than the message in which you first act",
                    "A waiver counts only if posted after the requester's latest response. It is a recorded assertion, not proof.",
                    "The reviewer declares `model:` in their first message; the tool reports (RV2) when the author of the counted verdict has not, or declares the requester's model.")),
                ("README.md", readme, (
                    "In a review channel it checks only that the author of the counted verdict declared a model different from the requester's (by string: no normalisation beyond case and spaces); "
                    "it cannot tell that two reviewers share an operator or a co-author, that a verdict was copied, or that the independent reviewer read the verifications by same-model reviewers, "
                    "which the ledger labels but does not block.",))]
        for name, text, phrases in rows:
            for p in phrases:
                self.assertIn(p, text, "%s must say: %s" % (name, p))


class Examples(unittest.TestCase):
    DIR = os.path.join(HERE, "examples", "synthetic")
    A, B = "review-pass-after-fixes-and-closed.md", "review-waived-and-closed.md"
    C = "review-contested-finding.md"

    def text(self, name):
        with open(os.path.join(self.DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def warns(self, text):
        res = cc.static_checks(text, now=cc.datetime.datetime(2026, 11, 2))
        self.assertFalse([r for r in res if r[1] == "FAIL"], res)
        return {c for c, s, _ in res if s == "WARN"}

    def edit(self, name, old, new):
        t = self.text(name)
        self.assertIn(old, t, (name, old))
        return t.replace(old, new, 1)

    def test_the_valid_examples_are_clean_and_terminal(self):
        for name in (self.A, self.B):
            t = self.text(name)
            self.assertEqual(self.warns(t), set(), name)
            s = cc.review_derive(t)
            self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True), name)

    def test_single_defect_variants(self):
        a, b = self.A, self.B
        cases = [
            (a, "kind: verdict\nNo new messages since #4", "kind: opinion\nNo new messages since #4", {"RV4"}),
            (a, "model: model-two", "model: model-one", {"RV2", "RV8"}),
            (a, "model: model-two\n", "", {"RV2", "RV8"}),
            (a, " | rev: 4f2a9c1", "", {"RV3", "RV8"}),
            (a, "criterion: C3 | text: The note states what a user sees when the retries are exhausted", "criterion: C3", {"RV5", "RV7", "RV8"}),
            (a, "criteria_met: C1,C2,C3", "criteria_met: C1,C2", {"RV7", "RV8"}),
            (a, "| disposition: fixed | verified_by: Ben", "| disposition: fixed", {"RV6", "RV8"}),
            (a, "verified_by: Ben | how", "verified_by: Ada | how", {"RV6", "RV8"}),
            (a, "state: closed", "state: open", {"RV8"}),
            (a, "kind: closeout", "kind: note", {"RV8"}),
            (a, "### Message 6 — Ada —", "### Message 6 — Zed —", {"RV8"}),
            (a, "verdict: PASS-AFTER-FIXES", "verdict: PASS", {"RV7", "RV8"}),
            (b, "humans: Dana\n", "", {"RV1", "RV6", "RV8"}),
            (b, ' | quote: "I ran it twice on the copy myself and the table matched. No further check needed from Ben."', "", {"RV6", "RV8"}),
            (b, "outcome: waived", "outcome: required", {"RV8"}),
            (b, "model: model-three", "model: model-one", {"RV2", "RV8"}),
        ]
        for name, old, new, want in cases:
            self.assertEqual(self.warns(self.edit(name, old, new)), want, (name, old, new))

    def test_the_contested_example_checks_the_author_of_the_counted_verdict_only(self):
        # Ada requests (model-one); Cleo's verdict #9 is REPLACED by Ben's #13, which is the counted one
        c = self.C
        t = self.text(c)
        self.assertEqual(self.warns(t), set())
        s = cc.review_derive(t)
        self.assertEqual((s["verdict"]["n"], s["verdict"]["author"]), (13, "Ben"))
        self.assertEqual(self.warns(self.edit(c, "model: model-two", "model: model-one")), {"RV2", "RV8"})
        self.assertEqual(self.warns(self.edit(c, "model: model-three", "model: model-one")), set())
        s = cc.review_derive(self.edit(c, "model: model-three", "model: model-one"))
        self.assertTrue(s["terminal"])
        self.assertTrue(s["independence"]["cleo"].startswith("NOT independent: same model as the requester"))

    def test_the_examples_use_only_neutral_names(self):
        neutral = {"Ada", "Ben", "Cleo", "Dana"}
        for name in (self.A, self.B):
            t = self.text(name)
            used = set(re.findall(r"(?m)^### Message \d+ — (.+?) — ", t))
            for line in re.findall(r"(?m)^(?:participants|humans|coordinator):\s*(.+)$", t):
                used |= {x.strip() for x in line.split(",")}
            self.assertLessEqual(used, neutral, name)
            self.assertNotRegex(t, r"[A-Za-z]:\\", name)

    def test_the_instantiated_template_validates_cleanly(self):
        with open(os.path.join(HERE, os.pardir, "templates", "review.md"), encoding="utf-8") as fh:
            t = fh.read()
        for a, b in (("<Name, Name, Name>", "Ada, Ben, Cleo"), ("humans: <Name>", "humans: Dana"), ("### Message 1 — <Name> — <timestamp>", "### Message 1 — Ada — 2026-11-01T10:00"),
                     ("polling: yes | no | untested", "polling: yes"), ("model: <the model or family you run on>", "model: model-one")):
            self.assertIn(a, t, a)
            t = t.replace(a, b)
        res = cc.static_checks(t, now=cc.datetime.datetime(2026, 11, 2))
        self.assertFalse([r for r in res if r[1] == "FAIL"], res)
        flav = [(c, s) for c, s, _ in res if c[:2] in ("RV", "FL")]
        self.assertTrue(flav)
        self.assertTrue({s for _, s in flav} <= {"PASS", "INFO", "WARN"})
        self.assertEqual(cc.flavor_name(t), "review")


class RecordedExamples(unittest.TestCase):
    """The recorded examples: two real channels in which this tool was used to review work on this tool, cleansed for publication (the
    participants' names changed, private paths, hashes and private items removed or fabricated). The tests pin what the tool says about them."""
    DIR = os.path.join(HERE, "examples", "recorded")
    TEAM, RV2 = "2026-12-01-PublicRepoTeamReview.md", "2026-12-02-RV2CountedVerdictReview.md"
    NAMES = {"Iris", "Jude", "Kai", "Lena", "Milo", "Scott"}

    def text(self, name):
        with open(os.path.join(self.DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def test_each_recorded_example_has_no_fail_and_is_terminal(self):
        for name, warns in ((self.TEAM, set()), (self.RV2, {"RV6"})):
            t = self.text(name)
            res = cc.static_checks(t, now=cc.datetime.datetime(2026, 12, 3))
            self.assertFalse([r for r in res if r[1] == "FAIL"], name)
            self.assertEqual({c for c, s, _ in res if s == "WARN"}, warns, name)
            s = cc.review_derive(t)
            self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True), name)

    def test_the_recorded_examples_say_what_they_record(self):
        # RV6 in the second: a relayed reviewer line carries a `disposition:` field that only the requester may set, and the tool refuses it
        for name, msgs, nfind, vn in ((self.TEAM, 34, 32, 32), (self.RV2, 13, 11, 12)):
            s = cc.review_derive(self.text(name))
            self.assertEqual((s["messages"], len(s["findings"]), s["requester"], s["verdict"]["author"], s["verdict"]["n"]), (msgs, nfind, "Iris", "Milo", vn), name)
            self.assertEqual((s["verdict"]["value"], s["verdict"]["met"], s["verdict"]["unmet"]), ("PASS-AFTER-FIXES", ["C1", "C2", "C3", "C4", "C5"], []), name)
            self.assertEqual(s["independence"]["milo"], "independent", name)
        # the first record shows the old rule's problem: same-model verdicts were given, and only the last one counts
        self.assertTrue(cc.review_derive(self.text(self.TEAM))["independence"]["lena"].startswith("NOT independent: same model as the requester"))

    def test_the_recorded_examples_use_only_the_recorded_names(self):
        synthetic = {"Ada", "Ben", "Cleo", "Dana"}
        for name in (self.TEAM, self.RV2):
            t = self.text(name)
            used = set(re.findall(r"(?m)^### Message \d+ — (.+?) — ", t))
            for line in re.findall(r"(?m)^(?:participants|humans|coordinator):\s*(.+)$", t):
                used |= {x.strip() for x in line.split(",")}
            self.assertLessEqual(used, self.NAMES, name)
            self.assertFalse(used & synthetic, name)
            # the one drive-letter path left is a test fixture the review quotes, which the tool exists to reject
            self.assertNotRegex(t.replace("C:\\Windows\\win.ini", ""), r"[A-Za-z]:\\", name)


if __name__ == "__main__":
    unittest.main()
