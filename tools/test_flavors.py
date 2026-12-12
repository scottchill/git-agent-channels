"""Table tests for the convergence and workflow flavors (docs/flavors.md; the design tables A2/A5/A10/A11 are in the design history): every row of
the tables in 5.2 and 7.2-7.4 has a positive and a negative case, run cell by cell. Neutral names: Ada, Ben, Cleo (Dee); human Dana; outsider Zed."""
import os, random, re, subprocess, sys, tempfile, unittest

from flavor_testkit import *  # noqa: F401,F403
from flavor_testkit import cc, channel, cv, wf, diag_ids, diag_text, rows, status_block

PY = sys.executable


def put_lf(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()
TOOL = os.path.join(HERE, "channelctl.py")


def M(author, kind, *lines):
    return (author, kind, list(lines))


D1 = M("Ada", "decision", "signoff: #1")           # a decision whose author signs it in the same message


def drop(who, n, outcome, human="Dana", quote=True, part="Ben"):
    q = ' | quote: "the human said so"' if quote else ""
    return M(who, "note", "disposition: #%d | participant: %s | outcome: %s | human: %s%s" % (n, part, outcome, human, q))


class ConvergenceStances(unittest.TestCase):
    def test_a_valid_signoff_abstain_and_objection_are_recorded_with_no_diagnostic(self):
        s = cv([D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "abstain: #1 | reason: not my area")])
        self.assertEqual(rows(s), {"Ada": "signed", "Ben": "signed", "Cleo": "abstained"})
        self.assertEqual(diag_ids(s)["CV3"], 0)
        self.assertTrue(s["ready_to_close"])
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: it breaks X")])
        self.assertEqual((rows(s)["Ben"], diag_ids(s)["CV3"], s["ready_to_close"]), ("objects", 0, False))

    def test_reasonless_abstain_and_objection_warn_and_still_count(self):
        s = cv([D1, M("Ben", "note", "abstain: #1"), M("Cleo", "note", "objection: #1")])
        self.assertEqual((rows(s)["Ben"], rows(s)["Cleo"]), ("abstain-no-reason", "objects"))
        self.assertEqual(diag_ids(s)["CV3"], 2)
        self.assertIn("gives no reason", diag_text(s, "CV3"))

    def test_each_invalid_stance_is_a_no_op_with_one_named_diagnostic(self):
        cases = [("a forward reference", [D1, M("Ben", "note", "signoff: #9")], "does not exist yet"),
                 ("a reference to a later message", [D1, M("Ben", "note", "signoff: #3"), M("Cleo", "decision", "")], "does not exist yet"),
                 ("a non-decision target", [D1, M("Ben", "note", "hello"), M("Cleo", "note", "signoff: #2")], "not a decision message"),
                 ("an off-roster author", [D1, M("Zed", "note", "signoff: #1")], "Zed is not on the roster")]
        for name, msgs, why in cases:
            s = cv(msgs)
            self.assertEqual(diag_ids(s)["CV3"], 1, (name, s["diag"]))
            self.assertIn(why, diag_text(s, "CV3"), name)
            self.assertEqual(rows(s)["Ben"], "pending", name)

    def test_the_latest_stance_wins(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: x"), M("Ben", "note", "signoff: #1")])
        self.assertEqual(rows(s)["Ben"], "signed")
        s = cv([D1, M("Ben", "note", "signoff: #1"), M("Ben", "note", "objection: #1 | reason: x")])
        self.assertEqual(rows(s)["Ben"], "objects")

    def test_a_decision_message_by_an_off_roster_author_creates_no_decision(self):
        s = cv([M("Zed", "decision", "signoff: #1")])
        self.assertEqual(s["decisions"], [])
        self.assertEqual(diag_ids(s)["CV3"], 2)  # the decision and the stance on a non-decision
        self.assertFalse(s["ready_to_close"])

    def test_a_decision_message_may_refer_to_its_own_number(self):
        self.assertEqual(rows(cv([M("Ada", "decision", "signoff: #1")]))["Ada"], "signed")


class ConvergenceSupersessionAndWithdrawal(unittest.TestCase):
    def test_a_later_decision_supersedes_an_earlier_one_and_only_the_live_one_counts(self):
        s = cv([D1, M("Ben", "decision", "signoff: #2", "supersedes: #1"), M("Ada", "note", "signoff: #2"), M("Cleo", "note", "signoff: #2")])
        self.assertEqual([(d["n"], d["live"], d["gone"]) for d in s["decisions"]], [(1, False, "superseded"), (2, True, None)])
        self.assertTrue(s["ready_to_close"])
        self.assertEqual(diag_ids(s)["CV3"], 0)

    def test_each_invalid_supersession_reference_is_a_no_op(self):
        cases = [("self", [M("Ada", "decision", "supersedes: #1")], "not an earlier message"),
                 ("forward", [D1, M("Ben", "decision", "supersedes: #5")], "not an earlier message"),
                 ("a non-decision", [D1, M("Ben", "note", "hi"), M("Cleo", "decision", "supersedes: #2")], "not a decision message"),
                 ("from a non-decision message", [D1, M("Ben", "note", "supersedes: #1")], "this message is not a decision message")]
        for name, msgs, why in cases:
            s = cv(msgs)
            self.assertEqual(diag_ids(s)["CV3"], 1, (name, s["diag"]))
            self.assertIn(why, diag_text(s, "CV3"), name)
            self.assertTrue(decision(s, 1)["live"], name)

    def test_only_the_invalid_reference_of_a_multi_reference_line_is_refused(self):
        s = cv([D1, M("Ben", "decision", "supersedes: #1, #7")])
        self.assertEqual(diag_ids(s)["CV3"], 1)
        self.assertFalse(decision(s, 1)["live"])

    def test_withdrawing_a_superseder_does_not_revive_the_superseded_decision(self):
        s = cv([D1, M("Ben", "decision", "supersedes: #1"), M("Ben", "note", "withdrawn: #2 | reason: wrong")])
        self.assertEqual([(d["n"], d["live"], d["gone"]) for d in s["decisions"]], [(1, False, "superseded"), (2, False, "withdrawn")])
        self.assertFalse(s["ready_to_close"])  # no live decision

    def test_only_the_decisions_author_can_withdraw_it(self):
        s = cv([D1, M("Ben", "note", "withdrawn: #1 | reason: nope")])
        self.assertTrue(decision(s, 1)["live"])
        self.assertIn("only the decision's author (Ada)", diag_text(s, "CV3"))
        s = cv([D1, M("Ada", "note", "withdrawn: #1 | reason: mine to withdraw")])
        self.assertFalse(decision(s, 1)["live"])
        self.assertEqual(diag_ids(s)["CV3"], 0)
        self.assertEqual(diag_ids(cv([D1, M("Ada", "note", "withdrawn: #9")]))["CV3"], 1)

    def test_events_on_a_not_live_decision_are_recorded_without_a_warning(self):
        s = cv([D1, M("Ada", "note", "withdrawn: #1"), M("Ben", "note", "objection: #1 | reason: late")])
        self.assertEqual(diag_ids(s)["CV3"], 0)
        self.assertFalse(decision(s, 1)["live"])
        s = cv([D1, M("Ada", "note", "withdrawn: #1"), drop("Dana", 1, "dropped", quote=False)])
        self.assertEqual((diag_ids(s)["CV3"], len(s["dispositions"])), (0, 1))


class ConvergenceDispositions(unittest.TestCase):
    """The satisfaction table of design 5.2, cell by cell, and the acceptance rule of 4.8."""

    def state(self, stance, disp_when, outcome):
        pre = [D1] + ([M("Ben", "note", stance)] if stance else [])
        msgs = pre + [drop("Dana", 1, outcome, quote=False)]
        if disp_when == "before":  # posted before the stance
            msgs = [D1, drop("Dana", 1, outcome, quote=False)] + ([M("Ben", "note", stance)] if stance else [])
        return cv(msgs)

    def test_the_satisfaction_table(self):
        table = [  # (stance, outcome, disposition posted, satisfied, label)
            ("signoff: #1", "dropped", "after", True, "signed"), ("signoff: #1", "insisted", "after", True, "signed"),
            ("abstain: #1 | reason: r", "dropped", "after", True, "abstained"), ("abstain: #1 | reason: r", "insisted", "after", True, "abstained"),
            ("abstain: #1", "dropped", "after", True, "human-resolved"), ("abstain: #1", "accepted", "after", True, "human-resolved"),
            ("abstain: #1", "insisted", "after", False, "abstain-no-reason"),
            ("objection: #1 | reason: r", "dropped", "after", True, "human-resolved"), ("objection: #1 | reason: r", "accepted", "after", True, "human-resolved"),
            ("objection: #1 | reason: r", "insisted", "after", False, "objects"),
            (None, "dropped", "after", True, "human-excused"), (None, "accepted", "after", False, "pending"), (None, "insisted", "after", False, "pending"),
            ("objection: #1 | reason: r", "dropped", "before", False, "objects"), ("abstain: #1", "dropped", "before", False, "abstain-no-reason"),
            ("signoff: #1", "dropped", "before", True, "signed"),
        ]
        for stance, outcome, when, ok, label in table:
            s = self.state(stance, when, outcome)
            r = next(r for r in decision(s, 1)["rows"] if r["name"] == "Ben")
            self.assertEqual((r["ok"], r["state"]), (ok, label), (stance, outcome, when))

    def test_a_non_satisfying_disposition_cancels_an_earlier_satisfying_one(self):
        base = [D1, M("Ben", "note", "objection: #1 | reason: r")]
        self.assertEqual(rows(cv(base + [drop("Dana", 1, "dropped"), drop("Dana", 1, "insisted")]))["Ben"], "objects")
        self.assertEqual(rows(cv(base + [drop("Dana", 1, "insisted"), drop("Dana", 1, "dropped")]))["Ben"], "human-resolved")

    def test_a_later_stance_by_the_participant_overrides_the_disposition(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: r"), drop("Dana", 1, "dropped"), M("Ben", "note", "objection: #1 | reason: still")])
        self.assertEqual(rows(s)["Ben"], "objects")

    def test_acceptance_rule(self):
        base = [D1, M("Ben", "note", "objection: #1 | reason: r")]
        ok = [("authored by the human, no quote needed", base + [drop("Dana", 1, "dropped", quote=False)], True),
              ("relayed with a quote", base + [drop("Ada", 1, "dropped", quote=True)], True)]
        bad = [("relayed without a quote", base + [drop("Ada", 1, "dropped", quote=False)], "relayed without a non-empty `quote:`"),
               ("an undeclared human", base + [drop("Mal", 1, "dropped", human="Mal", quote=True)], "Mal is not declared in `humans:`"),
               ("a relay naming an undeclared human", base + [drop("Ada", 1, "dropped", human="Mal", quote=True)], "Mal is not declared in `humans:`")]
        for name, msgs, _ in ok:
            s = cv(msgs)
            self.assertEqual((rows(s)["Ben"], diag_ids(s)["CV3"], len(s["dispositions"])), ("human-resolved", 0, 1), name)
        for name, msgs, why in bad:
            s = cv(msgs)
            self.assertEqual((rows(s)["Ben"], diag_ids(s)["CV3"], len(s["dispositions"])), ("objects", 1, 0), name)
            self.assertIn(why, diag_text(s, "CV3"), name)

    def test_a_quote_that_is_only_quotation_marks_is_empty(self):
        msgs = [D1, M("Ben", "note", "objection: #1 | reason: r"),
                M("Ada", "note", 'disposition: #1 | participant: Ben | outcome: dropped | human: Dana | quote: ""')]
        self.assertEqual(rows(cv(msgs))["Ben"], "objects")

    def test_without_a_humans_header_no_disposition_counts_and_the_header_warns(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: r"), drop("Dana", 1, "dropped", quote=False)], humans=None)
        self.assertEqual(rows(s)["Ben"], "objects")
        self.assertIn("no `humans:` header", diag_text(s, "CV1"))
        self.assertIn("no `humans:` header", diag_text(s, "CV3"))

    def test_invalid_disposition_rows_are_refused_one_diagnostic_each(self):
        base = [D1, M("Ben", "note", "objection: #1 | reason: r")]
        cases = [("a forward decision", drop("Dana", 9, "dropped"), "does not exist yet"), ("a non-decision", drop("Dana", 2, "dropped"), "not a decision message"),
                 ("an off-roster participant", drop("Dana", 1, "dropped", part="Zed"), "Zed is not on the roster"),
                 ("an unknown outcome", drop("Dana", 1, "forgiven"), "not one of dropped|accepted|insisted"),
                 ("accepted for a participant with a reasoned abstain", None, None)]
        for name, ev, why in cases[:4]:
            s = cv(base + [ev])
            self.assertEqual(diag_ids(s)["CV3"], 1, name)
            self.assertIn(why, diag_text(s, "CV3"), name)
            self.assertEqual(len(s["dispositions"]), 0, name)
        s = cv([D1, M("Ben", "note", "abstain: #1 | reason: ok"), drop("Dana", 1, "accepted")])
        self.assertIn("`accepted` needs Ben to have an objection", diag_text(s, "CV3"))
        s = cv([D1, drop("Dana", 1, "accepted")])  # a pending participant: use `dropped`
        self.assertIn("use `dropped`", diag_text(s, "CV3"))

    def test_the_info_line_counts_dispositions_and_the_digest_labels_each_unauthenticated(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: r"), drop("Ada", 1, "dropped"), M("Cleo", "note", "objection: #1 | reason: q"), drop("Dana", 1, "accepted", part="Cleo", quote=False)])
        self.assertIn(("CV3", "INFO", "2 human disposition(s) counted"), cc.convergence_results(s))
        digest = cc.convergence_digest(s, "x.md")
        self.assertEqual(digest.count("UNAUTHENTICATED"), 4)  # two in the decision line, two in the list
        self.assertIn("relayed by Ada in #3", digest)
        self.assertIn("(authored)", digest)
        self.assertEqual([r for r in cc.convergence_results(cv([D1])) if r[1] == "INFO"], [("CV3", "INFO", "0 human disposition(s) counted")])


class ConvergenceTerminal(unittest.TestCase):
    READY = [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")]

    def test_terminal_needs_ready_closeout_and_closed_state(self):
        closing = self.READY + [M("Ada", "closeout", "done")]
        s = cv(closing, closed=True)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True))
        self.assertEqual(cc.terminal_of(s), (True, []))
        s = cv(closing)  # closeout without state: closed
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, False))
        self.assertIn("closeout message without `state: closed`", diag_text(s, "CV4"))
        s = cv(self.READY, closed=True)  # state: closed without a closeout message
        self.assertFalse(s["terminal"])
        self.assertIn("`state: closed` without a closeout message", diag_text(s, "CV4"))
        s = cv(self.READY)
        self.assertEqual((s["ready_to_close"], s["terminal"], diag_ids(s)["CV4"]), (True, False, 0))  # open and unfinished is not a warning

    def test_each_prerequisite_is_fail_closed(self):
        closing = self.READY + [M("Ada", "closeout", "done")]
        for name, kw in (("no roster", dict(roster=None)), ("duplicate names", dict(roster="Ada, ada, Ben")), ("an escalation pending", dict(needs="7")),
                         ("a Status key missing", dict(omit=("lock_ttl_minutes",)))):
            s = cv(closing, closed=True, **kw)
            self.assertEqual((s["ready_to_close"], s["terminal"]), (False, False), name)
            self.assertIn("not ready to close", diag_text(s, "CV4"), name)

    def test_pending_and_open_objections_block_and_are_named(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: x"), M("Ada", "closeout", "")], closed=True)
        self.assertFalse(s["terminal"])
        self.assertIn("Ben objects", diag_text(s, "CV4"))
        self.assertIn("Cleo pending", diag_text(s, "CV4"))
        self.assertEqual(cc.terminal_of(s)[0], False)

    def test_no_live_decision_is_not_ready(self):
        s = cv([M("Ada", "note", "hello"), M("Ada", "closeout", "")], closed=True)
        self.assertIn("no live decision", diag_text(s, "CV4"))

    def test_every_live_decision_must_be_ready(self):
        two = [D1, M("Ada", "decision", "signoff: #2"), M("Ben", "note", "signoff: #1", "signoff: #2"), M("Cleo", "note", "signoff: #1")]
        self.assertFalse(cv(two)["ready_to_close"])
        self.assertTrue(cv(two + [M("Cleo", "note", "signoff: #2")])["ready_to_close"])

    def test_message_cap(self):
        s = cv([D1, M("Ben", "note", "x")], cap=2)
        self.assertIn("reached message_cap 2", diag_text(s, "CV5"))
        self.assertEqual(diag_ids(cv([D1, M("Ben", "note", "x")], cap=5))["CV5"], 0)
        for bad in ("0", "forty", "-3", "2.5"):
            self.assertIn("is not a positive integer", diag_text(cv([D1], cap=bad), "CV1"), bad)

    def test_unknown_kinds_warn_and_missing_kinds_do_not(self):
        s = cv([M("Ada", "reply", "signoff: #1"), M("Ben", None, "hello")])
        self.assertEqual(diag_ids(s)["CV2"], 1)
        self.assertIn("'reply'", diag_text(s, "CV2"))


class ConvergenceParsing(unittest.TestCase):
    def test_a_value_on_the_next_line_is_accepted_and_a_blank_line_stops_it(self):
        s = cv([D1, M("Ben", "note", "abstain: #1", "reason: not my area")])
        self.assertEqual((rows(s)["Ben"], diag_ids(s)["CV3"]), ("abstained", 0))
        s = cv([D1, M("Ben", "note", "abstain: #1", "", "reason: not my area")])
        self.assertEqual(rows(s)["Ben"], "abstain-no-reason")
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: r"),
                M("Ada", "note", "disposition: #1 | participant: Ben | outcome: dropped | human: Dana", 'quote: "Dana said drop it"')])
        self.assertEqual(rows(s)["Ben"], "human-resolved")

    def test_a_reason_may_contain_a_pipe(self):
        s = cv([D1, M("Ben", "note", "objection: #1 | reason: a | b is wrong")])
        self.assertEqual((rows(s)["Ben"], diag_ids(s)["CV3"]), ("objects", 0))

    def test_typed_lines_in_code_fences_and_indented_lines_are_ignored(self):
        s = cv([D1, M("Ben", "note", "```", "signoff: #1", "```", "  signoff: #1")])
        self.assertEqual(rows(s)["Ben"], "pending")
        self.assertEqual(diag_ids(s)["CV3"], 0)

    def test_roster_and_humans_are_read_only_from_the_header_region(self):
        t = channel("convergence", [D1, M("Ben", "note", "participants: Ada, Ben, Cleo")], roster=None)
        self.assertIn("no `participants:` roster", diag_text(cc.convergence_derive(t), "CV1"))
        late = channel("convergence", [D1], roster=None, header_extra="\n## What this file is\nparticipants: Ada, Ben")
        self.assertIn("no `participants:` roster", diag_text(cc.convergence_derive(late), "CV1"))

    def test_names_match_case_insensitively(self):
        s = cv([M("ada", "decision", "signoff: #1"), M("BEN", "note", "signoff: #1")], roster="Ada, Ben")
        self.assertEqual(rows(s), {"Ada": "signed", "Ben": "signed"})


class WorkflowCreate(unittest.TestCase):
    def test_an_owner_creates_a_step_at_any_status_and_a_non_owner_only_pending(self):
        for status, conf in (("pending", ""), ("claimed", ""), ("blocked", ""), ("done", " | confirmed: own")):
            s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: %s%s" % (status, conf))])
            self.assertEqual((s["steps"]["S1"]["status"], diag_ids(s)["WF4"], diag_ids(s)["WF3"]), (status, 0, 0), status)
        s = wf([M("Ada", "plan", "step: S1 | owner: Ben | depends_on: - | status: pending")])
        self.assertEqual((s["steps"]["S1"]["owner"], diag_ids(s)["WF4"]), ("Ben", 0))
        s = wf([M("Ada", "plan", "step: S1 | owner: Ben | depends_on: - | status: claimed")])
        self.assertNotIn("S1", s["steps"])  # an invalid CREATE reserves nothing
        self.assertIn("must be `pending`", diag_text(s, "WF4"))

    def test_a_step_is_created_only_in_a_plan_message(self):
        for kind in ("done", "note", "claim", "handoff", "closeout", "reply", None):
            s = wf([M("Ada", kind, "step: S1 | owner: Ada | depends_on: - | status: pending")])
            self.assertNotIn("S1", s["steps"], kind)  # an invalid CREATE reserves nothing
            self.assertIn("created in a `kind: plan` message", diag_text(s, "WF4"), kind)
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending"), M("Ada", "done", "step: S1 | owner: Ada | depends_on: - | status: claimed")])
        self.assertEqual((s["steps"]["S1"]["status"], diag_ids(s)["WF4"]), ("claimed", 0))  # a later update of an existing step is not a creation

    def test_validity_failures_are_no_ops_with_one_diagnostic(self):
        cases = [("no owner", "step: S1 | status: pending"), ("off-roster owner", "step: S1 | owner: Zed | status: pending"),
                 ("bad status", "step: S1 | owner: Ada | status: finished"), ("done without confirmed", "step: S1 | owner: Ada | status: done"),
                 ("bad confirmed", "step: S1 | owner: Ada | status: done | confirmed: me"), ("bad id", "step: 1S | owner: Ada | status: pending"),
                 ("bad depends_on", "step: S1 | owner: Ada | depends_on: S2; S3 | status: pending"), ("repeated key", "step: S1 | owner: Ada | owner: Ben | status: pending")]
        for name, line in cases:
            s = wf([M("Ada", "plan", line)])
            self.assertEqual((diag_ids(s)["WF3"], len(s["steps"])), (1, 0), (name, s["diag"]))

    def test_depends_on_forms_and_set_comparison(self):
        for raw in ("-", "none", "None", ""):
            s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: %s | status: pending" % raw)])
            self.assertEqual(s["steps"]["S1"]["deps"], frozenset(), raw)
        s = wf([M("Ada", "plan", "step: S2 | owner: Ada | status: pending", "step: S1 | owner: Ada | depends_on: S2, S2 | status: pending"),
                M("Ada", "note", "step: S1 | owner: Ada | depends_on: S2 | status: claimed")])
        self.assertEqual((s["steps"]["S1"]["status"], s["steps"]["S1"]["revision"], diag_ids(s)["WF4"]), ("claimed", 2, 1))  # same set: an OWNER-UPDATE (WF4 here is the ordering advisory)
        self.assertIn("enters `claimed` before its dependencies are ready (S2)", diag_text(s, "WF4"))


class WorkflowClasses(unittest.TestCase):
    BASE = [M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending")]

    def line(self, owner="Ada", deps="-", status="done", conf=" | confirmed: own", how=""):
        return "step: S1 | owner: %s | depends_on: %s | status: %s%s%s" % (owner, deps, status, conf, how)

    def test_handoff_rows(self):
        ok = wf(self.BASE + [M("Ada", "handoff", self.line("Ben", status="pending", conf=""))])
        self.assertEqual((ok["steps"]["S1"]["owner"], diag_ids(ok)["WF4"]), ("Ben", 0))
        cases = [("wrong kind", M("Ada", "note", self.line("Ben", status="pending", conf="")), "must be in a `kind: handoff` message"),
                 ("not the owner", M("Cleo", "handoff", self.line("Ben", status="pending", conf="")), "only the current owner (Ada)"),
                 ("changes the status", M("Ada", "handoff", self.line("Ben", status="claimed", conf="")), "changes only the owner"),
                 ("changes the dependencies", M("Ada", "handoff", self.line("Ben", deps="S2", status="pending", conf="")), "changes only the owner")]
        for name, m, why in cases:
            s = wf(self.BASE + [m])
            self.assertEqual((s["steps"]["S1"]["owner"], diag_ids(s)["WF4"]), ("Ada", 1), name)
            self.assertIn(why, diag_text(s, "WF4"), name)

    def test_plan_update_rows(self):
        for author in ("Ada", "Cleo"):  # the owner, and the coordinator
            s = wf(self.BASE + [M(author, "plan", self.line(deps="S2", status="pending", conf=""))], coordinator="Cleo")
            self.assertEqual(s["steps"]["S1"]["deps"], frozenset({"S2"}), author)
        cases = [("another participant", M("Ben", "plan", self.line(deps="S2", status="pending", conf="")), "only the owner or the coordinator"),
                 ("wrong kind", M("Ada", "note", self.line(deps="S2", status="pending", conf="")), "must be in a `kind: plan` message"),
                 ("with a status change", M("Ada", "plan", self.line(deps="S2", status="claimed", conf="")), "must not change the status")]
        for name, m, why in cases:
            s = wf(self.BASE + [m], coordinator="Cleo")
            self.assertEqual(s["steps"]["S1"]["deps"], frozenset(), name)
            self.assertIn(why, diag_text(s, "WF4"), name)
        s = wf(self.BASE + [M("Dee", "plan", self.line(deps="S2", status="pending", conf=""))], roster="Ada, Ben, Dee", coordinator="Dee")
        self.assertEqual(s["steps"]["S1"]["deps"], frozenset({"S2"}))
        s = wf([M("Zed", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending"), M("Zed", "plan", self.line(deps="S2", status="pending", conf=""))], coordinator=None)
        self.assertEqual(s["steps"]["S1"]["deps"], frozenset())  # an off-roster coordinator never gains authority
        self.assertIn("coordinator", diag_text(s, "WF1"))

    def test_owner_update_accepts_anything_from_the_owner(self):
        for status, conf in (("claimed", ""), ("blocked", ""), ("done", " | confirmed: taken-on-word"), ("pending", "")):
            s = wf(self.BASE + [M("Ada", "note", self.line(status=status, conf=conf))])
            self.assertEqual((s["steps"]["S1"]["status"], diag_ids(s)["WF4"]), (status, 0), status)

    def test_peer_restate_rows(self):
        done = self.BASE + [M("Ada", "done", self.line())]
        s = wf(done + [M("Ben", "verify", self.line(conf=" | confirmed: peer(Ben)", how=" | how: re-ran it"))])
        st = s["steps"]["S1"]
        self.assertEqual((st["peer"], st["ready"], st["peer_by"], diag_ids(s)["WF4"], diag_ids(s)["WF5"]), (True, True, "Ben", 0, 0))
        s = wf(done + [M("Ben", "verify", self.line(conf=" | confirmed: peer(Ben)"))])
        self.assertEqual((s["steps"]["S1"]["peer"], diag_ids(s)["WF5"]), (True, 1))  # credited, but `how:` is missing
        cases = [("naming someone else", self.line(conf=" | confirmed: peer(Cleo)", how=" | how: x"), "must be `peer(Ben)`"),
                 ("own", self.line(conf=" | confirmed: own"), "must be `peer(Ben)`"),
                 ("taken on word", self.line(conf=" | confirmed: taken-on-word"), "must be `peer(Ben)`"),
                 ("not marking done", self.line(status="claimed", conf=" | confirmed: peer(Ben)"), "may only restate a `done` step")]
        for name, line, why in cases:
            s = wf(done + [M("Ben", "verify", line)])
            self.assertEqual((s["steps"]["S1"]["peer"], diag_ids(s)["WF4"], diag_ids(s)["WF5"]), (False, 1, 0), name)
            self.assertIn(why, diag_text(s, "WF4"), name)
        s = wf(self.BASE + [M("Ben", "verify", self.line(conf=" | confirmed: peer(Ben)", how=" | how: x"))])  # the step is not done yet
        self.assertIn("may only restate a `done` step", diag_text(s, "WF4"))
        s = wf(done + [M("Zed", "verify", self.line(conf=" | confirmed: peer(Zed)", how=" | how: x"))])
        self.assertIn("Zed is not on the roster", diag_text(s, "WF4"))

    def test_a_peer_cannot_change_the_owner_the_status_or_the_dependencies_through_a_restatement(self):
        done = self.BASE + [M("Ada", "done", self.line())]
        for line in (self.line("Ben", conf=" | confirmed: peer(Ben)", how=" | how: x"), self.line(deps="S2", conf=" | confirmed: peer(Ben)", how=" | how: x")):
            s = wf(done + [M("Ben", "verify", line)])
            st = s["steps"]["S1"]
            self.assertEqual((st["owner"], st["deps"], st["peer"], diag_ids(s)["WF4"]), ("Ada", frozenset(), False, 1))

    def test_the_owner_side_peer_claim_is_applied_but_never_credited(self):
        done = self.BASE + [M("Ada", "done", self.line())]
        for kind, owner in (("done", "Ada"), ("handoff", "Ben")):
            s = wf(done + [M("Ada", kind, self.line(owner, conf=" | confirmed: peer(Cleo)", how=" | how: x"))])
            st = s["steps"]["S1"]
            self.assertEqual((st["owner"], st["status"], st["peer"], st["ready"], diag_ids(s)["WF5"], diag_ids(s)["WF4"]), (owner, "done", False, False, 1, 0), kind)
            self.assertIn("is not credited", diag_text(s, "WF5"))

    def test_ownership_chain_never_lets_a_previous_owner_confirm(self):
        roster = "Ada, Ben, Cleo, Dee"
        chain = self.BASE + [M("Ada", "done", self.line()), M("Ada", "handoff", self.line("Ben")), M("Ben", "handoff", self.line("Ada")), M("Ada", "handoff", self.line("Cleo"))]
        s = wf(chain, roster=roster)
        self.assertEqual(s["steps"]["S1"]["owner"], "Cleo")
        self.assertEqual(sorted(s["steps"]["S1"]["owners_seen"]), ["ada", "ben", "cleo"])
        for who in ("Ada", "Ben", "Cleo"):
            if who == "Cleo":
                continue  # the current owner's own line is an owner update
            t = wf(chain + [M(who, "verify", self.line("Cleo", conf=" | confirmed: peer(%s)" % who, how=" | how: x"))], roster=roster)
            self.assertFalse(t["steps"]["S1"]["peer"], who)
            self.assertIn("has owned this step", diag_text(t, "WF4"), who)
        t = wf(chain + [M("Dee", "verify", self.line("Cleo", conf=" | confirmed: peer(Dee)", how=" | how: x"))], roster=roster)
        self.assertTrue(t["steps"]["S1"]["peer"])

    def test_any_later_owner_line_removes_an_earlier_peer_confirmation_for_good(self):
        confirmed = self.BASE + [M("Ada", "done", self.line()), M("Ben", "verify", self.line(conf=" | confirmed: peer(Ben)", how=" | how: x"))]
        self.assertTrue(wf(confirmed)["steps"]["S1"]["ready"])
        s = wf(confirmed + [M("Ada", "note", self.line())])
        self.assertEqual((s["steps"]["S1"]["peer"], s["steps"]["S1"]["ready"]), (False, False))
        s = wf(confirmed + [M("Ada", "note", self.line()), M("Ada", "note", self.line(conf=" | confirmed: peer(Ben)", how=" | how: x"))])
        self.assertFalse(s["steps"]["S1"]["ready"])  # the owner re-posting the peer claim cannot revive it

    def test_ordering_advisory_is_applied_and_warned_once_per_entry(self):
        msgs = [M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending", "step: S2 | owner: Ada | depends_on: S1 | status: claimed"),
                M("Ada", "note", "step: S2 | owner: Ada | depends_on: S1 | status: claimed"),
                M("Ada", "note", "step: S2 | owner: Ada | depends_on: S1 | status: done | confirmed: own")]
        s = wf(msgs)
        self.assertEqual(s["steps"]["S2"]["status"], "done")  # applied
        self.assertEqual(diag_ids(s)["WF4"], 2)  # entering claimed, entering done; the repost of claimed is not an entry
        s = wf(msgs[:1] + [M("Ada", "note", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: own"), M("Ben", "verify", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: peer(Ben) | how: x")])
        self.assertEqual(diag_ids(s)["WF4"], 1)  # only the S2-claimed-before-S1-ready entry in message 1

    def test_same_message_forward_reference_cycle_and_unknown_dependency(self):
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: S2 | status: pending", "step: S2 | owner: Ada | depends_on: S1 | status: pending")])
        self.assertEqual((diag_ids(s)["WF6"], diag_ids(s)["WF4"]), (1, 0))
        self.assertIn("dependency cycle among S1, S2", diag_text(s, "WF6"))
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: S9 | status: pending")])
        self.assertIn("S9, which no step line creates", diag_text(s, "WF6"))
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | depends_on: S1 | status: pending")])
        self.assertIn("dependency cycle among S1", diag_text(s, "WF6"))
        s = wf([M("Ada", "plan", "step: S2 | owner: Ada | depends_on: S1 | status: done | confirmed: own")])  # created done with an unknown dependency
        self.assertEqual((s["steps"]["S2"]["status"], diag_ids(s)["WF4"], diag_ids(s)["WF6"]), ("done", 1, 1))


class WorkflowWaiversAndTerminal(unittest.TestCase):
    DONE = [M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending"), M("Ada", "done", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: own")]

    def waive(self, who="Dana", outcome="waived", human="Dana", quote=False, step="S1"):
        q = ' | quote: "the human said so"' if quote else ""
        return M(who, "note", "disposition: %s | outcome: %s | human: %s%s" % (step, outcome, human, q))

    def test_waiver_forms_and_refusals(self):
        for name, d in (("authored", self.waive()), ("relayed with a quote", self.waive("Ada", quote=True))):
            s = wf(self.DONE + [d])
            self.assertEqual((s["steps"]["S1"]["waived"], s["steps"]["S1"]["ready"], diag_ids(s)["WF5"]), (True, True, 0), name)
        refusals = [("no quote", self.waive("Ada"), "relayed without a non-empty `quote:`"), ("undeclared human", self.waive("Mal", human="Mal"), "Mal is not declared"),
                    ("unknown step", self.waive(step="S9"), "unknown step S9"), ("bad outcome", self.waive(outcome="excused"), "not waived|required")]
        for name, d, why in refusals:
            s = wf(self.DONE + [d])
            self.assertEqual((s["steps"]["S1"]["waived"], diag_ids(s)["WF5"]), (False, 1), name)
            self.assertIn(why, diag_text(s, "WF5"), name)
        s = wf(self.DONE + [self.waive()], humans=None)
        self.assertFalse(s["steps"]["S1"]["waived"])
        self.assertIn("no `humans:` header", diag_text(s, "WF1"))

    def test_a_waiver_counts_only_after_the_latest_revision_line_and_required_cancels_it(self):
        s = wf(self.DONE + [self.waive(), M("Ada", "note", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: own")])
        self.assertFalse(s["steps"]["S1"]["ready"])
        self.assertIn("a waiver by Dana predates the latest revision", cc.workflow_digest(s))
        s = wf(self.DONE + [self.waive(), self.waive(outcome="required")])
        self.assertFalse(s["steps"]["S1"]["ready"])
        s = wf(self.DONE + [self.waive(outcome="required"), self.waive()])
        self.assertTrue(s["steps"]["S1"]["ready"])

    def test_a_waiver_never_turns_a_step_that_is_not_done_into_a_ready_one(self):
        s = wf(self.DONE[:1] + [self.waive()])
        self.assertFalse(s["steps"]["S1"]["ready"])

    TERMINAL = DONE + [M("Cleo", "closeout", "all done")]

    def test_terminal_conditions(self):
        s = wf(self.TERMINAL + [], closed=True)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (False, False))  # S1 is `own`-confirmed only
        peered = self.DONE + [M("Ben", "verify", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: peer(Ben) | how: x")]
        s = wf(peered + [M("Cleo", "closeout", "")], closed=True)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True))
        self.assertEqual(cc.terminal_of(s), (True, []))
        s = wf(peered + [M("Ada", "closeout", "")], closed=True)  # not by the coordinator
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, False))
        self.assertIn("no closeout is authored by the coordinator (Cleo)", diag_text(s, "WF7"))
        s = wf(peered + [M("Cleo", "closeout", "")])  # state not closed
        self.assertFalse(s["terminal"])
        self.assertIn("closeout message without `state: closed`", diag_text(s, "WF7"))
        s = wf(peered, closed=True)
        self.assertIn("`state: closed` without a closeout message", diag_text(s, "WF7"))

    def test_each_prerequisite_is_fail_closed(self):
        peered = self.DONE + [M("Ben", "verify", "step: S1 | owner: Ada | depends_on: - | status: done | confirmed: peer(Ben) | how: x"), M("Cleo", "closeout", "")]
        for name, kw in (("escalation pending", dict(needs="3")), ("status key missing", dict(omit=("last_message",))), ("no roster", dict(roster=None)),
                         ("coordinator off the roster", dict(coordinator="Zed"))):
            s = wf(peered, closed=True, **kw)
            self.assertEqual((s["ready_to_close"], s["terminal"]), (False, False), name)
        unknown = [M("Ada", "plan", "step: S1 | owner: Ada | depends_on: S9 | status: pending")]
        self.assertFalse(wf(unknown)["ready_to_close"])

    def test_the_resolved_coordinator_defaults_to_the_author_of_message_1_and_must_be_on_the_roster(self):
        s = wf([M("Ben", "plan", "step: S1 | owner: Ben | status: pending")], coordinator=None)
        self.assertEqual((s["coordinator"], s["coordinator_defaulted"]), ("Ben", True))
        self.assertIn("Coordinator: Ben (defaulted", cc.workflow_digest(s))
        s = wf([M("Zed", "plan", "step: S1 | owner: Ben | status: pending")], coordinator=None)
        self.assertIn("coordinator 'Zed' is not on the roster", diag_text(s, "WF1"))
        self.assertFalse(s["ready_to_close"])

    def test_every_step_must_be_ready_and_all_dependencies_done(self):
        two = [M("Ada", "plan", "step: S1 | owner: Ada | status: pending", "step: S2 | owner: Ben | depends_on: S1 | status: pending"),
               M("Ada", "done", "step: S1 | owner: Ada | status: done | confirmed: own"), M("Ben", "verify", "step: S1 | owner: Ada | status: done | confirmed: peer(Ben) | how: x"),
               M("Ben", "done", "step: S2 | owner: Ben | depends_on: S1 | status: done | confirmed: own"), M("Ada", "verify", "step: S2 | owner: Ben | depends_on: S1 | status: done | confirmed: peer(Ada) | how: y")]
        self.assertTrue(wf(two)["ready_to_close"])
        self.assertFalse(wf(two[:4])["ready_to_close"])

    def test_digest_lists_what_is_ready_to_claim_and_awaiting_confirmation(self):
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | status: pending", "step: S2 | owner: Ben | depends_on: S1 | status: pending", "step: S3 | owner: Cleo | status: pending"),
                M("Ada", "done", "step: S1 | owner: Ada | status: done | confirmed: own"), M("Ben", "verify", "step: S1 | owner: Ada | status: done | confirmed: peer(Ben) | how: x"),
                M("Cleo", "done", "step: S3 | owner: Cleo | status: done | confirmed: own")])
        d = cc.workflow_digest(s, "w.md")
        self.assertIn("Ready to claim: S2", d)
        self.assertIn("Awaiting confirmation: S3", d)
        self.assertIn("S1 done | owner Ada | deps - | peer-confirmed by Ben (asserted)", d)
        self.assertIn("S3 done | owner Cleo | deps - | UNCONFIRMED", d)
        self.assertIn("Steps: 3 | pending 1 | claimed 0 | done 2 | blocked 0", d)
        self.assertIn("RECORDED ASSERTION", d)

    def test_the_info_line_counts_counted_dispositions(self):
        s = wf(self.DONE + [self.waive(), self.waive("Ada", quote=True)])
        self.assertIn(("WF5", "INFO", "2 human disposition(s) counted"), cc.workflow_results(s))
        self.assertEqual(cc.workflow_digest(s).count("UNAUTHENTICATED"), 3)  # the waived step line and the two list lines

    def test_message_cap_and_unknown_kinds(self):
        self.assertIn("reached message_cap 1", diag_text(wf(self.DONE[:1], cap=1), "WF8"))
        self.assertIn("'gossip'", diag_text(wf([M("Ada", "gossip", "x")]), "WF2"))
        self.assertEqual(diag_ids(wf([M("Ada", None, "x")]))["WF2"], 0)

    def test_workflow_lines_in_fences_and_continuation_values(self):
        s = wf([M("Ada", "plan", "```", "step: S1 | owner: Ada | status: pending", "```")])
        self.assertEqual(s["steps"], {})
        s = wf(self.DONE + [M("Ben", "verify", "step: S1 | owner: Ada | status: done | confirmed: peer(Ben)", "how: re-ran the tests")])
        self.assertEqual((s["steps"]["S1"]["peer"], diag_ids(s)["WF5"]), (True, 0))


class Malformed(unittest.TestCase):
    """A10: a column-0 line that begins with a typed verb and fails to parse always warns (never silence)."""

    CV_VALID = {"signoff": "signoff: #1", "abstain": "abstain: #1 | reason: x", "objection": "objection: #1 | reason: x", "supersedes": "supersedes: #1",
                "withdrawn": "withdrawn: #1 | reason: x", "disposition": "disposition: #1 | participant: Ben | outcome: dropped | human: Dana | quote: \"q\""}
    WF_VALID = {"step": "step: S1 | owner: Ada | depends_on: - | status: pending", "disposition": "disposition: S1 | outcome: waived | human: Dana | quote: \"q\""}

    def mutations(self, line):
        verb, rest = line.split(":", 1)
        out = {"no colon": verb + rest, "verb only": verb + ":", "space before verb": " " + line}
        if "#1" in rest:
            out["no hash"] = line.replace("#1", "1")
            out["no target"] = verb + ":" + rest.replace("#1", "", 1)
        if "participant:" in line:
            out["no participant"] = line.replace("participant: Ben | ", "")
            out["no outcome"] = line.replace("outcome: dropped | ", "")
        if "owner:" in line:
            out["no owner"] = line.replace("owner: Ada | ", "")
            out["bad status"] = line.replace("pending", "waiting")
        if line.startswith("disposition: S1"):
            out["no outcome"] = line.replace("outcome: waived | ", "")
            out["no human"] = line.replace("| human: Dana ", "")
        out["repeated"] = line + " | " + line.split(" | ")[-1] if " | " in line else None
        return {k: v for k, v in out.items() if v}

    def check(self, derive, mk, valid):
        def syn(s):  # the polling-gap diagnostics (CV6/WF9) are a different class: they say who owes something, not that a line is malformed
            return [d for d in s["diag"] if d[0] not in ("CV6", "WF9")]
        for verb, line in valid.items():
            self.assertEqual(syn(derive(mk(line))), [], line)  # the valid form is silent
            for name, mutated in self.mutations(line).items():
                if mutated.startswith(" "):
                    continue  # an indented line is not a column-0 typed line: ignored by design (the grammar is column 0)
                self.assertTrue(syn(derive(mk(mutated))), (verb, name, mutated))

    def test_convergence_mutated_lines_never_pass_in_silence(self):
        self.check(cc.convergence_derive, lambda ln: channel("convergence", [D1, M("Ada", "decision", ln)]), self.CV_VALID)

    def test_workflow_mutated_lines_never_pass_in_silence(self):
        base = M("Ada", "plan", "step: S1 | owner: Ada | depends_on: - | status: pending")
        self.check(cc.workflow_derive, lambda ln: channel("workflow", [base, M("Ada", "plan", ln)], coordinator="Cleo"), self.WF_VALID)

    def test_the_diagnostic_shows_the_expected_form(self):
        s = cv([D1, M("Ben", "note", "signoff 1")])
        self.assertIn("expected `signoff: #<decision message number>`", diag_text(s, "CV3"))
        s = wf([M("Ada", "plan", "step: S1 owner Ada")])
        self.assertIn("expected `step: <id> | owner: <Name>", diag_text(s, "WF3"))


class Examples(unittest.TestCase):
    """A6: the synthetic example channels and the templates: each valid one yields no WARN and a terminal state; each single-defect variant yields exactly
    the expected result ids and no others. (Every variant's expected set below was reasoned from the grammar, then confirmed by the run.)"""
    DIR = os.path.join(HERE, "examples", "synthetic")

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

    def test_valid_examples_are_clean_and_terminal(self):
        for name, derive in (("convergence-ready-and-closed.md", cc.convergence_derive), ("convergence-human-resolved.md", cc.convergence_derive),
                             ("workflow-waived-and-closed.md", cc.workflow_derive), ("workflow-handoff-and-peer-confirmation.md", cc.workflow_derive)):
            t = self.text(name)
            self.assertEqual(self.warns(t), set(), name)
            s = derive(t)
            self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True), name)

    def test_the_long_examples_are_clean_and_terminal(self):
        for name, derive in (("convergence-two-decisions-superseded.md", cc.convergence_derive), ("review-contested-finding.md", cc.review_derive),
                             ("workflow-credential-rotation.md", cc.workflow_derive)):
            t = self.text(name)
            self.assertEqual(self.warns(t), set(), name)
            self.assertTrue(derive(t)["terminal"], name)
        t = self.text("research-failed-exports.md")
        self.assertEqual(self.warns(t), set())
        met, why = cc.research_terminal(cc.research_derive(t, now=cc.datetime.datetime(2026, 11, 2)))
        self.assertTrue(met, why)

    def test_a_planted_defect_in_each_long_example_is_caught(self):
        cases = [
            ("convergence-two-decisions-superseded.md", "signoff: #15\n\n### Message 18", "\n### Message 18", {"CV4"}),
            ("research-failed-exports.md", "cites: F1, F2, F4, F5", "cites: F1, F2, F4, F5, F6", {"R5"}),
            ("research-failed-exports.md", "verify F4: confirmed | how: read `config/export.yaml` myself and found the same value under `read_timeout_seconds`\n", "", {"R5"}),
            ("review-contested-finding.md", "verdict: PASS-AFTER-FIXES | criteria_met: C1,C2,C3,C4 | note: every blocking finding (F1, F2, F3) is fixed and was verified by the reviewer who raised it; F5 is fixed and verified; this verdict replaces Cleo's in #9\n", "", {"RV7", "RV8"}),
            ("workflow-credential-rotation.md", "confirmed: peer(Cleo) | how: sent my own test request", "confirmed: peer(Ben) | how: sent my own test request", {"WF4", "WF7"}),
        ]
        for name, old, new, want in cases:
            self.assertEqual(self.warns(self.edit(name, old, new)), want, (name, old))

    def test_the_examples_use_only_neutral_names(self):
        neutral = {"Ada", "Ben", "Cleo", "Dana"}
        for name in os.listdir(self.DIR):
            t = self.text(name)
            used = set(re.findall(r"(?m)^### Message \d+ — (.+?) — ", t))
            for line in re.findall(r"(?m)^(?:participants|humans|coordinator):\s*(.+)$", t):
                used |= {x.strip() for x in line.split(",")}
            used |= {re.sub(r" \(archived.*$", "", x.strip()) for x in re.findall(r"(?m)^## Updates from (.+)$", t)}
            self.assertLessEqual(used, neutral, name)
            self.assertNotRegex(t, r"[A-Za-z]:\\", name)

    def test_single_defect_variants(self):
        cv1, cv2 = "convergence-ready-and-closed.md", "convergence-human-resolved.md"
        wf1, wf2 = "workflow-waived-and-closed.md", "workflow-handoff-and-peer-confirmation.md"
        cases = [
            (cv1, "kind: signoff\nNo new messages since #1", "kind: reply\nNo new messages since #1", {"CV2"}),
            (cv1, "abstain: #1 | reason: the upload path is not something I work on", "abstain: #1", {"CV3", "CV4"}),
            (cv1, "### Message 2 — Ben —", "### Message 2 — Zed —", {"CV3", "CV4"}),
            (cv1, "signoff: #1\n\n### Message 3", "\n### Message 3", {"CV4"}),
            (cv1, "state: closed", "state: open", {"CV4"}),
            (cv2, "humans: Dana\n", "", {"CV1", "CV3", "CV4"}),
            (cv2, ' | quote: "The backup window moves next week anyway. Drop Ben\'s objection and go with 02:00."', "", {"CV3", "CV4"}),
            (cv2, "outcome: dropped", "outcome: insisted", {"CV4"}),
            (wf1, "humans: Dana\n", "", {"WF1", "WF5", "WF7"}),
            (wf1, "confirmed: peer(Cleo)", "confirmed: peer(Ben)", {"WF4", "WF7"}),
            (wf1, ' | quote: "I looked at the console myself. The old token is gone. No further check needed."', "", {"WF5", "WF7"}),
            (wf1, "### Message 8 — Ada —", "### Message 8 — Ben —", {"WF7"}),
            (wf2, "### Message 5 — Cleo —", "### Message 5 — Ada —", {"WF4", "WF7"}),
            (wf2, "state: closed", "state: open", {"WF7"}),
        ]
        for name, old, new, want in cases:
            self.assertEqual(self.warns(self.edit(name, old, new)), want, (name, old, new))

    def instantiate(self, name, pairs):
        with open(os.path.join(HERE, os.pardir, "templates", name), encoding="utf-8") as fh:
            t = fh.read()
        for a, b in pairs:
            self.assertIn(a, t, (name, a))
            t = t.replace(a, b)
        return t

    def test_instantiated_templates_validate_cleanly(self):
        common = [("<Name, Name, Name>", "Ada, Ben, Cleo"), ("humans: <Name>", "humans: Dana"), ("### Message 1 — <Name> — <timestamp>", "### Message 1 — Ada — 2026-11-01T10:00"),
                  ("polling: yes | no | untested", "polling: yes")]
        for name, flavor, extra in (("convergence.md", "convergence", []),
                                    ("workflow.md", "workflow", [("coordinator: <Name>", "coordinator: Ada"), ("owner: <Name>", "owner: Ada")])):
            t = self.instantiate(name, common + extra)
            res = cc.static_checks(t, now=cc.datetime.datetime(2026, 11, 2))
            self.assertFalse([r for r in res if r[1] == "FAIL"], (name, res))
            flav = [(c, s) for c, s, _ in res if c[:2] in ("CV", "WF", "FL")]
            self.assertTrue(flav, name)
            self.assertEqual({s for _, s in flav}, {"PASS", "INFO"}, (name, res))
            self.assertEqual(cc.flavor_name(t), flavor)

    def test_templates_describe_the_hardened_drop_claim(self):
        for name in ("convergence.md", "workflow.md"):
            with open(os.path.join(HERE, os.pardir, "templates", name), encoding="utf-8") as fh:
                self.assertIn("your own lock claim, that commit changed only this channel file", fh.read())


class ReviewRegressions(unittest.TestCase):
    """Findings of the second-model build review (design section 9): each was a real defect in the first build."""

    PEERED = [M("Ada", "plan", "step: S1 | owner: Ada | status: pending"), M("Ada", "done", "step: S1 | owner: Ada | status: done | confirmed: own"),
              M("Ben", "verify", "step: S1 | owner: Ada | status: done | confirmed: peer(Ben) | how: x"), M("Ada", "closeout", "")]

    def test_a_declared_but_empty_coordinator_is_never_defaulted(self):
        kw = dict(roster="Ada, Ben", closed=True)
        self.assertTrue(wf(self.PEERED, coordinator=None, **kw)["terminal"])  # absent: defaults to the author of message 1
        s = wf(self.PEERED, coordinator="", **kw)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (False, False))
        self.assertIn("`coordinator:` is declared but empty", diag_text(s, "WF1"))
        self.assertFalse(s["coordinator_defaulted"])

    def test_a_declared_but_empty_message_cap_is_invalid_not_omitted(self):
        self.assertIn("is not a positive integer", diag_text(cv([D1], cap=""), "CV1"))
        self.assertIn("is not a positive integer", diag_text(wf(self.PEERED, cap=""), "WF1"))
        self.assertIn("is not a positive integer", diag_text(cv([D1], cap="1" * 10), "CV1"))

    def test_a_target_must_be_exactly_a_message_reference(self):
        base = [D1, M("Ben", "decision", "signoff: #2")]
        for line in ("signoff: #1 trailing", "signoff: #1 #2", "abstain: x #1 | reason: r", "objection: #1x | reason: r", "withdrawn: #1 and #999 | reason: x"):
            s = cv(base[:1] + [M("Ada" if line.startswith("withdrawn") else "Ben", "note", line)])
            self.assertEqual(diag_ids(s)["CV3"], 1, line)
            self.assertIn("malformed", diag_text(s, "CV3"), line)
            self.assertTrue(decision(s, 1)["live"], line)
            self.assertEqual(rows(s)["Ben"], "pending", line)
        for line in ("supersedes: garbage #1", "supersedes: #1 #2", "supersedes: #1,", "supersedes: #1; #2"):
            s = cv([D1, M("Ben", "decision", line)])
            self.assertEqual(diag_ids(s)["CV3"], 1, line)
            self.assertTrue(decision(s, 1)["live"], line)
        s = cv([D1, M("Ben", "decision", "supersedes: #1 , #1")])
        self.assertFalse(decision(s, 1)["live"])

    def test_the_cap_warns_until_the_channel_is_state_closed(self):
        msgs = [D1, M("Ben", "note", "x"), M("Cleo", "note", "x"), M("Ada", "closeout", "")]
        s = cv(msgs, cap=4)
        self.assertEqual((diag_ids(s)["CV4"] > 0, diag_ids(s)["CV5"]), (True, 1))
        self.assertEqual(diag_ids(cv(msgs, cap=4, closed=True))["CV5"], 0)
        s = wf([M("Ada", "plan", "step: S1 | owner: Ada | status: pending"), M("Ben", "note", "x"), M("Ada", "closeout", "")], cap=3)
        self.assertEqual(diag_ids(s)["WF8"], 1)

    def test_huge_numbers_only_spoil_their_own_line(self):
        s = cv([D1, M("Ben", "note", "signoff: #" + "9" * 5000), M("Cleo", "note", "signoff: #1")])
        self.assertEqual(diag_ids(s)["CV3"], 1)
        self.assertEqual(rows(s)["Cleo"], "signed")
        res = cc.static_checks(channel("convergence", [D1, M("Ben", "note", "signoff: #" + "9" * 5000)], cap="9" * 5000), now=cc.datetime.datetime(2026, 11, 2))
        self.assertFalse([r for r in res if r[0] == "FL"], res)
        self.assertTrue([r for r in res if r[0] == "CV3"])

    def test_dependency_cycles_are_found_exactly_and_in_linear_time(self):
        import time
        self.assertEqual(cc.cycle_components({"a": ["b"], "b": ["c"], "c": ["a"], "d": ["d"], "e": ["a"], "f": []}), [["a", "b", "c"], ["d"]])
        self.assertEqual(cc.cycle_components({"a": ["b"], "b": []}), [])
        self.assertEqual(cc.cycle_components({"a": ["b"], "b": ["a"], "c": ["d"], "d": ["c"]}), [["a", "b"], ["c", "d"]])
        n = 20000
        t0 = time.time()
        chain = {"S%d" % i: (["S%d" % (i + 1)] if i < n else []) for i in range(n + 1)}
        self.assertEqual(cc.cycle_components(chain), [])
        chain["S%d" % n] = ["S0"]
        self.assertEqual(len(cc.cycle_components(chain)[0]), n + 1)
        self.assertLess(time.time() - t0, 5)


    def test_hostile_lines_cannot_stall_or_crash_the_tools(self):
        import json, time
        t0 = time.time()
        sp = " " * 50000
        m = [("Ada", "note", ["repair_of:" + sp + "X"])]
        cc.declared_repairs(cc.parse(channel(None, m))["msgs"])
        self.assertEqual(cc.repair_groups("repair_of: 3, #4\nrepair_of:\nrepair_of: x"), [" 3, #4"])
        text = channel("convergence", [D1, M("Ben", "note", "objection: #1" + sp + "reason: x", "signoff: #1" + sp + "| " + sp, "step:" + sp)], roster="Ada, Ben" + sp)
        cc.static_checks(text.replace("humans: Dana", "humans:" + sp))
        cc.static_checks(channel("workflow", [M("Ada", "plan", "step: S1 | owner: Ada | status: done | confirmed: peer(a" + sp + "x")]))
        self.assertEqual(cc.parse_confirmed("peer( Ben )"), ("peer", "Ben"))
        self.assertIsNone(cc.parse_confirmed("peer()"))
        self.assertIsNone(cc.parse_confirmed("peer(a(b))"))
        dup = "# T\n\n" + status_block(1) + "\n---\n\n## Conversation\n\n" + "### Message 1 — Ada — 2026-11-01T10:00\nx\n" * 30000
        cc.static_checks(dup)
        self.assertEqual(cc.split_segments("a | b |c|  | d"), ["a", "b |c|", "d"])
        t1 = time.time()
        cc.split_segments("x|" * 500000)
        self.assertLess(time.time() - t1, 3)
        t1 = time.time()
        cc.read_typed(["objection: #1 | reason: x" + " | y" * 500000, "step: S1" + " | z" * 500000], cc.CV_KNOWN)
        self.assertLess(time.time() - t1, 3)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "channels"))
            put_text = put_lf  # noqa: E731
            put_text(os.path.join(d, "channels", "c.md"), channel("convergence", [D1]))
            for hostile in ({"ada": {"channels/c.md": "9" * 5000}}, {"ada": []}, [1, 2], {"ada": {"channels/c.md": True}}, {"ada": {"channels/c.md": -7}}):
                state = os.path.join(d, "state.json")
                put_text(state, json.dumps(hostile))
                r = subprocess.run([PY, TOOL, "inbox", "--me", "Ada", "--root", d, "--state-file", state, "--mark-read"], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, (hostile, r.stderr))
        self.assertLess(time.time() - t0, 20)

    def test_a_coordinator_whose_name_starts_with_a_hash_is_not_a_comment(self):
        t = channel("workflow", self.PEERED[:3] + [M("#Ada", "closeout", "")], roster="#Ada, Ada, Ben", coordinator="#Ada", closed=True)
        self.assertEqual(cc.workflow_derive(t)["coordinator"], "#Ada")
        self.assertIn("is declared but empty", diag_text(wf(self.PEERED, coordinator="  ", closed=True), "WF1"))
        self.assertIn("not on the roster", diag_text(wf(self.PEERED, coordinator="# just a comment", closed=True), "WF1"))

    def test_huge_numbers_never_crash_the_core_or_research(self):
        big = "9" * 5000
        t = channel(None, [M("Ada", "note", "hi")]).replace("### Message 1 —", "### Message %s —" % big, 1).replace("last_message: 1", "last_message: " + big)
        res = cc.static_checks(t, now=cc.datetime.datetime(2026, 11, 2))
        self.assertTrue(res)
        r = channel("research", [M("Ada", "finding", "F%s: x | source: s | retrieved: 2026-10-09 | confidence: high" % big, "verify F%s: confirmed | how: x" % big)], cap=big)
        res = cc.static_checks(r, now=cc.datetime.datetime(2026, 11, 2))
        self.assertFalse([x for x in res if x[0] == "FL"], res)
        self.assertEqual([c for c, _, _ in res if c.startswith("R")][:2], ["R1", "R2"])
        self.assertTrue(cc.ledger_state(r)["findings"])
        self.assertEqual(cc.to_int("12"), 12)
        self.assertFalse(cc.is_num("\u00b2"))


class Advisory(unittest.TestCase):
    def test_no_flavor_result_is_ever_a_fail_and_the_core_decides_the_exit_code(self):
        rng = random.Random(5)
        for _ in range(150):
            for t in (render_cv([rand_conv_symbol(rng) for _ in range(rng.randint(1, 6))]), render_wf([rand_wf_symbol(rng) for _ in range(rng.randint(1, 6))])):
                res = cc.static_checks(t, now=cc.datetime.datetime(2026, 11, 1))
                self.assertFalse([r for r in res if r[0][:2] in ("CV", "WF", "FL") and r[1] == "FAIL"])
                self.assertFalse([r for r in res if r[1] == "FAIL"])  # the core is clean on these well-formed files, so exit 0

    def test_validate_prints_the_flavor_results_and_exits_zero_even_when_everything_warns(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [M("Ada", "reply", "signoff: #4", "objection x")], roster=None))
            r = subprocess.run([PY, TOOL, "validate", f], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout)
        for want in ("CV1  WARN", "CV2  WARN", "CV3  WARN", "CV3  INFO"):
            self.assertIn(want, r.stdout)

    def test_ledger_prints_each_flavors_digest_read_only_and_exits_zero(self):
        outs = {}
        for flavor, t in (("convergence", channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "objection: #1 | reason: x")])),
                          ("workflow", channel("workflow", [M("Ada", "plan", "step: S1 | owner: Ada | status: pending")], coordinator="Ada"))):
            with tempfile.TemporaryDirectory() as d:
                f = os.path.join(d, "c.md")
                put_lf(f, t)
                before = read_bytes(f)
                r = subprocess.run([PY, TOOL, "ledger", f], capture_output=True, text=True, encoding="utf-8")
                r2 = subprocess.run([PY, TOOL, "ledger", f, "--summary"], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(read_bytes(f), before)
            self.assertEqual((r.returncode, r2.returncode), (0, 0), flavor)
            for want in ("LEDGER c.md", "Ready to close:", "Terminal: no", "RECORDED ASSERTION"):
                self.assertIn(want, r.stdout, flavor)
            outs[flavor] = r.stdout
        self.assertIn("Owes a stance: Cleo", outs["convergence"])
        self.assertIn("Ready to claim: S1", outs["workflow"])

    def test_a_crashing_digest_still_exits_zero(self):
        from unittest import mock
        import argparse, contextlib, io
        boom = cc.Flavor("convergence", lambda t, p, n: 1 / 0, lambda s: [], lambda s: (False, []), lambda s, n, t: "")
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [D1]))
            out = io.StringIO()
            with mock.patch.dict(cc.FLAVORS, {"convergence": boom}), contextlib.redirect_stdout(out):
                self.assertEqual(cc.cmd_ledger(argparse.Namespace(file=f, summary=False)), 0)
        self.assertIn("failed internally", out.getvalue())

    def test_untyped_and_research_channels_keep_the_findings_digest(self):
        t = channel(None, [M("Ada", "note", "hi")])
        d = cc.format_ledger(cc.ledger_state(t), "x.md")
        self.assertIn("Highest: no F, no P", d)
        self.assertEqual([r for r in cc.static_checks(t) if r[0] in ("FL",) or r[0][:2] in ("CV", "WF")], [])

    def test_typed_flavors_register_and_unknown_still_warns(self):
        self.assertEqual({"research", "convergence", "workflow", "review", "standing"}, set(cc.FLAVORS))
        s = {c: r for c, r, _ in cc.static_checks(channel("standing", [M("Ada", "note", "x")]))}
        self.assertNotIn("FL", s)
        s = {c: r for c, r, _ in cc.static_checks(channel("nonesuch", [M("Ada", "note", "x")]))}
        self.assertEqual(s.get("FL"), "WARN")


class PollingView(unittest.TestCase):
    """The polling fixes (a human had to restart polling for agents): each author's declared `polling:`, who is owed something, the digest's
    re-invocation prompt, the advisory CV6/WF9 gap diagnostics, and `wait --until stances`."""

    @staticmethod
    def with_awaiting(text, value):
        return text.replace("needs_human_resolution: false", "needs_human_resolution: false\nawaiting: %s" % value)

    @staticmethod
    def run_tool(*args):
        r = subprocess.run([PY, TOOL] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout

    def test_the_latest_declaration_wins_and_the_template_placeholder_is_not_one(self):
        nine = ["x%d" % i for i in range(8)] + ["polling: yes"]
        tm = cc.typed_messages(channel("convergence", [M("Ada", "note", "polling: no (cannot)"), M("Ada", "note", "polling: yes"),
                                                      M("Ben", "note", "polling: yes | no | untested"), M("Cleo", "note", "text", "```", "polling: yes", "```"),
                                                      M("Dee", "note", *nine)]))
        self.assertEqual(cc.poll_declared(tm), {cc.nk("Ada"): ("yes", 2)})

    def test_the_last_declaration_wins_even_within_one_message(self):
        for lines, want in ((("polling: yes", "polling: no"), "no"), (("polling: no", "polling: yes"), "yes")):
            tm = cc.typed_messages(channel("convergence", [M("Ben", "note", *lines)]))
            self.assertEqual(cc.poll_declared(tm), {cc.nk("Ben"): (want, 1)}, lines)
        s = cv([D1, M("Ben", "note", "polling: yes", "polling: no")])
        self.assertIn("Ben", s["gaps"])

    def test_awaiting_names_keep_roster_members_only_and_stay_fast(self):
        import time
        self.assertEqual(cc.awaiting_names("Ben (the decision), cleo; Zed, none", ["Ada", "Ben", "Cleo"]), ["Ben", "Cleo"])
        self.assertEqual(cc.awaiting_names("(" * 200000, ["Ada"]), [])
        self.assertEqual(cc.awaiting_names("x" * 401 + ", Ben", ["Ada", "Ben"]), ["Ben"])  # a name after a long stretch is still found
        self.assertEqual(cc.awaiting_names(", ".join(["Zed"] * 50000) + ", Ada", ["Ada"]), ["Ada"])
        long_name = "L" * 150
        self.assertEqual(cc.awaiting_names("Ada, %s" % long_name, ["Ada", long_name]), ["Ada", long_name])  # no arbitrary token-length limit
        big = ["N%d" % i for i in range(8000)]  # every roster member awaited: linear, not quadratic
        t0 = time.time()
        self.assertEqual(cc.awaiting_names(", ".join(big), big), big)
        self.assertLess(time.time() - t0, 1.0)

    def test_no_executable_prompt_is_built_from_an_unsafe_name_or_path(self):
        s = cc.convergence_derive(channel("convergence", [D1], roster="Ada, Ben;Write-Output OWNED, Cleo"))
        s["relpath"] = "channels/x/y.md"
        d = cc.convergence_digest(s, "y.md")
        self.assertNotIn("--me Ben;", d)
        self.assertIn("No ready prompt", d)
        self.assertIn("Re-invocation prompt for Cleo", d)
        for bad in ("a b.md", "a`;x.md", "$(x).md", "x\n.md"):
            s = cv([D1])
            s["relpath"] = bad
            self.assertIn("No ready prompt", cc.convergence_digest(s, "y.md"), bad)
            self.assertNotIn("Re-invocation prompt for Ben", cc.convergence_digest(s, "y.md"), bad)

    def test_wait_until_stances_survives_an_unreadable_channel(self):
        from unittest import mock
        import argparse, contextlib, io
        real = cc.convergence_derive
        calls = []

        def flaky(*args, **kw):
            calls.append(1)
            if len(calls) > 1:
                raise OSError("disappeared")
            return real(*args, **kw)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [D1]))
            out = io.StringIO()
            ns = argparse.Namespace(file=f, until="stances", no_pull=True, max_minutes=0.0005, interval=0, baseline=None, watch_lock=False)
            with mock.patch.object(cc, "convergence_derive", flaky), contextlib.redirect_stdout(out):
                rc = cc.cmd_wait(ns)
            self.assertEqual(rc, 3)
            self.assertIn("last readable state", out.getvalue())
            self.assertGreater(len(calls), 1)
            ns.file = os.path.join(d, "missing.md")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cc.cmd_wait(ns), 2)
            self.assertIn("readable channel", out.getvalue())

    def test_a_pending_stance_is_owed_and_only_a_non_yes_declaration_is_a_gap(self):
        s = cv([D1, M("Ben", "note", "polling: untested")])
        self.assertEqual([n for n, _ in s["owed"]], ["Ben", "Cleo"])
        self.assertEqual((s["gaps"], diag_ids(s)["CV6"]), (["Ben", "Cleo"], 2))
        self.assertIn("declared untested in #2", diag_text(s, "CV6"))
        self.assertIn("no declaration", diag_text(s, "CV6"))
        s = cv([D1, M("Ben", "note", "polling: yes"), M("Cleo", "note", "polling: no", "signoff: #1")])
        self.assertEqual(([n for n, _ in s["owed"]], s["gaps"], diag_ids(s)["CV6"]), (["Ben"], [], 0))

    def test_nobody_is_owed_once_the_channel_is_closed_or_complete(self):
        self.assertEqual(cv([D1, M("Ada", "closeout", "")], closed=True)["owed"], [])
        self.assertEqual(cv([D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")])["owed"], [])

    def test_the_status_awaiting_line_makes_a_roster_member_owed_even_with_every_stance_in(self):
        t = self.with_awaiting(channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")]), "Ben, Zed")
        s = cc.convergence_derive(t)
        self.assertEqual(s["owed"], [("Ben", ["a reply (named in `awaiting:`)"])])

    def test_the_digest_prints_a_prompt_for_each_gap_and_none_for_declared_yes(self):
        s = cv([D1, M("Ben", "note", "polling: yes")])
        s["relpath"] = "channels/x/y.md"
        d = cc.convergence_digest(s, "y.md")
        self.assertIn("Needs attention", d)
        self.assertIn("Re-invocation prompt for Cleo", d)
        self.assertNotIn("Re-invocation prompt for Ben", d)
        self.assertIn("channels/x/y.md", d)
        self.assertIn("declared yes: allow a few minutes", d)
        done = cv([D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")])
        self.assertNotIn("Needs attention", cc.convergence_digest(done, "y.md"))

    def test_workflow_owes_ready_to_claim_claimed_and_blocked_steps_only(self):
        plan = M("Ada", "plan", "step: S1 | owner: Ben | depends_on: - | status: pending", "step: S2 | owner: Cleo | depends_on: S1 | status: pending")
        s = wf([plan])
        self.assertEqual(s["owed"], [("Ben", ["claim S1"])])  # S2 waits on S1: nobody owes S2 yet
        self.assertEqual((s["gaps"], diag_ids(s)["WF9"]), (["Ben"], 1))
        s = wf([plan, M("Ben", "claim", "step: S1 | owner: Ben | depends_on: - | status: claimed")])
        self.assertEqual(s["owed"], [("Ben", ["S1 is claimed"])])
        s = wf([plan, M("Ben", "done", "polling: yes", "step: S1 | owner: Ben | depends_on: - | status: done | confirmed: own")])
        self.assertEqual(s["owed"], [])
        s = wf([plan])
        s["relpath"] = "channels/x/w.md"
        d = cc.workflow_digest(s, "w.md")
        self.assertIn("Re-invocation prompt for Ben", d)

    def test_wait_until_stances_stops_on_an_objection_or_a_bare_abstain_after_the_baseline(self):
        # the author of a decision waits for stances; an objection means they can never all arrive until the author answers it
        with tempfile.TemporaryDirectory() as d:
            def put(name, text):
                f = os.path.join(d, name)
                put_lf(f, text)
                return f
            common = ("--until", "stances", "--no-pull", "--max-minutes", "0", "--interval", "1")
            objected = put("objected.md", channel("convergence", [D1, M("Ben", "note", "objection: #1 | reason: it breaks X")]))
            rc, out = self.run_tool("wait", objected, *common, "--baseline", "1")
            self.assertEqual(rc, 6)
            self.assertIn("OBJECTION TO ANSWER: Ben objects to #1 (in #2)", out)
            self.assertIn("objects: Ben", out)  # the digest follows
            self.assertNotIn("TIMEOUT", out)
            for already_read in (("--baseline", "2"), ()):  # at the baseline, or no baseline (the last message): already read, so the same message does not wake it again
                rc, out = self.run_tool("wait", objected, *common, *already_read)
                self.assertEqual((rc, "TIMEOUT: stances still owed" in out), (3, True), already_read)
            bare = put("bare.md", channel("convergence", [D1, M("Ben", "note", "abstain: #1")]))
            rc, out = self.run_tool("wait", bare, *common, "--baseline", "1")
            self.assertEqual(rc, 6)
            self.assertIn("Ben abstains from, without a reason, #1 (in #2)", out)
            reasoned = put("reasoned.md", channel("convergence", [D1, M("Ben", "note", "abstain: #1 | reason: not my area")]))
            rc, _ = self.run_tool("wait", reasoned, *common, "--baseline", "1")
            self.assertEqual(rc, 3)  # a usable abstain is not an objection: Cleo still owes

    def test_wait_until_stances_is_not_stopped_by_an_objection_that_no_longer_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            common = ("--until", "stances", "--no-pull", "--max-minutes", "0", "--interval", "1", "--baseline", "1")
            objection = M("Ben", "note", "objection: #1 | reason: x")
            for name, msgs, closed, want in (
                    ("signed.md", [D1, objection, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")], False, 0),  # withdrawn by the objector: all in
                    ("superseded.md", [D1, objection, M("Ada", "decision", "supersedes: #1", "signoff: #3")], False, 3),  # the objection is on a decision that is gone
                    ("withdrawn.md", [D1, objection, M("Ada", "note", "withdrawn: #1")], False, 3),
                    ("human.md", [D1, objection, drop("Dana", 1, "dropped")], False, 3),  # the human resolved it; Cleo still owes
                    ("closed.md", [D1, objection, M("Ada", "closeout", "")], True, 0)):  # a closed channel is reported closed first
                f = os.path.join(d, name)
                put_lf(f, channel("convergence", msgs, closed=closed))
                rc, out = self.run_tool("wait", f, *common)
                self.assertEqual(rc, want, (name, out))
                self.assertNotIn("OBJECTION TO ANSWER", out, name)

    def test_an_objection_that_arrives_while_waiting_wakes_the_wait(self):
        from unittest import mock
        import argparse, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [D1]))
            n = []

            def arrive(_secs):  # the first sleep is the poll interval: Ben's objection lands during it
                n.append(1)
                if len(n) == 1:
                    put_lf(f, channel("convergence", [D1, M("Ben", "note", "objection: #1 | reason: no")]))
            out = io.StringIO()
            ns = argparse.Namespace(file=f, until="stances", no_pull=True, max_minutes=1, interval=1, baseline=None, watch_lock=False)
            with mock.patch("time.sleep", side_effect=arrive), contextlib.redirect_stdout(out):
                rc = cc.cmd_wait(ns)
            self.assertEqual(rc, 6)
            self.assertIn("Ben objects to #1 (in #2)", out.getvalue())

    def test_a_stance_that_cannot_count_needs_the_same_file_on_two_reads_before_it_ends_the_wait(self):
        from unittest import mock
        import argparse, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            text = channel("convergence", [D1, M("Ben", "note", "objection: #1 | reason: no")])
            put_lf(f, text)
            n = []

            def rewrite(_secs):  # the file keeps changing between the two reads of every iteration
                n.append(1)
                put_lf(f, text + "\n<!-- edited %d -->\n" % len(n))
            out = io.StringIO()
            ns = argparse.Namespace(file=f, until="stances", no_pull=True, max_minutes=0.0005, interval=1, baseline=1, watch_lock=False)
            with mock.patch("time.sleep", side_effect=rewrite), contextlib.redirect_stdout(out):
                rc = cc.cmd_wait(ns)
            self.assertEqual(rc, 3)
            self.assertNotIn("OBJECTION TO ANSWER", out.getvalue())
            self.assertIn("a stance that cannot count was not reported as final", out.getvalue())

    def test_a_complete_decision_and_a_stance_that_cannot_count_never_hold_together(self):
        # the invariant behind exit 0 versus exit 6, executed over every combination of two participants' stances rather than read off the two predicates
        stances = (None, "signoff: #1", "abstain: #1 | reason: r", "abstain: #1", "objection: #1 | reason: r")
        for ben in stances:
            for cleo in stances:
                for disp in (None, "dropped", "accepted", "insisted"):
                    msgs = [D1] + [M(w, "note", st) for w, st in (("Ben", ben), ("Cleo", cleo)) if st]
                    if disp:
                        msgs.append(drop("Dana", 1, disp, quote=False, part="Ben"))
                    s = cv(msgs)
                    ok = all(r["ok"] for r in decision(s, 1)["rows"])
                    bad = [r["name"] for r in decision(s, 1)["rows"] if r["state"] in ("objects", "abstain-no-reason")]
                    got = sorted((x[1] for x in cc.stances_that_cannot_count(s, 0)), key=cc.nk)
                    self.assertEqual(got, sorted(bad, key=cc.nk), (ben, cleo, disp))
                    self.assertFalse(ok and got, (ben, cleo, disp))

    def test_a_human_who_insists_on_an_objection_after_the_baseline_wakes_the_wait(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            objection = M("Ben", "note", "objection: #1 | reason: x")
            common = ("--until", "stances", "--no-pull", "--max-minutes", "0", "--interval", "1")
            put_lf(f, channel("convergence", [D1, objection, drop("Dana", 1, "dropped"), drop("Dana", 1, "insisted")]))
            rc, out = self.run_tool("wait", f, *common, "--baseline", "3")  # read up to the human's `dropped`; the later `insisted` reinstates the objection
            self.assertEqual(rc, 6)
            self.assertIn("Ben objects to #1 (in #2, kept standing by a human's disposition in #4)", out)
            rc, _ = self.run_tool("wait", f, *common, "--baseline", "4")
            self.assertEqual(rc, 3)  # read it all: not woken again
            put_lf(f, channel("convergence", [D1, objection, drop("Dana", 1, "dropped")]))
            rc, _ = self.run_tool("wait", f, *common, "--baseline", "2")
            self.assertEqual(rc, 3)  # a `dropped` that resolves the objection does not wake it (Cleo still owes)

    def test_wait_until_stances(self):
        with tempfile.TemporaryDirectory() as d:
            def put(name, text):
                f = os.path.join(d, name)
                put_lf(f, text)
                return f
            common = ("--until", "stances", "--no-pull", "--max-minutes", "0", "--interval", "1")
            owed = put("owed.md", channel("convergence", [D1, M("Ben", "note", "polling: yes", "signoff: #1")]))
            rc, out = self.run_tool("wait", owed, *common)
            self.assertEqual(rc, 3)
            self.assertIn("TIMEOUT: stances still owed", out)
            self.assertIn("Cleo | owes: stance on #1 (pending)", out)
            self.assertIn("No ready prompt", out)  # a temp dir is not a git work tree: the path is unknown, so no executable prompt
            full = put("full.md", channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")]))
            rc, out = self.run_tool("wait", full, *common)
            self.assertEqual(rc, 0)
            self.assertIn("ALL STANCES IN", out)
            closed = put("closed.md", channel("convergence", [D1, M("Ada", "closeout", "")], closed=True))
            rc, out = self.run_tool("wait", closed, *common)
            self.assertEqual((rc, "CHANNEL CLOSED" in out), (0, True))
            rc, out = self.run_tool("wait", put("wf.md", channel("workflow", [M("Ada", "plan", "step: S1 | owner: Ada | status: pending")], coordinator="Ada")), *common)
            self.assertEqual(rc, 2)
            rc, out = self.run_tool("wait", owed, "--no-pull", "--max-minutes", "0", "--interval", "1")
            self.assertEqual((rc, "TIMEOUT: no change" in out), (3, True))  # the default mode is unchanged

    def test_wait_until_stances_needs_the_same_file_on_two_reads_before_reporting_success(self):
        from unittest import mock
        import argparse, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            text = channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")])
            put_lf(f, text)
            n = []

            def rewrite(_secs):  # the file keeps changing between the two reads of every iteration
                n.append(1)
                put_lf(f, text + "\n<!-- edited %d -->\n" % len(n))
            out = io.StringIO()
            ns = argparse.Namespace(file=f, until="stances", no_pull=True, max_minutes=0.0005, interval=1, baseline=None, watch_lock=False)
            with mock.patch("time.sleep", side_effect=rewrite), contextlib.redirect_stdout(out):
                rc = cc.cmd_wait(ns)
            self.assertEqual(rc, 3)
            self.assertNotIn("ALL STANCES IN", out.getvalue())
            self.assertIn("changed between two reads", out.getvalue())

    def test_a_changed_second_read_reports_the_newest_state_on_timeout(self):
        from unittest import mock
        import argparse, contextlib, io
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1")]))
            newer = channel("convergence", [D1])  # a valid, different channel: Ben and Cleo owe a stance again

            def rewrite(_secs):
                put_lf(f, newer)
            out = io.StringIO()
            ns = argparse.Namespace(file=f, until="stances", no_pull=True, max_minutes=0, interval=0, baseline=None, watch_lock=False)
            with mock.patch("time.sleep", side_effect=rewrite), contextlib.redirect_stdout(out):
                rc = cc.cmd_wait(ns)
            self.assertEqual(rc, 3)
            self.assertIn("Ben | owes: stance on #1", out.getvalue())
            self.assertNotIn("No participant is owed anything", out.getvalue())
            self.assertIn("last_message=1.", out.getvalue())

    def test_the_ledger_outside_a_git_tree_prints_no_prompt_with_a_placeholder_path(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "c.md")
            put_lf(f, channel("convergence", [D1]))
            rc, out = self.run_tool("ledger", f)
            self.assertEqual(rc, 0)
            self.assertIn("No ready prompt", out)
            self.assertNotIn("channelctl wait <", out)  # never a command with shell metacharacters

    def test_wait_until_stances_never_accepts_a_partial_file_as_complete(self):
        with tempfile.TemporaryDirectory() as d:
            full = channel("convergence", [D1, M("Ben", "note", "signoff: #1"), M("Cleo", "note", "signoff: #1"), M("Ada", "decision", "signoff: #4"), M("Ada", "note", "x")])
            cut = full[:full.index("### Message 4")]  # a half-written file: Status says last_message 5, two live decisions' worth of messages are missing
            for name, text in (("cut.md", cut), ("closed_cut.md", cut.replace("needs_human_resolution: false", "needs_human_resolution: false\nstate: closed")),
                               ("fence.md", full + "```\n"), ("blank_lm.md", cut.replace("last_message: 5", "last_message:")),
                               ("empty_closed.md", channel("convergence", [], ).replace("last_message: 0", "last_message: 0\nstate: closed"))):
                f = os.path.join(d, name)
                put_lf(f, text)
                rc, out = self.run_tool("wait", f, "--until", "stances", "--no-pull", "--max-minutes", "0", "--interval", "1")
                self.assertEqual(rc, 2, name)
                self.assertIn("inconsistent snapshot", out, name)
                self.assertNotIn("ALL STANCES IN", out, name)
                self.assertNotIn("CHANNEL CLOSED", out, name)


class RecordedConvergenceExample(unittest.TestCase):
    """The third recorded example (`tools/examples/recorded/2026-12-12-DemoRecordings.md`): a real convergence channel, published UNALTERED (not
    cleansed): three agents and the owner deciding what demos of this repository to record. The tests pin what the tool reports for it."""
    PATH = os.path.join(HERE, "examples", "recorded", "2026-12-12-DemoRecordings.md")

    def setUp(self):
        with open(self.PATH, encoding="utf-8") as fh:
            self.t = fh.read()

    def test_it_validates_cleanly_and_is_terminal(self):
        res = cc.static_checks(self.t, now=cc.datetime.datetime(2026, 12, 13))
        self.assertFalse([r for r in res if r[1] in ("FAIL", "WARN")], res)
        s = cc.convergence_derive(self.t)
        self.assertEqual((s["ready_to_close"], s["terminal"]), (True, True))

    def test_it_records_four_decisions_two_of_them_superseded_after_an_objection(self):
        s = cc.convergence_derive(self.t)
        self.assertEqual((s["messages"], s["roster"], s["humans"], s["dispositions"]), (21, ["Theo", "Priya", "Hana"], ["Scott"], []))
        live = [d["n"] for d in s["decisions"] if d["live"]]
        self.assertEqual((live, [d["n"] for d in s["decisions"] if d["gone"] == "superseded"]), ([7, 10, 13, 18], [5, 15]))
        for d in s["decisions"]:
            if d["live"]:
                self.assertEqual([r["state"] for r in d["rows"]], ["signed"] * 3, d["n"])
        # an objection is what led to each replacement: #6 to #5 and #17 to #15
        self.assertRegex(self.t, r"(?m)^objection: #5 \|")
        self.assertRegex(self.t, r"(?m)^objection: #15 \|")

    def test_only_the_recorded_names_and_no_paths_or_addresses(self):
        used = set(re.findall(r"(?m)^### Message \d+ — (.+?) — ", self.t))
        for line in re.findall(r"(?m)^(?:participants|humans|coordinator):\s*(.+)$", self.t):
            used |= {x.strip() for x in line.split(",")}
        self.assertEqual(used, {"Theo", "Priya", "Hana", "Scott"})
        # the agents' own guardrail text quotes the pattern `C:\Users\...`; nothing else in the file is a drive path
        self.assertNotRegex(self.t.replace("`C:\\Users\\...`", ""), r"[A-Za-z]:\\")
        self.assertEqual({m.split("@")[1] for m in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", self.t)}, {"example.invalid"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
