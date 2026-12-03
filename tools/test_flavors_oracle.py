"""Oracle comparison, bounded trace enumeration and the metamorphic properties M1-M13 for the convergence and workflow flavors
(the design tables A3 and A4 are in the design history; see docs/flavors.md). Run with CHANNELCTL_DEEP=1 for the exhaustive length-3 sweep over the FULL
alphabets (several minutes); the default suite sweeps length <= 3 over the reduced alphabets and length <= 2 over the full ones."""
import itertools, os, random, unittest

from flavor_testkit import *  # noqa: F401,F403
from flavor_testkit import cc, collections

DEEP = bool(os.environ.get("CHANNELCTL_DEEP"))


def cv_state(msgs, closed=False, **kw):
    return cc.convergence_derive(render_cv(msgs, closed=closed, **kw))


def wf_state(msgs, closed=False, **kw):
    return cc.workflow_derive(render_wf(msgs, closed=closed, **kw))


class OracleBase(unittest.TestCase):
    def same_cv(self, msgs, closed=False, cap=None, humans="Dana"):
        s = cv_state(msgs, closed, cap=cap, humans=humans)
        o = oracle_cv(msgs, closed=closed, cap=cap, humans=(humans,) if humans else ())
        self.assertEqual(fp_cv(s), ({t: v for t, v in o["decisions"].items()}, o["ready"], o["terminal"]), (msgs, closed))
        ic = diag_ids(s)
        self.assertEqual({k: ic[k] for k in ("CV1", "CV2", "CV3", "CV4", "CV5")}, {k: o["ids"][k] for k in ("CV1", "CV2", "CV3", "CV4", "CV5")}, (msgs, closed, cap, humans, s["diag"]))

    def same_wf(self, msgs, closed=False, cap=None, humans="Dana", coordinator="Cleo"):
        s = wf_state(msgs, closed, cap=cap, humans=humans, coordinator=coordinator)
        o = oracle_wf(msgs, closed=closed, cap=cap, humans=(humans,) if humans else (), coordinator=coordinator)
        self.assertEqual(fp_wf(s), (o["steps"], o["ready"], o["terminal"]), (msgs, closed))
        ic = diag_ids(s)
        ks = ("WF1", "WF2", "WF3", "WF4", "WF5", "WF6", "WF7", "WF8")
        self.assertEqual({k: ic[k] for k in ks}, {k: o["counts"][k] for k in ks}, (msgs, closed, cap, humans, coordinator, s["diag"]))


class Enumeration(OracleBase):
    def sweep(self, same, alphabet, depth):
        for n in range(1, depth + 1):
            for tr in itertools.product(alphabet, repeat=n):
                same(list(tr), tr[-1][1] == "closeout")

    def test_convergence_all_traces_up_to_3_over_the_reduced_alphabet(self):
        self.sweep(self.same_cv, conv_alphabet(False), 3)

    def test_convergence_all_traces_up_to_2_over_the_full_alphabet(self):
        self.sweep(self.same_cv, conv_alphabet(True), 2)

    def test_workflow_all_traces_up_to_3_over_the_reduced_alphabet(self):
        self.sweep(self.same_wf, wf_alphabet(False), 3)

    def test_workflow_all_traces_up_to_2_over_the_full_alphabet(self):
        self.sweep(self.same_wf, wf_alphabet(True), 2)

    @unittest.skipUnless(DEEP, "set CHANNELCTL_DEEP=1")
    def test_deep_convergence_all_traces_of_length_3_over_the_full_alphabet(self):
        self.sweep(self.same_cv, conv_alphabet(True), 3)

    @unittest.skipUnless(DEEP, "set CHANNELCTL_DEEP=1")
    def test_deep_workflow_all_traces_of_length_3_over_the_full_alphabet(self):
        self.sweep(self.same_wf, wf_alphabet(True), 3)

    def test_fixed_seed_random_traces_up_to_8_with_random_headers(self):
        rng = random.Random(20261112)
        caps, humans, coords = (None, None, 3, 6, "0", "00", "", "x", "12345678901", "\u0661", "\uff11", "\u00b2"), ("Dana", "Dana", None), (None, "Cleo", "Cleo", "Zed", "")
        for _ in range(2000):
            self.same_cv([rand_conv_symbol(rng) for _ in range(rng.randint(1, 8))], rng.random() < 0.5, rng.choice(caps), rng.choice(humans))
            self.same_wf([rand_wf_symbol(rng) for _ in range(rng.randint(1, 8))], rng.random() < 0.5, rng.choice(caps), rng.choice(humans), rng.choice(coords))

    def test_perturbations_of_a_closed_ready_channel_reach_the_terminal_predicate(self):
        rng, hits = random.Random(77), collections.Counter()
        for _ in range(2500):
            m = perturb(rng, conv_skeleton(), rand_conv_symbol, 3)
            self.same_cv(m, True)
            hits["cv"] += oracle_cv(m, closed=True)["terminal"]
            m = perturb(rng, wf_skeleton(), rand_wf_symbol, 3)
            self.same_wf(m, True)
            hits["wf"] += oracle_wf(m, closed=True)["terminal"]
            m = perturb(rng, wf_skeleton_chain(), rand_wf_symbol, 3)
            self.same_wf(m, True, coordinator=rng.choice(("Cleo", None, "")))
        self.assertGreater(hits["cv"], 200)  # the predicate is exercised both ways, not vacuously
        self.assertGreater(hits["wf"], 100)

    def test_every_permutation_of_the_lines_inside_one_message(self):
        cv_pool = [("signoff", 1), ("objection", 1, True), ("abstain", 1, False), ("disposition", 1, "Ben", "dropped", "Dana", True),
                   ("disposition", 1, "Ben", "accepted", "Dana", True), ("disposition", 1, "Ben", "insisted", "Dana", True), ("withdrawn", 1)]
        for trio in itertools.combinations(cv_pool, 3):
            for perm in itertools.permutations(trio):
                for author in ("Ada", "Ben"):
                    self.same_cv([("Ada", "decision", [("signoff", "self")]), (author, "note", list(perm))])
        wf_pool = [("step", "S1", "Ada", [], "done", "own", False), ("step", "S1", "Ada", [], "done", ("peer", "Ben"), True), ("step", "S1", "Ada", ["S2"], "pending", None, False),
                   ("step", "S1", "Ben", [], "done", "own", False), ("disp", "S1", "waived", "Dana", True), ("disp", "S1", "required", "Dana", True),
                   ("step", "S2", "Ben", ["S1"], "done", "own", False)]
        for trio in itertools.combinations(wf_pool, 3):
            for perm in itertools.permutations(trio):
                for author, kind in (("Ada", "plan"), ("Ben", "verify"), ("Cleo", "plan")):
                    self.same_wf([("Ada", "plan", [("step", "S1", "Ada", [], "pending", None, False)]), (author, kind, list(perm))])


def cv_final(msgs, closed=False):
    return fp_cv(cv_state(msgs, closed))


def wf_final(msgs, closed=False):
    return fp_wf(wf_state(msgs, closed))


class Metamorphic(unittest.TestCase):
    """Properties over final traces (design A4). They catch what a hand-written oracle shares with the code."""

    def traces(self, seed, n):
        rng = random.Random(seed)
        for _ in range(n):
            yield ("cv", perturb(rng, conv_skeleton(), rand_conv_symbol, 4), rng.random() < 0.6)
            yield ("wf", perturb(rng, wf_skeleton(), rand_wf_symbol, 4), rng.random() < 0.6)
            yield ("cv", [rand_conv_symbol(rng) for _ in range(rng.randint(1, 8))], rng.random() < 0.5)
            yield ("wf", [rand_wf_symbol(rng) for _ in range(rng.randint(1, 8))], rng.random() < 0.5)

    def final(self, kind, msgs, closed):
        return cv_final(msgs, closed) if kind == "cv" else wf_final(msgs, closed)

    def test_M1_removing_any_single_invalid_event_changes_nothing(self):
        checked = 0
        for kind, msgs, closed in self.traces(1, 400):
            o = oracle_cv(msgs, closed=closed) if kind == "cv" else oracle_wf(msgs, closed=closed)
            base = self.final(kind, msgs, closed)
            for mi, ei in o["noops"]:
                ev = msgs[mi][2][ei]
                if ev[0] == "supersedes" and len(ev[1]) > 1:
                    continue  # only part of the line is invalid
                cut = [(a, k, [e for j, e in enumerate(evs) if not (i == mi and j == ei)]) for i, (a, k, evs) in enumerate(msgs)]
                self.assertEqual(self.final(kind, cut, closed), base, (kind, msgs, mi, ei))
                checked += 1
        self.assertGreater(checked, 300)

    def test_M2_a_note_message_with_no_typed_line_changes_no_state_and_no_predicate(self):
        for kind, msgs, closed in self.traces(2, 300):
            self.assertEqual(self.final(kind, msgs + [("Ben", "note", [])], closed), self.final(kind, msgs, closed))

    def test_M3_reordering_messages_of_different_authors_does_not_change_each_participants_satisfaction(self):
        rng = random.Random(3)
        verbs = [("signoff", 1), ("abstain", 1, True), ("abstain", 1, False), ("objection", 1, True), ("objection", 1, False)]
        for _ in range(300):
            a, b = rng.choice(verbs), rng.choice(verbs)
            m1 = [("Ada", "decision", [("signoff", "self")]), ("Ben", "note", [a]), ("Cleo", "note", [b])]
            m2 = [m1[0], m1[2], m1[1]]
            self.assertEqual(rows(cv_state(m1)), rows(cv_state(m2)))
            self.assertEqual(cv_final(m1)[1:], cv_final(m2)[1:])

    def test_M4_reposting_a_stance_disposition_or_peer_restate_immediately_is_idempotent_over_the_semantic_projection(self):
        done = 0
        for kind, msgs, closed in self.traces(4, 300):
            o = oracle_cv(msgs, closed=closed) if kind == "cv" else oracle_wf(msgs, closed=closed)
            for mi, (a, k, evs) in enumerate(msgs):
                for ei, ev in enumerate(evs):
                    if (mi, ei) in o["noops"]:
                        continue
                    repostable = (ev[0] in ("signoff", "abstain", "objection", "disposition", "disp") or
                                  (ev[0] == "step" and isinstance(ev[5], tuple) and ev[5][1] == a and ev[1] and a != ev[2]))
                    if not repostable:
                        continue
                    again = [(x, y, list(zs)) for x, y, zs in msgs]
                    again[mi][2].insert(ei + 1, ev)
                    self.assertEqual(self.final(kind, again, closed), self.final(kind, msgs, closed), (kind, msgs, mi, ei))
                    done += 1
        self.assertGreater(done, 400)

    def test_M5_an_off_roster_names_stances_never_change_terminal(self):
        rng = random.Random(5)
        for kind, msgs, closed in self.traces(5, 250):
            if kind != "cv":
                continue
            ev = rng.choice([("signoff", 1), ("objection", 1, True), ("abstain", 1, True), ("signoff", 2), ("objection", 2, False)])
            self.assertEqual(cv_final(msgs + [("Zed", "note", [ev])], closed), cv_final(msgs, closed), (msgs, ev))

    def test_M6_a_valid_roster_objection_against_a_live_decision_unreadies_a_ready_channel(self):
        n = 0
        for kind, msgs, closed in self.traces(6, 400):
            if kind != "cv":
                continue
            o = oracle_cv(msgs, closed=closed)
            if not o["ready"]:
                continue
            live = [t for t, v in o["decisions"].items() if v[0]]
            for t in live:
                for who in NAMES:
                    s = cv_state(msgs + [(who, "note", [("objection", t, True)])], closed)
                    self.assertFalse(s["ready_to_close"], (msgs, t, who))
                    self.assertFalse(s["terminal"])
                    n += 1
        self.assertGreater(n, 50)

    def test_M7_any_later_applied_owner_side_line_unreadies_a_step_until_reconfirmed_or_rewaived(self):
        base = [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own"), S_step("Ben", "verify", "S1", "Ada", [], "done", ("peer", "Ben"), True)]
        self.assertTrue(wf_state(base)["steps"]["S1"]["ready"])
        for later in (S_step("Ada", "note", "S1", "Ada", [], "done", "own"),                 # OWNER-UPDATE, identical repost
                      S_step("Ada", "handoff", "S1", "Cleo", [], "done", "own"),              # HANDOFF
                      S_step("Ada", "plan", "S1", "Ada", ["S2"], "done", "own"),              # PLAN-UPDATE by the owner (status unchanged)
                      S_step("Cleo", "plan", "S1", "Ada", ["S2"], "done", "own")):            # PLAN-UPDATE by the coordinator
            s = wf_state(base + [later])
            self.assertFalse(s["steps"]["S1"]["ready"], later)
        reconfirmed = base + [S_step("Ada", "note", "S1", "Ada", [], "done", "own"), S_step("Cleo", "verify", "S1", "Ada", [], "done", ("peer", "Cleo"), True)]
        self.assertTrue(wf_state(reconfirmed)["steps"]["S1"]["ready"])
        waived = base + [S_step("Ada", "note", "S1", "Ada", [], "done", "own"), S_disp("Dana", "S1", "waived")]
        self.assertTrue(wf_state(waived)["steps"]["S1"]["ready"])
        stale = base + [S_disp("Dana", "S1", "waived"), S_step("Ada", "note", "S1", "Ada", [], "done", "own")]
        self.assertFalse(wf_state(stale)["steps"]["S1"]["ready"])

    def test_M8_a_disposition_posted_before_a_later_stance_or_revision_has_no_effect(self):
        for first in ("dropped", "accepted", "insisted"):
            for stance in (("objection", 1, True), ("objection", 1, False), ("abstain", 1, False), ("abstain", 1, True), ("signoff", 1)):
                with_d = [("Ada", "decision", [("signoff", "self")]), ("Dana", "note", [("disposition", 1, "Ben", first, "Dana", False)]), ("Ben", "note", [stance])]
                without = [("Ada", "decision", [("signoff", "self")]), ("Dana", "note", []), ("Ben", "note", [stance])]
                self.assertEqual(rows(cv_state(with_d)), rows(cv_state(without)), (first, stance))
                self.assertEqual(cv_final(with_d)[1:], cv_final(without)[1:])
        pending_excused = [("Ada", "decision", [("signoff", "self")]), ("Dana", "note", [("disposition", 1, "Ben", "dropped", "Dana", False)])]
        self.assertEqual(rows(cv_state(pending_excused))["Ben"], "human-excused")  # no stance yet: the disposition does excuse
        base = [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own")]
        early = base + [S_disp("Dana", "S1", "waived"), S_step("Ada", "note", "S1", "Ada", [], "done", "own")]
        plain = base + [("Dana", "note", []), S_step("Ada", "note", "S1", "Ada", [], "done", "own")]
        self.assertEqual(wf_final(early)[0], wf_final(plain)[0])

    def test_M9_a_disposition_naming_an_undeclared_human_or_lacking_authorship_and_quote_is_a_no_op(self):
        for kind, msgs, closed in self.traces(9, 250):
            if kind == "cv":
                t = 1
                bad = [("Ada", "note", [("disposition", t, "Ben", o, "Dana", False)]) for o in ("dropped", "accepted", "insisted")] + \
                      [("Dana", "note", [("disposition", t, "Ben", o, "Mal", True)]) for o in ("dropped", "accepted", "insisted")]
            else:
                bad = [("Ada", "note", [("disp", s, o, "Dana", False)]) for s in ("S1", "S2") for o in ("waived", "required")] + \
                      [("Dana", "note", [("disp", s, o, "Mal", True)]) for s in ("S1", "S2") for o in ("waived", "required")]
            for b in bad:
                self.assertEqual(self.final(kind, msgs + [b], closed), self.final(kind, msgs, closed), (kind, b))

    def test_M10_a_participants_own_later_stance_supersedes_an_earlier_disposition(self):
        for outcome in ("dropped", "accepted"):
            head = [("Ada", "decision", [("signoff", "self")]), ("Ben", "note", [("objection", 1, True)]), ("Dana", "note", [("disposition", 1, "Ben", outcome, "Dana", False)])]
            self.assertEqual(rows(cv_state(head))["Ben"], "human-resolved")
            self.assertEqual(rows(cv_state(head + [("Ben", "note", [("objection", 1, True)])]))["Ben"], "objects")
            self.assertEqual(rows(cv_state(head + [("Ben", "note", [("signoff", 1)])]))["Ben"], "signed")
            again = head + [("Ben", "note", [("objection", 1, True)]), ("Dana", "note", [("disposition", 1, "Ben", outcome, "Dana", False)])]
            self.assertEqual(rows(cv_state(again))["Ben"], "human-resolved")  # the human may dispose again

    def test_M11_the_latest_counted_disposition_per_target_wins(self):
        for seq in itertools.chain.from_iterable(itertools.product(("dropped", "accepted", "insisted"), repeat=n) for n in (1, 2, 3)):
            msgs = [("Ada", "decision", [("signoff", "self")]), ("Ben", "note", [("objection", 1, True)])] + [("Dana", "note", [("disposition", 1, "Ben", o, "Dana", False)]) for o in seq]
            self.assertEqual(rows(cv_state(msgs))["Ben"] == "human-resolved", seq[-1] in ("dropped", "accepted"), seq)
        base = [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own")]
        for seq in itertools.chain.from_iterable(itertools.product(("waived", "required"), repeat=n) for n in (1, 2, 3)):
            msgs = base + [S_disp("Dana", "S1", o) for o in seq]
            self.assertEqual(wf_state(msgs)["steps"]["S1"]["ready"], seq[-1] == "waived", seq)

    def test_M12_no_sequence_of_non_owner_step_lines_changes_any_steps_owner_or_status(self):
        rng = random.Random(12)
        for _ in range(250):
            msgs = perturb(rng, wf_skeleton(), rand_wf_symbol, 3)
            for _ in range(8):
                before = {a: (st["owner"], st["status"]) for a, st in wf_state(msgs)["steps"].items()}
                cand = rand_wf_symbol(rng)
                ev = cand[2][0] if cand[2] else None
                if not ev or ev[0] != "step" or ev[1] in before and cand[0].lower() == before[ev[1]][0].lower():
                    continue
                msgs = msgs + [cand]
                after = {a: (st["owner"], st["status"]) for a, st in wf_state(msgs)["steps"].items()}
                self.assertEqual({a: v for a, v in after.items() if a in before}, before, (msgs[-1],))

    def test_M13_a_handoff_line_never_yields_peer_credit_whatever_it_carries(self):
        base = [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own")]
        for newowner in ("Ben", "Cleo"):
            for conf in (None, "own", "taken-on-word", ("peer", "Ben"), ("peer", "Cleo"), ("peer", "Ada")):
                s = wf_state(base + [S_step("Ada", "handoff", "S1", newowner, [], "done", conf or "own", True)] if conf is None else
                             base + [S_step("Ada", "handoff", "S1", newowner, [], "done", conf, True)])
                st = s["steps"]["S1"]
                self.assertEqual((st["owner"], st["peer"], st["ready"]), (newowner, False, False), (newowner, conf))


if __name__ == "__main__":
    unittest.main(verbosity=2)
