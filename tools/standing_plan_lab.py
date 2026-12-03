"""Standing-plan lab (spec 15.7b, review 24): temporary repositories with merges, renames, deletions, recreations and unsuitable objects, built with
`git fast-import` (one process per repository), plus an in-memory MODEL of every commit's tree in which every file carries a semantic id (`fid`), and an
ORACLE that computes the plan (N, C and the items) from the model alone.

The oracle never calls git's diff, rev-list or ls-tree and shares no code with `channelctl`. The one rule it takes from git is the documented one for
`-M`: a rename pairs a DELETED path with an ADDED path (a path absent in the parent) holding the same file; the generator keeps every rename exact or a
small edit, so git's pairing and the semantic id agree. Its model of git's records (`records`) is itself checked against REAL `git diff-tree -M -l0 -r`
for every pair of object kinds (test_standing_plan.RecordsParity, review 25 R25-6), and the generator's reach is shown from the trees (`witnesses`,
R25-7). Where git's own ambiguity matters (occupied targets, a skipped detection) the expected items are
hand-written in test_standing_plan.py instead. Synthetic content only; no secrets. Rebuild notes: evals/README.md."""
import collections
import os
import random
import re
import shutil
import stat
import subprocess
import tempfile

F = collections.namedtuple("F", "kind body fid")  # kind: f (regular file), l (symlink), g (gitlink), big (regular file over the size cap), dir (a directory)
BIG_BYTES = 5_000_001
REGULAR_BLOB = ("f", "big")  # what git calls a regular file: `big` is one too, but unsuitable for a standing file (over the size cap)
GROUP = {"f": "blob", "big": "blob", "l": "l", "g": "g", "dleaf": "dleaf"}  # the kinds git can pair or mix up in one change: blobs of any size, symlinks, gitlinks, a directory's leaf
OPERATIONS = ("merge", "octopus", "edit", "add", "delete", "rename", "rename2", "type_symlink", "type_dir", "overwrite", "toggle", "reverse")  # what gen_dag promises to perform
REACH_SEEDS = 100  # the number of seeds within which every operation must be witnessed in the trees
POOL = ("a.md", "b.md", "c.md", "d.md", "e.md", "f.md", "g.md", "arch.md", "idx.md", "arch2.md", "idx2.md")
SIDES = (("arch.md", "idx.md"), ("arch2.md", "idx2.md"), ("arch.md", "idx2.md"))
OTHER = "other.md"


class Commit:
    def __init__(self, cid, parents, tree, note=""):
        self.cid, self.parents, self.tree, self.note = cid, list(parents), tree, note


class Dag:
    def __init__(self, commits, head=None):
        self.commits = commits
        self.head = commits[-1].cid if head is None else head
        self.ops = collections.Counter()  # for gen_dag: how many times each operation was PERFORMED (a test asserts every one is reached)

    def reachable(self):
        seen, stack = set(), [self.head]
        while stack:
            c = stack.pop()
            if c not in seen:
                seen.add(c)
                stack.extend(self.commits[c].parents)
        return seen


# ---- the hand-written DSL -------------------------------------------------------------------------------------------------------------------------

def parse_tag(tag, plain=False):
    """A tag -> F. `x`, `x+`, `x++` are similar (a rename of one to another stays a rename); a different base is a total rewrite. `S:` prefix = a standing
    header; `@arch,idx` suffix = the archive and index paths it names; `L:target` a symlink; `G` a gitlink; `BIG` a file over the size cap; `DIR` a directory.
    `plain=True` drops the standing header (the axes of invariant I22)."""
    if tag.startswith("L:"):
        return F("l", tag[2:], tag)
    if tag in ("G", "BIG", "DIR"):
        return F({"G": "g"}.get(tag, tag.lower()), "1" * 40 if tag == "G" else "", tag)
    if tag == "BIGNEAR":  # a regular blob of 5,000,000 bytes (suitable) that git pairs with `BIG` (5,000,001 bytes, unsuitable) as a rename: same file, 99% similar
        return F("f", "x" * (BIG_BYTES - 1), "BIG")
    std = tag.startswith("S:") and not plain
    t = tag[2:] if tag.startswith("S:") else tag
    hdr = ""
    if "@" in t:
        t, sides = t.split("@", 1)
        a, i = sides.split(",")
        hdr = "archive: %s\narchive_index: %s\n" % (a, i)
    base = t.rstrip("+")
    body = ("flavor: standing\n" + hdr if std else "") + "".join("%s-%d\n" % (base, k) for k in range(8)) + "extra\n" * (len(t) - len(base))
    return F("f", body, base)


def mk(spec, head=None, plain=False):
    """spec: [(cid, [parent cids], {path: tag})] -> Dag. cids must be 0, 1, 2 ... and a parent is always an earlier cid."""
    return Dag([Commit(cid, ps, {p: parse_tag(t, plain) for p, t in tree.items()}, "c%d" % cid) for cid, ps, tree in spec], head)


# ---- building the repository ----------------------------------------------------------------------------------------------------------------------

def _entry(path, f):
    if f.kind == "l":
        b = f.body.encode()
        return b"M 120000 inline %s\ndata %d\n%s\n" % (path.encode(), len(b), b)
    if f.kind == "g":
        return b"M 160000 %s %s\n" % (f.body.encode(), path.encode())
    if f.kind == "dir":
        return b"M 100644 inline %s/f.md\ndata 3\nhi\n\n" % path.encode()
    b = ("x" * BIG_BYTES).encode() if f.kind == "big" else f.body.encode()
    return b"M 100644 inline %s\ndata %d\n%s\n" % (path.encode(), len(b), b)


def build_repo(dag, path, object_format=None):
    """Write the DAG into a new repository at `path`; returns {cid: commit id}. HEAD is the dag's head. `object_format="sha256"` where git supports it."""
    os.makedirs(path, exist_ok=True)
    init = ["git", "init", "-q"] + (["--object-format=" + object_format] if object_format else []) + [path]
    subprocess.run(init, check=True)
    subprocess.run(["git", "-C", path, "symbolic-ref", "HEAD", "refs/heads/main"], check=True)  # `init -b` needs git 2.28
    for k, v in (("user.name", "t"), ("user.email", "t@t.invalid"), ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        subprocess.run(["git", "-C", path, "config", k, v], check=True)
    out = bytearray()
    for c in dag.commits:
        msg = ("c%d %s\n" % (c.cid, c.note)).encode()
        out += b"commit refs/heads/c%d\nmark :%d\ncommitter t <t@t.invalid> %d +0000\ndata %d\n" % (c.cid, c.cid + 1, 1700000000 + c.cid * 60, len(msg)) + msg
        if c.parents:
            out += b"from :%d\n" % (c.parents[0] + 1)
            for p in c.parents[1:]:
                out += b"merge :%d\n" % (p + 1)
        out += b"deleteall\n"
        for name, f in sorted(c.tree.items()):
            out += _entry(name, f)
    marks = os.path.join(path, ".git", "marks.txt")
    r = subprocess.run(["git", "-C", path, "fast-import", "--quiet", "--export-marks=" + marks], input=bytes(out), capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace"))
    shas = {}
    with open(marks, encoding="utf-8") as fh:
        mark_lines = fh.read().splitlines()
    for ln in mark_lines:
        m, sha = ln.split()
        shas[int(m[1:]) - 1] = sha
    subprocess.run(["git", "-C", path, "symbolic-ref", "HEAD", "refs/heads/c%d" % dag.head], check=True)
    subprocess.run(["git", "-C", path, "reset", "-q", "--hard"], check=True, capture_output=True)
    return shas


def temp_repo(dag, object_format=None):
    d = tempfile.mkdtemp(prefix="r15lab-")
    return d, build_repo(dag, d, object_format)


def rm_tree(path):
    """Remove a repository folder on Windows, where git's object files are read-only."""
    def _onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=_onerror)


# ---- the random generator (semantic ids) ----------------------------------------------------------------------------------------------------------

def _fresh(rng, fid, standing):
    hdr = ""
    if standing:
        a, i = rng.choice(SIDES)
        hdr = "flavor: standing\narchive: %s\narchive_index: %s\n" % (a, i)
    return F("f", hdr + "".join("f%d-%06d\n" % (fid, rng.randrange(10 ** 6)) for _ in range(8)), fid)


def _repoint(rng, f):
    a, i = rng.choice(SIDES)
    body = re.sub(r"^archive: .*$", "archive: " + a, f.body, flags=re.M)
    return F(f.kind, re.sub(r"^archive_index: .*$", "archive_index: " + i, body, flags=re.M), f.fid)


def gen_dag(seed, n=14, merge_p=0.3, octopus_p=0.08, rename_p=0.2, unreachable_p=0.4, type_p=0.10):
    """Random DAGs: merges (octopus too) that pick, drop, edit and rename files per path; renames, deletions, recreations, standing headers that name
    archive and index paths and are repointed; more than six names; occupied targets and asymmetric branches arise from the merges; a file may become a
    symlink in place (a type change). Every file has a semantic id (fid) that follows edits, renames and merge picks."""
    rng, fids = random.Random(seed), iter(range(1, 10 ** 6))
    ops = collections.Counter()
    commits = [Commit(0, [], {rng.choice(POOL): _fresh(rng, next(fids), rng.random() < 0.6), OTHER: F("f", "o0\n", 0)}, "root")]
    for cid in range(1, n):
        existing = list(range(cid))
        if len(existing) >= 2 and rng.random() < merge_p:
            k = 3 if len(existing) >= 3 and rng.random() < octopus_p / merge_p else 2
            ops["octopus" if k == 3 else "merge"] += 1
            ps = rng.sample(existing, k)
            tree, seen = {}, set()
            for path in sorted(set().union(*[set(commits[p].tree) for p in ps]) - {OTHER}):
                holders = [commits[p].tree[path] for p in ps if path in commits[p].tree]
                f = rng.choice(holders)
                if rng.random() < 0.12 or f.fid in seen:
                    continue  # the merge drops the file (or would hold a second copy of one file)
                if rng.random() < 0.15 and f.kind == "f":
                    f = F("f", f.body + "merged%d\n" % cid, f.fid)
                seen.add(f.fid)
                tree[path] = f
            if rng.random() < rename_p:
                cand = [p for p, f in tree.items() if f.kind == "f"]
                free = [p for p in POOL if p not in tree]
                if cand and free:
                    old, new = rng.choice(cand), rng.choice(free)
                    tree[new] = tree.pop(old)
            tree[OTHER] = F("f", "m%d\n" % cid, 0)
            commits.append(Commit(cid, ps, tree, "merge"))
            continue
        base = rng.choice(existing)
        tree = dict(commits[base].tree)
        pool_in = [p for p in tree if p != OTHER]
        free = [p for p in POOL if p not in tree]
        op = rng.random()
        if op < 0.30 and pool_in:
            p = rng.choice(pool_in)
            f = tree[p]
            if f.kind == "f":
                ops["edit"] += 1
                f = F("f", f.body + "e%d\n" % cid, f.fid)
                if "archive:" in f.body and rng.random() < 0.3:
                    f = _repoint(rng, f)
                tree[p] = f
        elif op < 0.45 and free:
            fid = next(fids)
            ops["add"] += 1
            tree[rng.choice(free)] = _fresh(rng, fid, rng.random() < 0.6) if rng.random() < 0.8 else (F("l", "target%d" % cid, fid) if rng.random() < 0.5 else F("dir", "", fid))  # sometimes an unsuitable object is ADDED: its later change into a regular file is a reverse type change with no forward one before it
        elif op < 0.55 and pool_in:
            ops["delete"] += 1
            del tree[rng.choice(pool_in)]
        elif op < 0.55 + rename_p and pool_in and free:
            for j in range(2 if rng.random() < 0.3 else 1):  # sometimes two renames in one commit
                pool_now = [p for p in tree if p != OTHER and tree[p].kind == "f"]
                free_now = [p for p in POOL if p not in tree]
                if pool_now and free_now:
                    ops["rename2" if j else "rename"] += 1
                    old, new = rng.choice(pool_now), rng.choice(free_now)
                    f = tree.pop(old)
                    tree[new] = F("f", f.body + "r%d\n" % cid, f.fid) if rng.random() < 0.5 else f
        elif op < 0.55 + rename_p + type_p and pool_in:
            p = rng.choice(pool_in)
            symlink = rng.random() < 0.5
            ops["type_symlink" if symlink else "type_dir"] += 1
            tree[p] = F("l", "target%d" % cid, tree[p].fid) if symlink else F("dir", "", tree[p].fid)  # a file becomes a symlink or a directory in place
        elif op < 0.55 + rename_p + type_p + 0.05 and len(pool_in) >= 2:  # a rename into an occupied name (git sees a deletion and a modification, not a rename)
            old, new = rng.sample(pool_in, 2)
            if tree[old].kind == "f":
                ops["overwrite"] += 1
                tree[new] = tree.pop(old)
        elif op < 0.55 + rename_p + type_p + 0.10 and pool_in:  # the standing header is added to a file or removed from it
            p = rng.choice(pool_in)
            f = tree[p]
            if f.kind == "f":
                ops["toggle"] += 1
                if f.body.startswith("flavor: standing\n"):
                    body = re.sub(r"\Aflavor: standing\narchive: .*\narchive_index: .*\n", "", f.body)
                else:
                    a, i = rng.choice(SIDES)
                    body = "flavor: standing\narchive: %s\narchive_index: %s\n" % (a, i) + f.body
                tree[p] = F("f", body, f.fid)
        elif op < 0.55 + rename_p + type_p + 0.16 and any(f.kind != "f" for p, f in tree.items() if p != OTHER):  # a symlink or a directory becomes a regular file again (the reverse type change)
            p = rng.choice([p for p, f in tree.items() if p != OTHER and f.kind != "f"])
            ops["reverse"] += 1
            tree[p] = _fresh(rng, tree[p].fid, rng.random() < 0.6)
        tree[OTHER] = F("f", "u%d\n" % cid, 0)
        commits.append(Commit(cid, [base], tree, "step"))
    head = n - 1
    if rng.random() < unreachable_p and n > 4:
        head = rng.randrange(n // 2, n)
    dag = Dag(commits, head)
    dag.ops = ops
    return dag


def witnesses(dag):
    """The operations the TREES of a DAG show, parent against child, counted over its commits (a Counter keyed by OPERATIONS). Nothing the generator
    counted while it ran is consulted (`Dag.ops` is diagnostics only), so an operation that was counted and not performed is not witnessed."""
    w = collections.Counter()
    for c in dag.commits:
        if len(c.parents) >= 2:
            w["octopus" if len(c.parents) >= 3 else "merge"] += 1
            continue
        if len(c.parents) != 1:
            continue
        p, t = ({n: f for n, f in tr.items() if n != OTHER} for tr in (dag.commits[c.parents[0]].tree, c.tree))
        removed, added, both = sorted(set(p) - set(t)), sorted(set(t) - set(p)), sorted(set(p) & set(t))
        fids_p, fids_c = {f.fid for f in p.values()}, {f.fid for f in t.values()}
        renamed_from, renamed_to = set(), set()
        for r in removed:
            for a in added:
                if a not in renamed_to and p[r].kind == "f" and t[a].kind == "f" and p[r].fid == t[a].fid:
                    renamed_from.add(r)
                    renamed_to.add(a)
                    break
        if renamed_from:
            w["rename"] += 1
        if len(renamed_from) >= 2:
            w["rename2"] += 1
        for r in removed:
            if r in renamed_from:
                continue
            if p[r].kind == "f" and any(t[n].fid == p[r].fid and p[n].fid != p[r].fid and p[n].fid not in fids_c and t[n].kind == "f" for n in both):
                w["overwrite"] += 1  # the file moved onto a name another file held, and that other file is gone (a swap of two renames keeps it)
            elif p[r].fid not in fids_c:
                w["delete"] += 1
        for a in added:
            if a not in renamed_to and t[a].fid not in fids_p:
                w["add"] += 1
        for n in both:
            pf, tf = p[n], t[n]
            if pf.fid != tf.fid or pf[:2] == tf[:2]:
                continue
            if tf.kind == "l":
                w["type_symlink"] += 1
            elif tf.kind == "dir":
                w["type_dir"] += 1
            elif pf.kind != "f" and tf.kind == "f":
                w["reverse"] += 1
            elif pf.kind == tf.kind == "f":
                w["toggle" if is_standing(pf) != is_standing(tf) else "edit"] += 1
    return w


# ---- the oracle (the model alone) -----------------------------------------------------------------------------------------------------------------

def flat(tree):
    """The entries git's recursive `diff-tree -r` lists: a directory is its one leaf `name/f.md` (a regular blob of its own kind, `dleaf`)."""
    out = {}
    for n, f in tree.items():
        if f.kind == "dir":
            out[n + "/f.md"] = F("dleaf", "", f.fid)
        else:
            out[n] = f
    return out


def paired(old, new):
    """Whether git's `-M` pairs a deleted object with an added one of the same group: a directory's leaf with any leaf (one content, so path order decides); a
    symlink or a gitlink only when the target or object id is the same (git does not detect a similar one); a blob when it is the same file (an edit stays small)."""
    if GROUP[old.kind] == "dleaf":
        return True
    if GROUP[old.kind] in ("l", "g"):
        return old.fid == new.fid and old.body == new.body
    return old.fid == new.fid


def records(q, c):
    """git's `-M` rule on MODEL trees, checked against real `git diff-tree -M -l0 -r` for every pair of object kinds (test_standing_plan.RecordsParity):
    [(status, old, new)] for the edge q -> c (q = {} for a root commit). A rename pairs a DELETED path with an ADDED path holding the same file (same
    semantic id) of the same kind of object: regular blobs of any size pair with each other, a symlink with a symlink, a gitlink with a gitlink, a directory's
    leaf with a directory's leaf (every leaf has the same content, so those pair in path order); a change between kinds at one path is `T`, between a
    regular file and an oversized one `M`, and a directory is its leaf, so a file becoming a directory is a deletion and an addition."""
    q, c = flat(q), flat(c)
    added = sorted(n for n in c if n not in q)
    deleted = sorted(n for n in q if n not in c)
    recs, used_a, used_d = [], set(), set()
    for d in deleted:
        for a in added:
            if a not in used_a and GROUP[q[d].kind] == GROUP[c[a].kind] and paired(q[d], c[a]):
                recs.append(("R", d, a))
                used_a.add(a)
                used_d.add(d)
                break
    recs += [("A", a, a) for a in added if a not in used_a] + [("D", d, d) for d in deleted if d not in used_d]
    for n in sorted(set(q) & set(c)):
        if q[n][:2] != c[n][:2]:
            recs.append(("T" if GROUP[q[n].kind] != GROUP[c[n].kind] else "M", n, n))
    return recs



def _side_names(f):
    out = []
    if f is not None and f.kind == "f" and f.body.startswith("flavor: standing\n"):
        for key in ("archive", "archive_index"):
            m = re.search(r"^%s: (.*)$" % key, f.body, re.M)
            if m:
                out.append(m.group(1))
    return out


def is_standing(f):
    return f is not None and f.kind == "f" and f.body.startswith("flavor: standing\n")


def oracle_plan(dag, rel):
    """(items, standing, N) from the model trees only. items: a set of (cid, name, ((parent cid, parent path), ...)) or None when some item is a type
    change between a suitable and an unsuitable object (the plan is then None, spec 15.7b); standing: {(cid, name): bool or None}; N: the names."""
    reach = sorted(dag.reachable())
    tree = {c: dag.commits[c].tree for c in reach}
    edges = {(q, c): records(tree[q] if q is not None else {}, tree[c]) for c in reach for q in (dag.commits[c].parents or [None])}

    def differs(c, p):  # the candidate rule (F2): the path differs from at least one parent (a root: the path exists)
        ps = dag.commits[c].parents
        return (p in tree[c]) if not ps else any(tree[q].get(p) != tree[c].get(p) for q in ps)

    def in_c(w):
        return {c for c in reach if any(differs(c, p) for p in w)}
    N, S = {rel}, set()
    while True:
        C = in_c(N | S)
        before = (len(N), len(S))
        grown = True
        while grown:
            grown = False
            for c in C:
                for q in dag.commits[c].parents or [None]:
                    for st, o, nw in edges[(q, c)]:
                        if st == "R":
                            for grp in (N, S):
                                if (o in grp or nw in grp) and not {o, nw} <= grp:
                                    grp.update((o, nw))
                                    grown = True
        for c in C:
            for n in sorted(N):
                S.update(_side_names(tree[c].get(n)))
        if (len(N), len(S)) == before:
            break
    items, standing, none = set(), {}, False
    for c in sorted(C):
        parents = dag.commits[c].parents
        for n in sorted(N):
            here = tree[c].get(n)
            recs = [edges[(q, c)] for q in parents or [None]]
            plist = tuple((q, next((o for st, o, nw in r if st == "R" and nw == n), n)) for q, r in zip(parents, recs))
            if here is not None:
                if here.kind == "f":
                    items.add((c, n, plist))
                    standing[(c, n)] = is_standing(here)
                    if any(tree[q].get(pp) is not None and tree[q][pp].kind != "f" for q, pp in plist):
                        none = True  # a type change between a suitable and an unsuitable object, in either direction
                elif any((tree[q].get(pp) is not None and tree[q][pp].kind == "f") for q, pp in plist):
                    items.add((c, n, plist))
                    standing[(c, n)] = None
                    none = True
            elif any(st == "D" and o == n and tree[q][n].kind == "f" for q, r in zip(parents, recs) for st, o, nw in r):
                # a parent against which n was renamed away is left out of the list (its rows are checked by the item for the new name)
                items.add((c, n, tuple((q, pp) for (q, pp), r in zip(plist, recs) if not any(st == "R" and o == n for st, o, nw in r))))
                standing[(c, n)] = False
    return (None if none else items), standing, N


def plan_items(plan, shas):
    """The plan of channelctl.sh_history_plan as a comparable set {(cid, name, ((parent cid, parent path), ...))} and {(cid, name): standing}."""
    inv = {v: k for k, v in shas.items()}
    items, standing = set(), {}
    for c, n, plist, st in plan:
        items.add((inv[c], n, tuple((inv[q], p) for q, p in plist)))
        standing[(inv[c], n)] = st
    return items, standing
