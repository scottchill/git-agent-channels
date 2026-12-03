"""Test kit for the convergence and workflow flavors (see docs/flavors.md): document builders, event
renderers, two deliberately naive ORACLES (separate code from channelctl.py, transcribing the design's tables 5.2, 7.2, 7.3, 7.4), and
the trace alphabets. Neutral names only: participants Ada, Ben, Cleo; human Dana; outsider Zed."""
import collections, itertools, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channelctl as cc  # noqa: E402

NAMES = ("Ada", "Ben", "Cleo")


def status_block(last, closed=False, needs="false", omit=()):
    keys = [("lock_holder", "none"), ("lock_acquired_at", "null"), ("lock_ttl_minutes", "10"), ("last_message", str(last)), ("needs_human_resolution", needs)]
    lines = ["%s: %s" % kv for kv in keys if kv[0] not in omit]
    if closed:
        lines.append("state: closed")
    return "## Status\n\n```\n" + "\n".join(lines) + "\n```\n"


def channel(flavor, msgs, roster="Ada, Ben, Cleo", humans="Dana", coordinator=None, cap=None, closed=False, needs="false", omit=(), header_extra=""):
    """msgs: [(author, kind or None, [body lines])] numbered from 1."""
    h = ["# Test channel", ""]
    if roster is not None:
        h.append("participants: %s" % roster)
    if flavor:
        h.append("flavor: %s" % flavor)
    if humans:
        h.append("humans: %s" % humans)
    if coordinator is not None:
        h.append("coordinator: %s" % coordinator)
    if cap is not None:
        h.append("message_cap: %s" % cap)
    out = "\n".join(h) + "\n" + header_extra + "\n" + status_block(len(msgs), closed, needs, omit) + "\n---\n\n## Conversation\n\n"
    for n, (who, kind, lines) in enumerate(msgs, 1):
        out += "### Message %d — %s — 2026-11-01T10:%02d\n" % (n, who, n % 60)
        out += ("kind: %s\n" % kind if kind else "") + "".join(ln + "\n" for ln in lines) + "\n"
    return out


def cv(msgs, **kw):
    return cc.convergence_derive(channel("convergence", msgs, **kw))


def wf(msgs, **kw):
    kw.setdefault("coordinator", "Cleo")
    return cc.workflow_derive(channel("workflow", msgs, **kw))


def rv(msgs, **kw):
    return cc.review_derive(channel("review", msgs, **kw))


def diag_ids(s):
    return collections.Counter(i for i, _ in s["diag"])


def diag_text(s, i):
    return " || ".join(d for k, d in s["diag"] if k == i)


def decision(s, n):
    return next(d for d in s["decisions"] if d["n"] == n)


def rows(s, n=1):
    return {r["name"]: r["state"] for r in decision(s, n)["rows"]}


# ---- event renderers (structured trace -> message body lines) ----

def r_cv(ev, n):
    op = ev[0]

    def T(t):
        return "#%d" % (n if t == "self" else t)
    if op == "signoff":
        return "signoff: %s" % T(ev[1])
    if op in ("abstain", "objection"):
        return "%s: %s%s" % (op, T(ev[1]), " | reason: because" if ev[2] else "")
    if op == "supersedes":
        return "supersedes: " + ", ".join(T(t) for t in ev[1])
    if op == "withdrawn":
        return "withdrawn: %s | reason: changed my mind" % T(ev[1])
    _, t, who, outcome, human, quote = ev
    return "disposition: %s | participant: %s | outcome: %s | human: %s%s" % (T(t), who, outcome, human, ' | quote: "the human said so"' if quote else "")


def r_wf(ev, n=None):
    if ev[0] == "step":
        _, sid, owner, deps, status, conf, how = ev
        parts = ["step: %s" % sid, "owner: %s" % owner]
        if deps is not None:
            parts.append("depends_on: %s" % (",".join(deps) if deps else "-"))
        parts.append("status: %s" % status)
        if conf:
            parts.append("confirmed: " + ("peer(%s)" % conf[1] if isinstance(conf, tuple) else conf))
        if how:
            parts.append("how: re-read it")
        return " | ".join(parts)
    _, sid, outcome, human, quote = ev
    return "disposition: %s | outcome: %s | human: %s%s" % (sid, outcome, human, ' | quote: "the human said so"' if quote else "")


def render_cv(msgs, **kw):
    return channel("convergence", [(a, k, [r_cv(e, n) for e in evs]) for n, (a, k, evs) in enumerate(msgs, 1)], **kw)


def render_wf(msgs, **kw):
    kw.setdefault("coordinator", "Cleo")
    return channel("workflow", [(a, k, [r_wf(e) for e in evs]) for n, (a, k, evs) in enumerate(msgs, 1)], **kw)


# ---- the oracles: naive transcriptions of the design's tables, no shared code with channelctl.py ----

def low(s):
    return s.lower()


CV_VOCAB = ("proposal", "objection", "evidence", "question", "decision", "signoff", "closeout", "note")
WF_VOCAB = ("plan", "claim", "progress", "done", "verify", "blocked", "handoff", "closeout", "note")


def cap_of(cap):
    """(valid cap or None, is the declared value invalid): a message_cap header is a positive integer of at most nine digits."""
    if cap is None:
        return None, False
    s = str(cap)
    import re as _re
    return (int(s), False) if _re.fullmatch(r"[0-9]{1,9}", s) and int(s) > 0 else (None, True)


def oracle_cv(msgs, roster=NAMES, humans=("Dana",), closed=False, needs="false", cap=None):
    R, H = [low(x) for x in roster], [low(x) for x in humans]
    dec, cv3, cv2, clock, closeout, noops, disp_lines = {}, 0, 0, 0, False, [], 0
    for n, (author, kind, events) in enumerate(msgs, 1):
        if kind == "closeout":
            closeout = True
        if kind is not None and kind not in CV_VOCAB:
            cv2 += 1
        if kind == "decision":
            if low(author) in R:
                dec[n] = {"by": author, "ended": False, "log": []}
            else:
                cv3 += 1
        for k, ev in enumerate(events):
            clock += 1
            op = ev[0]
            disp_lines += op == "disposition"
            if op in ("signoff", "abstain", "objection"):
                t = n if ev[1] == "self" else ev[1]
                if not (t in dec and t <= n and low(author) in R):
                    cv3 += 1
                    noops.append((n - 1, k))
                    continue
                reason = True if op == "signoff" else ev[2]
                if op != "signoff" and not reason:
                    cv3 += 1
                dec[t]["log"].append((clock, "stance", low(author), op, reason))
            elif op == "supersedes":
                for t in ev[1]:
                    t = n if t == "self" else t
                    if not (n in dec and t in dec and t < n):
                        cv3 += 1
                        noops.append((n - 1, k))
                    else:
                        dec[t]["ended"] = True
            elif op == "withdrawn":
                t = n if ev[1] == "self" else ev[1]
                if t not in dec or low(author) != low(dec[t]["by"]):
                    cv3 += 1
                    noops.append((n - 1, k))
                else:
                    dec[t]["ended"] = True
            else:
                _, t, who, outcome, human, quote = ev
                t = n if t == "self" else t
                ok = t in dec and low(who) in R and outcome in ("dropped", "accepted", "insisted") and low(human) in H and (low(author) == low(human) or quote)
                if ok and outcome == "accepted":
                    sts = [e for e in dec[t]["log"] if e[1] == "stance" and e[2] == low(who)]
                    ok = bool(sts) and (sts[-1][3] == "objection" or (sts[-1][3] == "abstain" and not sts[-1][4]))
                if not ok:
                    cv3 += 1
                    noops.append((n - 1, k))
                    continue
                dec[t]["log"].append((clock, "disp", low(who), outcome))
    res = {}
    for t, d in dec.items():
        per = {}
        for name in roster:
            sts = [e for e in d["log"] if e[1] == "stance" and e[2] == low(name)]
            dps = [e for e in d["log"] if e[1] == "disp" and e[2] == low(name)]
            s, dp = (sts[-1] if sts else None), (dps[-1] if dps else None)
            if s and s[3] == "signoff":
                per[name] = True
            elif s and s[3] == "abstain" and s[4]:
                per[name] = True
            else:
                per[name] = bool(dp and dp[3] in ("dropped", "accepted") and (s is None or dp[0] > s[0]))
        res[t] = (not d["ended"], all(per.values()), per)
    live = [t for t in res if res[t][0]]
    roster_ok = len(roster) > 0 and len(set(R)) == len(R)
    ready = roster_ok and needs == "false" and bool(live) and all(res[t][1] for t in live)
    capv, cap_bad = cap_of(cap)
    closing = closeout or closed
    ids = collections.Counter({"CV1": (not roster_ok) + cap_bad + bool(disp_lines and not humans), "CV2": cv2, "CV3": cv3,
                               "CV4": (closeout != closed) + (not ready) if closing else 0, "CV5": int(bool(capv and not closed and len(msgs) >= capv))})
    return {"decisions": res, "ready": ready, "terminal": ready and closeout and closed, "CV3": cv3, "CV2": cv2, "noops": noops, "ids": ids}


def fp_cv(s):
    """The comparable fingerprint of an implementation state."""
    return {d["n"]: (d["live"], d["ready"], {r["name"]: r["ok"] for r in d["rows"]}) for d in s["decisions"]}, s["ready_to_close"], s["terminal"]


def oracle_wf(msgs, roster=NAMES, humans=("Dana",), coordinator="Cleo", closed=False, needs="false", cap=None):
    """coordinator: a name, "" (declared but empty) or None (header absent: the author of message 1)."""
    R, H = [low(x) for x in roster], [low(x) for x in humans]
    if coordinator is None:
        coordinator = msgs[0][0] if msgs else None
    coord_ok = coordinator is not None and low(coordinator) in R
    steps, counts, noops, clock, closeouts, disp_lines, wf2 = {}, collections.Counter(), [], 0, [], 0, 0

    def waived(S):
        return bool(S["disp"] and S["disp"][1] == "waived" and S["disp"][0] > S["rev"])

    def ready(sid):
        S = steps.get(sid)
        return bool(S and S["status"] == "done" and (S["peer"] or waived(S)))
    for n, (author, kind, events) in enumerate(msgs, 1):
        if kind == "closeout":
            closeouts.append(author)
        if kind is not None and kind not in WF_VOCAB:
            wf2 += 1
        for k, ev in enumerate(events):
            clock += 1
            disp_lines += ev[0] == "disp"
            if ev[0] == "disp":
                _, sid, outcome, human, quote = ev
                if sid in steps and outcome in ("waived", "required") and low(human) in H and (low(author) == low(human) or quote):
                    steps[sid]["disp"] = (clock, outcome)
                else:
                    counts["WF5"] += 1
                    noops.append((n - 1, k))
                continue
            _, sid, owner, deps, status, conf, how = ev
            if low(owner) not in R or (status == "done" and conf is None):
                counts["WF3"] += 1
                noops.append((n - 1, k))
                continue
            d = frozenset(deps or [])
            S = steps.get(sid)
            if S is None:
                cls, ok = "CREATE", (kind == "plan" and (status == "pending" or low(author) == low(owner)))
            elif low(owner) != low(S["owner"]):
                cls, ok = "HANDOFF", (kind == "handoff" and low(author) == low(S["owner"]) and status == S["status"] and d == S["deps"])
            elif d != S["deps"]:
                cls, ok = "PLAN", (kind == "plan" and (low(author) == low(S["owner"]) or (coord_ok and low(author) == low(coordinator))) and status == S["status"])
            elif low(author) == low(S["owner"]):
                cls, ok = "OWN", True
            else:
                cls = "PEER"
                ok = (S["status"] == "done" and status == "done" and isinstance(conf, tuple) and low(conf[1]) == low(author)
                      and low(author) in R and low(author) not in S["seen"])
            if not ok:
                counts["WF4"] += 1
                noops.append((n - 1, k))
                continue
            if cls != "PEER" and status in ("claimed", "done") and (S is None or S["status"] != status):
                if any(not ready(x) for x in d):
                    counts["WF4"] += 1
            if cls == "CREATE":
                S = steps[sid] = {"seen": {low(owner)}, "disp": None, "rev": 0, "peer": False, "nrev": 0}
            if cls == "HANDOFF":
                S["seen"].add(low(owner))
            S["owner"], S["deps"], S["status"] = owner, d, status
            if cls == "PEER":
                S["peer"] = True
                if not how:
                    counts["WF5"] += 1
            else:
                S["peer"], S["rev"] = False, clock
                S["nrev"] += 1
                if isinstance(conf, tuple):
                    counts["WF5"] += 1
    ids = list(steps)
    unknown = [(a, b) for a in ids for b in steps[a]["deps"] if b not in steps]
    counts["WF6"] += len(unknown)
    reach = {a: {b for b in steps[a]["deps"] if b in steps} for a in ids}
    for m in ids:
        for a in ids:
            if m in reach[a]:
                reach[a] |= reach[m]
    cyc = [a for a in ids if a in reach[a]]
    seen, comps = set(), 0
    for a in sorted(cyc):
        if a not in seen:
            comps += 1
            seen |= {b for b in cyc if b in reach[a] and a in reach[b]} | {a}
    counts["WF6"] += comps
    roster_ok = len(roster) > 0 and len(set(R)) == len(R)
    ready_all = bool(ids) and all(ready(a) for a in ids)
    rtc = roster_ok and needs == "false" and coord_ok and not unknown and not cyc and ready_all
    coord_closeout = coordinator is not None and any(low(a) == low(coordinator) for a in closeouts)
    per = {a: (steps[a]["owner"], steps[a]["status"], tuple(sorted(steps[a]["deps"])), ready(a), steps[a]["peer"], waived(steps[a]),
               steps[a]["nrev"], tuple(sorted(steps[a]["seen"]))) for a in ids}
    capv, cap_bad = cap_of(cap)
    closing = bool(closeouts) or closed
    counts["WF1"] = (not roster_ok) + (not coord_ok) + cap_bad + bool(disp_lines and not humans)
    counts["WF2"] = wf2
    counts["WF7"] = ((bool(closeouts) != closed) + bool(closeouts and not coord_closeout) + (not rtc)) if closing else 0
    counts["WF8"] = int(bool(capv and not closed and len(msgs) >= capv))
    return {"steps": per, "ready": rtc, "terminal": rtc and coord_closeout and closed, "counts": counts, "noops": noops}


def fp_wf(s):
    return ({a: (st["owner"], st["status"], tuple(sorted(st["deps"])), st["ready"], st["peer"], st["waived"], st["revision"], tuple(sorted(st["owners_seen"])))
             for a, st in s["steps"].items()}, s["ready_to_close"], s["terminal"])


# ---- trace alphabets: message-level symbols (author, kind, [events]) ----

def conv_alphabet(full):
    S = [("Ada", "decision", []), ("Zed", "decision", []), ("Ben", "note", []), ("Ada", "decision", [("signoff", "self")]),
         ("Ada", "decision", [("supersedes", [1])]), ("Ben", "decision", [("supersedes", [1, 2])]), ("Ada", "closeout", []),
         ("Ben", "reply", []), ("Ben", None, []), ("Ben", "evidence", []), ("Ben", "proposal", []), ("Cleo", "question", []), ("Cleo", "objection", []), ("Cleo", "signoff", [])]
    authors = ("Ada", "Ben", "Cleo", "Zed") if full else ("Ada", "Ben", "Zed")
    stances = [("signoff",), ("abstain", True), ("abstain", False), ("objection", True), ("objection", False)] if full else [("signoff",), ("abstain", False), ("objection", True)]
    for a in authors:
        for st in stances:
            for t in (1, 2):
                S.append((a, "note", [(st[0], t) + st[1:]]))
    for a in ("Ada", "Ben", "Zed"):
        for t in ((1, 2) if full else (1,)):
            S.append((a, "note", [("withdrawn", t)]))
    relays = [("Dana", "Dana", False), ("Ada", "Dana", True), ("Ada", "Dana", False), ("Ada", "Mal", True)]
    if full:
        combos = [(who, o, r) for who in ("Ben", "Cleo", "Zed") for o in ("dropped", "accepted", "insisted") for r in relays]
        targets = (1, 2)
    else:
        combos = [("Ben", o, r) for o in ("dropped", "accepted", "insisted") for r in relays[:2]] + [("Ben", "dropped", relays[2]), ("Ben", "dropped", relays[3]), ("Cleo", "dropped", relays[0])]
        targets = (1,)
    for t in targets:
        for who, o, (relay, human, quote) in combos:
            S.append((relay, "note", [("disposition", t, who, o, human, quote)]))
    return S


def S_step(author, kind, sid, owner, deps, status, conf=None, how=False):
    return (author, kind, [("step", sid, owner, deps, status, conf, how)])


def S_disp(author, sid, outcome, human="Dana", quote=False):
    return (author, "note", [("disp", sid, outcome, human, quote)])


def wf_alphabet(full):
    S = [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ben", "note", "S1", "Ada", [], "pending"),
         S_step("Ada", "claim", "S1", "Ada", [], "claimed"), S_step("Ben", "note", "S1", "Ada", [], "claimed"),
         S_step("Ada", "done", "S1", "Ada", [], "done", "own"), S_step("Ada", "done", "S1", "Ada", [], "done", ("peer", "Ben")),
         S_step("Ben", "verify", "S1", "Ada", [], "done", ("peer", "Ben"), True), S_step("Ben", "verify", "S1", "Ada", [], "done", ("peer", "Ben")),
         S_step("Ben", "verify", "S1", "Ada", [], "done", ("peer", "Ada"), True), S_step("Cleo", "verify", "S1", "Ada", [], "done", ("peer", "Cleo"), True),
         S_step("Zed", "verify", "S1", "Ada", [], "done", ("peer", "Zed"), True),
         S_step("Ada", "handoff", "S1", "Ben", [], "claimed"), S_step("Ada", "handoff", "S1", "Ben", [], "done", "own"), S_step("Ada", "handoff", "S1", "Ben", [], "pending"),
         S_step("Ada", "note", "S1", "Ben", [], "claimed"), S_step("Ben", "handoff", "S1", "Cleo", [], "claimed"),
         S_step("Ben", "handoff", "S1", "Ada", [], "done", ("peer", "Cleo"), True),
         S_step("Ada", "plan", "S1", "Ada", ["S2"], "pending"), S_step("Cleo", "plan", "S1", "Ada", ["S2"], "claimed"), S_step("Ben", "plan", "S1", "Ada", ["S2"], "pending"),
         S_step("Ada", "verify", "S1", "Ben", [], "done", ("peer", "Ada"), True), S_step("Cleo", "verify", "S1", "Ben", [], "done", ("peer", "Cleo"), True),
         S_step("Ben", "handoff", "S1", "Ada", [], "done", "own"), S_step("Ada", "handoff", "S1", "Cleo", [], "done", "own"),
         S_step("Ada", "note", "S1", "Ada", ["S2"], "claimed"),
         S_step("Ben", "plan", "S2", "Ben", ["S1"], "pending"), S_step("Ben", "claim", "S2", "Ben", ["S1"], "claimed"), S_step("Ben", "done", "S2", "Ben", ["S1"], "done", "own"),
         S_step("Ada", "verify", "S2", "Ben", ["S1"], "done", ("peer", "Ada"), True), S_step("Ben", "done", "S2", "Ben", ["S1"], "done", "taken-on-word"),
         S_step("Ada", "plan", "S2", "Zed", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done"),
         S_disp("Dana", "S1", "waived"), S_disp("Ada", "S1", "waived", "Dana", True), S_disp("Ada", "S1", "waived", "Dana", False), S_disp("Dana", "S1", "required"),
         S_disp("Ada", "S2", "waived", "Mal", True), S_disp("Dana", "S2", "waived"),
         ("Cleo", "closeout", []), ("Ada", "closeout", []), ("Ben", "progress", []), ("Ben", "blocked", []), ("Ben", "gossip", []), ("Ada", "claim", []), ("Ada", None, [])]
    if full:
        S += [S_step("Ben", "claim", "S3", "Ben", ["S1", "S2"], "claimed"), S_step("Cleo", "plan", "S3", "Cleo", ["S3"], "pending"), S_step("Cleo", "plan", "S2", "Ben", ["S3"], "pending"),
              S_step("Ada", "plan", "S3", "Ada", ["S9"], "pending"), S_step("Cleo", "verify", "S3", "Ada", [], "done", ("peer", "Cleo"), True)]
    return S


def rand_conv_symbol(rng):
    return rng.choice(conv_alphabet(True))


def rand_wf_symbol(rng):
    if rng.random() < 0.4:
        return rng.choice(wf_alphabet(True))
    sid = rng.choice(("S1", "S2", "S3"))
    owner = rng.choice(("Ada", "Ben", "Cleo", "Zed"))
    author = rng.choice(("Ada", "Ben", "Cleo", "Zed"))
    kind = rng.choice(("note", "plan", "handoff", "claim", "done", "verify"))
    deps = rng.choice((None, [], ["S1"], ["S2"], ["S1", "S2"], ["S3"], ["S9"]))
    status = rng.choice(("pending", "claimed", "done", "blocked"))
    conf = rng.choice((None, "own", "taken-on-word", ("peer", "Ada"), ("peer", "Ben"), ("peer", "Cleo")))
    return S_step(author, kind, sid, owner, deps, status, conf, rng.random() < 0.6)


def conv_skeleton():
    """A channel that is ready to close and closed: perturbations of it exercise the terminal predicate (random traces rarely reach it)."""
    return [("Ada", "decision", [("signoff", "self")]), ("Ben", "note", [("signoff", 1)]), ("Cleo", "note", [("signoff", 1)]), ("Ada", "closeout", [])]


def wf_skeleton():
    return [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own"),
            S_step("Ben", "verify", "S1", "Ada", [], "done", ("peer", "Ben"), True), S_step("Ben", "plan", "S2", "Ben", ["S1"], "pending"),
            S_step("Ben", "done", "S2", "Ben", ["S1"], "done", "own"), S_disp("Dana", "S2", "waived"), ("Cleo", "closeout", [])]


def wf_skeleton_chain():
    """Ownership chain Ada -> Ben -> Ada -> Cleo with `done` kept at each hand-off: a restate by anyone who ever owned the step must be refused."""
    return [S_step("Ada", "plan", "S1", "Ada", [], "pending"), S_step("Ada", "done", "S1", "Ada", [], "done", "own"),
            S_step("Ada", "handoff", "S1", "Ben", [], "done", "own"), S_step("Ben", "handoff", "S1", "Ada", [], "done", "own"),
            S_step("Ada", "handoff", "S1", "Cleo", [], "done", "own"), S_step("Ben", "verify", "S1", "Cleo", [], "done", ("peer", "Ben"), True),
            ("Cleo", "closeout", [])]


def perturb(rng, skeleton, symbol, k):
    """Insert up to k random symbols at random positions after message 1 (so message 1 keeps its role)."""
    msgs = list(skeleton)
    for _ in range(rng.randint(0, k)):
        msgs.insert(rng.randint(1, len(msgs)), symbol(rng))
    return msgs
