"""Mutation pass over the `standing` flavor of channelctl.py (kept so the pass can be re-run when the flavor changes; no secrets, no network).

  python standing_mutation_pass.py [--limit N] [--report FILE]

Same method as review_mutation_pass.py: it copies channelctl.py, test_flavors_standing.py and examples/ into a scratch folder, then for every single-token mutant of the
standing code (the region from `STANDING_LIMIT =` to `class Flavor`) writes the mutant over the scratch channelctl.py and runs `python -m unittest test_flavors_standing`.
A mutant is KILLED when that run fails or errors (a compile failure is NOT evidence and is counted separately). A SURVIVOR is read by hand: an equivalent mutant (say
why) or a test that passed for the wrong reason (add the case, re-run until it is killed).

Operators (tokens outside strings only): and<->or, drop `not`, True<->False, `is None`<->`is not None`, == <-> !=, < <-> >=, > <-> <=, + <-> -, an integer literal +1,
a short comparison string literal changed (the vocabulary: unbounded/closed/date/author/PASS/WARN/INFO), `continue` -> `pass`.
"""
import argparse, io, os, shutil, subprocess, sys, tempfile, time, tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "channelctl.py")


def read_file(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write_file(path, text, newline=None):
    with open(path, "w", encoding="utf-8", newline=newline) as fh:
        fh.write(text)


FILES = ("test_flavors_standing.py", "test_standing_commit_check.py", "test_standing_plan.py", "standing_plan_lab.py")
SWAP_NAME = {"and": "or", "or": "and", "True": "False", "False": "True"}
SWAP_OP = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">", "+": "-", "-": "+"}
LITERALS = {"unbounded": "bounded", "closed": "open", "date": "dat", "author": "authr", "PASS": "WARN", "WARN": "PASS", "INFO": "PASS", "FAIL": "WARN", "blank": "break", "break": "blank",
            "entry": "bad_row", "orphan": "comment", "footer": "comment", "updates": "update", "from": "form", "oldest": "newest", "participants": "participant"}
# The v0.12 commit check (spec section 15): functions that call git run against the slow suite (the temporary-repository tests); the others, against the
# fast pure-function classes. The standing_derive region (SG7) runs against the existing suite.
GIT_FUNCS = {"sh_precommit", "sh_check_revs", "sh_name_status", "sh_side_paths", "sh_is_standing"}
# R15 (spec 15.7b): the commit plan, the object reads and the graph policy G1 to G4 run against the quick plan suite (the old git classes plus the new
# plan tests, failfast); a mutant that survives it is run once more against SLOW (the 52- and 200-rename chains and the plain axis) before it counts.
PLAN_FUNCS = {"sh_git_object", "sh_run", "sh_history", "sh_unreadable", "sh_ever_standing", "sh_history_plan", "sh_classify", "sh_git_env", "sh_batches", "sh_edge_tag", "cmd_history", "cmd_history_standing"}
GIT_CLASSES = ("GitWiring", "GitReadings", "MutationReadings", "NameStatusReadings", "PassFourReadings", "BuildReviewReadings")
SUITES = {"git": ["test_standing_commit_check.%s" % c for c in GIT_CLASSES],
          "plan": ["test_standing_plan.Batches", "test_standing_plan.Invariants.test_sh_run_says_why_a_read_failed", "test_standing_plan.Invariants.test_i15_each_read_failing_alone_makes_the_plan_none", "test_standing_plan.PolicyRows", "test_standing_plan.Invariants",
                   "test_standing_plan.EndToEnd", "test_standing_plan.MatrixRows.test_every_row_with_the_file_standing", "test_standing_plan.MatrixRows.test_row_30_a_side_name_that_is_also_a_standing_name_keeps_its_roles",
                   "test_standing_plan.OracleRuns"] + ["test_standing_commit_check.%s" % c for c in GIT_CLASSES],
          "pure": ["test_standing_commit_check.%s" % c for c in ("Walkthroughs", "Rules", "Declarations", "Repair", "Recheck", "Unreadable", "SidePaths", "LoaderRejections", "Invariants", "MutationReadings", "PassFiveReadings")],
          "legacy": ["test_flavors_standing"]}
SLOW = ["test_standing_plan.MatrixRows.test_row_27_and_i21_a_chain_of_52_renames_has_no_round_cap", "test_standing_plan.MatrixRows.test_every_row_with_the_file_plain",
        "test_standing_plan.MatrixRows.test_row_34_and_i21_a_chain_of_200_renames_with_190_character_names_plans_completely"]


def region_lines(lines, start="STANDING_LIMIT =", end="class Flavor"):
    s = next(i for i, ln in enumerate(lines) if ln.startswith(start))
    e = next(i for i, ln in enumerate(lines) if i > s and ln.startswith(end))
    return set(range(s, e))


def suite_for(lines, row):
    """The suite a mutant on source line `row` (0-based) is run against."""
    for i in range(row, -1, -1):
        if lines[i].startswith("def "):
            name = lines[i][4:].split("(")[0]
            if name in PLAN_FUNCS:
                return "plan"
            if name in GIT_FUNCS:
                return "git"
            return "pure" if name.startswith("sh_") else "legacy"
    return "legacy"


def mutants(text, start="STANDING_LIMIT =", end="class Flavor"):
    lines = text.splitlines(keepends=True)
    inside = region_lines(lines, start, end)
    toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    out = []
    for k, t in enumerate(toks):
        row = t.start[0] - 1
        if row not in inside or t.type in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            continue
        new = None
        if t.type == tokenize.NAME and t.string in SWAP_NAME:
            new = SWAP_NAME[t.string]
        elif t.type == tokenize.NAME and t.string == "not":
            if not (toks[k - 1].type == tokenize.NAME and toks[k - 1].string == "is"):
                new = ""
        elif t.type == tokenize.NAME and t.string == "is":
            nxt = toks[k + 1]
            if nxt.type == tokenize.NAME and nxt.string == "not":
                out.append((t.start, nxt.end, "is not", "is"))
            else:
                new = "is not"
        elif t.type == tokenize.OP and t.string in SWAP_OP:
            new = SWAP_OP[t.string]
        elif t.type == tokenize.NUMBER and t.string.isdigit():
            new = str(int(t.string) + 1)
        elif t.type == tokenize.STRING and len(t.string) <= 22 and t.string[0] in "\"'" and t.string[:3] not in ('"""', "'''"):
            body = t.string[1:-1]
            if body in LITERALS:
                new = t.string[0] + LITERALS[body] + t.string[-1]
        elif t.type == tokenize.NAME and t.string == "continue":
            new = "pass"
        if new is not None:
            out.append((t.start, t.end, t.string, new))
    return lines, out


def apply(lines, m):
    (r1, c1), (r2, c2), old, new = m
    if r1 != r2:
        return None
    ls = list(lines)
    ls[r1 - 1] = ls[r1 - 1][:c1] + new + ls[r1 - 1][c2:]
    return "".join(ls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--report", default="")
    ap.add_argument("--region-start", default="STANDING_LIMIT =", help="source line prefix where the mutated region starts")
    ap.add_argument("--region-end", default="class Flavor", help="source line prefix where the mutated region ends")
    ap.add_argument("--shard", default="1/1", help="K/N: run every Nth mutant starting at the Kth (parallel runs)")
    ap.add_argument("--only-suite", default="", help="run only the mutants whose suite is this one (git, pure, legacy or plan)")
    ap.add_argument("--only-at", default="", help="LINE:COL,LINE:COL: run only the mutants at these source positions of the CURRENT channelctl.py (re-run survivors after a test was added)")
    a = ap.parse_args()
    k, n = (int(x) for x in a.shard.split("/"))
    text = read_file(SRC)
    lines, ms = mutants(text, a.region_start, a.region_end)
    if a.only_suite:
        ms = [m for m in ms if suite_for(lines, m[0][0] - 1) == a.only_suite]
    if a.only_at:
        want = {tuple(int(x) for x in p.split(":")) for p in a.only_at.split(",")}
        ms = [m for m in ms if (m[0][0], m[0][1]) in want]
    ms = ms[k - 1::n]
    if a.limit:
        ms = ms[:a.limit]
    scratch = tempfile.mkdtemp(prefix="standing-mut-")
    tools = os.path.join(scratch, "tools")
    os.makedirs(tools)
    for f in FILES:
        shutil.copy(os.path.join(HERE, f), tools)
    shutil.copytree(os.path.join(HERE, "examples"), os.path.join(tools, "examples"))
    target = os.path.join(tools, "channelctl.py")
    shutil.copy(SRC, target)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    def cmd_for(suite):
        return [sys.executable, "-B", "-W", "ignore", "-m", "unittest"] + (["-f"] if suite == "plan" else []) + SUITES[suite]
    for suite in ([a.only_suite] if a.only_suite else SUITES):
        base = subprocess.run(cmd_for(suite), cwd=tools, capture_output=True, text=True, env=env)
        assert base.returncode == 0, "the unmutated code must pass the %s suite first:\n%s" % (suite, base.stderr[-800:])
    slow_base = subprocess.run([sys.executable, "-B", "-W", "ignore", "-m", "unittest"] + SLOW, cwd=tools, capture_output=True, text=True, env=env) if a.only_suite in ("", "plan") else None
    assert slow_base is None or slow_base.returncode == 0, "the unmutated code must pass the SLOW tests first:\n%s" % slow_base.stderr[-800:]
    killed, survived, broken, timed_out = [], [], [], []
    TIMEOUT = 2400  # seconds per run: under contention a legitimate run is slow; a timeout is retried below, never fatal and never counted as a kill

    def run_tests(cmd):
        try:
            return subprocess.run(cmd, cwd=tools, capture_output=True, text=True, env=env, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return None

    def judge(m, tag):
        suite = suite_for(lines, m[0][0] - 1)
        r = run_tests(cmd_for(suite))
        if r is not None and r.returncode == 0 and suite == "plan":
            r = run_tests([sys.executable, "-B", "-W", "ignore", "-m", "unittest", "-f"] + SLOW)
        return r
    for i, m in enumerate(ms, 1):
        src = apply(lines, m)
        if src is None:
            continue
        try:
            compile(src, "mutant", "exec")
        except SyntaxError:
            broken.append(m)
            continue
        write_file(target, src, newline="")
        t0 = time.time()
        r = judge(m, "first")
        verdict = "TIMEOUT" if r is None else ("killed" if r.returncode != 0 else "SURVIVED")
        print("%d/%d line %d col %d [%s] %r -> %r: %s (%ds)" % (i, len(ms), m[0][0], m[0][1], suite_for(lines, m[0][0] - 1), m[2], m[3], verdict, time.time() - t0), flush=True)
        if r is None:
            timed_out.append(m)
            continue
        (killed if r.returncode != 0 else survived).append(m)
    for m in timed_out:  # one more attempt, alone at the end of this shard
        write_file(target, apply(lines, m), newline="")
        r = judge(m, "retry")
        print("retry line %d col %d: %s" % (m[0][0], m[0][1], "STILL TIMED OUT (undecided)" if r is None else ("killed" if r.returncode != 0 else "SURVIVED")), flush=True)
        if r is not None:
            (killed if r.returncode != 0 else survived).append(m)
    undecided = [m for m in timed_out if m not in killed and m not in survived]
    rep = ["shard %s | mutants %d | killed %d | survived %d | did not compile %d (not evidence) | undecided (timeout) %d" % (a.shard, len(killed) + len(survived) + len(broken) + len(undecided), len(killed), len(survived), len(broken), len(undecided))]
    for (r1, c1), _, old, new in undecided:
        rep.append("UNDECIDED line %d col %d: %r -> %r" % (r1, c1, old, new))
    for (r1, c1), _, old, new in survived:
        rep.append("SURVIVOR line %d col %d [%s]: %r -> %r | %s" % (r1, c1, suite_for(lines, r1 - 1), old, new, lines[r1 - 1].strip()[:140]))
    print("\n".join(rep))
    if a.report:
        write_file(a.report, "\n".join(rep) + "\n")
    shutil.rmtree(scratch, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
