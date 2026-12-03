"""Mutation pass over the `review` flavor of channelctl.py (kept so the pass can be re-run when the flavor changes; no secrets, no network).

  python review_mutation_pass.py [--limit N] [--report FILE]

It copies channelctl.py, flavor_testkit.py, test_flavors_review.py and examples/ plus templates/review.md, docs/flavors.md and README.md into a scratch folder, then for every
single-token mutant of the review code (the region from `RV_KINDS =` to `STANDING_LIMIT =`, plus the `review` branch of `owed_of`) writes the mutant over
the scratch channelctl.py and runs `python -m unittest test_flavors_review`. A mutant is KILLED when that run fails or errors (a compile failure is NOT
evidence and is counted separately, never as a kill). A SURVIVOR is read by hand: either an equivalent mutant (say why) or a test that passed for the
wrong reason (add the case, re-run until it is killed).

Operators (tokens outside strings only): and<->or, drop `not`, True<->False, `is None`<->`is not None`, == <-> !=, < <-> >=, > <-> <=, + -> -, an integer
literal +1, a short comparison string literal changed (the vocabularies: yes/no/fixed/accepted/rejected/waived/required/major/moderate/minor/PASS/FAIL/
false/true), `continue` -> `pass`.
"""
import argparse, io, os, re, shutil, subprocess, sys, tempfile, tokenize

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "channelctl.py")


def read_file(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write_file(path, text, newline=None):
    with open(path, "w", encoding="utf-8", newline=newline) as fh:
        fh.write(text)


FILES = ("flavor_testkit.py", "test_flavors_review.py")
SWAP_NAME = {"and": "or", "or": "and", "True": "False", "False": "True"}
SWAP_OP = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">", "+": "-"}
LITERALS = {"yes": "no", "no": "yes", "fixed": "accepted", "accepted": "fixed", "rejected": "fixed", "waived": "required", "required": "waived", "major": "minor",
            "moderate": "major", "minor": "moderate", "PASS": "FAIL", "FAIL": "PASS", "PASS-AFTER-FIXES": "PASS", "false": "true", "true": "false",
            "review": "convergence", "closed": "open", "request": "note", "closeout": "note", "verdict": "note", "finding": "note"}


def region_lines(lines):
    start = next(i for i, ln in enumerate(lines) if ln.startswith("RV_KINDS ="))
    end = next(i for i, ln in enumerate(lines) if ln.startswith("STANDING_LIMIT ="))
    owed = next(i for i, ln in enumerate(lines) if 'elif s["flavor"] == "review":' in ln)
    return set(range(start, end)) | set(range(owed, owed + 9))


def mutants(text):
    lines = text.splitlines(keepends=True)
    inside = region_lines(lines)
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
    a = ap.parse_args()
    text = read_file(SRC)
    lines, ms = mutants(text)
    if a.limit:
        ms = ms[:a.limit]
    scratch = tempfile.mkdtemp(prefix="review-mut-")
    tools = os.path.join(scratch, "tools")
    os.makedirs(tools)
    for f in FILES:
        shutil.copy(os.path.join(HERE, f), tools)
    shutil.copytree(os.path.join(HERE, "examples"), os.path.join(tools, "examples"))
    os.makedirs(os.path.join(scratch, "templates"))
    shutil.copy(os.path.join(HERE, os.pardir, "templates", "review.md"), os.path.join(scratch, "templates"))
    os.makedirs(os.path.join(scratch, "docs"))      # the tests that pin the rule in prose read the flavor document and the README
    shutil.copy(os.path.join(HERE, os.pardir, "docs", "flavors.md"), os.path.join(scratch, "docs"))
    shutil.copy(os.path.join(HERE, os.pardir, "README.md"), scratch)
    target = os.path.join(tools, "channelctl.py")
    shutil.copy(SRC, target)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    cmd = [sys.executable, "-B", "-W", "ignore", "-m", "unittest", "test_flavors_review"]
    base = subprocess.run(cmd, cwd=tools, capture_output=True, text=True, env=env)
    assert base.returncode == 0, "the unmutated code must pass first:\n" + base.stderr[-800:]
    killed, survived, broken = [], [], []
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
        r = subprocess.run(cmd, cwd=tools, capture_output=True, text=True, env=env, timeout=300)
        (killed if r.returncode != 0 else survived).append(m)
        if i % 25 == 0:
            print("%d/%d mutants run, %d survivors so far" % (i, len(ms), len(survived)), flush=True)
    rep = ["mutants %d | killed %d | survived %d | did not compile %d (not evidence)" % (len(killed) + len(survived) + len(broken), len(killed), len(survived), len(broken))]
    for (r1, c1), _, old, new in survived:
        rep.append("SURVIVOR line %d col %d: %r -> %r | %s" % (r1, c1, old, new, lines[r1 - 1].strip()[:140]))
    print("\n".join(rep))
    if a.report:
        write_file(a.report, "\n".join(rep) + "\n")
    shutil.rmtree(scratch, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
