#!/usr/bin/env python3
"""channelctl v0.12 -- validator and session-start inbox for multi-agent coordination channel files.

Subcommands
  validate FILE              static checks on a channel file's current content
  history  FILE              replay every git commit that touched FILE (retrospective); for a `flavor: standing` file: the two-snapshot commit check (SH1-SH8)
  precommit [--msg-file F]   check what is STAGED right now (the forward-run / hook entry point); also the standing commit check for a staged standing file, archive or index
  staged   FILE              enforce-style scope check: staged diff touches only FILE
  inbox --me NAME [--mark-read]   which channels name me, are they open, and is last_message beyond my untracked baseline
                             (.read-state.json). No baseline yet = everything unread. Channels without a `participants:` line in the
                             first 15 lines are listed as UNCLASSIFIED (cannot be matched to anyone).
  wait FILE [--baseline N]   polling in ONE command (run it async after you post): pulls (fast-forward ONLY, never a merge) every --interval s and exits 0 the moment
                             last_message/highest message differs from the baseline, 3 on timeout (default 180 min), 4 (DIVERGED) if this clone holds unpushed commits
                             origin lacks (typically a rejected lock claim: run `drop-claim` first). Pass --baseline
                             with the last_message you have read - if the channel already moved, it returns immediately.
                             --watch-lock also wakes on a lock_holder change (parsed from the ## Status block only).
                             --until stances (`flavor: convergence` only; exit 2 otherwise): ignore intermediate changes and block until every live decision has
                             a usable stance from every participant (or the channel is closed), then print the digest and exit 0; on timeout (3) print who
                             still owes and a ready re-invocation prompt for each. It does NOT ignore a stance that cannot count (an objection, or an abstain
                             without a reason) posted after --baseline (default: the last message when the wait starts): it stops with the digest and exit 6,
                             because that decision cannot complete until someone answers it (typically the decision's author: revise, supersede, withdraw).
                             Use it to wait on OTHER people's stances to your own decision; whoever owes a stance or a reply should use the default mode.
  drop-claim [--me NAME]     safe recovery after a REJECTED lock-claim push: verifies the fetch succeeded, your only unpushed commit is `lock: <you> composing`
                             (you = --me, else the first word of git config user.name), that commit changed exactly one channel file, and nothing is
                             staged, then `git reset --keep origin/<branch>` (never a merge, never --hard). Refuses (exit 2) otherwise - then stop and ask your human.
  ledger FILE [--summary]    read-only digest of a channel, derived from its message lines: Status, messages per author, last post per author, then the
                             flavor's digest. Untyped, research (and unknown/registered-but-unbuilt flavors): findings by state (peer-verified / partial-only /
                             unverified / withdrawn / disputed), by lane, highest F and P, and whether the last synthesis cites only peer-verified findings
                             (docs/flavors.md, research). `flavor: convergence`: one line per decision (signed / human-resolved / pending / objects), who owes a
                             stance, ready-to-close and terminal. `flavor: workflow`: coordinator, steps with owner/deps/confirmation, steps ready to claim,
                             steps awaiting confirmation, ready-to-close and terminal. `flavor: review`: the request (artifact, revision, pre-registered criteria),
                             declared models and each reviewer's independence label (RV2 checks only the author of the counted verdict), one line per finding (open /
                             fixed and verified / accepted / rejected; a verification by a reviewer who is not independent says so), blocking findings without a disposition or
                             verification, the verdict, ready-to-close and terminal. The typed digests also print a "Needs attention" block while the channel is
                             open: each roster member the channel is waiting on (a decision stance, a step to claim or finish, or a name in the Status
                             `awaiting:` line), what each last DECLARED about `polling:` (an assertion), their last post, and a ready-to-paste re-invocation
                             prompt for the human for everyone who has not declared `polling: yes`. Also the rejoin digest (protocol "Going quiet and rejoining").
                             Per-finding table unless --summary. Never modifies anything; always exit 0.
Global: --log PATH  append one JSON record per check;  --mode observe|enforce  (precommit; default observe:
        report + log, always exit 0.  enforce: exit 1 on any FAIL);  --channel-dir DIR (repeatable) -- which repo-relative
        directories hold channels. Otherwise $CHANNELCTL_CHANNEL_DIR, then <repo>/.channelctl.json {"channel_dirs": [...]},
        then use `channels/`. Nested scope folders and README.md are handled.

Checks: C1 numbering / C1b append-only (a declared `repair_of:` line exempts), C1w timestamps, C2 staleness
statement (presence, and verified against the preceding state when it cites a message number), C3 commit scope,
C4 structure, C5 lock discipline (matching claim before a message; claim-over-held-lock warning), C6 no message appended to a closed channel.
Flavors (`flavor: NAME` in the header region: the first 15 lines, ending early at the first `## ` heading or `### Message` line; ADVISORY - flavor
results are PASS, INFO or WARN, never FAIL, never change the exit code, and run only by `validate` after every core check; an unknown flavor name
warns FL). `research`: R1 header (time_box_until, message_cap), R2 `kind:` vocabulary,
R3 findings well-formed with unique ids, R4 verify/challenge/resolve references (no self-verification), R5 synthesis cites only peer-verified undisputed
findings, R6 time box / message cap, R7 closed channel has a synthesis, R8 `polling:` declared in each author's first message
(docs/flavors.md, research). `convergence` (typed, opt-in): CV1 header, CV2 kinds, CV3 typed lines (stances, supersession,
withdrawal, human dispositions), CV4 closing state, CV5 message cap, CV6 polling gap: a participant who owes something and has not declared `polling: yes`
(docs/flavors.md, convergence). `workflow`: WF1 header, WF2 kinds,
WF3 step-line validity, WF4 transition classes and ordering, WF5 confirmations and dispositions, WF6 dependency graph, WF7 closing state, WF8 message cap,
WF9 polling gap (docs/flavors.md, workflow). `review` (typed, opt-in): RV1 header, RV2 independence (the author of the current counted verdict, the last one, declared a `model:` that differs from the requester's,
both in time; every other reviewer is labelled in the ledger, not checked), RV3 pre-registration (a request fixes the criteria and names the artifact and its revision before any finding), RV4 kinds,
RV5 typed-line validity, RV6 finding transitions (create / respond / revise / verify), human dispositions, RV7 the verdict covers every criterion and agrees
with the findings, RV8 closing state, RV9 message cap, RV10 polling gap (docs/flavors.md, review). `standing` (per-party tables, no lock,
never closed): SG1 header (participants, lifecycle, archive_threshold, archive and archive_index), SG2 one `## Updates from <name>` section per participant with its
table, SG3 entry rows (orphan text, malformed rows, detached entries, Author column, future dates), SG4 archive due, SG5 archive integrity (the header-named archive
and index files), SG6 the `*Last updated:*` footer against the newest entry, SG7 the Author column when `authorship: column` is declared (docs/flavors.md, standing).
See docs/protocol.md section 10 and docs/flavors.md. Stdlib only. Only three commands change anything: `wait` runs a fast-forward-only `git pull`; `drop-claim` runs `git fetch origin` and then `git reset --keep`; `inbox --mark-read` writes the baseline file (by default the untracked .read-state.json in the repository root; --state-file names another path). Every other command is read-only (apart from the optional --log file).
"""
import argparse, collections, copy, datetime, hashlib, json, os, posixpath, re, subprocess, sys

VERSION = "0.12"


def to_int(s):
    """int() of a digit string that can neither raise nor stall: saturates at 10**9 (a 5,000-digit number is never a real message number)."""
    return int(s) if len(s) <= 9 else 10 ** 9


def is_num(s):
    """An ASCII digit string (str.isdigit() also accepts characters such as a superscript two, which int() rejects)."""
    return bool(re.fullmatch(r"[0-9]+", s or ""))


def read_text(path, errors="strict"):
    """The text of a file, UTF-8, with the file closed again (a bare `open(...).read()` leaves that to the garbage collector)."""
    with open(path, encoding="utf-8", errors=errors) as fh:
        return fh.read()


MSG_RE = re.compile(r"^### Message (\d+) — (.+?) — (\d{4}-\d\d-\d\dT\d\d:\d\d)\s*$")
STALE_RE = re.compile(r"(no new messages|nothing (has )?changed|re-?read check|new messages? #?\d+|since #?\d+|highest message (is )?(still )?#?\d+|last_message)", re.I)
CLAIM_RE = re.compile(r"(?:since|replying to)\s+#?(\d+)(?!\d|[-:/.]\d)|(?:still|is|through)\s+#(\d+)|highest message(?: is)?(?: still)?\s+#?(\d+)", re.I)  # a bare number after is/still/through ("the suite is 507 tests") and a date or time after since are not message numbers
ACK_NEW_RE = re.compile(r"(?<!no )new messages? (?:#?\d+|arrived|landed|appeared)", re.I)
LOCK_SUBJ_RE = re.compile(r"^lock:\s*([^:]+?)\s+composing\b", re.I)
MSG_SUBJ_RE = re.compile(r"^msg\s+(\d+):\s*(.*)$", re.I)


def subject_name(s):
    """A participant name as a commit subject writes it: a trailing parenthesis such as `(agent)` removed, spaces collapsed, lower case."""
    return re.sub(r"\s+", " ", re.sub(r"\s*\([^)]*\)\s*$", "", s.strip())).lower()


def msg_subject_author(rest, authors):
    """The name a `msg N: <Name> ...` subject starts with: the longest of the new messages' complete author names that the text starts with at a word
    boundary (so a name of several words is read whole and one word of it is not the name); else the first word."""
    low = rest.lower()
    for c in sorted({subject_name(a) for a in authors}, key=len, reverse=True):
        if c and low.startswith(c) and (len(low) == len(c) or not low[len(c)].isalnum()):
            return c
    first = re.match(r"[^\s:]+", rest)
    return first.group(0).lower() if first else ""
KEYS = ["lock_holder", "lock_acquired_at", "lock_ttl_minutes", "last_message", "needs_human_resolution"]
CHANNEL_DIR_CANDIDATES = ["channels/"]  # the default when nothing is configured


def channel_dirs(repo, cli_dirs=None):
    """Directories (repo-relative, trailing slash) whose *.md files are channels.
    Precedence: --channel-dir (repeatable) > $CHANNELCTL_CHANNEL_DIR (os.pathsep-separated) > <repo>/.channelctl.json
    {"channel_dirs": [...]} > the first existing of CHANNEL_DIR_CANDIDATES (all existing ones are used)."""
    def norm(d):
        d = d.replace("\\", "/").strip("/")
        return d + "/" if d else ""
    if cli_dirs:
        return [norm(d) for d in cli_dirs]
    env = os.environ.get("CHANNELCTL_CHANNEL_DIR")
    if env:
        return [norm(d) for d in env.split(os.pathsep) if d.strip()]
    cfg = os.path.join(repo, ".channelctl.json")
    if os.path.exists(cfg):
        with open(cfg, encoding="utf-8") as fh:
            dirs = json.load(fh).get("channel_dirs") or []
        if dirs:
            return [norm(d) for d in dirs]
    found = [d for d in CHANNEL_DIR_CANDIDATES if os.path.isdir(os.path.join(repo, d))]
    return found or list(CHANNEL_DIR_CANDIDATES)


def is_channel_path(rel, dirs):
    base = rel.rsplit("/", 1)[-1].lower()
    return rel.endswith(".md") and base != "readme.md" and any(rel.startswith(d) for d in dirs)


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def utc_now():
    """The current time as a naive UTC datetime: every time written in a channel is UTC (docs/protocol.md section 3), so every comparison with 'now' is too."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


PULL_TIMEOUT_SECONDS = 120


def pull_ff_only(repo):
    """The fast-forward-only `git pull` of the polling loops: it never waits on a credential prompt and never outlives PULL_TIMEOUT_SECONDS.
    Returns (ok, git's own error line: the first one that starts with fatal: or error:, else the first line of its output)."""
    try:
        r = subprocess.run(["git", "-C", repo, "pull", "-q", "--ff-only"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), timeout=PULL_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return False, "git pull did not finish within %d seconds" % PULL_TIMEOUT_SECONDS
    if r.returncode == 0:
        return True, ""
    lines = [x.strip() for x in (r.stderr or "").strip().splitlines() if x.strip()]
    reasons = [x for x in lines if x.startswith(("fatal:", "error:"))]  # git's own verdict line, not the advice that follows it
    return False, (reasons or lines or ["git pull exited %d" % r.returncode])[0].rstrip(".")


def pull_note(pulls, failed, last_err):
    """What a polling loop adds to its TIMEOUT line so that a loop that never reached the remote cannot read as a quiet channel."""
    if not failed:
        return ""
    return " %d of %d pulls failed (last: %s): %s." % (failed, pulls, last_err, "the remote was never read" if failed == pulls else "the remote was read only some of the time")


def blob(repo, rev, relpath):
    """rev like 'HEAD' or a sha; rev == '' reads the index (staged) version."""
    spec = "%s:%s" % (rev, relpath)
    r = subprocess.run(["git", "-C", repo, "show", spec], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else None


def parse(text):
    lines = text.splitlines()
    in_fence = in_conv = False
    status_open = status_done = in_status_fence = False
    status_lines, msgs, cur, fence_marks, bad = [], [], None, 0, []
    for i, ln in enumerate(lines):
        if ln.startswith("```"):
            in_fence = not in_fence
            fence_marks += 1
            if status_open and not status_done:
                if in_status_fence:
                    status_done = True
                else:
                    in_status_fence = True
            continue
        if not in_fence and ln.startswith("## "):
            h = ln[3:].strip().lower()
            # Once inside `## Conversation`, only the two fixed section headings end it; any other `## ` line is a sub-heading
            # inside a message body (a synthesis may use them) and stays body text.
            if not (in_conv and h not in ("conversation", "status")):
                in_conv = h == "conversation"
                status_open = h == "status"
                continue
        if status_open and in_status_fence and not status_done:
            status_lines.append(ln)
        if in_conv and not in_fence:
            m = MSG_RE.match(ln)
            if m:
                cur = {"n": to_int(m.group(1)), "author": m.group(2), "ts": m.group(3), "line": i + 1, "body": []}
                msgs.append(cur)
                continue
            if ln.startswith("### Message"):
                bad.append((i + 1, ln.strip()[:100]))  # a heading in the message form that MSG_RE does not accept: it is not a message, and the validator must say so
        if cur is not None and in_conv:
            cur["body"].append(ln)
    status = {}
    for ln in status_lines:
        if ":" in ln:
            k, v = ln.split(":", 1)
            status[k.strip()] = v.strip()
    for m in msgs:
        m["text"] = "\n".join(m["body"]).strip()
        m["raw"] = "\n".join(m["body"]).rstrip()  # body bytes modulo line endings and trailing blank lines
        m["hash"] = hashlib.sha256(m["raw"].encode()).hexdigest()[:12]
    return {"status": status, "msgs": msgs, "fences_balanced": not in_fence, "fence_marks": fence_marks, "bad_headings": bad}


def window(m):
    return m["text"][:400]


def repair_groups(head):
    """The number lists of the `repair_of:` lines in `head` (a line `repair_of: 3, #4`): linear, no regex backtracking on hostile lines."""
    out = []
    for ln in head.splitlines():
        m = re.match(r"^\s*repair_of\s*:(.*)$", ln, re.I)
        if m and m.group(1) and re.fullmatch(r"[#\d,\s]+", m.group(1)):
            out.append(m.group(1))
    return out


def declared_repairs_by_message(msgs):
    """[(message, {numbers it declares in repair_of})] for messages that declare any."""
    out = []
    for m in msgs:
        head = "\n".join(m["text"].splitlines()[:20])
        nums = set()
        for g in repair_groups(head):
            nums |= {to_int(x) for x in re.findall(r"\d+", g)}
        if nums:
            out.append((m, nums))
    return out


def declared_repairs(msgs):
    out = set()
    for _m, nums in declared_repairs_by_message(msgs):
        out |= nums
    return out


RESEARCH_KINDS = {"question", "scope", "source", "finding", "challenge", "verify", "synthesis", "note", "closeout"}
R_KIND_RE = re.compile(r"^\s*kind\s*:\s*([A-Za-z-]+)\s*$", re.I)
R_FINDING_RE = re.compile(r"^F(\d+)\s*:\s*(.+)$")
R_VERIFY_RE = re.compile(r"^verify\s+F(\d+)\s*:\s*(confirmed|refuted|partial)\b(.*)$", re.I)
R_CHALLENGE_RE = re.compile(r"^challenge\s+F(\d+)\s*:\s*(.+)$", re.I)
R_RESOLVE_RE = re.compile(r"^(resolved|withdrawn)\s+F(\d+)\s*:", re.I)
R_CITES_RE = re.compile(r"^cites\s*:\s*(.+)$", re.I)
R_POLL_RE = re.compile(r"^polling\s*:\s*(yes|no|untested)\b", re.I)
R_FRICTION_RE = re.compile(r"^P(\d+)\s*:")
R_EXTEND_RE = re.compile(r"^extend_time_box\s*:\s*(\d{4}-\d\d-\d\dT\d\d:\d\d)\s*$", re.I)
R_TS_FMT = "%Y-%m-%dT%H:%M"


def valid_ts(s):
    """True when `s` is a real date and time in the written form YYYY-MM-DDTHH:MM (month 1 to 12, a day the month has, hour 0 to 23, minute 0 to 59)."""
    try:
        datetime.datetime.strptime(s, R_TS_FMT)
    except ValueError:
        return False
    return len(s) == 16


def header_lines(text):
    """The header region: the first 15 lines, ending early at the first `## ` heading or `### Message` line, so a message body
    can never declare a flavor or a flavor header key (the header lines must be within fifteen lines of the top)."""
    out = []
    for ln in text.splitlines()[:15]:
        if ln.startswith("## ") or ln.startswith("### Message"):
            break
        out.append(ln)
    return out


def header_line_value(ln, key):
    """The text after `key:` on a header line, None when the line is not that key. Linear time (hostile lines of spaces must not stall it)."""
    m = re.match(r"^\s*(?:\*\*)?%s(?:\*\*)?\s*:(.*)$" % re.escape(key), ln, re.I)
    return None if m is None else m.group(1)


def strip_comment(v):
    """Drop a trailing ` # comment` (a `#` preceded by whitespace); a value that merely starts with `#` is kept. Linear time."""
    i = v.find("#")
    while i != -1:
        if i > 0 and v[i - 1].isspace():
            return v[:i].rstrip()
        i = v.find("#", i + 1)
    return v


def header_value(text, key):
    """Value of `key: value` in the header region."""
    for ln in header_lines(text):
        v = header_line_value(ln, key)
        if v:
            return strip_comment(v.strip()).strip()
    return None


def header_raw(text, key):
    """Like header_value, but a key that is present with an EMPTY value returns "" (None only when the key is absent), so a flavor can
    reject a declared-but-empty header instead of treating it as omitted."""
    for ln in header_lines(text):
        v = header_line_value(ln, key)
        if v is not None:
            return strip_comment(v.strip()).strip()
    return None


def header_names(text, key):
    """A header line holding a list of names (`participants: A, B, C`); [] when absent."""
    v = header_value(text, key)
    return [x.strip() for x in re.split(r"[,/]", v) if x.strip()] if v else []


def body_lines(m, all_lines, end):
    """Message body lines outside code fences, from the raw text (parse() drops the fence markers)."""
    out, fenced = [], False
    for ln in all_lines[m["line"]:end]:
        if ln.startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append(ln)
    return out


def ids_in(s):
    return [to_int(x) for x in re.findall(r"F(\d+)", s, re.I)]


def typed_messages(text, p=None):
    """The one pass over message bodies that every flavor shares: [{n, author, ts, kind, lines}].
    `lines` = body lines outside code fences; `kind` = the first `kind:` among the first six non-blank lines (or None)."""
    p = p or parse(text)
    all_lines = text.splitlines()
    out = []
    for i, m in enumerate(p["msgs"]):
        lines = body_lines(m, all_lines, p["msgs"][i + 1]["line"] - 1 if i + 1 < len(p["msgs"]) else len(all_lines))
        head = [ln for ln in lines if ln.strip()][:6]
        kinds = [k.group(1).lower() for k in (R_KIND_RE.match(ln) for ln in head) if k]
        out.append({"n": m["n"], "author": m["author"], "ts": m["ts"], "kind": kinds[0] if kinds else None, "lines": lines})
    return out


def finding_state(fd):
    """withdrawn > disputed > peer-verified > partial-only > unverified (research flavor v0 section 4)."""
    vals = fd["verdicts"].values()
    if fd["withdrawn"]:
        return "withdrawn"
    if fd["open"] or "refuted" in vals:
        return "disputed"
    if "confirmed" in vals:
        return "peer-verified"
    if "partial" in vals:
        return "partial-only"
    return "unverified"


def author_summary(tm):
    """Per author: message count, the last message number/kind/timestamp (the digest's generic lines; every flavor shares it)."""
    authors = {}
    for m in tm:
        au = authors.setdefault(m["author"], {"count": 0})
        au.update(count=au["count"] + 1, last=m["n"], kind=m["kind"], ts=m["ts"])
    return authors


POLL_PLACEHOLDER_RE = re.compile(r"yes\s*\|\s*no", re.I)  # the template's own `polling: yes | no | untested` is not a declaration
SAFE_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")  # a name or path from a channel file is embedded in a command a human pastes only if it is this plain
SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}$")


def poll_declared(tm):
    """Each author's latest `polling:` declaration: a column-0 line among the first eight non-blank body lines outside code fences.
    {nk(author): (yes|no|untested, message number)}. What an agent declares is an assertion; nothing here can check a live poll."""
    out = {}
    for m in tm:
        for ln in [x for x in m["lines"] if x.strip()][:8]:
            r = R_POLL_RE.match(ln)
            if r and not POLL_PLACEHOLDER_RE.search(ln[:40]):
                out[nk(m["author"])] = (r.group(1).lower(), m["n"])  # no break: the last declaration, in the last message that has one, wins
    return out


def awaiting_names(value, roster):
    """The roster names listed in the Status `awaiting:` value (comma, semicolon or slash separated; a parenthetical after a name is ignored).
    The whole value is read, in linear time (every part is matched from its start only); it stops early once every roster name is found."""
    by = {nk(x): x for x in roster}
    out, seen = [], set()
    for part in re.split(r"[,;/]", value or ""):
        m = re.match(r"\s*([^\s(]+)", part)
        k = nk(m.group(1)) if m else None
        if k in by and k not in seen:
            seen.add(k)
            out.append(by[k])
            if len(out) == len(by):
                break
    return out


def owed_of(s):
    """[(name, [reasons])] in roster order: roster members the channel is waiting on, from the flavor's own derivation plus the Status
    `awaiting:` line. Empty once the channel is closed. Convergence: a live decision on which they have no usable stance. Workflow: a step
    they own that is ready to claim, claimed, or blocked. Review: the requester owes a disposition for each blocking finding without one;
    a finding's author owes the verification of a blocking finding the requester says is fixed (until it is verified or waived)."""
    if s["closed_state"]:
        return []
    why = {}

    def add(name, reason):
        why.setdefault(nk(name), (name, []))[1].append(reason)

    if s["flavor"] == "convergence":
        for d in s["decisions"]:
            if d["live"]:
                for r in d["rows"]:
                    if not r["ok"]:
                        add(r["name"], "stance on #%d (%s)" % (d["n"], r["state"]))
    elif s["flavor"] == "workflow":
        steps = s["steps"]
        for sid in sorted(steps):
            st = steps[sid]
            if st["status"] == "pending" and all(x in steps and steps[x]["ready"] for x in st["deps"]):
                add(st["owner"], "claim %s" % sid)
            elif st["status"] in ("claimed", "blocked"):
                add(st["owner"], "%s is %s" % (sid, st["status"]))
    elif s["flavor"] == "review":
        for fid in sorted(s["findings"]):
            F = s["findings"][fid]
            if not F["blocking"]:
                continue
            if F["disposition"] is None and s["requester"] is not None:
                add(s["requester"], "a disposition for blocking finding %s" % fid)
            elif F["disposition"] is not None and F["disposition"][0] == "fixed" and not F["ready"]:
                add(F["creator"], "verification of the fix of %s" % fid)
    for name in awaiting_names(s["status"]["awaiting"], s["roster"]):
        add(name, "a reply (named in `awaiting:`)")
    return [why[nk(x)] for x in s["roster"] if nk(x) in why]


def apply_poll_state(s, tm, code):
    """Add the polling view to a typed flavor's state: what each author declared, who is owed something, and the advisory gap
    diagnostics (`code` = CV6 or WF9) for an owed participant who has not declared `polling: yes`."""
    s["polling"] = poll_declared(tm)
    s["owed"] = owed_of(s)
    s["gaps"] = []
    for name, why in s["owed"]:
        v = s["polling"].get(nk(name))
        if not v or v[0] != "yes":
            s["gaps"].append(name)
            s["diag"].append((code, "%s owes %s and has not declared `polling: yes` (%s): nothing wakes them on its own, so a human must re-invoke them (`channelctl ledger` prints a ready prompt)" % (
                name, "; ".join(why), "declared %s in #%d" % v if v else "no declaration")))
    return s


def attention_lines(s):
    """The digest's 'Needs attention' block: who owes something, what each declared about polling, and a ready re-invocation prompt
    for the human for everyone who has not declared `polling: yes`. Empty when nobody owes anything."""
    if not s.get("owed"):
        return []
    rel = s.get("relpath") or "<this channel file>"
    out = ["Needs attention (who owes something; polling is only what each agent declared, an assertion this tool cannot check):"]
    last = {nk(a): v for a, v in s["authors"].items()}
    for name, why in s["owed"]:
        v = s["polling"].get(nk(name))
        lp = last.get(nk(name))
        out.append("  %s | owes: %s | polling: %s | last post %s | %s" % (
            name, "; ".join(why), "%s (declared in #%d)" % v if v else "not declared",
            "#%d %s" % (lp["last"], lp["ts"]) if lp else "none",
            "declared yes: allow a few minutes, then re-invoke" if v and v[0] == "yes" else "no automatic wake: a human must re-invoke"))
    for name in s["gaps"]:
        if SAFE_NAME_RE.fullmatch(name) and rel != "<this channel file>" and SAFE_PATH_RE.fullmatch(rel):
            out.append("  Re-invocation prompt for %s: In your clone of this repository run `git pull`, then `channelctl inbox --me %s`; read `%s` in full (header and Status first) and reply "
                       "as its header says; after you post, start the bounded poll of protocol Step 7 (`channelctl wait %s --baseline <last message you read> --watch-lock`), "
                       "or say in your message that you cannot poll." % (name, name, rel, rel))
        else:
            out.append("  No ready prompt: a participant's name, or the channel's path in its repository, is unknown (not in a git work tree) or has characters outside A-Z a-z 0-9 _ - . / (it cannot be embedded safely in a command): re-invoke them by hand.")
    return out


def research_derive(text, p=None, now=None, tm=None):
    """The one derivation of a research channel: the findings ledger, the digest facts and the R1-R5, R7, R8 warnings, from message lines.
    Pure and read-only. It is flavor-agnostic (an untyped channel simply has no findings): `ledger` uses it for every channel,
    `research_checks` renders the advisory results from it only when `flavor: research` is declared."""
    p = p or parse(text)
    tm = tm if tm is not None else typed_messages(text, p)
    warn = {k: [] for k in ("R1", "R2", "R3", "R4", "R5", "R7", "R8")}
    tb_raw, cap_raw = header_value(text, "time_box_until"), header_value(text, "message_cap")
    tb = cap = None
    try:
        tb = datetime.datetime.strptime(tb_raw, R_TS_FMT) if tb_raw else None
    except ValueError:
        warn["R1"].append("time_box_until %r is not YYYY-MM-DDTHH:MM" % tb_raw)
    if not tb_raw:
        warn["R1"].append("no time_box_until in the first 15 lines")
    if cap_raw and is_num(cap_raw):
        cap = to_int(cap_raw)
    else:
        warn["R1"].append("no numeric message_cap in the first 15 lines")
    findings, friction, seen_authors, synth, closeout = {}, [], set(), [], False
    for m in tm:
        lines, kind = m["lines"], m["kind"]
        if kind is None:
            warn["R2"].append("#%d has no `kind:` line in its first lines" % m["n"])
        elif kind not in RESEARCH_KINDS:
            warn["R2"].append("#%d kind %r is not in the research vocabulary" % (m["n"], kind))
        if m["author"] not in seen_authors:
            seen_authors.add(m["author"])
            if not any(R_POLL_RE.match(ln) for ln in lines):
                warn["R8"].append("#%d (%s's first message) declares no `polling: yes|no|untested`" % (m["n"], m["author"]))
        cited = []
        for ln in lines:
            ln = ln.strip()
            f = R_FINDING_RE.match(ln)
            if f:
                fid, segs = to_int(f.group(1)), [s.strip() for s in f.group(2).split(" | ")]
                if fid in findings:
                    warn["R3"].append("#%d reuses finding id F%d (first used in #%d)" % (m["n"], fid, findings[fid]["n"]))
                    continue
                keys = {s.split(":", 1)[0].strip().lower(): s.split(":", 1)[1].strip() for s in segs[1:] if ":" in s}
                bad = []
                if not keys.get("source"):
                    bad.append("source")
                if not re.match(r"^\d{4}-\d\d-\d\d$", keys.get("retrieved", "")):
                    bad.append("retrieved (YYYY-MM-DD)")
                if keys.get("confidence", "").lower() not in ("low", "medium", "high"):
                    bad.append("confidence (low|medium|high)")
                if bad:
                    warn["R3"].append("F%d in #%d is missing/invalid: %s" % (fid, m["n"], ", ".join(bad)))
                lane = re.match(r"L(\d+)\b", f.group(2))
                findings[fid] = {"id": fid, "n": m["n"], "author": m["author"], "lane": lane.group(0) if lane else None,
                                 "verdicts": {}, "withdrawn": False, "open": 0}
                continue
            v = R_VERIFY_RE.match(ln)
            if v:
                fid = to_int(v.group(1))
                fd = findings.get(fid)
                if not fd:
                    warn["R4"].append("#%d verifies unknown F%d" % (m["n"], fid))
                elif m["author"] == fd["author"] and v.group(2).lower() != "refuted":
                    warn["R4"].append("#%d: %s verifies their own F%d (does not count)" % (m["n"], m["author"], fid))
                else:
                    if "how:" not in v.group(3).lower():
                        warn["R4"].append("#%d verify F%d states no `how:` (what was independently re-checked)" % (m["n"], fid))
                    fd["verdicts"][m["author"]] = v.group(2).lower()  # a participant's latest verify replaces their earlier one
                continue
            c = R_CHALLENGE_RE.match(ln)
            if c:
                fd = findings.get(to_int(c.group(1)))
                if fd:
                    fd["open"] += 1
                else:
                    warn["R4"].append("#%d challenges unknown F%s" % (m["n"], c.group(1)))
                continue
            r = R_RESOLVE_RE.match(ln)
            if r:
                fd = findings.get(to_int(r.group(2)))
                if not fd:
                    warn["R4"].append("#%d %s unknown F%s" % (m["n"], r.group(1).lower(), r.group(2)))
                else:
                    fd["open"] = 0
                    fd["withdrawn"] = fd["withdrawn"] or r.group(1).lower() == "withdrawn"
                continue
            fr = R_FRICTION_RE.match(ln)
            if fr:
                friction.append(to_int(fr.group(1)))
                continue
            if kind == "synthesis":
                cm = R_CITES_RE.match(ln)
                if cm:
                    cited += ids_in(cm.group(1))
            e = R_EXTEND_RE.match(ln)
            if e:
                try:
                    tb = datetime.datetime.strptime(e.group(1), R_TS_FMT)
                except ValueError:
                    pass
        if kind == "synthesis":
            synth.append((m["n"], cited))
        if kind == "closeout":
            closeout = True
    for fd in findings.values():
        fd["state"] = finding_state(fd)
    closed = closeout or p["status"].get("state", "open").lower() == "closed"
    if synth:
        sn, cited = synth[-1]
        for fid in cited:
            fd = findings.get(fid)
            why = ("unknown" if not fd else "withdrawn" if fd["withdrawn"] else "refuted" if "refuted" in fd["verdicts"].values()
                   else "open challenge" if fd["open"] else "unverified (no peer `verify ... confirmed`)" if "confirmed" not in fd["verdicts"].values() else None)
            if why:
                warn["R5"].append("last synthesis #%d cites F%d which is now %s" % (sn, fid, why))
    if closed and not synth:
        warn["R7"].append("channel is closed/closing but no `kind: synthesis` message exists")
    st = p["status"]
    return {"findings": findings, "friction": friction, "authors": author_summary(tm), "synthesis": synth[-1] if synth else None,
            "status": {k: st.get(k, d) for k, d in (("state", "open"), ("last_message", "?"), ("lock_holder", "?"), ("awaiting", "none"))},
            "messages": len(p["msgs"]), "warn": warn, "tb": tb, "cap": cap, "closed": closed, "closeout": closeout,
            "last": max([m["n"] for m in p["msgs"]], default=0), "now": now or utc_now()}


R_DETAIL = {"R1": "header declares flavor, time box and message cap", "R2": "every message carries a valid `kind:`",
            "R3": "findings well-formed with unique ids", "R4": "verify/challenge/resolve references resolve; no self-verification",
            "R5": "synthesis cites only peer-verified, undisputed findings", "R7": "a closed channel has a synthesis",
            "R8": "each author's first message declares `polling:`"}


def research_results(s, now=None):
    """Advisory results (PASS or WARN, never FAIL) rendered from a research_derive state."""
    now = now or s["now"]
    warn, out = s["warn"], []
    for k in ("R1", "R2", "R3", "R4", "R5"):
        out.append((k, "WARN" if warn[k] else "PASS", "; ".join(warn[k]) if warn[k] else R_DETAIL[k]))
    over = []
    if s["tb"] and not s["closed"] and now > s["tb"]:
        over.append("time box expired %s with no closeout" % s["tb"].strftime(R_TS_FMT))
    if s["cap"] and not s["closed"] and s["last"] >= s["cap"]:
        over.append("last_message %d has reached message_cap %d" % (s["last"], s["cap"]))
    out.append(("R6", "WARN" if over else "PASS", "; ".join(over) if over else "within time box and message cap"))
    for k in ("R7", "R8"):
        out.append((k, "WARN" if warn[k] else "PASS", "; ".join(warn[k]) if warn[k] else R_DETAIL[k]))
    return out


def research_terminal(s):
    """Research flavor v0 section 5: a synthesis exists, the last one cites only peer-verified undisputed findings, and a closeout is posted."""
    reasons = ([] if s["synthesis"] else ["no synthesis"]) + list(s["warn"]["R5"]) + ([] if s["closeout"] else ["no `kind: closeout` message"])
    return (not reasons, reasons)


def research_checks(text, p=None, now=None):
    """Advisory-only checks for `flavor: research` channels (research flavor v0). Results are PASS or WARN, never FAIL."""
    if (header_value(text, "flavor") or "").lower() != "research":
        return []
    return research_results(research_derive(text, p, now), now)


def ledger_state(text, p=None):
    """Derive the findings ledger and a rejoin digest from message lines. Read-only; a channel with no `F<n>:` lines just has none."""
    return research_derive(text, p)


def ledger_head(L, name=""):
    """The lines every channel's digest starts with, whatever its flavor."""
    out = ["LEDGER %s" % name]
    s = L["status"]
    out.append("Status: state %s | last_message %s | lock_holder %s | awaiting %s" % (s["state"], s["last_message"], s["lock_holder"], s["awaiting"]))
    out.append("Messages: %d | %s" % (L["messages"], ", ".join("%s %d" % (a, v["count"]) for a, v in sorted(L["authors"].items(), key=lambda kv: -kv[1]["count"]))))
    out.append("Last post by author: " + "; ".join("%s #%d %s %s" % (a, v["last"], v["kind"] or "-", v["ts"]) for a, v in sorted(L["authors"].items(), key=lambda kv: kv[1]["last"])))
    return out


def format_ledger(L, name="", table=True):
    fs = L["findings"]
    by_state = {}
    for fid in sorted(fs):
        by_state.setdefault(fs[fid]["state"], []).append("F%d" % fid)
    out = ledger_head(L, name)
    if fs:
        parts = ["findings %d" % len(fs)]
        for stt in ("peer-verified", "partial-only", "unverified", "withdrawn", "disputed"):
            ids = by_state.get(stt, [])
            parts.append("%s %d%s" % (stt, len(ids), (" (%s)" % ", ".join(ids)) if ids and stt != "peer-verified" else ""))
        out.append("Findings: " + " | ".join(parts))
        lanes = {}
        for fd in fs.values():
            if fd["lane"]:
                lanes[fd["lane"]] = lanes.get(fd["lane"], 0) + 1
        if lanes:
            out.append("By lane: " + ", ".join("%s %d" % (k, lanes[k]) for k in sorted(lanes)))
    out.append("Highest: %s, %s" % ("F%d" % max(fs) if fs else "no F", "P%d" % max(L["friction"]) if L["friction"] else "no P"))
    if L["synthesis"]:
        n, cited = L["synthesis"]
        bad = ["F%d (%s)" % (c, fs[c]["state"] if c in fs else "unknown") for c in cited if c not in fs or fs[c]["state"] != "peer-verified"]
        out.append("Last synthesis: #%d cites %d; not currently citable: %s" % (n, len(cited), ", ".join(bad) if bad else "none"))
    else:
        out.append("Last synthesis: none")
    if table and fs:
        out.append("")
        for fid in sorted(fs):
            fd = fs[fid]
            vs = "; ".join("%s %s" % (k, ", ".join(sorted(a for a, v in fd["verdicts"].items() if v == k))) for k in ("confirmed", "partial", "refuted") if k in fd["verdicts"].values())
            out.append("F%-4d %-14s %-6s #%-3d %s" % (fid, fd["state"], fd["lane"] or "-", fd["n"], ("by %s: %s" % (fd["author"], vs)) if vs else "by %s" % fd["author"]))
    return "\n".join(out)


# ----------------------------------------------------------------------------------------------------------------------
# S1: the typed flavors, `convergence` and `workflow` (docs/flavors.md).
# ADVISORY (PASS/WARN/INFO, never FAIL) and pure: one derive(text) per flavor; checks, digest and terminal are rendered from its state.

HONEST_LIMIT = ("A disposition is a RECORDED ASSERTION that a human decided, and a peer confirmation a recorded assertion that a check was made: this tool "
                "cannot authenticate a message's author or a quote, and `participants:`, `humans:` and `coordinator:` are editable file headers. "
                "The conditions above are reported, not enforced.")
KEY_RE = re.compile(r"^([A-Za-z_]+)\s*:\s*(.*)$")
CONT_RE = re.compile(r"^(reason|how|quote)\s*:\s*(.*)$", re.I)
NUM_RE = re.compile(r"^#([0-9]{1,9})$")
REFS_RE = re.compile(r"^#[0-9]{1,9}(?:\s*,\s*#[0-9]{1,9})*$")
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
def split_segments(s):
    """Split at ` | ` (a pipe with whitespace on both sides), in linear time; a pipe without whitespace on both sides stays in the text."""
    parts = s.split("|")
    segs, cur = [], [parts[0]]
    for nxt in parts[1:]:
        if cur[-1][-1:].isspace() and nxt[:1].isspace():
            segs.append("|".join(cur))
            cur = [nxt]
        else:
            cur.append(nxt)
    segs.append("|".join(cur))
    return [x.strip() for x in segs]


def parse_confirmed(v):
    """`own`, `taken-on-word` or `peer(<Name>)` -> (kind, name) or None. No backtracking regex."""
    v = v.strip()
    if v.lower() in ("own", "taken-on-word"):
        return (v.lower(), None)
    if v[:5].lower() == "peer(" and v.endswith(")"):
        name = v[5:-1].strip()
        if name and "(" not in name and ")" not in name:
            return ("peer", name)
    return None


def nk(s):
    """Name comparison key: names match case-insensitively (as `inbox` already matches the roster)."""
    return (s or "").strip().casefold()


def quote_text(v):
    return (v or "").strip().strip("\"'\u201c\u201d\u2018\u2019 ").strip()


def positive_cap(text):
    """(cap, problem): the optional `message_cap:` header must be a positive integer (a declared but empty value is a problem, not an omission)."""
    raw = header_raw(text, "message_cap")
    if raw is None:
        return None, None
    if re.fullmatch(r"[0-9]{1,9}", raw) and int(raw) > 0:
        return int(raw), None
    return None, "message_cap %r is not a positive integer" % raw


def cycle_components(deps):
    """The dependency cycles of {node: [nodes]} as sorted lists of nodes (strongly connected components with a cycle). Iterative Tarjan: linear time and
    stack depth, so a long dependency chain costs no more than its length."""
    index, low, onstack, stack, comps, counter = {}, {}, set(), [], [], [0]
    for root in sorted(deps):
        if root in index:
            continue
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        onstack.add(root)
        work = [(root, iter(sorted(deps[root])))]
        while work:
            v, it = work[-1]
            descended = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    onstack.add(w)
                    work.append((w, iter(sorted(deps[w]))))
                    descended = True
                    break
                if w in onstack:
                    low[v] = min(low[v], index[w])
            if descended:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    onstack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1 or v in deps[v]:
                    comps.append(sorted(comp))
    return sorted(comps)


def read_typed(lines, known):
    """The typed lines of one message body, in line order. `known` = {verb: field keys}. A column-0 line that BEGINS with a verb is always
    returned: well-formed as {verb, head, fields, dups, raw}, or {verb, malformed, raw} (it is never silently ignored). Fields are split at ` | `;
    a segment that does not start with a known `key:` is free text and stays with the previous field (so a reason may contain a pipe).
    A `reason:`/`how:`/`quote:` the line lacks is accepted from the immediately following column-0 lines (real agents put values there)."""
    verbs = "|".join(sorted(known, key=len, reverse=True))
    prefix, full = re.compile(r"^(%s)\b" % verbs, re.I), re.compile(r"^(%s)\s*:\s*(.*)$" % verbs, re.I)
    out = []
    for i, ln in enumerate(lines):
        pm = prefix.match(ln)
        if not pm:
            continue
        m = full.match(ln)
        if not m:
            out.append({"verb": pm.group(1).lower(), "malformed": "no `:` straight after the verb", "raw": ln})
            continue
        verb = m.group(1).lower()
        chunks = split_segments(m.group(2).strip())
        head_parts, frag, dups, last = [chunks[0]], {}, [], None
        for ch in chunks[1:]:
            km = KEY_RE.match(ch)
            if km and km.group(1).lower() in known[verb]:
                last = km.group(1).lower()
                if last in frag:
                    dups.append(last)
                else:
                    frag[last] = [km.group(2).strip()]
            elif last is not None:
                frag[last].append(ch)
            else:
                head_parts.append(ch)
        head, fields = " | ".join(head_parts), {k: " | ".join(v) for k, v in frag.items()}
        j = i + 1
        while j < len(lines):
            cm = CONT_RE.match(lines[j])
            if not cm or cm.group(1).lower() not in known[verb] or cm.group(1).lower() in fields:
                break
            fields[cm.group(1).lower()] = cm.group(2).strip()
            j += 1
        out.append({"verb": verb, "head": head.strip(), "fields": fields, "dups": dups, "raw": ln})
    return out


def base_prereq(p, roster):
    """The prerequisites both typed flavors share (design 4.7): a usable roster, a complete Status block, no pending escalation."""
    out = []
    if not roster:
        out.append("no `participants:` roster in the header region")
    elif len({nk(x) for x in roster}) != len(roster):
        out.append("duplicate names in `participants:`")
    missing = [k for k in KEYS if k not in p["status"]]
    if missing:
        out.append("Status block lacks %s" % ", ".join(missing))
    elif p["status"].get("needs_human_resolution", "").strip().lower() != "false":
        out.append("`needs_human_resolution` is not `false`")
    return out


def acceptance_failure(author, human, quote, humans):
    """None when the acceptance rule for a human disposition holds (design 4.8), else the failed condition."""
    if not humans:
        return "no `humans:` header declares any human"
    if not (human or "").strip():
        return "the line names no `human:`"
    if nk(human) not in {nk(h) for h in humans}:
        return "%s is not declared in `humans:`" % human
    if nk(author) != nk(human) and not quote_text(quote):
        return "relayed without a non-empty `quote:` (and %s did not author the message)" % human
    return None


def malformed_text(t, expected):
    why = t.get("malformed") or ("a field is repeated: %s" % ", ".join(t["dups"]) if t.get("dups") else "unreadable")
    return "malformed `%s` line (%s): %r; expected %s" % (t["verb"], why, t["raw"][:80], expected)


def render_diag(diag, ids, ok_text, no_messages=(), messages=1):
    """One result per check id: PASS with its meaning, or WARN with every diagnostic raised. A check listed in `no_messages` that has no message to
    examine is INFO, not PASS: a PASS must not assert something nobody has declared yet."""
    out = []
    for i in ids:
        items = [d for k, d in diag if k == i]
        if not items and not messages and i in no_messages:
            out.append((i, "INFO", "no messages yet: nothing to check"))
        else:
            out.append((i, "WARN" if items else "PASS", "; ".join(items) if items else ok_text[i]))
    return out


# ---- convergence ------------------------------------------------------------------------------------------------------

CV_KINDS = {"proposal", "objection", "evidence", "question", "decision", "signoff", "closeout", "note"}
CV_KNOWN = {"signoff": ("reason",), "abstain": ("reason",), "objection": ("reason",), "supersedes": ("reason",), "withdrawn": ("reason",),
            "disposition": ("participant", "outcome", "human", "quote")}
CV_EXPECT = {"signoff": "`signoff: #<decision message number>`", "abstain": "`abstain: #<n> | reason: <text>`", "objection": "`objection: #<n> | reason: <text>`",
             "supersedes": "`supersedes: #<n>[, #<n>]`", "withdrawn": "`withdrawn: #<n> | reason: <text>`",
             "disposition": "`disposition: #<n> | participant: <Name> | outcome: dropped|accepted|insisted | human: <Name> [| quote: \"...\"]`"}
CV_OUTCOMES = ("dropped", "accepted", "insisted")
CV_OK = {"CV1": "roster, message_cap and humans declarations usable", "CV2": "every `kind:` is in the convergence vocabulary",
         "CV3": "every typed line is well-formed and valid", "CV4": "not closing, or ready to close", "CV5": "within message_cap",
         "CV6": "everyone who owes something has declared `polling: yes`, or nobody owes anything"}


def convergence_derive(text, p=None, now=None, tm=None):
    p = p or parse(text)
    tm = tm if tm is not None else typed_messages(text, p)
    roster, humans = header_names(text, "participants"), header_names(text, "humans")
    rset = {nk(x) for x in roster}
    cap, cap_bad = positive_cap(text)
    diag, dec, counted, seen, seq, disp_lines, closeout = [], {}, [], set(), 0, 0, False

    def d3(msg):
        diag.append(("CV3", msg))

    for m in tm:
        n, who, kind = m["n"], m["author"], m["kind"]
        seen.add(n)
        closeout = closeout or kind == "closeout"
        if kind is not None and kind not in CV_KINDS:
            diag.append(("CV2", "#%d kind %r is not in the convergence vocabulary" % (n, kind)))
        if kind == "decision":  # phase 2: the decision exists before any of the message's lines is read
            if nk(who) not in rset:
                d3("#%d is a decision message by %s, who is not on the roster: it creates no decision" % (n, who))
            elif n not in dec:
                dec[n] = {"n": n, "author": who, "gone": None, "stances": {}, "disp": {}}
        for t in read_typed(m["lines"], CV_KNOWN):  # phase 3: typed events in line order
            seq += 1
            verb = t["verb"]
            disp_lines += verb == "disposition"
            if t.get("malformed") or t["dups"] or not t["head"]:
                d3("#%d: %s" % (n, malformed_text(t, CV_EXPECT[verb])))
                continue
            f, head = t["fields"], t["head"]
            if verb == "supersedes":
                if not REFS_RE.match(head):
                    d3("#%d: %s" % (n, malformed_text(t, CV_EXPECT[verb])))
                    continue
                for r in [int(x) for x in re.findall(r"#([0-9]+)", head)]:
                    why = ("this message is not a decision message" if n not in dec else
                           "#%d is not an earlier message" % r if r not in seen or r >= n else "#%d is not a decision message" % r if r not in dec else None)
                    if why:
                        d3("#%d: `supersedes: #%d` ignored: %s" % (n, r, why))
                    elif dec[r]["gone"] is None:
                        dec[r]["gone"] = "superseded"
                continue
            tgt = NUM_RE.match(head)
            if not tgt:
                d3("#%d: %s" % (n, malformed_text(t, CV_EXPECT[verb])))
                continue
            mn = int(tgt.group(1))
            if verb in ("signoff", "abstain", "objection"):
                why = ("#%d does not exist yet" % mn if mn not in seen or mn > n else "#%d is not a decision message" % mn if mn not in dec else
                       "%s is not on the roster" % who if nk(who) not in rset else None)
                if why:
                    d3("#%d: `%s: #%d` ignored: %s" % (n, verb, mn, why))
                    continue
                reason = f.get("reason", "").strip()
                if verb != "signoff" and not reason:
                    d3("#%d: `%s: #%d` gives no reason" % (n, verb, mn))
                dec[mn]["stances"][nk(who)] = {"seq": seq, "kind": verb, "reason": bool(reason), "n": n}
            elif verb == "withdrawn":
                why = ("#%d is not a decision message" % mn if mn not in dec else
                       "only the decision's author (%s) may withdraw it" % dec[mn]["author"] if nk(who) != nk(dec[mn]["author"]) else None)
                if why:
                    d3("#%d: `withdrawn: #%d` ignored: %s" % (n, mn, why))
                elif dec[mn]["gone"] is None:
                    dec[mn]["gone"] = "withdrawn"
            else:  # disposition
                part, outcome = f.get("participant", "").strip(), f.get("outcome", "").strip().lower()
                if not part or not outcome:
                    d3("#%d: %s" % (n, malformed_text(t, CV_EXPECT[verb])))
                    continue
                why = ("#%d does not exist yet" % mn if mn not in seen or mn > n else "#%d is not a decision message" % mn if mn not in dec else
                       "%s is not on the roster" % part if nk(part) not in rset else
                       "outcome %r is not one of dropped|accepted|insisted" % outcome if outcome not in CV_OUTCOMES else
                       acceptance_failure(who, f.get("human"), f.get("quote"), humans))
                if why is None and outcome == "accepted":
                    s = dec[mn]["stances"].get(nk(part))
                    if not (s and (s["kind"] == "objection" or (s["kind"] == "abstain" and not s["reason"]))):
                        why = "`accepted` needs %s to have an objection or an abstain without a reason (use `dropped` for a participant who has not answered)" % part
                if why:
                    d3("#%d: disposition on #%d for %s not counted: %s" % (n, mn, part, why))
                    continue
                rec = {"seq": seq, "n": n, "author": who, "decision": mn, "participant": part, "outcome": outcome, "human": f["human"].strip(),
                       "authored": nk(who) == nk(f["human"]), "quote": quote_text(f.get("quote"))}
                dec[mn]["disp"][nk(part)] = rec
                counted.append(rec)
    decisions = sorted(dec.values(), key=lambda d: d["n"])
    for d in decisions:
        d["live"] = d["gone"] is None
        d["rows"] = []
        for name in roster:
            s, dd = d["stances"].get(nk(name)), d["disp"].get(nk(name))
            if s and s["kind"] == "signoff":
                row = ("signed", True)
            elif s and s["kind"] == "abstain" and s["reason"]:
                row = ("abstained", True)
            elif dd and (not s or dd["seq"] > s["seq"]) and dd["outcome"] in ("dropped", "accepted"):
                row = ("human-resolved" if s else "human-excused", True)
            else:
                row = ("pending" if not s else "objects" if s["kind"] == "objection" else "abstain-no-reason", False)
            d["rows"].append({"name": name, "state": row[0], "ok": row[1], "disp": dd if row[0].startswith("human") else None})
        d["ready"] = all(r["ok"] for r in d["rows"])
    live = [d for d in decisions if d["live"]]
    reasons = base_prereq(p, roster)
    if not live:
        reasons.append("no live decision")
    for d in live:
        if not d["ready"]:
            reasons.append("decision #%d: %s" % (d["n"], ", ".join("%s %s" % (r["name"], r["state"]) for r in d["rows"] if not r["ok"])))
    closed_state = p["status"].get("state", "open").strip().lower() == "closed"
    closing = closeout or closed_state
    last = max([m["n"] for m in p["msgs"]], default=0)
    if not roster:
        diag.append(("CV1", "no `participants:` roster in the header region (the first 15 lines, before the first `## ` heading)"))
    elif len({nk(x) for x in roster}) != len(roster):
        diag.append(("CV1", "duplicate names in `participants:`"))
    if cap_bad:
        diag.append(("CV1", cap_bad))
    if disp_lines and not humans:
        diag.append(("CV1", "`disposition:` lines are present but no `humans:` header declares a human"))
    if closing:
        if closeout != closed_state:
            diag.append(("CV4", "closeout message without `state: closed`" if closeout else "`state: closed` without a closeout message"))
        if reasons:
            diag.append(("CV4", "closing or closed but not ready to close: " + "; ".join(reasons)))
    if cap and not closed_state and last >= cap:
        diag.append(("CV5", "last_message %d has reached message_cap %d" % (last, cap)))
    return apply_poll_state({"flavor": "convergence", "roster": roster, "humans": humans, "decisions": decisions, "dispositions": counted, "diag": diag,
            "ready_to_close": not reasons, "reasons": reasons, "closeout": closeout, "closed_state": closed_state,
            "terminal": not reasons and closeout and closed_state, "authors": author_summary(tm), "messages": len(p["msgs"]), "last": last,
            "status": {k: p["status"].get(k, d) for k, d in (("state", "open"), ("last_message", "?"), ("lock_holder", "?"), ("awaiting", "none"))},
            "now": now or utc_now()}, tm, "CV6")


def convergence_results(s):
    out = render_diag(s["diag"], ("CV1", "CV2", "CV3", "CV4", "CV5", "CV6"), CV_OK, ("CV2", "CV3"), s["messages"])
    out.insert(3, ("CV3", "INFO", "%d human disposition(s) counted" % len(s["dispositions"])))
    return out


def terminal_of(s):
    """(met, reasons) for either typed flavor: ready_to_close and a closeout and `state: closed` (design 4.7)."""
    why = list(s["reasons"])
    if not s["closeout"]:
        why.append("no `kind: closeout` message" + (" by the coordinator" if s["flavor"] == "workflow" else ""))
    if not s["closed_state"]:
        why.append("Status is not `state: closed`")
    return (s["terminal"], why)


def disp_label(r):
    return "%s by %s%s, UNAUTHENTICATED" % (r["outcome"], r["human"], " (authored)" if r["authored"] else ", relayed by %s in #%d" % (r["author"], r["n"]))


def convergence_digest(s, name="", table=True):
    out = ledger_head(s, name)
    for d in s["decisions"]:
        if not d["live"]:
            out.append("#%d %s | by %s" % (d["n"], d["gone"], d["author"]))
            continue
        rows = d["rows"]
        hr = ["%s (%s, %s)" % (r["state"], r["name"], disp_label(r["disp"])) for r in rows if r["disp"]]
        out.append("#%d live | by %s | signed %d/%d | %s | pending: %s | objects: %s%s" % (
            d["n"], d["author"], sum(r["state"] == "signed" for r in rows), len(rows), ("human-resolved %d: %s" % (len(hr), "; ".join(hr))) if hr else "human-resolved 0",
            ", ".join(r["name"] for r in rows if r["state"] == "pending") or "none", ", ".join(r["name"] for r in rows if r["state"] == "objects") or "none",
            (" | abstain without reason: " + ", ".join(r["name"] for r in rows if r["state"] == "abstain-no-reason")) if any(r["state"] == "abstain-no-reason" for r in rows) else ""))
    if not s["decisions"]:
        out.append("Decisions: none (a `kind: decision` message by a roster member creates one)")
    owes = sorted({r["name"] for d in s["decisions"] if d["live"] for r in d["rows"] if not r["ok"]}, key=nk)
    out.append("Owes a stance: %s" % (", ".join(owes) or "nobody"))
    out.extend(attention_lines(s))
    for r in s["dispositions"]:
        out.append("Disposition #%d: %s for %s on #%d (%s)" % (r["n"], r["outcome"], r["participant"], r["decision"], disp_label(r)))
    met, why = terminal_of(s)
    out.append("Ready to close: %s%s" % ("yes" if s["ready_to_close"] else "no", "" if s["ready_to_close"] else " (" + "; ".join(s["reasons"]) + ")"))
    out.append("Terminal: %s%s" % ("yes" if met else "no", "" if met else " (" + "; ".join(why) + ")"))
    out.append(HONEST_LIMIT)
    return "\n".join(out)


# ---- workflow ---------------------------------------------------------------------------------------------------------

WF_KINDS = {"plan", "claim", "progress", "done", "verify", "blocked", "handoff", "closeout", "note"}
WF_STATUS = ("pending", "claimed", "done", "blocked")
WF_KNOWN = {"step": ("owner", "depends_on", "status", "confirmed", "how", "note"), "disposition": ("outcome", "human", "quote")}
WF_EXPECT = {"step": "`step: <id> | owner: <Name> | depends_on: <ids or -> | status: pending|claimed|done|blocked [| confirmed: own|peer(<Name>)|taken-on-word] [| how: ...]`",
             "disposition": "`disposition: <step id> | outcome: waived|required | human: <Name> [| quote: \"...\"]`"}
WF_OK = {"WF1": "roster, coordinator, message_cap and humans declarations usable", "WF2": "every `kind:` is in the workflow vocabulary",
         "WF3": "every step line is well-formed and valid", "WF4": "every step line applied in order, none refused",
         "WF5": "every peer confirmation and disposition counts", "WF6": "dependencies resolve and are acyclic",
         "WF7": "not closing, or ready to close with the coordinator's closeout", "WF8": "within message_cap",
         "WF9": "everyone who owes something has declared `polling: yes`, or nobody owes anything"}


def workflow_derive(text, p=None, now=None, tm=None):
    p = p or parse(text)
    tm = tm if tm is not None else typed_messages(text, p)
    roster, humans = header_names(text, "participants"), header_names(text, "humans")
    rset = {nk(x) for x in roster}
    cap, cap_bad = positive_cap(text)
    coord_hdr = header_raw(text, "coordinator")
    coord = coord_hdr if coord_hdr is not None else (tm[0]["author"] if tm else None)
    coord_ok = coord is not None and nk(coord) in rset
    diag, steps, counted, seq, disp_lines, closeouts = [], {}, [], 0, 0, []

    def waived(st):
        dd = st["disp"]
        return bool(dd and dd["outcome"] == "waived" and dd["seq"] > st["rev_seq"])

    def ready(st):
        return st["status"] == "done" and (st["peer"] or waived(st))

    for m in tm:
        n, who, kind = m["n"], m["author"], m["kind"]
        if kind == "closeout":
            closeouts.append(who)
        if kind is not None and kind not in WF_KINDS:
            diag.append(("WF2", "#%d kind %r is not in the workflow vocabulary" % (n, kind)))
        for t in read_typed(m["lines"], WF_KNOWN):
            seq += 1
            verb, f = t["verb"], t.get("fields", {})
            disp_lines += verb == "disposition"
            if t.get("malformed") or t["dups"] or not ID_RE.match(t["head"]):
                diag.append(("WF3", "#%d: %s" % (n, malformed_text(t, WF_EXPECT[verb]))))
                continue
            sid = t["head"]
            if verb == "disposition":
                outcome = f.get("outcome", "").strip().lower()
                if not outcome:
                    diag.append(("WF3", "#%d: %s" % (n, malformed_text(t, WF_EXPECT[verb]))))
                    continue
                why = ("unknown step %s" % sid if sid not in steps else "outcome %r is not waived|required" % outcome if outcome not in ("waived", "required") else
                       acceptance_failure(who, f.get("human"), f.get("quote"), humans))
                if why:
                    diag.append(("WF5", "#%d: disposition for %s not counted: %s" % (n, sid, why)))
                    continue
                rec = {"seq": seq, "n": n, "author": who, "target": sid, "outcome": outcome, "human": f["human"].strip(),
                       "authored": nk(who) == nk(f["human"]), "quote": quote_text(f.get("quote"))}
                steps[sid]["disp"] = rec
                counted.append(rec)
                continue
            # step line: validity V1-V3
            owner, status = f.get("owner", "").strip(), f.get("status", "").strip().lower()
            bad, conf, deps = [], None, frozenset()
            if not owner:
                bad.append("no `owner:`")
            elif nk(owner) not in rset:
                bad.append("owner %s is not on the roster" % owner)
            if status not in WF_STATUS:
                bad.append("status %r is not pending|claimed|done|blocked" % status)
            if "confirmed" in f:
                conf = parse_confirmed(f["confirmed"])
                if conf is None:
                    bad.append("confirmed %r is not own|peer(<Name>)|taken-on-word" % f["confirmed"])
            elif status == "done":
                bad.append("status done without `confirmed:`")
            raw = f.get("depends_on")
            if raw is not None and nk(raw) not in ("", "-", "none"):
                parts = [x.strip() for x in raw.split(",")]
                if all(ID_RE.match(x) for x in parts):
                    deps = frozenset(parts)
                else:
                    bad.append("depends_on %r is not a comma-separated list of step ids" % raw)
            if bad:
                diag.append(("WF3", "#%d: step %s refused: %s" % (n, sid, "; ".join(bad))))
                continue
            S = steps.get(sid)
            if S is None:
                cls = "CREATE"
            elif nk(owner) != nk(S["owner"]):
                cls = "HANDOFF"
            elif deps != S["deps"]:
                cls = "PLAN-UPDATE"
            elif nk(who) == nk(S["owner"]):
                cls = "OWNER-UPDATE"
            else:
                cls = "PEER-RESTATE"
            why = None
            if cls == "CREATE":
                if kind != "plan":
                    why = "a step is created in a `kind: plan` message"
                elif status != "pending" and nk(who) != nk(owner):
                    why = "a step created by someone other than its owner must be `pending`"
            elif cls == "HANDOFF":
                why = ("a handoff must be in a `kind: handoff` message" if kind != "handoff" else
                       "only the current owner (%s) may hand a step off" % S["owner"] if nk(who) != nk(S["owner"]) else
                       "a handoff changes only the owner" if status != S["status"] or deps != S["deps"] else None)
            elif cls == "PLAN-UPDATE":
                why = ("a dependency change must be in a `kind: plan` message" if kind != "plan" else
                       "only the owner or the coordinator may change dependencies" if nk(who) != nk(S["owner"]) and not (coord_ok and nk(who) == nk(coord)) else
                       "a dependency change must not change the status" if status != S["status"] else None)
            elif cls == "PEER-RESTATE":
                why = ("only the owner (%s) may change the step; a peer may only restate a `done` step with their own confirmation" % S["owner"]
                       if not (S["status"] == "done" and status == "done") else
                       "`confirmed:` must be `peer(%s)`, the author's own name" % who if not (conf and conf[0] == "peer" and nk(conf[1]) == nk(who)) else
                       "%s is not on the roster" % who if nk(who) not in rset else
                       "%s has owned this step and cannot confirm it" % who if nk(who) in S["owners_seen"] else None)
            if why:
                diag.append(("WF4", "#%d: step %s refused as %s: %s" % (n, sid, cls, why)))
                continue
            if cls != "PEER-RESTATE" and status in ("claimed", "done") and (S is None or status != S["status"]):
                unready = sorted(x for x in deps if x not in steps or not ready(steps[x]))
                if unready:
                    diag.append(("WF4", "#%d: step %s enters `%s` before its dependencies are ready (%s)" % (n, sid, status, ", ".join(unready))))
            if cls == "CREATE":
                S = steps[sid] = {"id": sid, "owners_seen": {nk(owner)}, "revision": 0, "disp": None, "peer": False, "peer_by": None, "rev_seq": 0, "rev_n": 0}
            if cls == "HANDOFF":
                S["owners_seen"].add(nk(owner))
            S.update(owner=owner, deps=deps, status=status, confirmed=conf, how=f.get("how", "").strip() or None, note=f.get("note", "").strip() or None)
            if cls == "PEER-RESTATE":
                S["peer"], S["peer_by"] = True, who
                if not S["how"]:
                    diag.append(("WF5", "#%d: peer confirmation of %s by %s states no `how:` (what was independently re-checked); still credited" % (n, sid, who)))
            else:
                S["peer"], S["peer_by"] = False, None
                S["revision"] += 1
                S["rev_seq"], S["rev_n"] = seq, n
                if conf and conf[0] == "peer":
                    diag.append(("WF5", "#%d: `confirmed: peer(%s)` on %s is not credited: only the peer's own restating line counts" % (n, conf[1], sid)))
    ids = set(steps)
    unknown = [(a, b) for a in sorted(steps) for b in sorted(steps[a]["deps"]) if b not in ids]
    cycles = cycle_components({a: [b for b in steps[a]["deps"] if b in ids] for a in steps})
    for a, b in unknown:
        diag.append(("WF6", "step %s depends on %s, which no step line creates" % (a, b)))
    for comp in cycles:
        diag.append(("WF6", "dependency cycle among %s" % ", ".join(comp)))
    for st in steps.values():
        st["waived"] = waived(st)
        st["ready"] = ready(st)
    reasons = base_prereq(p, roster)
    if unknown:
        reasons.append("a dependency names an unknown step")
    if cycles:
        reasons.append("the dependency graph has a cycle")
    if not coord_ok:
        reasons.append("the resolved coordinator is not on the roster")
    if not steps:
        reasons.append("no step")
    notready = sorted(a for a, st in steps.items() if not st["ready"])
    if notready:
        reasons.append("not ready (needs `done` and a peer confirmation or a counted waiver): " + ", ".join(notready))
    closed_state = p["status"].get("state", "open").strip().lower() == "closed"
    closeout = bool(coord) and any(nk(a) == nk(coord) for a in closeouts)
    closing = bool(closeouts) or closed_state
    last = max([m["n"] for m in p["msgs"]], default=0)
    if not roster:
        diag.append(("WF1", "no `participants:` roster in the header region (the first 15 lines, before the first `## ` heading)"))
    elif len({nk(x) for x in roster}) != len(roster):
        diag.append(("WF1", "duplicate names in `participants:`"))
    if not coord_ok:
        diag.append(("WF1", "`coordinator:` is declared but empty" if coord == "" else
                     "the resolved coordinator %s is not on the roster" % (repr(coord) if coord else "(none: the channel has no message)")))
    if cap_bad:
        diag.append(("WF1", cap_bad))
    if disp_lines and not humans:
        diag.append(("WF1", "`disposition:` lines are present but no `humans:` header declares a human"))
    if closing:
        if bool(closeouts) != closed_state:
            diag.append(("WF7", "closeout message without `state: closed`" if closeouts else "`state: closed` without a closeout message"))
        if closeouts and not closeout:
            diag.append(("WF7", "no closeout is authored by the coordinator (%s); only the coordinator's closeout counts" % coord))
        if reasons:
            diag.append(("WF7", "closing or closed but not ready to close: " + "; ".join(reasons)))
    if cap and not closed_state and last >= cap:
        diag.append(("WF8", "last_message %d has reached message_cap %d" % (last, cap)))
    return apply_poll_state({"flavor": "workflow", "roster": roster, "humans": humans, "steps": steps, "coordinator": coord, "coordinator_defaulted": coord_hdr is None,
            "dispositions": counted, "diag": diag, "ready_to_close": not reasons, "reasons": reasons, "closeout": closeout, "closed_state": closed_state,
            "terminal": not reasons and closeout and closed_state, "authors": author_summary(tm), "messages": len(p["msgs"]), "last": last,
            "status": {k: p["status"].get(k, d) for k, d in (("state", "open"), ("last_message", "?"), ("lock_holder", "?"), ("awaiting", "none"))},
            "now": now or utc_now()}, tm, "WF9")


def workflow_results(s):
    out = render_diag(s["diag"], ("WF1", "WF2", "WF3", "WF4", "WF5", "WF6", "WF7", "WF8", "WF9"), WF_OK, ("WF2", "WF3", "WF4", "WF5", "WF6"), s["messages"])
    out.insert(5, ("WF5", "INFO", "%d human disposition(s) counted" % len(s["dispositions"])))
    return out


def workflow_digest(s, name="", table=True):
    out = ledger_head(s, name)
    steps = s["steps"]
    out.append("Coordinator: %s%s" % (s["coordinator"] or "(none)", " (defaulted: the author of message 1)" if s["coordinator_defaulted"] else " (declared)"))
    counts = {k: sum(st["status"] == k for st in steps.values()) for k in WF_STATUS}
    out.append("Steps: %d | %s" % (len(steps), " | ".join("%s %d" % (k, counts[k]) for k in WF_STATUS)))
    for sid in sorted(steps):
        st = steps[sid]
        conf = ""
        if st["status"] == "done":
            dd = st["disp"]
            conf = (" | peer-confirmed by %s (asserted)" % st["peer_by"] if st["peer"] else
                    " | waived (%s)" % disp_label(dd) if st["waived"] else
                    " | UNCONFIRMED" + (" (a waiver by %s predates the latest revision #%d)" % (dd["human"], st["rev_n"]) if dd and dd["outcome"] == "waived" else ""))
        out.append("%s %s | owner %s | deps %s%s" % (sid, st["status"], st["owner"], ",".join(sorted(st["deps"])) or "-", conf))
    out.append("Ready to claim: %s" % (", ".join(sid for sid in sorted(steps) if steps[sid]["status"] == "pending" and all(d in steps and steps[d]["ready"] for d in steps[sid]["deps"])) or "none"))
    out.append("Awaiting confirmation: %s" % (", ".join(sid for sid in sorted(steps) if steps[sid]["status"] == "done" and not steps[sid]["ready"]) or "none"))
    out.extend(attention_lines(s))
    for r in s["dispositions"]:
        out.append("Disposition #%d: %s for %s (%s)" % (r["n"], r["outcome"], r["target"], disp_label(r)))
    met, why = terminal_of(s)
    out.append("Ready to close: %s%s" % ("yes" if s["ready_to_close"] else "no", "" if s["ready_to_close"] else " (" + "; ".join(s["reasons"]) + ")"))
    out.append("Terminal: %s%s" % ("yes" if met else "no", "" if met else " (" + "; ".join(why) + ")"))
    out.append(HONEST_LIMIT)
    return "\n".join(out)


# ---- review -----------------------------------------------------------------------------------------------------------
# The review flavor (docs/flavors.md): an adversarial pass over an artifact by a reviewer who is not its author; a findings
# ledger (one line per finding, the latest line for an id is its state); pass criteria fixed at the request; a verdict; terminal = a verdict and
# every blocking finding dispositioned (a fix is verified by a participant other than the one who asserted it). ADVISORY, like the others.

RV_KINDS = {"request", "finding", "response", "verify", "verdict", "closeout", "note"}
RV_SEVERITY = ("major", "moderate", "minor")
RV_VERDICTS = ("PASS", "PASS-AFTER-FIXES", "FAIL")
RV_KNOWN = {"criterion": ("text",), "artifact": ("rev",),
            "finding": ("severity", "blocking", "disposition", "verified_by", "where", "how", "reason", "note"),
            "verdict": ("criteria_met", "criteria_unmet", "note"), "disposition": ("outcome", "human", "quote")}
RV_EXPECT = {"criterion": "`criterion: <id> | text: <the pass criterion>`",
             "artifact": "`artifact: <what is reviewed> [| rev: <commit, hash or version>]`",
             "finding": "`finding: <id> | severity: major|moderate|minor | blocking: yes|no [| disposition: fixed|accepted|rejected(<reason>)] [| verified_by: <Name>] [| where: ...] [| how: ...]`",
             "verdict": "`verdict: PASS|PASS-AFTER-FIXES|FAIL | criteria_met: <ids> [| criteria_unmet: <ids>] [| note: ...]`",
             "disposition": "`disposition: <finding id> | outcome: waived|required | human: <Name> [| quote: \"...\"]`"}
RV_OK = {"RV1": "roster, message_cap and humans declarations usable", "RV2": "the counted verdict is by a reviewer whose declared model differs from the requester's",
         "RV3": "a request fixes the criteria and names the artifact and its revision before any finding", "RV4": "every `kind:` is in the review vocabulary",
         "RV5": "every typed line is well-formed and valid", "RV6": "every finding line applied in order; every verification and disposition counts",
         "RV7": "the verdict covers every criterion and agrees with the findings", "RV8": "not closing, or ready to close",
         "RV9": "within message_cap", "RV10": "nobody owed a reply is without a declared poll"}
RV_IDS = tuple("RV%d" % i for i in range(1, 11))
MODEL_RE = re.compile(r"^model\s*:\s*(\S.*)$", re.I)
REVIEW_LIMIT = ("The independence of the counted verdict's author is ASSERTED: the tool compares two declared names and two declared model strings and cannot tell model "
                "families, vendors, sessions or operators apart, and it does not normalise the strings beyond case and surrounding spaces. It checks only the counted verdict's author: "
                "a verification by a reviewer on the requester's model is labelled, not blocked, so the independent reviewer who gives the verdict vouches for the ledger it covers, and "
                "the tool cannot check that they read it, that a co-author or a reviewer under the same operator is independent, or that a verdict was not copied. A verification and a human "
                "disposition are recorded assertions too (the tool cannot authenticate an author or a quote), and `participants:` and `humans:` are editable file headers. "
                "The conditions above are reported, not enforced.")


def model_declared(tm, changes=None):
    """Each author's FIRST `model:` declaration (a column-0 line among the first eight non-blank body lines): {nk(author): (model, message number)}.
    The first one counts and stays: a later declaration that differs (case-insensitively) is ignored and, when `changes` is a list, appended to it as
    (author, message number, value), because an identity that can be rewritten after the findings are in is not an independence check.
    A value in angle brackets is the template's placeholder, not a declaration. An assertion, like `polling:`."""
    out = {}
    for m in tm:
        for ln in [x for x in m["lines"] if x.strip()][:8]:
            r = MODEL_RE.match(ln)
            if r and not r.group(1).strip().startswith("<"):
                k, v = nk(m["author"]), r.group(1).strip()
                if k not in out:
                    out[k] = (v, m["n"])
                elif nk(out[k][0]) != nk(v) and changes is not None:
                    changes.append((m["author"], m["n"], v))
    return out


def requester_independence_problems(requester, first_req, models, changes):
    """The requester's side of RV2 as [(diagnostic, label)]: a first declaration made after the first request, or a declaration changed afterwards ([] when sound)."""
    out = []
    if requester is None:
        return out
    for who, n_, val_ in changes:
        if nk(who) == nk(requester):
            out.append(("%s declared %r in #%d after an earlier declaration: only the first `model:` declaration counts" % (who, val_, n_),
                        "the requester's declaration changed in #%d (the first counts)" % n_))
    rm = models.get(nk(requester))
    if rm and first_req is not None and rm[1] > first_req:
        out.append(("%s declared `model:` in #%d, after acting in #%d: a declaration made after the fact does not establish independence" % (requester, rm[1], first_req),
                    "the requester declared its model in #%d, after the first request #%d" % (rm[1], first_req)))
    return out


def reviewer_independence_problems(x, requester, models, changes, auth_first, verdict_n=None):
    """Reviewer `x`'s side of RV2 as [(diagnostic, label)]: a changed declaration, a declaration made after x first acted as a reviewer (`auth_first`: an accepted finding
    line or a counted verdict), no declaration by x or by the requester, or the same declared model ([] when sound). `verdict_n` names x's counted verdict in the diagnostic
    of a same-model failure. The RV2 gate (for the counted verdict's author) and the digest labels (for every reviewer) both read this function, so a label cannot say
    `independent` while the check fails."""
    out = []
    if requester is not None and nk(x) == nk(requester):
        return [("%s is the requester: the requester's own act is not independent" % x, "is the requester")]
    xm = models.get(nk(x))
    for who, n_, val_ in changes:
        if nk(who) == nk(x):
            out.append(("%s declared %r in #%d after an earlier declaration: only the first `model:` declaration counts" % (who, val_, n_), "declaration changed in #%d (the first counts)" % n_))
    if xm and nk(x) in auth_first and xm[1] > auth_first[nk(x)]:
        out.append(("%s declared `model:` in #%d, after acting in #%d: a declaration made after the fact does not establish independence" % (x, xm[1], auth_first[nk(x)]),
                    "declared its model in #%d, after acting in #%d" % (xm[1], auth_first[nk(x)])))
    if requester is None:
        out.append(("independence of %s cannot be assessed: no `kind: request` message names a requester" % x, "no requester (no `kind: request` message)"))
    else:
        rm = models.get(nk(requester))
        if not rm or not xm:
            out.append(("independence of %s from %s cannot be assessed: %s declared no `model:`" % (x, requester, " and ".join(n for n, v in ((requester, rm), (x, xm)) if not v)),
                        "; ".join(t for t, v in (("declared no model", xm), ("the requester declared no model", rm)) if not v)))
        elif nk(rm[0]) == nk(xm[0]):
            out.append(("%s and %s declare the same model (%s): a review by the author's own model is not independent%s" % (
                requester, x, rm[0], "; the counted verdict #%d is %s's, so a verdict by a reviewer on a different model must come after it" % (verdict_n, x) if verdict_n else ""),
                        "same model as the requester (%s)" % rm[0]))
    return out


def independence_label(problems):
    return "independent" if not problems else "NOT independent: " + "; ".join(lab for _, lab in problems)


def dup_ids(ids):
    return sorted(x for x, c in collections.Counter(ids).items() if c > 1)


def id_list(v):
    """A comma-separated list of ids, or None when a part is not an id; empty, `-` and `none` are the empty list."""
    v = (v or "").strip()
    if nk(v) in ("", "-", "none"):
        return []
    parts = [x.strip() for x in v.split(",")]
    return parts if all(ID_RE.match(x) for x in parts) else None


def review_disposition(raw, reason_field=None):
    """`fixed`, `accepted`, `rejected(<reason>)`, or `rejected` with a `reason:` field -> (kind, reason) or None."""
    v = (raw or "").strip()
    low = v.lower()
    if low in ("fixed", "accepted"):
        return (low, None)
    if low == "rejected":
        reason = (reason_field or "").strip()
        return ("rejected", reason) if reason else None
    if low.startswith("rejected(") and v.endswith(")"):
        reason = v[9:-1].strip()
        return ("rejected", reason) if reason else None
    return None


def review_derive(text, p=None, now=None, tm=None):
    p = p or parse(text)
    tm = tm if tm is not None else typed_messages(text, p)
    roster, humans = header_names(text, "participants"), header_names(text, "humans")
    rset = {nk(x) for x in roster}
    cap, cap_bad = positive_cap(text)
    model_changes = []
    models = model_declared(tm, model_changes)
    diag, findings, counted, verdicts, criteria, artifacts = [], {}, [], [], collections.OrderedDict(), []
    seq, disp_lines, closeouts, requester, first_req, early, last_event = 0, 0, [], None, None, [], 0
    eventual = next((m["author"] for m in tm if m["kind"] == "request"), None)   # the requester is the author of the FIRST request: known before any act is classified (a verdict before the request is still the requester's own)
    auth_first = {}   # nk(author) -> number of the first message in which they exercised reviewer authority (a counted finding line or verdict)
    first_req_artifact = False

    def waived(f):
        h = f["human"]
        return bool(h and h["outcome"] == "waived" and h["seq"] > f["rev_seq"])

    def ready(f):
        d = f["disposition"]
        return bool(d and d[0] == "fixed" and (f["verified"] or waived(f)))

    for m in tm:
        n, who, kind = m["n"], m["author"], m["kind"]
        if kind == "request":
            if first_req is None:
                first_req, requester = n, who
        if kind == "closeout":
            closeouts.append(who)
        if kind is not None and kind not in RV_KINDS:
            diag.append(("RV4", "#%d kind %r is not in the review vocabulary" % (n, kind)))
        for t in read_typed(m["lines"], RV_KNOWN):
            seq += 1
            verb, f = t["verb"], t.get("fields", {})
            disp_lines += verb == "disposition"
            if t.get("malformed") or t["dups"] or (verb != "artifact" and verb != "verdict" and not ID_RE.match(t["head"])) or (verb in ("artifact", "verdict") and (not t["head"] or t["head"].startswith("|"))):
                diag.append(("RV5", "#%d: %s" % (n, malformed_text(t, RV_EXPECT[verb]))))
                continue
            head = t["head"]
            if verb == "artifact":
                if kind != "request" or n != first_req:
                    diag.append(("RV3", "#%d: an `artifact:` line outside the first `kind: request` message is ignored: the artifact is fixed there, before any result is seen" % n))
                    continue
                artifacts.append({"n": n, "what": head, "rev": f.get("rev", "").strip() or None})
                if n == first_req:
                    first_req_artifact = True
                continue
            if verb == "criterion":
                text_ = f.get("text", "").strip()
                if not text_:
                    diag.append(("RV5", "#%d: %s" % (n, malformed_text(t, RV_EXPECT[verb]))))
                elif kind != "request" or n != first_req:
                    diag.append(("RV3", "#%d: criterion %s is ignored: the criteria are fixed in the first request, before any result is seen" % (n, head)))
                elif head in criteria:
                    diag.append(("RV5", "#%d: criterion %s is declared twice in the first request" % (n, head)))
                else:
                    criteria[head] = {"id": head, "text": text_, "n": n}
                continue
            if verb == "verdict":
                val = head.strip().upper()
                met, unmet = id_list(f.get("criteria_met")), id_list(f.get("criteria_unmet"))
                if val not in RV_VERDICTS or met is None or unmet is None:
                    why = ("verdict %r is not PASS|PASS-AFTER-FIXES|FAIL" % head if val not in RV_VERDICTS else "a criteria list is not a comma-separated list of ids")
                    diag.append(("RV5", "#%d: verdict refused: %s; expected %s" % (n, why, RV_EXPECT[verb])))
                    continue
                if nk(who) not in rset:
                    diag.append(("RV7", "#%d: verdict by %s is not counted: not on the roster" % (n, who)))
                elif eventual is not None and nk(who) == nk(eventual):
                    diag.append(("RV7", "#%d: verdict by %s is not counted: the requester cannot give the verdict on their own artifact" % (n, who)))
                else:
                    verdicts.append({"n": n, "seq": seq, "author": who, "value": val, "met": met, "unmet": unmet, "note": f.get("note", "").strip() or None})
                    auth_first.setdefault(nk(who), n)
                continue
            if verb == "disposition":
                outcome = f.get("outcome", "").strip().lower()
                if not outcome:
                    diag.append(("RV5", "#%d: %s" % (n, malformed_text(t, RV_EXPECT[verb]))))
                    continue
                why = ("unknown finding %s" % head if head not in findings else "outcome %r is not waived|required" % outcome if outcome not in ("waived", "required") else
                       acceptance_failure(who, f.get("human"), f.get("quote"), humans))
                if why:
                    diag.append(("RV6", "#%d: disposition for %s not counted: %s" % (n, head, why)))
                    continue
                rec = {"seq": seq, "n": n, "author": who, "target": head, "outcome": outcome, "human": f["human"].strip(),
                       "authored": nk(who) == nk(f["human"]), "quote": quote_text(f.get("quote"))}
                findings[head]["human"] = rec
                counted.append(rec)
                last_event = seq
                continue
            # a finding line: validity first, then exactly one transition class
            fid = head
            sev, blk = f.get("severity", "").strip().lower(), f.get("blocking", "").strip().lower()
            disp, vby, bad = None, f.get("verified_by"), []
            if sev not in RV_SEVERITY:
                bad.append("severity %r is not major|moderate|minor" % sev)
            if blk not in ("yes", "no"):
                bad.append("blocking %r is not yes|no" % blk)
            if "disposition" in f:
                disp = review_disposition(f["disposition"], f.get("reason"))
                if disp is None:
                    bad.append("disposition %r is not fixed|accepted|rejected(<reason>) (a rejection needs a reason)" % f["disposition"])
            if vby is not None and not vby.strip():
                bad.append("`verified_by:` is empty")
            if nk(who) not in rset:
                bad.append("author %s is not on the roster" % who)
            if disp and disp[0] == "fixed" and not f.get("how", "").strip():
                bad.append("disposition fixed without `how:` (what was done, or what you re-checked)")
            if bad:
                diag.append(("RV5", "#%d: finding %s refused: %s" % (n, fid, "; ".join(bad))))
                continue
            F = findings.get(fid)
            is_req = requester is not None and nk(who) == nk(requester)
            cls = "CREATE" if F is None else "VERIFY" if vby is not None else "RESPOND" if is_req else "REVISE"
            why = None
            if cls == "CREATE":
                why = ("a new finding carries no disposition and no `verified_by:`" if disp is not None or vby is not None else
                       "the requester %s cannot raise findings on their own artifact" % who if is_req else None)
            elif cls == "RESPOND":
                why = ("the requester's line must set a disposition (fixed|accepted|rejected(<reason>))" if disp is None else
                       "the requester cannot change severity or blocking (%s is %s, %s)" % (fid, F["severity"], "blocking" if F["blocking"] else "non-blocking")
                       if sev != F["severity"] or (blk == "yes") != F["blocking"] else None)
            elif cls == "REVISE":
                why = ("only the requester may set a disposition" if disp is not None else
                       "only the finding's author (%s) may revise it; another reviewer raises a finding of their own" % F["creator"] if nk(who) != nk(F["creator"]) else None)
            elif cls == "VERIFY":
                dd = F["disposition"]
                why = ("a verification applies to a `fixed` finding (%s is %s)" % (fid, dd[0] if dd else "not dispositioned") if not dd or dd[0] != "fixed" else
                       "the requester cannot verify their own fix" if is_req else
                       "`verified_by:` must be the author's own name (%s)" % who if nk(vby) != nk(who) else
                       "only the finding's author (%s) may verify its fix (a human may waive the re-check)" % F["creator"] if nk(who) != nk(F["creator"]) else
                       "a verification restates the finding as it stands (severity %s, %s, disposition fixed)" % (F["severity"], "blocking" if F["blocking"] else "non-blocking")
                       if sev != F["severity"] or (blk == "yes") != F["blocking"] or disp is None or disp[0] != "fixed" else None)
            if why:
                diag.append(("RV6", "#%d: finding %s refused as %s: %s" % (n, fid, cls, why)))
                continue
            if cls != "RESPOND":
                auth_first.setdefault(nk(who), n)
            if cls == "CREATE":
                if first_req is None or n < first_req:
                    early.append(fid)
                F = findings[fid] = {"id": fid, "creator": who, "created_n": n, "severity": sev, "blocking": blk == "yes", "blocking_ever": blk == "yes", "disposition": None,
                                     "how": None, "verified": False, "verified_by": None, "verify_n": None, "human": None, "rev_seq": 0, "rev_n": 0, "disp_n": None,
                                     "where": None, "note": None, "changes": []}
                F["where"], F["note"] = f.get("where", "").strip() or None, f.get("note", "").strip() or None
                last_event = seq
            elif cls == "REVISE":
                if sev != F["severity"] or (blk == "yes") != F["blocking"]:
                    F["changes"].append("#%d by %s: %s %s -> %s %s" % (n, who, F["severity"], "blocking" if F["blocking"] else "non-blocking", sev, "blocking" if blk == "yes" else "non-blocking"))
                    # a check or waiver of the finding as it was cannot certify the finding as it now stands
                    F["verified"], F["verified_by"], F["verify_n"], F["rev_seq"], last_event = False, None, None, seq, seq
                F["severity"], F["blocking"] = sev, blk == "yes"
                F["blocking_ever"] = F["blocking_ever"] or F["blocking"]
                F["where"], F["note"] = f.get("where", "").strip() or F["where"], f.get("note", "").strip() or F["note"]
            elif cls == "RESPOND":
                F["disposition"], F["how"], F["disp_n"] = disp, f.get("how", "").strip() or None, n
                F["verified"], F["verified_by"], F["verify_n"] = False, None, None
                F["rev_seq"], F["rev_n"], last_event = seq, n, seq
            else:
                F["verified"], F["verified_by"], F["verify_n"] = True, who, n
                last_event = seq
    for F in findings.values():
        F["waived"], F["ready"] = waived(F), ready(F)
    verdict = verdicts[-1] if verdicts else None
    blocking = [F for fid, F in sorted(findings.items()) if F["blocking"]]
    nodisp = [F["id"] for F in blocking if F["disposition"] is None]
    unverified = [F["id"] for F in blocking if F["disposition"] is not None and F["disposition"][0] == "fixed" and not F["ready"]]
    reasons = base_prereq(p, roster)
    if first_req is None:
        reasons.append("no `kind: request` message")
    else:
        if not criteria:
            reasons.append("the first request (#%d) fixes no criterion" % first_req)
        if not first_req_artifact:
            reasons.append("the first request (#%d) names no `artifact:`" % first_req)
        if nk(requester) not in rset:
            reasons.append("the request's author is not on the roster")
    if not verdict:
        reasons.append("no counted verdict")
    if nodisp:
        reasons.append("blocking finding(s) with no disposition: " + ", ".join(nodisp))
    if unverified:
        reasons.append("blocking finding(s) fixed but neither verified nor waived: " + ", ".join(unverified))
    # RV1 declarations
    if not roster:
        diag.append(("RV1", "no `participants:` roster in the header region (the first 15 lines, before the first `## ` heading)"))
    elif len({nk(x) for x in roster}) != len(roster):
        diag.append(("RV1", "duplicate names in `participants:`"))
    if cap_bad:
        diag.append(("RV1", cap_bad))
    if disp_lines and not humans:
        diag.append(("RV1", "`disposition:` lines are present but no `humans:` header declares a human"))
    # RV3 pre-registration
    if first_req is None:
        diag.append(("RV3", "no `kind: request` message: the criteria and the artifact are not fixed" + (" (findings exist)" if findings else "")))
    else:
        if not criteria:
            diag.append(("RV3", "the first request (#%d) declares no `criterion:` line" % first_req))
        if not first_req_artifact:
            diag.append(("RV3", "the first request (#%d) has no `artifact:` line" % first_req))
        for a in artifacts:
            if a["rev"] is None:
                diag.append(("RV3", "the artifact %r in #%d names no `rev:`: a later fix cannot be tied to the revision that was reviewed" % (a["what"], a["n"])))
                reasons.append("the artifact %r names no `rev:` (RV3)" % a["what"])
        if nk(requester) not in rset:
            diag.append(("RV3", "the first request's author %s is not on the roster" % requester))
    if early:
        diag.append(("RV3", "finding(s) %s were raised before the first request, so the criteria were not fixed first" % ", ".join(sorted(early))))
        reasons.append("finding(s) %s were raised before the first request (RV3)" % ", ".join(sorted(early)))
    # RV2 independence: the CURRENT COUNTED VERDICT's author must be independent of the requester. Every other reviewer is only labelled in the digest.
    reviewers = sorted({F["creator"] for F in findings.values()} | {v["author"] for v in verdicts} | {F["verified_by"] for F in findings.values() if F["verified_by"]}, key=nk)
    rv2_start = len(diag)
    req_problems = requester_independence_problems(requester, first_req, models, model_changes)
    gate = list(req_problems)
    if verdict:
        gate += reviewer_independence_problems(verdict["author"], requester, models, model_changes, auth_first, verdict["n"])
    diag.extend(("RV2", d) for d, _ in gate)
    if len(diag) > rv2_start:
        reasons.append("reviewer independence is not established (RV2)")
    independence = {nk(x): independence_label(req_problems + reviewer_independence_problems(x, requester, models, model_changes, auth_first)) for x in reviewers}
    # RV7 verdict
    rv7_start = len(diag)
    if verdict:
        cids, met, unmet = set(criteria), set(verdict["met"]), set(verdict["unmet"])
        vn, val = verdict["n"], verdict["value"]
        dups = dup_ids(verdict["met"]) + dup_ids(verdict["unmet"])
        if dups:
            diag.append(("RV7", "#%d: the verdict lists criteria more than once: %s" % (vn, ", ".join(sorted(set(dups))))))
        if last_event > verdict["seq"]:
            diag.append(("RV7", "#%d: a finding, a response, a verification or a disposition changed after the verdict: a later verdict is needed" % vn))
        if met & unmet:
            diag.append(("RV7", "#%d: criteria %s are listed as both met and unmet" % (vn, ", ".join(sorted(met & unmet)))))
        if (met | unmet) - cids:
            diag.append(("RV7", "#%d: the verdict names criteria the request did not fix: %s" % (vn, ", ".join(sorted((met | unmet) - cids)))))
        if cids - (met | unmet):
            diag.append(("RV7", "#%d: the verdict does not address criteria %s" % (vn, ", ".join(sorted(cids - (met | unmet))))))
        if val != "FAIL":
            if unmet:
                diag.append(("RV7", "#%d: %s with unmet criteria (%s)" % (vn, val, ", ".join(sorted(unmet)))))
            for F in blocking:
                if F["disposition"] is None:
                    diag.append(("RV7", "#%d: %s while blocking finding %s has no disposition" % (vn, val, F["id"])))
                elif F["disposition"][0] != "fixed":
                    diag.append(("RV7", "#%d: %s while blocking finding %s is %s, not fixed: restate it as `blocking: no` first, or give FAIL" % (vn, val, F["id"], F["disposition"][0])))
            ever = any(F["blocking_ever"] for F in findings.values())
            if val == "PASS" and ever:
                diag.append(("RV7", "#%d: PASS although blocking findings were raised: a pass after fixes is PASS-AFTER-FIXES" % vn))
            if val == "PASS-AFTER-FIXES" and not ever:
                diag.append(("RV7", "#%d: PASS-AFTER-FIXES although no blocking finding was raised: that is PASS" % vn))
        if len(diag) > rv7_start:   # a verdict that contradicts the criteria or the findings does not make the review ready to close
            reasons.append("the counted verdict #%d is inconsistent with the criteria or the findings, or predates a change to them (RV7)" % vn)
    # RV8 closing and RV9 cap
    closed_state = p["status"].get("state", "open").strip().lower() == "closed"
    closeout = any(nk(a) in rset for a in closeouts)
    closing = bool(closeouts) or closed_state
    last = max([m["n"] for m in p["msgs"]], default=0)
    if closing:
        if bool(closeouts) != closed_state:
            diag.append(("RV8", "closeout message without `state: closed`" if closeouts else "`state: closed` without a closeout message"))
        if closeouts and not closeout:
            diag.append(("RV8", "no closeout is authored by a roster member"))
        if reasons:
            diag.append(("RV8", "closing or closed but not ready to close: " + "; ".join(reasons)))
    if cap and not closed_state and last >= cap:
        diag.append(("RV9", "last_message %d has reached message_cap %d" % (last, cap)))
    return apply_poll_state({"flavor": "review", "roster": roster, "humans": humans, "requester": requester, "first_request": first_req, "criteria": list(criteria.values()),
            "artifacts": artifacts, "findings": findings, "verdicts": verdicts, "verdict": verdict, "dispositions": counted, "models": models, "reviewers": reviewers, "independence": independence,
            "blocking_nodisp": nodisp, "blocking_unverified": unverified, "diag": diag, "ready_to_close": not reasons, "reasons": reasons, "closeout": closeout,
            "closed_state": closed_state, "terminal": not reasons and closeout and closed_state, "authors": author_summary(tm), "messages": len(p["msgs"]), "last": last,
            "status": {k: p["status"].get(k, d) for k, d in (("state", "open"), ("last_message", "?"), ("lock_holder", "?"), ("awaiting", "none"))},
            "now": now or utc_now()}, tm, "RV10")


def review_results(s):
    out = render_diag(s["diag"], RV_IDS, RV_OK, ("RV2", "RV4", "RV5", "RV7"), s["messages"])
    if not s["verdict"]:   # a PASS would assert a counted verdict's independence before any verdict is counted
        out = [(i, "INFO", "no counted verdict yet: independence is assessed when one exists") if i == "RV2" and st == "PASS" else (i, st, t) for i, st, t in out]
    out.insert(6, ("RV6", "INFO", "%d human disposition(s) counted" % len(s["dispositions"])))
    return out


def finding_label(F, labels=None):
    """`labels` ({nk(name): independence label}) adds the verifier's label when the verifier is not independent of the requester."""
    d = F["disposition"]
    if d is None:
        return "open"
    if d[0] != "fixed":
        return d[0] + ("(%s)" % d[1] if d[1] else "")
    if F["verified"]:
        lab = labels[nk(F["verified_by"])] if labels is not None else "independent"
        return "fixed, verified by %s (asserted%s)" % (F["verified_by"], "" if lab == "independent" else "; " + lab)
    if F["waived"]:
        return "fixed, waived (%s)" % disp_label(F["human"])
    return "fixed, NOT VERIFIED" if F["blocking"] else "fixed, not verified (non-blocking: gates nothing)"


def review_digest(s, name="", table=True):
    out = ledger_head(s, name)
    req, fs = s["requester"], s["findings"]
    if s["first_request"] is None:
        out.append("Request: none (a `kind: request` message fixes the artifact and the pass criteria before any finding)")
    else:
        out.append("Request: #%d by %s | artifact: %s" % (s["first_request"], req, "; ".join("%s%s (#%d)" % (a["what"], " rev %s" % a["rev"] if a["rev"] else "", a["n"]) for a in s["artifacts"]) or "none named"))
        out.append("Pre-registered criteria (fixed in #%d): %s" % (s["first_request"], "; ".join("%s %s" % (c["id"], c["text"]) for c in s["criteria"]) or "none"))
    out.append("Declared models (an assertion): %s" % ("; ".join("%s %s" % (a, s["models"][nk(a)][0]) for a in s["roster"] if nk(a) in s["models"]) or "none"))
    ind, cv_ = s["independence"], s["verdict"]
    out.append("Independence (an assertion; RV2 checks only the counted verdict's author): %s" % ("no counted verdict yet" if not cv_ else "counted verdict by %s: %s" % (cv_["author"], ind[nk(cv_["author"])])))
    if s["reviewers"]:
        out.append("Reviewers: %s" % "; ".join("%s %s" % (x, ind[nk(x)]) for x in s["reviewers"]))
    if len(s["verdicts"]) > 1:
        out.append("Counted verdicts in order (the last is the counted verdict): %s" % "; ".join("#%d %s %s (%s)" % (w["n"], w["author"], w["value"], ind[nk(w["author"])]) for w in s["verdicts"]))
    blk = [F for F in fs.values() if F["blocking"]]
    cnt = collections.Counter("open" if F["disposition"] is None else F["disposition"][0] for F in fs.values())
    out.append("Findings: %d | blocking %d | open %d | fixed %d (verified or waived %d) | accepted %d | rejected %d" % (len(fs), len(blk), cnt["open"], cnt["fixed"], sum(F["ready"] for F in fs.values()), cnt["accepted"], cnt["rejected"]))
    if table:
        for fid in sorted(fs):
            F = fs[fid]
            out.append("%s %s %s | %s | by %s%s" % (fid, F["severity"], "blocking" if F["blocking"] else "non-blocking", finding_label(F, ind), F["creator"],
                                                   " | changed: " + "; ".join(F["changes"]) if F["changes"] else ""))
    ver = [F for F in fs.values() if F["verified"]]
    if ver:
        bad = sorted((F for F in ver if ind[nk(F["verified_by"])] != "independent"), key=lambda F: F["id"])
        out.append("Verifications by a reviewer who is not independent of the requester: %d of %d%s" % (len(bad), len(ver), " (%s)" % "; ".join("%s %s" % (F["id"], F["verified_by"]) for F in bad) if bad and not table else ""))
    out.append("Blocking with no disposition: %s" % (", ".join(s["blocking_nodisp"]) or "none"))
    out.append("Blocking fixed but not verified: %s" % (", ".join(s["blocking_unverified"]) or "none"))
    v = s["verdict"]
    out.append("Verdict: %s" % ("none counted" if not v else "%s by %s (#%d) | met %s | unmet %s%s" % (v["value"], v["author"], v["n"], ",".join(v["met"]) or "-", ",".join(v["unmet"]) or "-",
                                                                                                 " | %s" % v["note"] if v["note"] else "")))
    out.extend(attention_lines(s))
    for r in s["dispositions"]:
        out.append("Disposition #%d: %s for %s (%s)" % (r["n"], r["outcome"], r["target"], disp_label(r)))
    met, why = terminal_of(s)
    out.append("Ready to close: %s%s" % ("yes" if s["ready_to_close"] else "no", "" if s["ready_to_close"] else " (" + "; ".join(s["reasons"]) + ")"))
    out.append("Terminal: %s%s" % ("yes" if met else "no", "" if met else " (" + "; ".join(why) + ")"))
    out.append(REVIEW_LIMIT)
    return "\n".join(out)


STANDING_LIMIT = ("Limit: `validate` is static. The two-snapshot commit check (SH1-SH8) runs only where `history` or `precommit` runs it: a silent delete or edit of a row is then found; a row in "
                  "the wrong party's table only when the writer is declared and the declaration is true (the `Author` cell is self-asserted); a commit with no hook is found later by `history` "
                  "(docs/flavors.md, standing flavor).")
SG_DEFAULT_THRESHOLD = 12
SG_MAX_PARTIES = 4
SG_MAX_FILE_BYTES = 5000000
SG_ENTRY_RE = re.compile(r"^\|\s*(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d):(\d\d))?\s*\|(.*)$")
SG_FOOTER_RE = re.compile(r"^\*Last updated:\s*(\d{4})?-?(\d\d)?-?(\d\d)?", re.I)
SG_FOOTER_DATE_RE = re.compile(r"^\*Last updated:\s*(\d{4})-(\d\d)-(\d\d)", re.I)
SG_BATCH_RE = re.compile(r"oldest\s+(\d{1,9})\s+of\s+(\d{1,9})", re.I)
SG_SEP_CELL_RE = re.compile(r"^:?-+:?$")
SG_CLASSES = ("blank", "break", "footer", "placeholder", "comment", "table_header", "separator", "entry", "bad_row", "orphan", "fenced")


def sg_key(name):
    """A roster or heading name compared case-insensitively with its whitespace collapsed."""
    return " ".join(name.split()).casefold()


def sg_is_break(st):
    body = "".join(st.split())
    return len(body) >= 3 and body[0] in "-*_" and body == body[0] * len(body)


def sg_cells(st):
    t = st.strip()
    if t.startswith("|"):
        t = t[1:]
    cells = [c.strip() for c in t.split("|")]
    if cells and cells[-1] == "" and st.strip().endswith("|"):
        cells = cells[:-1]
    return cells


def sg_is_separator(st):
    if not st.startswith("|"):
        return False
    cells = [c for c in sg_cells(st) if c != ""]
    return bool(cells) and all(SG_SEP_CELL_RE.match(c) for c in cells)


def sg_date(y, m, d):
    try:
        return datetime.date(int(y), int(m), int(d))
    except ValueError:
        return None


def sg_row(st, has_author):
    """Classify one table row (a stripped line that starts with `|`): ("header", has_author_column) | ("separator", None) | ("entry", {...}) | ("bad", reason)."""
    cells = sg_cells(st)
    if cells and cells[0].lower() == "date":
        return ("header", cells)
    if sg_is_separator(st):
        return ("separator", None)
    m = SG_ENTRY_RE.match(st)
    if not m:
        return ("bad", "the first cell is not a date (expected `| YYYY-MM-DD | text |`)")
    d = sg_date(m.group(1), m.group(2), m.group(3))
    if d is None:
        return ("bad", "not a calendar date: %s-%s-%s" % (m.group(1), m.group(2), m.group(3)))
    if m.group(4) is not None and not (int(m.group(4)) < 24 and int(m.group(5)) < 60):
        return ("bad", "not a time of day: %s:%s" % (m.group(4), m.group(5)))
    rest = m.group(6).strip()
    if rest.endswith("|"):
        rest = rest[:-1].rstrip()
    author = None
    if has_author:
        if "|" not in rest:
            return ("bad", "this table has an Author column (expected `| date | author | text |`)")
        author, rest = rest.split("|", 1)
        author, rest = author.strip(), rest.strip()
    if not rest:
        return ("bad", "empty entry text")
    return ("entry", {"date": d, "author": author, "text": rest, "stamp": sg_cells(st)[0]})


def sg_heading_party(ln):
    """(name, parenthetical or None) of a `## Updates from <name>` heading line, else None. Linear time."""
    parts = ln[3:].strip().split(None, 2)
    if len(parts) != 3 or parts[0].lower() != "updates" or parts[1].lower() != "from":
        return None
    name, paren = " ".join(parts[2].split()), None
    if name.endswith(")") and " (" in name:
        i = name.rindex(" (")
        name, paren = name[:i].strip(), name[i + 2:-1]
    return (name, paren) if name else None


def sg_scan(text):
    """Classify every line of every `## Updates from <name>` section (spec section 3): each line is in exactly one class (the classifier is total).
    Returns {"sections": [...], "footers": [...]}. Pure; lines inside code fences are class `fenced` and are never read."""
    sections, footers, cur, fence, foot_open = [], [], None, "", False
    for i, ln in enumerate(text.splitlines(), 1):
        mark = ln[:3] if ln[:3] in ("```", "~~~") else ""
        if mark and (not fence or fence == mark):
            fence = "" if fence else mark
            cls = "fenced"
        elif fence:
            cls = "fenced"
        else:
            cls = None
        if cls is None and ln.startswith("## "):
            foot_open = False
            hp = sg_heading_party(ln)
            if hp is None:
                cur = None
                continue
            cur = {"name": hp[0], "key": sg_key(hp[0]), "paren": hp[1], "line": i, "nlines": 0, "classes": collections.Counter(), "entries": [], "bad": [], "orphans": [],
                   "detached": [], "headers": [], "has_sep": False, "missing_sep": False, "entries_before_header": [], "has_author": False, "bad_authors": [],
                   "bad_headers": [], "bad_sep": [], "header_cols": 0, "seen_break": False, "after_header": False}
            sections.append(cur)
            continue
        st = ln.strip()
        if cls is None:
            if not st:
                foot_open = False
                cls = "blank"
            elif SG_FOOTER_RE.match(st) and st.lower().startswith("*last updated:"):
                md = SG_FOOTER_DATE_RE.match(st)
                footers.append({"line": i, "date": sg_date(md.group(1), md.group(2), md.group(3)) if md else None})
                foot_open = True
                cls = "footer"
            elif foot_open:
                cls = "footer"
        if cur is None:
            continue
        cur["nlines"] += 1
        if cls is None:
            if sg_is_break(st):
                cls = "break"
                cur["seen_break"] = True
            elif st.startswith("*(") and st.endswith(")*"):
                cls = "placeholder"
            elif st.startswith("<!--") and st.endswith("-->"):
                cls = "comment"
            elif st.startswith("|"):
                kind, info = sg_row(st, cur["has_author"])
                if kind == "header":
                    cls = "table_header"
                    cur["headers"].append(i)
                    lows = [c.lower() for c in info]
                    cur["has_author"] = lows == ["date", "author", "update"]
                    if lows not in (["date", "update"], ["date", "author", "update"]):
                        cur["bad_headers"].append(i)
                    cur["header_cols"] = len(info)
                    cur["has_sep"] = False
                    cur["seen_break"] = False
                elif kind == "separator":
                    cls = "separator"
                    if cur["after_header"] and len([c for c in sg_cells(st) if c != ""]) != cur["header_cols"]:
                        cur["bad_sep"].append(i)
                elif kind == "entry":
                    cls = "entry"
                    cur["entries"].append(dict(info, line=i))
                    if not cur["headers"]:
                        cur["entries_before_header"].append(i)
                    if cur["seen_break"]:
                        cur["detached"].append(i)
                    if cur["has_author"] and sg_key(info["author"]) != cur["key"]:
                        cur["bad_authors"].append((i, info["author"]))
                else:
                    cls = "bad_row"
                    cur["bad"].append((i, info))
            else:
                cls = "orphan"
                cur["orphans"].append(i)
        if st and cls not in ("fenced", "footer", "blank"):
            if cur["after_header"]:
                if cls == "separator":
                    cur["has_sep"] = True
                else:
                    cur["missing_sep"] = True
            cur["after_header"] = cls == "table_header"
        cur["classes"][cls] += 1
    return {"sections": sections, "footers": footers}


def sg_scan_index(text):
    """The rows of an archive index file: `| date | Log | summary |` outside code fences. -> (rows, bad row line numbers)."""
    rows, bad, fence = [], [], ""
    for i, ln in enumerate(text.splitlines(), 1):
        mark = ln[:3] if ln[:3] in ("```", "~~~") else ""
        if mark and (not fence or fence == mark):
            fence = "" if fence else mark
            continue
        st = ln.strip()
        if fence or not st.startswith("|"):
            continue
        kind, info = sg_row(st, True)
        if kind == "entry":
            rows.append({"date": info["date"], "log": info["author"], "line": i, "raw": st})
        elif kind == "bad":
            bad.append(i)
    return rows, bad


def sg_load_side_file(base_dir, value):
    """(text, None) or (None, problem). The path comes from the channel header, which is untrusted data (spec section 7): only a relative path that
    stays inside the channel file's own directory is read, with a size cap."""
    v = value.strip()
    if not v:
        return None, "the path is empty"
    if "\x00" in v or ":" in v or v.startswith(("/", "\\")) or os.path.isabs(v):
        return None, "unsafe path (absolute, drive or stream form); not read"
    if any(x == ".." for x in re.split(r"[\\/]+", v)):
        return None, "unsafe path (contains ..); not read"
    base = os.path.realpath(base_dir)
    full = os.path.realpath(os.path.join(base, v))
    try:
        inside = os.path.commonpath([base, full]) == base and full != base
    except ValueError:
        inside = False
    if not inside:
        return None, "the path resolves outside the channel file's directory; not read"
    if not os.path.isfile(full):
        return None, "file not found"
    try:
        if os.path.getsize(full) > SG_MAX_FILE_BYTES:
            return None, "larger than %d bytes; not read" % SG_MAX_FILE_BYTES
        with open(full, encoding="utf-8", errors="replace") as fh:
            return fh.read(), None
    except OSError as e:
        return None, "unreadable (%s)" % type(e).__name__


def sg_lines(nums, limit=3):
    return ", ".join(str(n) for n in nums[:limit]) + (", ..." if len(nums) > limit else "")


def sg_norm(text):
    return text.strip()  # a row is identical to another only when its text is, exactly (the cell's outer spaces aside)


def sg_section_problems(sec):
    """The structural problems of one party section's table (live file and archive file alike): header, separator, entries before the header."""
    out = []
    if not sec["headers"]:
        out.append("no table header row (`| Date | Update |`)")
    elif sec["missing_sep"] or not sec["has_sep"]:
        out.append("the table header row is not followed by a separator row")
    if len(sec["headers"]) > 1:
        out.append("%d table header rows (one table per section)" % len(sec["headers"]))
    if sec["bad_headers"]:
        out.append("the table header row at line %d is not `| Date | Update |` or `| Date | Author | Update |`" % sec["bad_headers"][0])
    if sec["bad_sep"]:
        out.append("the separator row at line %d does not have as many cells as the header row" % sec["bad_sep"][0])
    if sec["entries_before_header"]:
        out.append("%d entr%s before any table header (first at line %d)" % (len(sec["entries_before_header"]), "y" if len(sec["entries_before_header"]) == 1 else "ies", sec["entries_before_header"][0]))
    return out


def standing_derive(text, p=None, now=None, tm=None):
    """The state of a `standing` channel and its advisory results (SG1-SG7, docs/flavors.md). Pure except for reading the
    archive and index files the header names, when `p["path"]` (set by `validate` and `ledger`) says where the channel file is."""
    p = p or parse(text)
    now = now or utc_now()
    today = now.date() if isinstance(now, datetime.datetime) else now
    scan = sg_scan(text)
    res = []

    def add(i, status, detail):
        res.append((i, status, detail))

    # SG1 header
    roster, seen, dupes = [], set(), []
    for nm in header_names(text, "participants"):
        k = sg_key(nm)
        if k in seen:
            dupes.append(nm)
        else:
            seen.add(k)
            roster.append(nm)
    keys = [sg_key(n) for n in roster]
    problems = []
    if not roster:
        problems.append(("WARN", "no `participants:` line (the names in the `## Updates from <name>` headings)"))
    elif len(roster) < 2:
        problems.append(("WARN", "one participant: a standing channel is an exchange between two to %d fixed parties" % SG_MAX_PARTIES))
    elif len(roster) > SG_MAX_PARTIES:
        problems.append(("INFO", "%d participants: above %d the spec's graduation trigger (K9) suggests a real transport" % (len(roster), SG_MAX_PARTIES)))
    if dupes:
        problems.append(("WARN", "duplicate participant name(s): %s" % ", ".join(dupes)))
    lc = header_raw(text, "lifecycle")
    if lc is None:
        problems.append(("INFO", "`lifecycle:` not declared (unbounded assumed)"))
    elif lc.lower() != "unbounded":
        problems.append(("WARN", "`lifecycle: %s`: a standing channel is unbounded (no lock, no cap, never closed)" % lc[:30]))
    raw_thr, threshold = header_raw(text, "archive_threshold"), SG_DEFAULT_THRESHOLD
    if raw_thr is None:
        problems.append(("INFO", "`archive_threshold:` not declared (%d assumed)" % SG_DEFAULT_THRESHOLD))
    elif re.fullmatch(r"[0-9]{1,9}", raw_thr) and int(raw_thr) > 0:
        threshold = int(raw_thr)
    else:
        problems.append(("WARN", "`archive_threshold: %s` is not a positive integer (%d assumed)" % (raw_thr[:30], SG_DEFAULT_THRESHOLD)))
    arch_v, idx_v = header_raw(text, "archive"), header_raw(text, "archive_index")
    if bool(arch_v) != bool(idx_v):
        problems.append(("WARN", "`archive:` and `archive_index:` go together (declared: %s)" % ("archive" if arch_v else "archive_index" if idx_v else "neither")))
    if (p.get("status") or {}).get("state", "").lower() == "closed":
        problems.append(("WARN", "`state: closed`: a standing channel is never closed"))
    if problems:
        for st_, d in problems:
            add("SG1", st_, d)
    else:
        add("SG1", "PASS", "header: %d participants (%s), lifecycle unbounded, archive_threshold %d" % (len(roster), ", ".join(roster), threshold))

    # party sections
    by_key = collections.defaultdict(list)
    for sec in scan["sections"]:
        by_key[sec["key"]].append(sec)
    stranger = [s_ for s_ in scan["sections"] if roster and s_["key"] not in seen]
    if roster:
        parties_order = roster
    else:
        parties_order, first_seen = [], set()
        for s_ in scan["sections"]:
            if s_["key"] not in first_seen:
                first_seen.add(s_["key"])
                parties_order.append(s_["name"])
    parties = []
    for nm in parties_order:
        secs = by_key.get(sg_key(nm), [])
        ents = [e for s_ in secs for e in s_["entries"]]
        dates = [e["date"] for e in ents]
        parties.append({"name": nm, "key": sg_key(nm), "sections": secs, "live": len(ents), "archived": 0, "newest": max(dates) if dates else None,
                        "oldest": min(dates) if dates else None, "oldest_all": min(dates) if dates else None, "newest_all": max(dates) if dates else None,
                        "detached": sum(len(s_["detached"]) for s_ in secs), "due": False})

    # SG2 sections
    problems = []
    for nm in roster:
        n = len(by_key.get(sg_key(nm), []))
        if n == 0:
            problems.append("no `## Updates from %s` section" % nm)
        elif n > 1:
            problems.append("%d `## Updates from %s` sections (one per participant)" % (n, nm))
    if stranger:
        problems.append("section(s) for a name that is not a participant: %s" % ", ".join(sorted({s_["name"] for s_ in stranger})))
    for sec in scan["sections"]:
        label = "Updates from %s (line %d)" % (sec["name"], sec["line"])
        for pr in sg_section_problems(sec):
            problems.append("%s: %s" % (label, pr))
    if problems:
        for d in problems:
            add("SG2", "WARN", d)
    else:
        add("SG2", "PASS", "%d section(s), each with its table header and separator" % len(scan["sections"]))

    # SG3 entries
    problems, tomorrow = [], today + datetime.timedelta(days=1)
    for sec in scan["sections"]:
        label = "Updates from %s" % sec["name"]
        if sec["orphans"]:
            problems.append("%s: %d line(s) that are not table rows (text outside any entry; first at line %s); an entry is one table row" % (label, len(sec["orphans"]), sg_lines(sec["orphans"])))
        if sec["bad"]:
            problems.append("%s: %d malformed row(s) (line %s: %s)" % (label, len(sec["bad"]), sg_lines([b[0] for b in sec["bad"]]), sec["bad"][0][1]))
        if sec["detached"]:
            problems.append("%s: %d entr%s after a thematic break (first at line %d): detached from the table, the symptom of an end-of-file append that landed in the last table" % (label, len(sec["detached"]), "y" if len(sec["detached"]) == 1 else "ies", sec["detached"][0]))
        if sec["bad_authors"]:
            problems.append("%s: %d entr%s whose author cell is not %s (line %s: %r): misfiled?" % (label, len(sec["bad_authors"]), "y" if len(sec["bad_authors"]) == 1 else "ies", sec["name"], sg_lines([b[0] for b in sec["bad_authors"]]), sec["bad_authors"][0][1][:30]))
        fut = [e["line"] for e in sec["entries"] if e["date"] > tomorrow]
        if fut:
            problems.append("%s: %d entr%s dated after tomorrow (line %s)" % (label, len(fut), "y" if len(fut) == 1 else "ies", sg_lines(fut)))
    total = sum(pt["live"] for pt in parties)
    if problems:
        for d in problems:
            add("SG3", "WARN", d)
    else:
        add("SG3", "PASS", "%d entr%s, every other line classified (%s)" % (total, "y" if total == 1 else "ies", ", ".join("%s %d" % (pt["name"], pt["live"]) for pt in parties) or "none"))

    # SG5 inputs first: the archived counts feed the digest
    arch = {"declared": bool(arch_v and idx_v), "entries": None, "index_rows": None, "problems": [], "info": None}
    if arch["declared"]:
        base = os.path.dirname(os.path.abspath(p["path"])) if p.get("path") else None
        if base is None:
            arch["info"] = "archive not checked: no file path (validate was given text only)"
        else:
            atext, ap = sg_load_side_file(base, arch_v)
            itext, ip = sg_load_side_file(base, idx_v)
            if ap:
                arch["problems"].append("archive file %r: %s" % (arch_v[:60], ap))
            if ip:
                arch["problems"].append("archive index %r: %s" % (idx_v[:60], ip))
            if atext is not None and itext is not None:
                asc = sg_scan(atext)
                rows, badrows = sg_scan_index(itext)
                a_count = collections.Counter((s_["key"], e["date"]) for s_ in asc["sections"] for e in s_["entries"])
                i_count = collections.Counter((sg_key(r["log"]), r["date"]) for r in rows)
                arch["entries"], arch["index_rows"] = sum(a_count.values()), len(rows)
                for pt in parties:
                    pt["archived"] = sum(len(s_["entries"]) for s_ in asc["sections"] if s_["key"] == pt["key"])
                    adates = [e["date"] for s_ in asc["sections"] if s_["key"] == pt["key"] for e in s_["entries"]]
                    alld = adates + [e["date"] for s_ in pt["sections"] for e in s_["entries"]]
                    pt["oldest_all"], pt["newest_all"] = (min(alld), max(alld)) if alld else (None, None)
                diff = [(k, a_count[k], i_count[k]) for k in sorted(set(a_count) | set(i_count)) if a_count[k] != i_count[k]]
                if diff:
                    arch["problems"].append("%d (participant, date) pair(s) where the archive's rows and the index's rows differ, for example %s" % (len(diff), "; ".join("%s %s: archive %d, index %d" % (k[0], k[1], a, i) for k, a, i in diff[:3])))
                live_norm = collections.Counter((pt["key"], e["date"], sg_norm(e["text"])) for pt in parties for s_ in pt["sections"] for e in s_["entries"])
                a_norm = collections.Counter((s_["key"], e["date"], sg_norm(e["text"])) for s_ in asc["sections"] for e in s_["entries"])
                copied = sum(min(c, live_norm[k]) for k, c in a_norm.items() if k in live_norm)
                if copied:
                    arch["problems"].append("%d archived entr%s still live verbatim (a copy is not a move)" % (copied, "y is" if copied == 1 else "ies are"))
                dup = sum(c - 1 for c in a_norm.values() if c > 1)
                if dup:
                    arch["problems"].append("%d duplicate row(s) in the archive file" % dup)
                for s_ in asc["sections"]:
                    m = SG_BATCH_RE.search(s_["paren"][:200]) if s_["paren"] else None
                    if m and int(m.group(1)) != len(s_["entries"]):
                        arch["problems"].append("archive batch %r heads %s but holds %d row(s)" % (s_["paren"][:50], m.group(1), len(s_["entries"])))
                    if roster and s_["key"] not in seen:
                        arch["problems"].append("archive section for a name that is not a participant: %s" % s_["name"])
                    if s_["orphans"] or s_["bad"]:
                        arch["problems"].append("archive section %s: %d non-row line(s) and %d malformed row(s)" % (s_["name"], len(s_["orphans"]), len(s_["bad"])))
                    for pr in sg_section_problems(s_):
                        arch["problems"].append("archive section %s: %s" % (s_["name"], pr))
                if badrows:
                    arch["problems"].append("archive index: %d malformed row(s) (line %s)" % (len(badrows), sg_lines(badrows)))

    # SG4 archive due
    for pt in parties:
        pt["due"] = pt["live"] > threshold
    due = [pt for pt in parties if pt["due"]]
    if due:
        for pt in due:
            add("SG4", "WARN", "archive due: %s has %d live entries (threshold %d): after this session's required read, move the oldest (top) rows verbatim to the archive file with one index row each%s" %
                (pt["name"], pt["live"], threshold, "" if arch["declared"] else " (no archive is declared in the header)"))
    else:
        add("SG4", "PASS", "no party over %d live entries (%s)" % (threshold, ", ".join("%s %d" % (pt["name"], pt["live"]) for pt in parties) or "none"))

    # SG5 report
    if not arch["declared"]:
        add("SG5", "INFO", "no archive declared (`archive:` and `archive_index:` in the header): archive integrity not checked")
    elif arch["info"]:
        add("SG5", "INFO", arch["info"])
    elif arch["problems"]:
        for d in arch["problems"]:
            add("SG5", "WARN", d)
    else:
        add("SG5", "PASS", "archive: %d entr%s, index %d row(s), consistent" % (arch["entries"], "y" if arch["entries"] == 1 else "ies", arch["index_rows"]))

    # SG6 footer
    newest = max([pt["newest"] for pt in parties if pt["newest"]], default=None)
    foots = scan["footers"]
    if not foots:
        add("SG6", "INFO", "no `*Last updated:*` footer (not required: the digest derives last activity)")
    elif len(foots) > 1:
        add("SG6", "WARN", "%d `*Last updated:*` footers (lines %s): there is one" % (len(foots), sg_lines([f["line"] for f in foots], 5)))
    elif foots[0]["date"] is None:
        add("SG6", "WARN", "the footer at line %d has no readable date (`*Last updated: YYYY-MM-DD ...*`)" % foots[0]["line"])
    elif newest is not None and foots[0]["date"] < newest:
        add("SG6", "WARN", "the footer is stale: it says %s and the newest entry is dated %s" % (foots[0]["date"], newest))
    elif foots[0]["date"] > tomorrow:
        add("SG6", "WARN", "the footer date %s is after tomorrow" % foots[0]["date"])
    else:
        add("SG6", "PASS", "footer %s is not older than the newest entry (%s)" % (foots[0]["date"], newest or "none"))
    # SG7 authorship column (spec 15.8): the cell is typed by the writer, so neither a PASS nor an INFO is evidence of who wrote a row
    av, no_col = header_raw(text, "authorship"), [s_ for s_ in scan["sections"] if not s_["has_author"]]
    if av is None:
        if no_col:
            add("SG7", "INFO", "authorship is not declared (`authorship: column`): a row in the wrong table is checked only at commit time (SH5), from the committer's own declaration; the Author cell is self-asserted, not evidence of who wrote a row")
        else:
            add("SG7", "PASS", "every section has an Author column (authorship is not declared; the cell is self-asserted, not evidence of who wrote a row)")
    elif av.lower() == "column":
        if no_col:
            add("SG7", "WARN", "`authorship: column`: %d section(s) without an `| Date | Author | Update |` table header (%s)" % (len(no_col), ", ".join(s_["name"][:30] for s_ in no_col[:3])))
        else:
            add("SG7", "PASS", "authorship: column: every section has an Author column (self-asserted: not evidence of who wrote a row)")
    else:
        add("SG7", "WARN", "`authorship: %s` is not `column` (the only value read)" % av[:30])
    return {"flavor": "standing", "roster": roster, "parties": parties, "threshold": threshold, "archive": arch, "footers": foots, "newest": newest, "results": res,
            "sections": scan["sections"], "stranger": stranger}


def standing_results(s):
    return list(s["results"])


def standing_terminal(s):
    return (False, ["a standing channel is never closed"])


def standing_digest(s, name="", table=True):
    out = ["LEDGER %s" % name, "Flavor: standing (unbounded: no lock, no message cap, never closed) | archive threshold %d live entries per party" % s["threshold"]]
    for pt in s["parties"]:
        out.append("%s: %d live, %s archived, total %s | newest %s | oldest %s%s%s" % (
            pt["name"], pt["live"], pt["archived"] if s["archive"]["entries"] is not None else "?", pt["live"] + pt["archived"] if s["archive"]["entries"] is not None else "?",
            pt["newest_all"] or "-", pt["oldest_all"] or "-", " | detached %d" % pt["detached"] if pt["detached"] else "", " | ARCHIVE DUE" if pt["due"] else ""))
    ar = s["archive"]
    if not ar["declared"]:
        out.append("Archive: none declared")
    elif ar["info"]:
        out.append("Archive: declared; %s" % ar["info"])
    else:
        out.append("Archive: %s entr%s, index %s row(s) | %s" % (ar["entries"] if ar["entries"] is not None else "?", "y" if ar["entries"] == 1 else "ies", ar["index_rows"] if ar["index_rows"] is not None else "?",
                                                              "%d problem(s)" % len(ar["problems"]) if ar["problems"] else "consistent"))
    f = s["footers"]
    out.append("Footer: %s" % ("none" if not f else "%d footers" % len(f) if len(f) > 1 else "%s (line %d)%s" % (f[0]["date"] or "unreadable date", f[0]["line"], " STALE" if f[0]["date"] and s["newest"] and f[0]["date"] < s["newest"] else "")))
    warns = [r for r in s["results"] if r[1] == "WARN"]
    out.append("Advisory warnings: %d%s" % (len(warns), " (run `validate` for the list)" if warns else ""))
    out.append("Ready to close: not applicable (a standing channel is never closed)")
    out.append(STANDING_LIMIT)
    return "\n".join(out)


# ── The two-snapshot commit check (spec section 15, v0.12): SH1-SH8, run by `history` and `precommit` over the parent and the commit ───────────────
# A "rev" is plain data (so the check is pure and testable without git):
#   {"standing": (state, text), "archive": (state, text), "index": (state, text), "problems": [str], "header_standing": bool, "values": {...}}
# where state is "absent", "unreadable" (text is the reason) or "text".

SH_ABSENT = ("absent", "")


def sh_declarations(message):
    """The declarations in the WHOLE commit message (lines starting `#` ignored): standing-author names, the `entry: <Name>` subject name, and the
    standing-repair reason. -> {"authors": [...], "entry": name or None, "repair": reason or None, "repair_empty": bool}"""
    lines = [ln for ln in (message or "").splitlines() if not ln.startswith("#")]
    out = {"authors": [], "entry": None, "repair": None, "repair_empty": False}
    for ln in lines:
        m = re.match(r"^standing-author:[ \t]*(.*?)[ \t]*$", ln, re.I)
        if m:
            out["authors"].append(m.group(1))
        m = re.match(r"^standing-repair:[ \t]*(.*?)[ \t]*$", ln, re.I)
        if m:
            if m.group(1):
                out["repair"] = out["repair"] or m.group(1)
            else:
                out["repair_empty"] = True
    if lines:
        m = re.match(r"^entry:[ \t]*(\S.*?)[ \t]*$", lines[0], re.I)
        if m:
            out["entry"] = m.group(1)
    return out


def sh_side_path(standing_rel, value):
    """(repo-relative path, None) or (None, reason): the section 2 rules for the archive and index paths a header names."""
    v = (value or "").strip()
    if not v:
        return None, "the path is empty"
    if "\x00" in v or ":" in v or v.startswith(("/", "\\")) or os.path.isabs(v):
        return None, "unsafe path (absolute, drive or stream form)"
    segs = [s for s in re.split(r"[\\/]+", v) if s]
    if ".." in segs or not segs:
        return None, "unsafe path (contains .. or is empty)"
    return posixpath.normpath(posixpath.join(posixpath.dirname(standing_rel), "/".join(segs))), None


def sh_classify(mode, typ, size):
    """None for a SUITABLE object (a regular file within SG_MAX_FILE_BYTES; mode, type and size are from one `ls-tree -l` or `ls-files -s` record), else
    the reason it is not (spec 15.2 and 15.7b: ONE definition, used by the object reads and by the plan, so the two cannot disagree)."""
    if mode == "120000":
        return "a symlink"
    if mode == "160000" or typ == "commit":
        return "a submodule"
    if typ != "blob":
        return "not a regular file"
    if not size.isdigit():
        return "the size could not be read"
    if int(size) > SG_MAX_FILE_BYTES:
        return "larger than %d bytes" % SG_MAX_FILE_BYTES
    return None


def sh_git_env(literal=False):
    """The environment of every git process of the commit check: the real objects (GIT_NO_REPLACE_OBJECTS: a replace ref cannot hide a commit; G3) and,
    for a plan read, literal pathspecs (a file name with `[`, `*` or `?` is a name, not a pattern; review 23 R14)."""
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1")
    if literal:
        env["GIT_LITERAL_PATHSPECS"] = "1"
    return env


def sh_git_object(repo, rev, path):
    """(state, text or reason): the file `path` as it is at commit `rev` (rev "" = the index), never the working tree. The MODE and the SIZE are read
    first: a symlink, a submodule, a directory or a file over SG_MAX_FILE_BYTES is `unreadable` before any content is read (spec 15.7). A git read that
    writes anything to standard error is a failed read (G4); the real objects are read (G3)."""
    def run(*args):
        r = subprocess.run(["git", "--literal-pathspecs", "-C", repo] + list(args), capture_output=True, env=sh_git_env())
        return (-1 if r.stderr else r.returncode), r.stdout
    try:
        if rev:
            rc, so = run("ls-tree", "-l", "-z", rev, "--", path)
            if rc != 0:
                return "unreadable", "git could not read the revision"
            hits = []
            for e in (x for x in so.split(b"\0") if x):
                meta, _, name = e.partition(b"\t")
                f = meta.split()
                if len(f) >= 4 and name.decode("utf-8", "replace") == path:
                    hits.append((f[0].decode(), f[1].decode(), f[2].decode(), f[3].decode()))
            if not hits:
                return "absent", ""
            mode, typ, sha, size = hits[0]
        else:
            rc, so = run("ls-files", "-s", "-z", "--", path)
            if rc != 0:
                return "unreadable", "git could not read the index"
            hits = []
            for e in (x for x in so.split(b"\0") if x):
                meta, _, name = e.partition(b"\t")
                f = meta.split()
                if len(f) >= 3 and name.decode("utf-8", "replace") == path:
                    hits.append((f[0].decode(), f[1].decode(), f[2].decode()))
            if not hits:
                return "absent", ""
            if len(hits) > 1:
                return "unreadable", "the path is unmerged in the index"
            mode, sha, _stage = hits[0]
            typ = "commit" if mode == "160000" else "blob"
            src, sso = run("cat-file", "-s", sha)
            size = sso.decode().strip() if src == 0 else "-"
        why = sh_classify(mode, typ, size)
        if why:
            return "unreadable", why
        brc, bso = run("cat-file", "blob", sha)
        if brc != 0:
            return "unreadable", "the object could not be read"
        return "text", bso.decode("utf-8", "replace")
    except (OSError, ValueError):
        return "unreadable", "a read error"


def sh_load_rev(repo, rev, path, fallback=None, reader=None):
    """The rev data (above) for the standing file at `path` as of `rev`. The archive and index paths are the ones this revision's header names; a key
    the header lacks, or a header that is not `flavor: standing`, takes the value in `fallback` (the parent's). `reader` replaces sh_git_object in tests."""
    reader = reader or sh_git_object
    state, txt = reader(repo, rev, path)
    out = {"standing": (state, txt), "archive": SH_ABSENT, "index": SH_ABSENT, "problems": [], "header_standing": False, "values": {}, "path": path}
    if state == "unreadable":
        out["problems"].append("the standing file is unreadable (%s)" % txt)
        return out
    hdr = txt if state == "text" else None
    if hdr is not None:
        out["header_standing"] = (header_raw(hdr, "flavor") or "").lower() == "standing"
        hdr = hdr if out["header_standing"] else None
    paths = {}
    for key, slot in (("archive", "archive"), ("archive_index", "index")):
        v = header_raw(hdr, key) if hdr is not None else None
        if v is None and fallback is not None:
            v = fallback.get(key)
        out["values"][key] = v
        if v is None:
            continue
        p, why = sh_side_path(path, v)
        if why:
            out["problems"].append("the %s path is rejected (%s)" % (slot, why))
            continue
        paths[slot] = p
    seen = {posixpath.normpath(path).casefold()}
    for slot, p in paths.items():
        if p.casefold() in seen:
            out["problems"].append("the %s path is not distinct from the standing file or the other side file" % slot)
        seen.add(p.casefold())
    if out["problems"]:
        return out
    for slot, p in paths.items():
        st2, tx2 = reader(repo, rev, p)
        out[slot] = (st2, tx2)
        if st2 == "unreadable":
            out["problems"].append("the %s file is unreadable (%s)" % (slot, tx2))
    return out


def sh_tuple(e):
    return (e["stamp"], e["author"], e["text"])


def sh_parse(rev):
    """The rows of one revision: live rows per party key in file order, archive batches (key, heading text, rows) and index rows (raw, log key, date)."""
    stext = rev["standing"][1] if rev["standing"][0] == "text" else ""
    live, names = collections.OrderedDict(), {}
    for s_ in sg_scan(stext)["sections"]:
        names.setdefault(s_["key"], s_["name"])
        live.setdefault(s_["key"], []).extend(sh_tuple(e) for e in s_["entries"])
    batches = []
    if rev["archive"][0] == "text":
        for s_ in sg_scan(rev["archive"][1])["sections"]:
            names.setdefault(s_["key"], s_["name"])
            batches.append((s_["key"], s_["paren"] or "", tuple(sh_tuple(e) for e in s_["entries"])))
    index = []
    if rev["index"][0] == "text":
        index = [(r["raw"], sg_key(r["log"]), r["date"].isoformat()) for r in sg_scan_index(rev["index"][1])[0]]
    return {"live": live, "names": names, "batches": batches, "index": index, "roster": header_names(stext, "participants")}


def sh_all_rows(P):
    return [t for rows in P["live"].values() for t in rows] + [t for b in P["batches"] for t in b[2]]


def sh_rows_by_key(P):
    out = collections.defaultdict(collections.Counter)
    for k, rows in P["live"].items():
        out[k].update(rows)
    for b in P["batches"]:
        out[b[0]].update(b[2])
    return out


def sh_unmatched(old, new, key=lambda x: x):
    """(the items of `new` left when `old` is matched into it as a subsequence (leftmost), whether all of `old` matched)."""
    i, left = 0, []
    for x in new:
        if i < len(old) and key(x) == key(old[i]):
            i += 1
        else:
            left.append(x)
    return left, i == len(old)


def sh_dates(rows, limit=3):
    ds = sorted({t[0][:10] for t in rows})
    return ", ".join(ds[:limit]) + (", ..." if len(ds) > limit else "")


def sh_writers(P1, base, kf):
    """The party keys whose LIVE table holds a new row: a row whose tuple (by `kf`) is in none of `base`'s (a Counter of the parent rows). A repeat
    of an existing row is not new here (SH8 owns duplicates); a moved or archived row is not new."""
    return [k for k, rows in P1["live"].items() if any(base[kf(t)] == 0 for t in rows)]


def sh_roster_keys(P1, P0):
    names = P1["roster"] or P0["roster"]
    return {sg_key(n) for n in names} if names else set(P1["live"]) | set(P0["live"])


def sh_writer_result(add, P1, P0, base, kf, decl, label):
    changed = sh_writers(P1, base, kf)
    declared = decl["authors"] + ([decl["entry"]] if decl["entry"] else [])
    shown = ", ".join(P1["names"].get(k, k)[:30] for k in changed)
    if declared:
        dk, rk = {sg_key(n) for n in declared}, sh_roster_keys(P1, P0)
        bad = [n for n in declared if sg_key(n) not in rk]
        wrong = [k for k in changed if k not in dk]
        if bad or wrong:
            msg = []
            if bad:
                msg.append("declared name(s) not a participant: %s" % ", ".join(repr(n[:30]) for n in bad[:3]))
            if wrong:
                msg.append("a new row in the section of %s, who is not declared (wrote in another party's section)" % ", ".join(P1["names"].get(k, k)[:30] for k in wrong))
            add("SH5", "FAIL", "; ".join(msg))
        else:
            add("SH5", "PASS", "declared %s; %s" % (", ".join(n[:30] for n in declared), "new rows in %s %s" % (shown, label) if changed else "no new row in a live table"))
    elif changed:
        add("SH5", "WARN", "new row(s) in the section of %s with no declared writer (`standing-author:` or the `entry: <Name>` subject): the Author cell is self-asserted, so the writer is not checked" % shown)
    else:
        add("SH5", "PASS", "no new row in a live table")


def sh_check_nonmerge(c, p, message, add):
    P0, P1, decl = sh_parse(p), sh_parse(c), sh_declarations(message)
    repair = decl["repair"]
    kf = (lambda t: (t[0], t[2])) if repair else (lambda t: t)
    L0, L1 = P0["live"], P1["live"]
    keys = sorted(set(L0) | set(L1) | {b[0] for b in P0["batches"] + P1["batches"]})
    NB, ok_b = sh_unmatched(P0["batches"], P1["batches"])
    NI, ok_i = sh_unmatched(P0["index"], P1["index"], key=lambda x: x[0])
    nb_rows = {k: collections.Counter(t for b in NB if b[0] == k for t in b[2]) for k in keys}
    rm = {k: collections.Counter(L0.get(k, [])) - collections.Counter(L1.get(k, [])) for k in keys}
    all0, all1 = collections.Counter(kf(t) for t in sh_all_rows(P0)), collections.Counter(kf(t) for t in sh_all_rows(P1))
    n0, n1 = sum(len(v) for v in L0.values()), sum(len(v) for v in L1.values())
    if repair:
        lost = [t for t, n in all0.items() if all1[t] < n]
        if lost:
            add("SH1", "FAIL", "declared repair: %d row(s) are no longer present anywhere (live or archive, any party; dates %s): a repair may move rows, never lose or reword one" % (sum(all0[t] - all1[t] for t in lost), sh_dates(lost)))
        else:
            add("SH1", "PASS", "declared repair: every row of the parent is still present (pooled over parties, live and archive)")
        add("SH2", "INFO", "declared repair: order and per-party accounting are replaced by pooled conservation")
    else:
        lost = []
        for k in keys:
            gone = rm[k] - nb_rows[k]
            if gone:
                lost.append("%s: %d row(s), dates %s" % (P1["names"].get(k, P0["names"].get(k, k))[:30], sum(gone.values()), sh_dates(gone)))
        if lost:
            add("SH1", "FAIL", "row(s) left a live table and are in no new archive batch (a delete, or the old half of an edit): %s" % "; ".join(lost[:3]))
        else:
            add("SH1", "PASS", "no row left a live table unaccounted (%d live row(s) before, %d now)" % (n0, n1))
        bad = []
        for k in keys:
            m = sum(rm[k].values())
            n = len(L0.get(k, [])) - m
            if L1.get(k, [])[:n] != L0.get(k, [])[m:]:
                bad.append(P1["names"].get(k, P0["names"].get(k, k))[:30])
        if bad:
            add("SH2", "FAIL", "append-only order broken in the table of %s: an old row was edited, reordered, or a new row inserted above an old one" % ", ".join(bad[:3]))
        else:
            add("SH2", "PASS", "every table keeps its old rows in order, new rows only at the tail")
        wrong = []
        for k in keys:
            extra = nb_rows[k] - rm[k]
            if extra:
                wrong.append("%s: %d archived row(s) did not leave the live table (a copy, or a row never live)" % (P1["names"].get(k, k)[:30], sum(extra.values())))
            m = sum(rm[k].values())
            if m and collections.Counter(L0.get(k, [])[:m]) != rm[k]:
                wrong.append("%s: the rows that left were not the top (oldest) rows" % P1["names"].get(k, P0["names"].get(k, k))[:30])
        pb = collections.Counter((b[0], t[0][:10]) for b in NB for t in b[2])
        pi = collections.Counter((x[1], x[2]) for x in NI)
    if repair:
        wrong = []
        pb = collections.Counter(t[0][:10] for b in NB for t in b[2])
        pi = collections.Counter(x[2] for x in NI)
    c_bad = sorted(d for d in set(pb) | set(pi) if pb[d] != pi[d])
    if c_bad:
        wrong.append("%d %s where the new archive rows and the new index rows differ in number (a move without its index rows, or an index row without a move)" % (len(c_bad), "date(s) (declared repair: parties pooled)" if repair else "(party, date) pair(s)"))
    if wrong:
        add("SH3", "FAIL", "; ".join(wrong[:3]))
    else:
        add("SH3", "PASS", "%d row(s) moved to the archive, each with its index row; the rows that left were the top rows" % sum(len(b[2]) for b in NB))
    if ok_b and ok_i:
        add("SH4", "PASS", "the archive (%d batch(es)) and the index (%d row(s)) keep everything that existed" % (len(P0["batches"]), len(P0["index"])))
    else:
        add("SH4", "FAIL", "the archive or the index lost or changed something that existed (%s%s): an archived row, a batch or an index row was deleted, edited, reordered or moved between batches" %
            ("" if ok_b else "an archive batch", "" if ok_i else (" and " if not ok_b else "") + "an index row"))
    sh_writer_result(add, P1, P0, all0, kf, decl, "(a new row, not a moved one)" if repair else "")
    dup = [t for t, n in all1.items() if n > max(1, all0[t])]
    i0, i1 = collections.Counter(x[0] for x in P0["index"]), collections.Counter(x[0] for x in P1["index"])
    idup = [r for r, n in i1.items() if n > max(1, i0[r])]
    if dup or idup:
        add("SH8", "FAIL", "duplicate row(s): %d row(s) now appear more often than before (dates %s)%s" % (sum(all1[t] - max(1, all0[t]) for t in dup), sh_dates(dup) if dup else "-", "; %d duplicate index row(s)" % len(idup) if idup else ""))
    else:
        add("SH8", "PASS", "no row (live or archive, any party) and no index row appears more often than before")
    if repair:
        add("SH6", "INFO", "declared repair: order and per-party accounting are replaced by pooled conservation (%s)" % repair[:60])
    return decl


def sh_check_merge(c, parents, message, add):
    P1, PP, decl = sh_parse(c), [sh_parse(p) for p in parents], sh_declarations(message)
    repair = decl["repair"]
    kf = (lambda t: (t[0], t[2])) if repair else (lambda t: t)
    cu = collections.Counter()
    for P in PP:
        for t, n in collections.Counter(kf(t) for t in sh_all_rows(P)).items():
            cu[t] = max(cu[t], n)
    c1 = collections.Counter(kf(t) for t in sh_all_rows(P1))
    short = [t for t, n in cu.items() if c1[t] < n]
    moved = []
    if not repair:
        r1 = sh_rows_by_key(P1)
        for i, P in enumerate(PP):
            for k, cnt in sh_rows_by_key(P).items():
                if cnt - r1.get(k, collections.Counter()):
                    moved.append("parent %d, %s" % (i + 1, P["names"].get(k, k)[:30]))
    if short or moved:
        add("SH1", "FAIL", "merge: %d row(s) of a parent are missing from the merge%s" % (sum(cu[t] - c1[t] for t in short), "; per party: " + "; ".join(moved[:3]) + " (a row moved to another party's table, or its Author cell changed, or lost)" if moved else ""))
    else:
        add("SH1", "PASS", "merge: every row of every parent is present (%s)" % ("pooled, declared repair" if repair else "pooled, and per party"))
    bad = [i + 1 for i, P in enumerate(PP) if not (sh_unmatched(P["batches"], P1["batches"])[1] and sh_unmatched(P["index"], P1["index"], key=lambda x: x[0])[1])]
    if bad:
        add("SH4", "FAIL", "merge: the archive or the index of parent %s is not kept whole in the merge (an archived row, a batch or an index row was lost, edited, reordered or moved)" % ", ".join(str(i) for i in bad))
    else:
        add("SH4", "PASS", "merge: every parent's archive batches and index rows are kept in order")
    sh_writer_result(add, P1, PP[0], cu, kf, decl, "(in no parent)")
    iu = collections.Counter()
    for P in PP:
        for r, n in collections.Counter(x[0] for x in P["index"]).items():
            iu[r] = max(iu[r], n)
    i1 = collections.Counter(x[0] for x in P1["index"])
    dup, idup = [t for t, n in c1.items() if n > max(1, cu[t])], [r for r, n in i1.items() if n > max(1, iu[r])]
    if dup or idup:
        add("SH8", "FAIL", "merge: duplicate row(s): %d row(s) appear more often than in any parent (dates %s)%s" % (sum(c1[t] - max(1, cu[t]) for t in dup), sh_dates(dup) if dup else "-", "; %d duplicate index row(s)" % len(idup) if idup else ""))
    else:
        add("SH8", "PASS", "merge: no row or index row appears more often than in any parent")
    add("SH6", "INFO", "merge: its own content is checked in the commits it merges")
    if repair:
        add("SH6", "INFO", "declared repair: order and per-party accounting are replaced by pooled conservation (%s)" % repair[:60])


def sh_row_checks(c, parents, message):
    """The whole row check of one commit against its parent(s): [(id, PASS|INFO|WARN|FAIL, detail)] (spec 15.3). It never raises: an internal error is
    SH7 FAIL. `c` and `parents` are rev data (sh_load_rev)."""
    res = []

    def add(i, s, d):
        res.append((i, s, d))
    try:
        std = [p for p in parents if p["standing"][0] == "text" and p["header_standing"]]
        probs = list(c["problems"]) + [x for p in parents if p["standing"][0] == "unreadable" for x in p["problems"]] + [x for p in std for x in p["problems"]]
        if probs:
            add("SH7", "FAIL", "not checkable: %s" % "; ".join(sorted(set(probs))[:3]))
            return res
        if not std:
            add("SH6", "INFO", "baseline: the checks start with the next commit (no parent holds a standing version of this file)")
            return res
        if len(std) >= 2:
            sh_check_merge(c, std, message, add)
            return res
        if c["standing"][0] == "text" and not c["header_standing"]:
            add("SH6", "WARN", "the standing declaration was removed (`flavor: standing` is gone from the header): the row checks still run")
        elif c["standing"][0] == "absent":
            add("SH6", "FAIL", "the standing file was removed")
        decl = sh_check_nonmerge(c, std[0], message, add)
        if decl["repair_empty"] and not decl["repair"]:
            add("SH6", "WARN", "`standing-repair:` has no reason: not a declared repair")
        if c["standing"][0] == "text" and c["header_standing"]:
            add("SH6", "PASS", "standing, header present, file present")
    except Exception as e:  # fail closed: the check never lets an exception out
        return [("SH7", "FAIL", "not checkable: internal error %s" % type(e).__name__)]
    return res


def sh_commit_time_warnings(c, parents=()):
    """The two static advisories a commit can leave behind, shown at commit time as WARN, never FAIL (spec 15.6 (4), the maintainer's decision on review 23 R3 and
    R4): an archive due (SG4) and a stale, undated or repeated footer (SG6). Shown whenever the commit's file is text and it, or a parent the check ran
    against, is standing (so removing the header does not silence them: review 23 R11). Never raises."""
    try:
        if c["standing"][0] != "text" or not (c["header_standing"] or any(p["header_standing"] for p in parents)):
            return []
        return [(i, "WARN", "at commit time: " + d) for i, s, d in standing_derive(c["standing"][1])["results"] if i in ("SG4", "SG6") and s == "WARN"]
    except Exception:
        return []


def sh_commit_check(c, parents, message):
    """The whole check of one commit: the row checks SH1 to SH8 (sh_row_checks), then, when the commit is checkable, the commit-time WARNs."""
    res = sh_row_checks(c, parents, message)
    return res if any(i == "SH7" and s == "FAIL" for i, s, _ in res) else res + sh_commit_time_warnings(c, parents)


# Where the commit check runs (spec 15.7): `history` over past commits (nothing to install) and `precommit` over the staged commit.

SH_FLAVOR_RE = r"^[[:space:]]*(\*\*)?flavor(\*\*)?[[:space:]]*:[[:space:]]*standing"  # the header parser's own forms (header_line_value), for git grep -E and git log -G with -i


def sh_run(repo, *args, literal=False, why=None, inp=None):
    """stdout of a git command, or None when it fails (a failed read is never an empty answer): a start failure, an exit code other than 0 or 1 (1 is how
    `rev-parse -q` and `grep` say "nothing"), or ANYTHING written to standard error (G4: git exits 0 with only a warning when it skips a rename
    detection, so a warning is a failed read). Every command reads the real objects (G3). `literal` makes every pathspec literal; `inp` is standard
    input; `why`, when a list, receives the reason of a failure (the SH7 text)."""
    try:
        r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, env=sh_git_env(literal), input=inp)
    except OSError:
        if why is not None:
            why.append("git could not be started")
        return None
    if r.stderr:
        if why is not None:
            lines = r.stderr.decode("utf-8", "replace").strip().splitlines() or ["(blank)"]
            why.append("git wrote to standard error: " + lines[0][:80])
        return None
    if r.returncode not in (0, 1):
        if why is not None:
            why.append("git exited with status %d" % r.returncode)
        return None
    return r.stdout.decode("utf-8", "replace")


def sh_is_standing(text):
    return text is not None and (header_raw(text, "flavor") or "").lower() == "standing"


def sh_name_status(out):
    """[(status letter, old path, new path)] from `git diff --name-status -z` output."""
    toks, i, res = (out or "").split("\0"), 0, []
    while i < len(toks) and toks[i]:
        st = toks[i]
        if st[0] in "RC" and i + 2 < len(toks) and toks[i + 1] and toks[i + 2]:
            res.append((st[0], toks[i + 1], toks[i + 2]))
            i += 3
        elif st[0] not in "RC" and i + 1 < len(toks) and toks[i + 1]:
            res.append((st[0], toks[i + 1], toks[i + 1]))
            i += 2
        else:
            break
    return res


def sh_side_paths(path, text):
    """The repo-relative archive and index paths a standing header names (only the well-formed ones)."""
    out = []
    for key in ("archive", "archive_index"):
        v = header_raw(text, key) if sh_is_standing(text) else None
        if v:
            p, why = sh_side_path(path, v)
            if p and not why:
                out.append(p)
    return out


def sh_check_revs(repo, c_rev, c_path, parent_revs, message, reader=None):
    """Load the commit side and every parent side, then run the check. `parent_revs` is [(rev, path at that parent)]; rev "" means the index."""
    loaded = [sh_load_rev(repo, r_, p_, reader=reader) for r_, p_ in parent_revs]
    fallback = next((p["values"] for p in loaded if p["header_standing"]), None)
    c = sh_load_rev(repo, c_rev, c_path, fallback=fallback, reader=reader)
    return sh_commit_check(c, loaded, message)


def sh_unreadable(what, rel="(git)", why=None):
    """The fail-closed answer when git cannot be read (spec 15.3 step 1): a failed listing must never read as an empty one. `why` (a list of reasons
    from sh_run and the graph policy) names the first reason in the line."""
    return [(rel, [("SH7", "FAIL", "not checkable: git could not read %s%s" % (what, " (%s)" % why[0] if why else ""))])]


def sh_precommit(repo, message):
    """[(path, results)] for every standing file the staged commit touches, its archive or its index (spec 15.7). Reads the index and HEAD only."""
    staged_out = sh_run(repo, "diff", "--cached", "-M", "-l0", "--name-status", "-z")
    if staged_out is None:
        return sh_unreadable("the staged changes")
    staged = sh_name_status(staged_out)
    touched = {p for _s, o, n in staged for p in (o, n)}
    renamed = {n: o for s, o, n in staged if s == "R"}
    head_out = sh_run(repo, "rev-parse", "--verify", "-q", "HEAD")
    if head_out is None:
        return sh_unreadable("HEAD")  # a failed read is not "no commit yet": only an empty answer (exit 1) is
    has_head = bool(head_out.strip())
    found = set()
    # Candidates by the header parser's own forms (any case, leading space, bold key); each is confirmed on the Git object below.
    flavor_re = SH_FLAVOR_RE
    for args, prefix in ((("grep", "-i", "-l", "-z", "-E", flavor_re, "HEAD", "--", "*.md"), "HEAD:"),
                         (("grep", "-i", "--cached", "-l", "-z", "-E", flavor_re, "--", "*.md"), "")):
        if prefix and not has_head:
            continue
        listing = sh_run(repo, *args)
        if listing is None:
            return sh_unreadable("the list of standing files")
        for name in listing.split("\0"):
            if name:
                found.add(name[len(prefix):] if prefix and name.startswith(prefix) else name)
    # A rename's old path is the parent side of its new path, not a file of its own: but a standing source makes its TARGET a candidate even when the
    # target no longer declares the flavor (a rename plus a header removal in one commit; review 23 R13).
    found |= {n for s, o, n in staged if s == "R" and o in found}
    found -= {o for s, o, n in staged if s == "R"}
    out = []
    for path in sorted(found):
        old = renamed.get(path, path)
        names, standing = {path, old}, False
        for rv, pth in (("", path), ("HEAD", old)):
            if rv == "HEAD" and not has_head:
                continue
            st, tx = sh_git_object(repo, rv, pth)
            if st == "text":
                standing = standing or sh_is_standing(tx)
                names.update(sh_side_paths(pth, tx))
        if not standing or not names & touched:
            continue
        out.append((path, sh_check_revs(repo, "", path, [("HEAD", old)] if has_head else [], message)))
    return out


class ShPlanStop(Exception):
    """Internal flow control of sh_history_plan only: a read failed, so the whole plan is None (never a partial plan). Never leaves the function."""


SH_LS_BATCH = 8000  # characters of names per `ls-tree` command: a command line is limited (spec 15.7b, R24-R2-3)


def sh_batches(names, limit=SH_LS_BATCH):
    """The names in order, in lists whose total length is at most `limit` characters (a longer single name goes alone)."""
    out, cur, size = [], [], 0
    for n in names:
        if cur and size + len(n) + 1 > limit:
            out.append(cur)
            cur, size = [], 0
        cur.append(n)
        size += len(n) + 1
    return out + ([cur] if cur else [])


def sh_edge_tag(rec, n):
    """What an edge record says about the name n: (tag, the name at that parent). tag: A, M, T, D, `R` (n is the NEW name of a rename: the parent's name is
    the old one), `away` (n was renamed to another name: it makes no item) or None (no record: n is unchanged against that parent)."""
    for st, o, nw in rec:
        if st == "R":
            if nw == n:
                return "R", o
            if o == n:
                return "away", n
        elif nw == n:
            return st, n
    return None, n


def sh_history_plan(repo, rel, why=None):
    """The commit plan of `history` as ITEMS BY NAME (spec 15.7b rev 3): [(commit, name, [(parent, the name at that parent)], standing)], oldest first
    (`git rev-list --topo-order`, then the name); an item for every commit that differs from at least one parent for a name in N (the standing file's
    names, closed under rename in both directions) or in S (the archive and index paths the standing headers at items name) and every name of N that
    exists at it (or was deleted by it). Nothing is inferred across a parent edge: a parent's name is the plain rule on that one edge's `-M -l0` record.
    ONE plan serves the dispatch (sh_ever_standing) and the check (sh_history). [] for a repository with no commit. None when the plan cannot be
    trusted: a failed git read or any line on standard error (G4), a shallow repository or a graft file (G2), a type change between a suitable and an
    unsuitable object; `why` (a list) receives the first reason. Every git read goes through sh_run (so each can be made to fail alone in a test)."""
    why = [] if why is None else why

    def run(*args, inp=None):
        out = sh_run(repo, *args, literal=True, why=why, inp=inp)
        if out is None:
            raise ShPlanStop()
        return out
    try:
        head = run("rev-parse", "--verify", "-q", "HEAD^{commit}").strip()  # G1: HEAD is resolved ONCE, to the full object id (40 or 64 characters)
        if not head:
            return []  # a repository with no commit has no commit to check
        shallow = run("rev-parse", "--is-shallow-repository").strip()  # G2: refuse what hides history
        if shallow != "false":
            why.append("a shallow repository hides history" if shallow == "true" else "git answered %r for --is-shallow-repository" % shallow[:20])
            return None
        graft = run("rev-parse", "--git-path", "info/grafts").strip()
        if not graft:
            why.append("git did not name the graft file")
            return None
        try:
            if os.path.isfile(os.path.join(repo, graft)) and os.path.getsize(os.path.join(repo, graft)) > 0:
                why.append("a graft file hides history")
                return None
        except OSError:
            why.append("the graft file could not be read")
            return None
        parents, order = {}, []
        for ln in run("rev-list", "--parents", "--topo-order", head).splitlines():
            f = ln.split()
            if f:
                parents[f[0]] = f[1:]
                order.append(f[0])
        order.reverse()  # oldest first: parents before children
        position = {c: i for i, c in enumerate(order)}
        edges, kinds, infos = {}, {}, {}

        def edge(q, c):
            """The `-M -l0` record of the edge q -> c ([(status, old, new)]); q None = a root commit."""
            if (q, c) not in edges:
                edges[(q, c)] = sh_name_status(run("diff-tree", "-M", "-l0", "-r", "--name-status", "-z", "--no-commit-id", *(["--root", c] if q is None else [q, c])))
            return edges[(q, c)]

        def candidates(names):
            listing = run("rev-list", "--full-history", "--stdin", inp=("%s\n--\n%s\n" % (head, "\n".join(sorted(names)))).encode("utf-8"))
            return {x for x in listing.split() if x in position}

        def present(c, names):
            """Fill kinds[(c, n)] = None (absent) or (mode, type, id, size) for every name, in batches of at most SH_LS_BATCH characters."""
            for batch in sh_batches(sorted(n for n in names if (c, n) not in kinds)):
                found = {}
                for e in run("ls-tree", "-z", "-l", c, "--", *batch).split("\0"):
                    if not e:
                        continue
                    meta, tab, name = e.partition("\t")
                    f = meta.split()
                    if not tab or not name or len(f) != 4:  # a record that cannot be read is a failed read, never "absent"
                        why.append("git printed a tree record that cannot be read")
                        raise ShPlanStop()
                    found[name] = tuple(f)
                for n in batch:
                    kinds[(c, n)] = found.get(n)

        def suitable(c, n):
            return kinds[(c, n)] is not None and sh_classify(*kinds[(c, n)][:2], kinds[(c, n)][3]) is None

        def info(c, n):
            """(standing, the side paths its header names) of the object of n at c: read ONCE per (object id, directory), and only the answer is kept (a
            file of 5,000,000 bytes with a thousand versions must not be held in memory)."""
            key = (kinds[(c, n)][2], posixpath.dirname(n))
            if key not in infos:
                t = run("cat-file", "blob", key[0])
                infos[key] = (sh_is_standing(t), tuple(sh_side_paths(n, t)))
            return infos[key]
        N, S = {rel}, set()
        while True:
            while True:  # the names settle: no round cap; each round reads only the edges of commits new in C
                C = candidates(N | S)
                grew = False
                for c in C:
                    for q in parents[c] or [None]:
                        for st, o, nw in edge(q, c):
                            if st == "R":
                                for grp in (N, S):  # both directions: either name in the group puts both in it
                                    if (o in grp or nw in grp) and not (o in grp and nw in grp):
                                        grp.update((o, nw))
                                        grew = True
                if not grew:
                    break
            side_grew = False
            for c in sorted(C, key=position.get):
                present(c, N)
                for n in sorted(N):
                    if suitable(c, n):
                        for p in info(c, n)[1]:
                            if p not in S:
                                S.add(p)
                                side_grew = True
            if not side_grew:
                break
        plan = []
        for c in sorted(C, key=position.get):
            recs = [(q, edge(q, c)) for q in (parents[c] or [None])]
            for n in sorted(N):
                plist, tags = [], []
                for q, rec in recs:
                    tag, pq = sh_edge_tag(rec, n)
                    tags.append((q, pq, tag))
                    if q is not None:
                        plist.append((q, pq))
                if kinds[(c, n)] is not None:
                    if suitable(c, n):
                        standing = info(c, n)[0]
                        for q, pq, t in tags:  # a parent that held an UNSUITABLE object at this name makes a type change too (a directory, a symlink, a gitlink or an oversized file became a regular file; review 25 R25-1)
                            if q is not None and t is not None:
                                present(q, [pq])
                                if kinds[(q, pq)] is not None and not suitable(q, pq):
                                    standing = None
                        plan.append((c, n, plist, standing))
                        continue
                    for q, pq, t in tags:  # an unsuitable object: an item only against a parent that held a suitable one (a type change)
                        if q is not None and t in ("M", "T", "D", "R"):
                            present(q, [pq])
                            if suitable(q, pq):
                                plan.append((c, n, plist, None))
                                break
                else:
                    for q, pq, t in tags:  # absent: an item only when a parent that held it as a suitable object lost it by a deletion
                        if t == "D":
                            present(q, [n])
                            if suitable(q, n):
                                # a parent against which n was renamed away is left out: its rows are checked by the item for the new name (maintainer decision)
                                plan.append((c, n, [(x, p) for x, p, tg in tags if x is not None and tg != "away"], False))
                                break
        if any(item[3] is None for item in plan):
            why.append("a name changed between a suitable and an unsuitable object (a symlink, a submodule, a directory or an oversized file)")
            return None
        return plan
    except ShPlanStop:
        return None
    except Exception as e:  # a bug in the plan must not escape (the check never lets an exception out, 15.3 step 6): fail closed, never a partial plan
        why.append("internal error %s" % type(e).__name__)
        return None


def sh_ever_standing(repo, rel, plan=None):
    """True when some item of the plan holds a version whose header declares `flavor: standing` (so a file whose header was later removed is still
    checked); False when none does; None when the plan cannot be built (the caller reports SH7). `plan` is the plan the caller already built: the
    dispatch and the check share ONE plan object (spec 15.7b). Reads Git objects only, never the working tree."""
    plan = sh_history_plan(repo, rel) if plan is None else plan
    if plan is None:
        return None
    return any(item[3] for item in plan)


def sh_history(repo, rel, plan=None, why=None):
    """[(label, results)] for every item of the plan: the label is the seven characters of the commit, or `<7 characters>:<name>` when the commit holds
    several items; the message by the whole `%B` (once per commit); every parent of an item with its own name there (spec 15.7b). `plan` is the one
    object `cmd_history` built; without it one is built here."""
    why = [] if why is None else why
    plan = sh_history_plan(repo, rel, why) if plan is None else plan
    if plan is None:
        return sh_unreadable("the history", rel, why)
    per_commit, messages, results = collections.Counter(item[0] for item in plan), {}, []
    for c, n, plist, _standing in plan:
        label = c[:7] if per_commit[c] == 1 else "%s:%s" % (c[:7], n)
        if c not in messages:
            messages[c] = sh_run(repo, "log", "-1", "--format=%B", c)
        if messages[c] is None:
            results.append((label, sh_unreadable("the commit", rel)[0][1]))
            continue
        results.append((label, sh_check_revs(repo, c, n, plist, messages[c])))
    return results


class Flavor:
    """A channel flavor: one pure derivation, and everything else rendered from its state (design 3.2).
    derive(text, p, now) -> state; checks(state) -> [(id, PASS|INFO|WARN, detail)]; terminal(state) -> (met, reasons);
    digest(state, name, table) -> text. Only `validate`/`ledger` call a flavor, and only through the dispatch below."""

    def __init__(self, name, derive, checks, terminal, digest):
        self.name, self.derive, self.checks, self.terminal, self.digest = name, derive, checks, terminal, digest


FLAVORS = {"research": Flavor("research", research_derive, research_results, research_terminal, format_ledger),
           "convergence": Flavor("convergence", convergence_derive, convergence_results, terminal_of, convergence_digest),
           "workflow": Flavor("workflow", workflow_derive, workflow_results, terminal_of, workflow_digest),
           "review": Flavor("review", review_derive, review_results, terminal_of, review_digest),
           "standing": Flavor("standing", standing_derive, standing_results, standing_terminal, standing_digest)}
STUB_FLAVORS = ()  # known names with no checks yet: a channel declaring one gets no output, and no warning (none since `standing` was built)


def flavor_name(text):
    return (header_value(text, "flavor") or "").lower()


def coerce_advisory(r):
    """A flavor can never fail a channel: any status other than PASS/INFO/WARN becomes WARN (spec H.1, design 3.3)."""
    try:
        c, s, d = r
    except (TypeError, ValueError):
        return ("FL", "WARN", "a flavor returned a malformed result: %r" % (r,))
    if s in ("PASS", "INFO", "WARN"):
        return (c, s, d)
    return (c, "WARN", "[%s coerced to advisory] %s" % (s, d))


def flavor_results(text, p, now):
    """The advisory results of the flavor the header declares. Runs after every core check, on a deep copy of the parse,
    and an internal failure becomes one WARN: core output and the exit code cannot be changed by a flavor."""
    name = flavor_name(text)
    if not name or name in STUB_FLAVORS:
        return []
    fl = FLAVORS.get(name)
    if fl is None:
        return [("FL", "WARN", "unknown flavor %r (known: %s); no flavor checks applied" % (name, ", ".join(sorted(set(FLAVORS) | set(STUB_FLAVORS)))))]
    try:
        state = fl.derive(text, copy.deepcopy(p), now or utc_now())
        res = list(fl.checks(state))
    except Exception as e:  # noqa: BLE001 - a flavor bug must never take the core down
        return [("FL", "WARN", "flavor %r failed internally: %s: %s" % (name, type(e).__name__, e))]
    return [coerce_advisory(r) for r in res]


def cmd_ledger(a):
    ap_ = os.path.abspath(a.file)
    text = read_text(ap_, "replace")
    fl = FLAVORS.get(flavor_name(text)) or FLAVORS["research"]  # untyped, unknown and stub flavors keep the findings digest, exactly as before
    try:
        p = parse(text)
        p["path"] = ap_
        state = fl.derive(text, p, None)
        try:
            state["relpath"] = repo_and_rel(a.file)[1].replace("\\", "/")  # for the digest's re-invocation prompt; best effort
        except Exception:  # noqa: BLE001 - not in a git work tree: the prompt falls back to a placeholder
            pass
        print(fl.digest(state, os.path.basename(ap_), not a.summary))
    except Exception as e:  # noqa: BLE001 - a failing flavor never changes `ledger`'s exit code (an unreadable file is exit 2, from main)
        print("LEDGER %s\nFL WARN flavor %r failed internally: %s: %s" % (os.path.basename(ap_), fl.name, type(e).__name__, e))
    return 0


def static_checks(text, now=None, path=None):
    p = parse(text)
    p["path"] = path  # only a flavor that reads a file the header names (standing's archive) uses it
    out = []
    nums = [m["n"] for m in p["msgs"]]
    if nums != list(range(1, len(nums) + 1)):
        dup = sorted(n for n, c in collections.Counter(nums).items() if c > 1)
        out.append(("C1", "FAIL", "numbering not 1..N consecutive (duplicates=%s, seq=%s)" % (dup, nums[:60])))
    elif not nums:
        standing = flavor_name(text) == "standing"
        out.append(("C1", "INFO", "no numbered messages: a standing file keeps tables, not messages" if standing else "no messages yet: numbering has nothing to check"))
    else:
        out.append(("C1", "PASS", "numbering 1..%d consecutive" % len(nums)))
    absent = [k for k in KEYS if k not in p["status"]]
    legacy = bool(absent)
    if legacy and len(absent) < len(KEYS):
        out.append(("C4", "WARN", "status block incomplete: missing %s (present: %s); last_message and the lock are not checked until it is complete" % (absent, sorted(p["status"]))))
    elif legacy:
        out.append(("C4", "INFO", "status block missing/legacy (keys present: %s)" % sorted(p["status"])))
    else:
        lm = p["status"].get("last_message", "")
        if is_num(lm) and nums and to_int(lm) != max(nums):
            out.append(("C1", "FAIL", "last_message=%s but highest message is %d" % (lm[:12], max(nums))))
        else:
            out.append(("C4", "PASS", "status block parses; last_message consistent"))
        acquired, ttl = p["status"].get("lock_acquired_at", "").strip(), p["status"].get("lock_ttl_minutes", "").strip()
        badval = []
        if acquired != "null" and not valid_ts(acquired):
            badval.append("lock_acquired_at %r is not `null` or a real UTC time YYYY-MM-DDTHH:MM" % acquired[:30])
        if not re.fullmatch(r"[0-9]{1,6}", ttl) or int(ttl) < 1:
            badval.append("lock_ttl_minutes %r is not a whole number from 1 to 999999" % ttl[:30])
        if badval:
            out.append(("C4", "WARN", "status block values: " + "; ".join(badval)))
    out.append(("C4", "PASS" if p["fences_balanced"] else "FAIL", "code fences %s" % ("balanced" if p["fences_balanced"] else "UNBALANCED")))
    for ln_no, txt in p["bad_headings"][:5]:
        out.append(("C4", "WARN", "line %d starts with `### Message` but is not `### Message N — Name — YYYY-MM-DDTHH:MM` (em dashes, UTC, no seconds, no zone suffix), so it is not read as a message and its typed lines are ignored: %s" % (ln_no, txt)))
    ts = [m["ts"] for m in p["msgs"]]
    unreal = [m["n"] for m in p["msgs"] if not valid_ts(m["ts"])]
    back = [p["msgs"][i]["n"] for i in range(1, len(ts)) if ts[i] < ts[i - 1]]
    if unreal:
        out.append(("C1w", "WARN", "timestamp of message(s) %s is not a real date and time (YYYY-MM-DDTHH:MM, UTC)" % unreal[:20] + ("; also non-monotonic at messages %s" % back if back else "")))
    elif len(ts) < 2:
        out.append(("C1w", "INFO", "fewer than two messages: timestamps have nothing to compare"))
    else:
        out.append(("C1w", "WARN" if back else "PASS", ("timestamps non-monotonic at messages %s" % back) if back else "timestamps monotonic"))
    missing = [m["n"] for m in p["msgs"] if m["n"] > 1 and not STALE_RE.search(window(m))]
    if len(nums) < 2:
        out.append(("C2", "INFO", "fewer than two messages: no message needs a staleness statement yet"))
    else:
        out.append(("C2", "WARN" if missing else "PASS", ("staleness statement absent in messages %s" % missing) if missing else "staleness statement present in all messages >1"))
    if not legacy and p["status"].get("lock_holder", "none") != "none":
        out.append(("C5", "WARN", "file at rest with lock_holder=%s acquired %s" % (p["status"]["lock_holder"], p["status"].get("lock_acquired_at"))))
    out.extend(flavor_results(text, p, now))
    return out


def eval_commit(prev_text, cur_text, sub, files, rel, prev_lock_name):
    """Apply the per-commit checks. Returns (findings, new_prev_lock_name). findings: (check, result, detail)."""
    f = []
    cur = parse(cur_text)
    old = parse(prev_text) if prev_text is not None else {"msgs": [], "status": {}}
    have_parent = prev_text is not None
    old_by_n = {}
    for m in old["msgs"]:
        old_by_n.setdefault(m["n"], []).append(m)
    cur_by_n = {}
    for m in cur["msgs"]:
        cur_by_n.setdefault(m["n"], []).append(m)
    new_msgs = sorted([m for m in cur["msgs"] if m["n"] not in old_by_n], key=lambda x: x["line"])
    declared = declared_repairs(new_msgs)
    declarers = declared_repairs_by_message(new_msgs)
    cur_raws = [m["raw"] for m in cur["msgs"]]
    # C6: nothing may be appended to a channel whose preceding state was already closed
    if have_parent and old["status"].get("state", "open").lower() == "closed" and new_msgs:
        f.append(("C6", "FAIL", "message(s) %s appended to a channel already marked state: closed — open a new linked channel" % [m["n"] for m in new_msgs]))
    # C1b append-only. A message that disappeared or changed needs a declared repair_of AND its body bytes preserved:
    # either elsewhere in the file (renumber/move) or verbatim inside the declaring message. Body edits are never a repair.
    for n, olds in old_by_n.items():
        cur_hashes = {m["hash"] for m in cur_by_n.get(n, [])}
        for om in olds:
            if om["hash"] in cur_hashes:
                continue
            preserved_in_place = om["raw"] in cur_raws
            quoted = any(n in nums and om["raw"] and om["raw"] in dm["raw"] for dm, nums in declarers)
            if n not in declared:
                f.append(("C1b", "FAIL", "append-only violated: message %d changed or removed with no repair_of declaration" % n))
            elif preserved_in_place or quoted:
                f.append(("C1b", "PASS", "message %d moved/removed under a declared repair_of; body bytes preserved (%s)" % (n, "in file" if preserved_in_place else "quoted verbatim in the repair message")))
            else:
                f.append(("C1b", "FAIL", "repair_of declared for message %d but its body bytes are not preserved anywhere (a repair may not change a message body)" % n))
    nums = [m["n"] for m in cur["msgs"]]
    if nums != list(range(1, len(nums) + 1)):
        f.append(("C1", "FAIL", "numbering broken: %s" % nums[-8:]))
    lm = cur["status"].get("last_message", "")
    if all(k in cur["status"] for k in KEYS) and is_num(lm) and nums and to_int(lm) != max(nums):
        f.append(("C1", "FAIL", "last_message=%s but highest message is %d (Step 6 not applied?)" % (lm[:12], max(nums))))
    if not cur["fences_balanced"]:
        f.append(("C4", "FAIL", "unbalanced code fences"))
    old_bad = {t for _, t in old.get("bad_headings", [])}
    for ln_no, txt in cur["bad_headings"]:
        if txt not in old_bad:
            f.append(("C4", "WARN", "line %d starts with `### Message` but is not `### Message N — Name — YYYY-MM-DDTHH:MM` (em dashes, UTC, no seconds, no zone suffix), so it is not read as a message: %s" % (ln_no, txt)))
    # C2 staleness
    expected = max([m["n"] for m in old["msgs"]], default=0)
    for m in new_msgs:
        if m["n"] == 1:
            expected = 1
            continue
        w = window(m)
        if not STALE_RE.search(w):
            f.append(("C2", "WARN", "message %d: no staleness statement" % m["n"]))
        elif not have_parent:
            f.append(("C2", "UNVERIFIABLE", "message %d: no parent snapshot (initial/relocated commit)" % m["n"]))
        else:
            found = CLAIM_RE.findall(w)
            claims = [to_int(t[0]) for t in found if t[0]]  # only `since #N` and `replying to #N` are a staleness claim; an `is #N` elsewhere in the prose is not
            if claims and not ACK_NEW_RE.search(w):
                k = max(claims)
                if k != expected:
                    f.append(("C2", "FAIL", "message %d claims read-through #%d but preceding state had #%d" % (m["n"], k, expected)))
                else:
                    f.append(("C2", "PASS", "message %d staleness claim #%d matches preceding state" % (m["n"], k)))
            else:
                f.append(("C2", "UNVERIFIABLE", "message %d: statement present but not machine-checkable" % m["n"]))
        expected = m["n"]
    # C5 lock discipline
    mm = LOCK_SUBJ_RE.match(sub)
    if mm:
        who = subject_name(mm.group(1))
        holder = subject_name(old["status"].get("lock_holder", "none")) if have_parent else "none"
        if holder not in ("none", "", who):
            f.append(("C5", "WARN", "lock claimed by %s while the file shows lock_holder=%s" % (who, holder)))
        prev_lock_name = who
    mm = MSG_SUBJ_RE.match(sub)
    if mm:
        who = msg_subject_author(mm.group(2), [m["author"] for m in new_msgs])
        opener = not have_parent and mm.group(1) == "1"  # the template: the opener posts Message 1 and releases the lock in the same commit
        if prev_lock_name != who and opener:
            f.append(("C5", "PASS", "'%s' opens a new channel: message 1 of a new file needs no lock claim" % sub[:40]))
        elif prev_lock_name != who:
            f.append(("C5", "FAIL", "lock-skip: '%s' posted with no preceding lock claim by %s (last claim: %s)" % (sub[:50], who, prev_lock_name)))
        else:
            f.append(("C5", "PASS", "'%s' preceded by matching lock claim" % sub[:40]))
        prev_lock_name = None
        names = {subject_name(m["author"]) for m in new_msgs}
        if new_msgs and who not in names:
            f.append(("C5", "WARN", "commit subject author %s not in new message header authors %s" % (who, sorted(names))))
    # C3 scope
    if re.match(r"^(lock:|msg\s+\d+:)", sub, re.I):
        extra = [x for x in files if x != rel]
        if extra:
            f.append(("C3", "FAIL", "protocol commit '%s' also touches: %s" % (sub[:40], extra)))
        else:
            f.append(("C3", "PASS", "protocol commit scoped to channel file"))
    return f, prev_lock_name


def repo_and_rel(path):
    ap = os.path.abspath(path)
    d = os.path.dirname(ap) if not os.path.isdir(ap) else ap
    repo = git(d, "rev-parse", "--show-toplevel").strip()
    return repo, os.path.relpath(ap, repo).replace("\\", "/")


def emit(a, rec):
    if getattr(a, "log", None):
        rec = dict(rec)
        rec["ts"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        rec["tool"] = "channelctl " + VERSION
        with open(a.log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")


def cmd_validate(a):
    res = static_checks(read_text(a.file), path=a.file)
    fails = 0
    for c, s, d in res:
        print("%-4s %-5s %s" % (c, s, d))
        fails += s == "FAIL"
        emit(a, {"mode": "observe", "cmd": "validate", "file": a.file, "check": c, "result": s, "detail": d})
    return 1 if fails else 0


def lock_state_from_history(repo, rel):
    """The holder of the last lock claim in the history of this one file (None once a message commit followed it, or when there is no claim). Newest commit
    first, back to where the file was created (an A status) and no further. Renames are followed by the same rule `history` uses (`diff-tree -M`, no copy
    detection) at that creation commit: `git log --follow` is not used, because it follows a COPY (a channel made from a template, or from another channel,
    tracked in the same repository) into the history of the file it was copied from, and a copy is a creation; and with `--reverse` it returns a fragment."""
    rev, seen = "HEAD", set()
    while (rev, rel) not in seen:
        seen.add((rev, rel))
        out = git(repo, "--literal-pathspecs", "log", "--name-status", "--format=%x00%H%x00%s", rev, "--", rel, check=False).split("\0")[1:]
        created = None
        for h, rest in zip(out[0::2], out[1::2]):
            sub, _, status = rest.partition("\n")
            mm = LOCK_SUBJ_RE.match(sub)
            if mm:
                return subject_name(mm.group(1))
            if re.match(r"^msg\s+\d+:", sub, re.I):
                return None
            if status.lstrip().startswith("A"):
                created = h
                break
        if created is None:
            return None
        edges = sh_name_status(git(repo, "diff-tree", "-M", "-l0", "-r", "--name-status", "-z", "--no-commit-id", created + "^", created, check=False))
        old = [o for st, o, nw in edges if st == "R" and nw == rel]
        if not old:
            return None
        rev, rel = created + "^", old[0]
    return None


def plain_version_ids(repo, plan, why):
    """{(commit, name): the blob id of that name at that commit, or None when the name is absent there} for every item of the plan and every (parent, the name
    at that parent) it lists, in one `git cat-file --batch-check`. None when git could not be read: an unreadable answer is never "absent"."""
    keys = []
    for c, n, plist, _standing in plan:
        for k in [(c, n)] + list(plist):
            if k not in keys:
                keys.append(k)
    if any("\n" in k[1] for k in keys):
        why.append("a file name holds a line break")
        return None
    out = sh_run(repo, "cat-file", "--batch-check", inp="".join("%s:%s\n" % k for k in keys).encode("utf-8"), why=why)
    lines = None if out is None else out.splitlines()
    if lines is None or len(lines) != len(keys):
        why.append("git cat-file did not answer every name")
        return None
    ids = {}
    for k, ln in zip(keys, lines):
        f = ln.split(" ")
        if len(f) == 3 and f[1] == "blob":
            ids[k] = f[0]
        elif ln.endswith(" missing"):
            ids[k] = None
        else:
            why.append("git cat-file answered %r" % ln[:60])
            return None
    return ids


def plain_lineage(items, ids, parents, rel):
    """The versions of the ONE file whose last name in the plan is `rel`, from the items of the plan [(commit, name, [(parent, the name at that parent)], blob id
    or None for a deletion)], oldest first, with `ids` ({(commit, name): blob id or None}, see plain_version_ids) and `parents` ({commit: [parents]}). The plan
    groups every name a rename ever linked, so it can hold several files. The file of an item is reached from the item through the names it had at its parents
    (a name that was absent at a parent is a creation, so a name that was deleted, or renamed away and then used again, starts another file: nothing is inferred
    from names or from the order of commits). A version is an item that differs from at least one parent (by name or by blob), a creation or a deletion: a
    second name that a commit did not change is not a version. Returns [(item, [the versions it derives from: one per parent that has the file, first parent
    first, each the nearest version through that parent; [] for a creation])] in plan order; [] for a name that is not in the plan. ValueError when the plan
    and the graph disagree (the caller fails closed)."""
    index = {(c, n): k for k, (c, n, _p, _b) in enumerate(items)}
    held = {}

    def holders(q, name):  # the items that hold the version `name` has at commit q: its own item, or (q changed nothing for it) those of its parents
        if (q, name) not in held:
            out, stack, seen = [], [q], set()
            while stack:
                x = stack.pop()
                if x in seen:
                    continue
                seen.add(x)
                if (x, name) in index:
                    out.append(index[(x, name)])
                else:
                    stack.extend(reversed(parents.get(x, [])))
            held[(q, name)] = out
        return held[(q, name)]

    def preds(k, first_only=False):
        out = []
        for q, pq in items[k][2]:
            if ids.get((q, pq)) is not None:
                found = holders(q, pq)
                if not found:
                    raise ValueError("no item holds %r at %s" % (pq, q[:7]))
                out.extend(found[:1] if first_only else found)
        return out  # the versions this one derives from, first parent first

    def is_version(k):
        c, n, plist, bid = items[k]
        existing = [(q, pq) for q, pq in plist if ids.get((q, pq)) is not None]
        return bid is None or not existing or any(pq != n or ids[(q, pq)] != bid for q, pq in existing)

    heads = [k for k, it in enumerate(items) if it[1] == rel]
    if not heads:
        return []
    closure, stack = set(), [heads[-1]]
    while stack:
        k = stack.pop()
        if k not in closure:
            closure.add(k)
            stack.extend(preds(k))
    out = []
    for k in sorted(closure):
        if not is_version(k):
            continue
        prevs = []
        for p in preds(k, True):  # one per parent that has the file, first parent first
            while p is not None and not is_version(p):
                q = preds(p, True)
                p = q[0] if q else None
            if p is not None and items[p] not in prevs:
                prevs.append(items[p])
        out.append((items[k], prevs))
    return out


def cmd_history_standing(a, repo, rel, results=None, plan=None):
    """`history` for a `flavor: standing` file: the two-snapshot commit check (SH1 to SH8) over every item of the plan (spec 15.7b)."""
    results = sh_history(repo, rel, plan) if results is None else results
    print("standing file: %s | commits checked: %d" % (rel, len(results)))
    summary = {}
    for h, res in results:
        for c, s, d in res:
            summary[(c, s)] = summary.get((c, s), 0) + 1
            emit(a, {"mode": "observe", "cmd": "history", "file": rel, "commit": h, "check": c, "result": s, "detail": d})
            if s in ("FAIL", "WARN") or a.verbose:
                print("%s %-4s %-5s %s" % (h, c, s, d))
    print("summary: " + ", ".join("%s/%s=%d" % (c, s, n) for (c, s), n in sorted(summary.items())))
    return 0


def cmd_history(a):
    repo, rel = repo_and_rel(a.file)
    why = []
    plan = sh_history_plan(repo, rel, why)  # ONE plan for the dispatch and the check; from Git objects only: the working tree never decides what history checks
    ever = None if plan is None else sh_ever_standing(repo, rel, plan)
    if ever is None:
        return cmd_history_standing(a, repo, rel, sh_unreadable("whether the file was ever a standing file", rel, why))
    if ever:
        return cmd_history_standing(a, repo, rel, plan=plan)
    if plan:
        ids = plain_version_ids(repo, plan, why)  # the plan is the one history of the file (the dispatch above reads it too); each version is read under the name it had THEN
        listing = None if ids is None else sh_run(repo, "rev-list", "--parents", "HEAD", why=why)
        if listing is None:
            return cmd_history_standing(a, repo, rel, sh_unreadable("the versions of the file", rel, why))
        parents = {f[0]: f[1:] for f in (ln.split() for ln in listing.splitlines()) if f}
        try:
            lineage = plain_lineage([(c, n, plist, ids[(c, n)]) for c, n, plist, _standing in plan], ids, parents, rel)
        except ValueError as e:
            return cmd_history_standing(a, repo, rel, sh_unreadable("the history of the file (%s)" % e, rel, why))
    else:  # an empty plan: a repository with no commit (nothing touches the file, and `git log` would raise) or a file that was never there
        head = sh_run(repo, "rev-parse", "--verify", "-q", "HEAD")
        if head is None:
            return cmd_history_standing(a, repo, rel, sh_unreadable("HEAD", rel, why))
        lineage = []
    texts = {}
    for (c, n, _plist, bid), _prev in lineage:
        if bid is not None:
            texts[(c, n)] = blob(repo, c, n)
            if texts[(c, n)] is None:  # the object is known to exist: a failed read is a failed read, never a deletion
                return cmd_history_standing(a, repo, rel, sh_unreadable("a version of the file", rel, why))
    meta = {}
    if lineage:
        listing = sh_run(repo, "log", "--no-walk=unsorted", "--stdin", "--format=%H%x00%an%x00%s", inp=("\n".join(i[0][0] for i in lineage) + "\n").encode("utf-8"), why=why)
        if listing is None:
            return cmd_history_standing(a, repo, rel, sh_unreadable("the commits of the file", rel, why))
        for ln in listing.splitlines():
            h, an, sub = (ln.split("\0", 2) + ["", ""])[:3]
            meta[h] = (an, sub)
    authors = {meta.get(i[0][0], ("",))[0] for i in lineage}
    print("channel: %s | commits touching it: %d | distinct git authors: %d (%s)" % (rel, len(lineage), len(authors), ", ".join(sorted(authors))))
    summary, lock_after = {}, {}
    for (h, name, _plist, bid), prevs in lineage:
        if bid is None:  # a deletion is counted, not checked
            continue
        sub = meta.get(h, ("", ""))[1]
        files = [x for x in git(repo, "show", "--name-only", "--format=", h).splitlines() if x.strip()]
        results = []  # one check per version it derives from (a merge: each parent that has the file, as the standing check does), never against a commit of another branch
        for prev in (prevs or [None]):
            prev_text, prev_lock = (None, None) if prev is None else (texts.get((prev[0], prev[1])), lock_after.get((prev[0], prev[1])))
            results.append(eval_commit(prev_text, texts[(h, name)], sub, files, name, prev_lock))
        lock_after[(h, name)] = results[0][1]
        if len(results) == 1:
            fs = results[0][0]
        else:  # a finding made against every parent is stated once; one made against some parents says which
            common = set.intersection(*[set(r[0]) for r in results])
            fs = [f for f in results[0][0] if f in common]
            for (found, _lock), prev in zip(results, prevs):
                fs += [(c, s, "%s [against the version at %s]" % (d, prev[0][:7])) for c, s, d in found if (c, s, d) not in common]
        for c, s, d in fs:
            summary[(c, s)] = summary.get((c, s), 0) + 1
            emit(a, {"mode": "observe", "cmd": "history", "file": rel, "commit": h[:7], "check": c, "result": s, "detail": d})
            if s in ("FAIL", "WARN") or a.verbose:
                print("%s %-4s %-12s %s" % (h[:7], c, s, d))
    print("summary: " + ", ".join("%s/%s=%d" % (c, s, n) for (c, s), n in sorted(summary.items())))
    return 0


def cmd_precommit(a):
    repo = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    msg_text = ""
    if a.msg_file and os.path.exists(a.msg_file):
        with open(a.msg_file, encoding="utf-8", errors="replace") as fh:
            msg_text = fh.read()
    sfails = 0
    try:
        standing = sh_precommit(repo, msg_text)
    except Exception as e:  # a crash here must never block a commit in observe mode; in enforce mode it is a FAIL
        standing = [("(standing check)", [("SH7", "FAIL", "not checkable: internal error %s" % type(e).__name__)])]
    for path, res in standing:
        for c, s, d in res:
            emit(a, {"mode": a.mode, "cmd": "precommit", "file": path, "commit": "staged", "check": c, "result": s, "detail": d, "subject": msg_text.splitlines()[0] if msg_text.strip() else ""})
            if s in ("FAIL", "WARN") or a.verbose:
                print("channelctl %-4s %-5s %s: %s" % (c, s, path, d))
            sfails += s == "FAIL"
    staged = [x for x in git(repo, "diff", "--cached", "--name-only").splitlines() if x.strip()]
    chans = [x for x in staged if is_channel_path(x, channel_dirs(repo, a.channel_dir))]
    if not chans:
        if sfails and a.mode == "enforce":
            print("channelctl: %d standing FAIL(s) — commit blocked (mode=enforce)" % sfails)
            return 1
        return 0
    sub = msg_text.splitlines()[0].strip() if msg_text.strip() else ""
    fails = sfails
    for rel in chans:
        cur = blob(repo, "", rel)
        prev = blob(repo, "HEAD", rel)
        fs, _ = eval_commit(prev, cur or "", sub, staged, rel, lock_state_from_history(repo, rel))
        if not sub:  # without a subject, scope can only be advised
            fs = [x for x in fs if x[0] != "C3"]
            extra = [x for x in staged if x != rel]
            if extra:
                fs.append(("C3", "WARN", "staged diff also touches %s (subject unknown, cannot confirm protocol commit)" % extra))
        for c, s, d in fs:
            emit(a, {"mode": a.mode, "cmd": "precommit", "file": rel, "commit": "staged", "check": c, "result": s, "detail": d, "subject": sub})
            if s in ("FAIL", "WARN") or a.verbose:
                print("channelctl %-4s %-5s %s" % (c, s, d))
            fails += s == "FAIL"
        emit(a, {"mode": a.mode, "cmd": "precommit", "file": rel, "commit": "staged", "check": "commit", "result": "OBSERVED",
                 "detail": "%d finding(s): %s" % (len(fs), ", ".join(sorted({"%s/%s" % (c, s) for c, s, _ in fs if s in ("FAIL", "WARN")})) or "none"),
                 "subject": sub})
    if fails and a.mode == "enforce":
        print("channelctl: %d FAIL(s) — commit blocked (mode=enforce)" % fails)
        return 1
    return 0


def read_header_participants(text):
    for ln in text.splitlines()[:15]:
        v = header_line_value(ln, "participants")
        if v:
            return [p.strip() for p in re.split(r"[,/]", v.strip()) if p.strip()]
    return None


def load_read_state(path):
    """The untracked .read-state.json as {name: {channel: last_message_read}}; a hostile or damaged file yields only its usable entries
    (ValueError/OSError for an unreadable file, as before)."""
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    out = {}
    if isinstance(raw, dict):
        for who, per in raw.items():
            if isinstance(per, dict):
                out[who] = {k: (v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10 ** 9 else to_int(v) if isinstance(v, str) and is_num(v) else 0)
                            for k, v in per.items()}
    return out


def cmd_inbox(a):
    """Session-start check: which channels name me, are they open, and is last_message beyond what I have read?"""
    root = a.root or git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    dirs = channel_dirs(root, a.channel_dir)
    me = a.me.strip().lower()
    state_path = a.state_file or os.path.join(root, ".read-state.json")
    base = {}
    if os.path.exists(state_path):
        try:
            base = load_read_state(state_path).get(me, {})
        except (ValueError, OSError):
            print("note: %s unreadable; treating every channel as unread" % state_path)
    rows = []
    for dp, _dn, fns in os.walk(root):
        if os.sep + ".git" in dp + os.sep:
            continue
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), root).replace("\\", "/")
            if not is_channel_path(rel, dirs):
                continue
            text = read_text(os.path.join(root, rel), "replace")
            p = parse(text)
            parts = read_header_participants(text)
            state = p["status"].get("state", "unknown").lower()
            lm = p["status"].get("last_message", "")
            last = to_int(lm) if is_num(lm) else max([m["n"] for m in p["msgs"]], default=0)
            rows.append({"rel": rel, "participants": parts, "state": state, "last": last, "lock": p["status"].get("lock_holder", "?"),
                         "named": parts is not None and me in [x.lower() for x in parts], "read": base.get(rel, 0)})
    rows.sort(key=lambda r: r["rel"])
    unread = [r for r in rows if r["named"] and r["state"] != "closed" and r["last"] > r["read"]]
    current = [r for r in rows if r["named"] and r["state"] != "closed" and r["last"] <= r["read"]]
    closed = [r for r in rows if r["named"] and r["state"] == "closed"]
    unclassified = [r for r in rows if r["participants"] is None]
    print("inbox for %s (%s) — channel dirs: %s" % (a.me, "no baseline file yet: everything counts as unread" if not base else "baseline loaded", ", ".join(dirs)))
    print("UNREAD (%d):" % len(unread))
    for r in unread:
        print("  %s | state=%s | last_message=%d (you have read %d) | lock=%s" % (r["rel"], r["state"], r["last"], r["read"], r["lock"]))
    print("OPEN, up to date (%d)%s" % (len(current), ":" if a.verbose and current else ""))
    if a.verbose:
        for r in current:
            print("  %s | last_message=%d" % (r["rel"], r["last"]))
    print("CLOSED naming you: %d" % len(closed))
    if unclassified:
        print("UNCLASSIFIED — no `participants:` line in the first 15 lines, so it cannot be matched to you (%d):" % len(unclassified))
        for r in unclassified:
            print("  %s | state=%s | last_message=%d" % (r["rel"], r["state"], r["last"]))
    if a.mark_read:
        allstate = {}
        if os.path.exists(state_path):
            try:
                allstate = load_read_state(state_path)
            except (ValueError, OSError):
                allstate = {}
        mine = allstate.get(me, {})
        for r in unread + current:
            mine[r["rel"]] = r["last"]
        allstate[me] = mine
        tmp = state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(allstate, fh, indent=2, sort_keys=True)
        os.replace(tmp, state_path)
        print("marked read: %d channel(s) -> %s" % (len(unread) + len(current), state_path))
    return 0


def stances_that_cannot_count(s, base):
    """The (decision, name, state, stance message, message since which it stands) of every stance on a live decision that cannot count (an objection, or an abstain without a reason) and
    was put in that state by a message numbered above `base`: the stance itself, or a later human `insisted` disposition that keeps it standing (a
    human who dropped an objection and then insists on it reinstates it). Such a decision cannot complete until someone answers it, so a waiter must be told."""
    out = []
    for d in s["decisions"]:
        if not d["live"]:
            continue
        for r in d["rows"]:
            st = d["stances"].get(nk(r["name"]))
            if r["state"] not in ("objects", "abstain-no-reason") or not st:
                continue
            since, dd = st["n"], d["disp"].get(nk(r["name"]))
            if dd and dd["seq"] > st["seq"]:
                since = max(since, dd["n"])
            if since > base:
                out.append((d["n"], r["name"], r["state"], st["n"], since))
    return sorted(out, key=lambda x: (x[4], x[0], nk(x[1])))


def wait_stances(a):
    """`wait --until stances`: block until every live decision of a `flavor: convergence` channel has a usable stance from every participant
    (or the channel is closed), then print the digest. It also stops, with the digest, when a stance that cannot count (an objection, or an abstain without
    a reason) arrives on a live decision in a message numbered above the baseline (`--baseline`, default: the file's last message when the wait starts):
    that decision cannot complete until someone answers it, so waiting on would only wait on the one who must act (the decision's author, typically).
    A stance at or below the baseline counts as already read, so a waiter that re-waits after reading it is not woken again by the same message.
    Exit 0 = all in or closed, 2 = not a convergence channel or unreadable at the start,
    3 = timed out (prints who still owes), 4 = DIVERGED (as the default mode), 5 = timed out and every `git pull` failed (the remote was never read),
    6 = a stance that cannot count arrived after the baseline (an objection to answer).
    A channel file that becomes unreadable mid-wait is retried until the deadline: it never crashes the poll."""
    import time
    ap = os.path.abspath(a.file)
    repo = None if a.no_pull else repo_and_rel(a.file)[0]
    try:
        relpath = repo_and_rel(a.file)[1]
    except Exception:  # noqa: BLE001 - not in a git work tree: the prompt falls back to a placeholder
        relpath = None

    def state():
        try:
            text = read_text(ap, "replace")
            if flavor_name(text) != "convergence":
                return None, "the channel no longer declares `flavor: convergence`", None
            p = parse(text)
            nums, lm = [m["n"] for m in p["msgs"]], p["status"].get("last_message", "")
            if not nums or nums != list(range(1, len(nums) + 1)) or not p["fences_balanced"] or not is_num(lm) or to_int(lm) != max(nums):
                # a half-written file can parse as a shorter channel (fewer decisions, or a closed state without the later messages): never accept it as complete
                return None, "an inconsistent snapshot (no message, numbering, fences or last_message disagree or are missing: a partial write, or a channel that fails its own checks)", None
            s = convergence_derive(text, p, None)
        except Exception as e:  # noqa: BLE001 - a missing, locked or unparsable file is retried, never fatal
            return None, "unreadable (%s: %s)" % (type(e).__name__, e), None
        s["relpath"] = relpath
        return s, None, text

    s, err, _ = state()
    if s is None:
        print("--until stances needs a readable channel that declares `flavor: convergence`: %s" % err, flush=True)
        return 2
    deadline = time.time() + a.max_minutes * 60
    base = a.baseline if a.baseline is not None else s["last"]
    print("waiting on %s until every live decision has a usable stance from every participant (now: %s); also stops on an objection, or an abstain without a reason, after message #%d; every %ds; up to %g min%s" % (
        os.path.basename(ap), ", ".join("%s owes %s" % (n, "; ".join(w)) for n, w in s["owed"]) or "no stance owed", base, a.interval, a.max_minutes, " (no pull)" if a.no_pull else ""), flush=True)
    last_good = s
    pulls = failed = 0
    last_err = ""
    while True:
        if not a.no_pull:
            ok, perr = pull_ff_only(repo)
            pulls += 1
            if not ok:
                branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD", check=False).strip()  # never merge (see the default mode)
                ahead = [ln for ln in git(repo, "log", "origin/%s..HEAD" % branch, "--format=%h %s", check=False).splitlines() if ln.strip()]
                if ahead:
                    print("DIVERGED: this clone has unpushed commits origin does not: %s. A rejected lock claim? Run `channelctl drop-claim` (never a plain pull), then wait again." % ahead, flush=True)
                    return 4
                failed, last_err = failed + 1, perr
                if failed == 1:
                    print("PULL FAILED: %s. The remote is not being read; only the local copy is polled." % perr, flush=True)
        s, err, text = state()
        note = None
        if s is not None:
            last_good = s
            live = [d for d in s["decisions"] if d["live"]]
            if s["closed_state"] or (live and all(r["ok"] for d in live for r in d["rows"])):
                time.sleep(min(a.interval, 1))  # never report success on one read: a second read must show the identical file
                s2, err2, text2 = state()
                if s2 is not None and text2 == text:
                    print("CHANNEL CLOSED" if s["closed_state"] else "ALL STANCES IN", flush=True)
                    print(convergence_digest(s, os.path.basename(ap), False), flush=True)
                    return 0
                note = "The channel changed between two reads, so a complete-looking state was not reported as final."
                if s2 is not None:
                    last_good = s2  # report from the newest readable state
                else:
                    err = err2
            else:
                blockers = stances_that_cannot_count(s, base)
                if blockers:
                    time.sleep(min(a.interval, 1))  # the same second read as for success: a half-written file never ends the wait
                    s2, err2, text2 = state()
                    if s2 is not None and text2 == text:
                        print("OBJECTION TO ANSWER: %s. The decision cannot be complete until someone answers it (its author revises or supersedes it or withdraws it, or the human resolves it); this wait stops here instead of waiting for stances that cannot all arrive." % "; ".join(
                            "%s %s #%d (in #%d%s)" % (nm, "objects to" if st == "objects" else "abstains from, without a reason,", dn, mn, ", kept standing by a human's disposition in #%d" % since if since != mn else "")
                            for dn, nm, st, mn, since in blockers), flush=True)
                        print(convergence_digest(s, os.path.basename(ap), False), flush=True)
                        return 6
                    note = "The channel changed between two reads, so a stance that cannot count was not reported as final."
                    if s2 is not None:
                        last_good = s2
                    else:
                        err = err2
        if time.time() >= deadline:
            print("TIMEOUT: stances still owed after %g min; last_message=%s.%s%s%s" % (a.max_minutes, last_good["status"]["last_message"], (" %s" % note) if note else "",
                  (" The channel is now %s; this is the last readable state." % err) if err else "", pull_note(pulls, failed, last_err)), flush=True)
            print("\n".join(attention_lines(last_good)) or "No participant is owed anything by the flavor's own derivation or `awaiting:`; no live decision is complete.", flush=True)
            return 5 if pulls and failed == pulls else 3
        time.sleep(a.interval)


def cmd_wait(a):
    """Polling in one command: blocks until the channel's last_message / highest message differs from the baseline, or times out.
    Run it as a background/async process after you post (protocol section 5). Exit 0 = changed, 3 = timed out, 4 = DIVERGED, 5 = timed out and every
    `git pull` failed (the remote was never read). `--until stances`: see wait_stances (it also has exit 6, an objection to answer)."""
    if getattr(a, "until", "change") == "stances":
        return wait_stances(a)
    import time
    ap = os.path.abspath(a.file)
    repo = None if a.no_pull else repo_and_rel(a.file)[0]

    def snapshot():
        p = parse(read_text(ap, "replace"))
        hi = max([m["n"] for m in p["msgs"]], default=0)
        lm = p["status"].get("last_message", "")
        return (to_int(lm) if is_num(lm) else hi), hi, p["status"].get("lock_holder", "?")

    cur_last, cur_hi, cur_holder = snapshot()
    base_last = base_hi = a.baseline if a.baseline is not None else None
    if base_last is None:
        base_last, base_hi = cur_last, cur_hi
    base_holder = cur_holder
    deadline = time.time() + a.max_minutes * 60
    print("waiting on %s: baseline last_message=%d%s; every %ds; up to %g min%s" % (os.path.basename(ap), base_last, (", lock_holder=%s (also waking on lock change)" % base_holder) if a.watch_lock else "", a.interval, a.max_minutes, " (no pull)" if a.no_pull else ""), flush=True)
    pulls = failed = 0
    last_err = ""
    while True:
        if not a.no_pull:
            ok, perr = pull_ff_only(repo)
            pulls += 1
            if not ok:
                # Never merge: a plain pull against an unpushed lock-claim commit starts a conflicting merge of the Status block (seen live, 2026-10-08).
                branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD", check=False).strip()
                ahead = [ln for ln in git(repo, "log", "origin/%s..HEAD" % branch, "--format=%h %s", check=False).splitlines() if ln.strip()]
                if ahead:
                    print("DIVERGED: this clone has unpushed commits origin does not: %s. A rejected lock claim? Run `channelctl drop-claim` (never a plain pull), then wait again." % ahead, flush=True)
                    return 4
                failed, last_err = failed + 1, perr  # not ahead: a network or credential failure, or a branch with no upstream; keep polling the local copy but say so
                if failed == 1:
                    print("PULL FAILED: %s. The remote is not being read; only the local copy is polled." % perr, flush=True)
        last, hi, holder = snapshot()
        lock_moved = a.watch_lock and holder != base_holder
        if last != base_last or hi != base_hi or lock_moved:
            print("CHANGED: last_message=%d highest=%d lock_holder=%s (baseline was %d / %s)" % (last, hi, holder, base_last, base_holder), flush=True)
            if not a.no_pull:
                print(git(repo, "log", "--format=%h %an %ad | %s", "--date=format:%H:%M:%S", "-4", check=False), end="")
            return 0
        if time.time() >= deadline:
            print("TIMEOUT: no change after %g min; last_message=%d.%s Re-invoke a wait, or tell your human you are no longer polling." % (a.max_minutes, last, pull_note(pulls, failed, last_err)), flush=True)
            return 5 if pulls and failed == pulls else 3
        time.sleep(a.interval)


def cmd_drop_claim(a):
    """Safe recovery after a REJECTED lock-claim push: drop your unpushed claim commit and re-sync (never merge the Status block).
    Refuses unless (1) the fetch succeeded, (2) your only unpushed commit is `lock: <you> composing` (the name is yours: --me NAME, else the
    first word of `git config user.name`, or all of it without a trailing `(agent)`; case-insensitive), (3) that commit changed exactly one path and it is a channel file (spec F.1),
    (4) nothing is staged (reset --keep keeps working-tree content but NOT staging state), and (5) git's own `reset --keep` accepts.
    On any refusal: stop and ask your human."""
    repo = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    remote = "origin/" + branch
    fr = subprocess.run(["git", "-C", repo, "fetch", "-q", "origin"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if fr.returncode != 0:
        print("REFUSED: `git fetch origin` failed (%s), so what the remote holds is unknown and nothing was dropped. Stop and ask your human." % (fr.stderr.strip() or "exit %d" % fr.returncode))
        return 2
    unpushed = [ln for ln in git(repo, "log", "%s..HEAD" % remote, "--format=%h|%s", check=False).splitlines() if ln.strip()]
    if len(unpushed) != 1:
        print("REFUSED: expected exactly one unpushed commit (your lock claim), found %d: %s. Stop and ask your human." % (len(unpushed), unpushed))
        return 2
    sha, subject = unpushed[0].split("|", 1)
    claim = LOCK_SUBJ_RE.match(subject)
    if not claim:
        print("REFUSED: the one unpushed commit is not a lock claim ('%s'). Stop and ask your human." % subject)
        return 2
    user_name = git(repo, "config", "user.name", check=False).strip()
    me = (a.me or "").strip() or (user_name.split() or [""])[0]
    if not me:
        print("REFUSED: cannot tell whose claim this should be: pass --me NAME or set `git config user.name`. Stop and ask your human.")
        return 2
    mine = {subject_name(me)} if (a.me or "").strip() else {subject_name(me), subject_name(user_name)}  # without --me: the first word of user.name, or all of it without a trailing `(agent)`
    if subject_name(claim.group(1)) not in mine:
        print("REFUSED: the unpushed lock claim is %s's, not %s's ('%s'). Stop and ask your human." % (claim.group(1), me, subject))
        return 2
    changed = [x for x in git(repo, "-c", "core.quotepath=false", "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha, check=False).splitlines() if x.strip()]
    if len(changed) != 1 or not is_channel_path(changed[0], channel_dirs(repo, a.channel_dir)):
        print("REFUSED: a lock claim must change exactly one channel file; this commit changed %s. Stop and ask your human." % (changed or "nothing"))
        return 2
    staged = [x for x in git(repo, "diff", "--cached", "--name-only").splitlines() if x.strip()]
    if staged:
        print("REFUSED: staged changes present %s; reset --keep would flatten them to unstaged. Commit or unstage them first, then retry." % staged)
        return 2
    r = subprocess.run(["git", "-C", repo, "reset", "--keep", remote], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("REFUSED by git: %s Stop and ask your human (you have uncommitted work that conflicts with what you would drop)." % r.stderr.strip())
        return 2
    print("dropped unpushed claim commit %s ('%s'); now at %s. Go back to Step 2 (re-check the lock)." % (sha, subject, remote))
    return 0


def cmd_staged(a):
    repo, rel = repo_and_rel(a.file)
    extra = [x for x in git(repo, "diff", "--cached", "--name-only").splitlines() if x.strip() and x != rel]
    if extra:
        print("C3 FAIL staged diff touches files other than %s: %s" % (rel, extra))
        return 1
    print("C3 PASS staged diff scoped to %s" % rel)
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="channelctl")
    ap.add_argument("--log", help="append JSON-lines records to this file")
    ap.add_argument("--mode", choices=["observe", "enforce"], default="observe")
    ap.add_argument("--channel-dir", action="append", help="repo-relative channel directory (repeatable); see channel_dirs()")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, takes_file in (("validate", cmd_validate, True), ("history", cmd_history, True), ("staged", cmd_staged, True), ("precommit", cmd_precommit, False), ("inbox", cmd_inbox, False), ("wait", cmd_wait, True), ("drop-claim", cmd_drop_claim, False), ("ledger", cmd_ledger, True)):
        p = sp.add_parser(name)
        if takes_file:
            p.add_argument("file")
        if name == "ledger":
            p.add_argument("--summary", action="store_true", help="print only the digest lines, not the per-finding table")
        if name == "wait":
            p.add_argument("--baseline", type=int, help="the last_message you have read (default: the file's current value). Pass it: if the channel moved since you last read, wait returns at once")
            p.add_argument("--interval", type=int, default=75, help="seconds between polls (default 75)")
            p.add_argument("--max-minutes", type=float, default=180, help="give up after this long (default 180)")
            p.add_argument("--no-pull", action="store_true", help="do not git pull (tests)")
            p.add_argument("--watch-lock", action="store_true", help="also wake when lock_holder changes (e.g. the lock becomes free so you can claim it); parsed from the ## Status block only")
            p.add_argument("--until", choices=["change", "stances"], default="change", help="change (default): wake on any change. stances: for `flavor: convergence`, block until every live decision has a usable stance from every participant (or the channel is closed), then print the digest; it also stops (exit 6) when an objection, or an abstain without a reason, arrives on a live decision after --baseline, because only an answer to it can complete the decision; on timeout print who still owes")
        if name == "precommit":
            p.add_argument("--msg-file")
        if name == "drop-claim":
            p.add_argument("--me", help="your canonical short name, as in your lock claim (default: the first word of `git config user.name`, or all of it without a trailing `(agent)`)")
        if name == "inbox":
            p.add_argument("--me", required=True, help="your canonical short name, e.g. Ada")
            p.add_argument("--mark-read", action="store_true", help="record every listed channel's last_message as read")
            p.add_argument("--root", help="repo root (default: git toplevel of the current directory)")
            p.add_argument("--state-file", help="baseline file (default: <root>/.read-state.json, untracked)")
        p.add_argument("-v", "--verbose", action="store_true")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    try:
        code = a.fn(a)
    except Exception as e:  # noqa: BLE001 - one line instead of a traceback for any failure to run: an unreadable or undecodable file, a malformed .channelctl.json, a path outside a repository, a failed git command
        print("channelctl %s: cannot run: %s: %s" % (a.cmd, type(e).__name__, e), file=sys.stderr)
        if getattr(a, "verbose", False):
            import traceback
            traceback.print_exc()
        code = 0 if a.cmd == "precommit" and a.mode == "observe" else 2  # observe mode never blocks a commit
    sys.exit(code)


if __name__ == "__main__":
    main()
