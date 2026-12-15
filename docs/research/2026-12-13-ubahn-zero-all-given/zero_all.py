"""Plain U-Bahn where every 0 is given, on clingo (2026-12-13).

Chris, 2026-12-13: an 8x8 U-Bahn, only 0 givens, with the added rule that
all 0s are given, so a number not shown is not 0. A network N is then a
puzzle exactly when no other network has the same zero pattern (which of the
4n x 4 piece numbers are 0). The givens are N's zero set, so the fewest
givens is the fewest zeros.

CEGAR on two clingo controls over `zero_all.lp` (the plain rules of
`finders/ubahn/hybrid_clingo.lp`):

- the master proposes N under the answer conditions with at most K zeros;
- the checker looks for a network M != N with N's zero pattern, as
  assumptions on its `has/3` atoms;
- a second M bars the pattern, in its 8 images, from the master: every
  network with it has a second answer, so no puzzle is lost;
- a unique N is logged and its pattern barred in its 8 images, so each
  puzzle is listed once per symmetry class.

K rises from `--from` to `--to`; a K whose master has no answer is a proof
that every puzzle with at most K givens is listed (or none exists).

Answer conditions (Chris's interesting filter): `--all-kinds` (turn,
straight, branch and cross each in the answer), `--asymmetric` (the shape,
moved to the top-left corner, equals none of its 7 other images; such N are
barred one by one, since another network may share the zero pattern),
`--no-lame` (no border turn 0), `--max-zeros Z` (at most Z of a line's four
numbers are 0).

`--far LOG... --far-cells D` keeps every answer at least D cells away from
each puzzle in the logs, in all 8 images, and from each puzzle found since
(Chris, 2026-12-14: radically different puzzles, not edits of the known).

`--near LOG --radius D` searches only the networks that differ from LOG's
first found network in at most D edges (Chris, 2026-12-13: look for a puzzle
with fewer zeros near Null-Bahn #0). A K with none is then a proof for that
ball only.

    uv run zero_all.py --n 8 --log LOG [--from K] [--to K] [--all-kinds]
        [--asymmetric] [--no-lame] [--max-zeros Z] [--max-found F]
        [--cross-rows R] [--cross-cols C] [--cascade L]
        [--squeeze L --squeeze-lines M] [--no-clash] [--ban-run L]
        [--minutes M] [--near LOG --radius D]
        [--far LOG... --far-cells D [--zero-share P]]
"""

import argparse
import collections
import json
import sys
import time
from pathlib import Path

import clingo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "finders" / "ubahn"))
import network

PROGRAM = (HERE / "zero_all.lp").read_text()
NAMES = network.KIND_NAMES


def cell_maps(n):
    """The 8 symmetries of the square board."""
    m = n - 1
    return [
        lambda r, c: (r, c),
        lambda r, c: (c, m - r),
        lambda r, c: (m - r, m - c),
        lambda r, c: (m - c, r),
        lambda r, c: (r, m - c),
        lambda r, c: (m - r, c),
        lambda r, c: (c, r),
        lambda r, c: (m - c, m - r),
    ]


def map_line(f, x, i):
    """The image of row or column i under the cell map f."""
    r, c = (i, 0) if x == "r" else (0, i)
    r2, c2 = f(r, c)
    r3, _ = f(*((i, 1) if x == "r" else (1, i)))
    return ("r", r2) if r2 == r3 else ("c", c2)


def pattern_images(pattern, n):
    out = set()
    for f in cell_maps(n):
        out.add(frozenset((*map_line(f, x, i), k) for x, i, k in pattern))
    return out


def shape_symmetric(net, n):
    """`zero_pernet.shape_symmetric`: N moved to the top-left corner equals
    one of its 7 other images moved there too."""

    def corner(edges):
        r0 = min(r for e in edges for r, _ in e)
        c0 = min(c for e in edges for _, c in e)
        return frozenset(tuple(sorted((r - r0, c - c0) for r, c in e)) for e in edges)

    images = [
        frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net) for f in cell_maps(n)
    ]
    base = corner(images[0])
    return any(corner(image) == base for image in images[1:])


def nonzero(net, n):
    """N's pattern: the (axis, line, kind) whose number is not 0."""
    rows, cols = network.outside_numbers(net, n, n)
    return frozenset(
        (x, i, k)
        for x, nums in (("r", rows), ("c", cols))
        for i in range(n)
        for k in range(4)
        if nums[i][k]
    )


def zeros_of(net, n):
    """N's zero set: the (axis, line, kind) whose number is 0."""
    every = {(x, i, k) for x in "rc" for i in range(n) for k in range(4)}
    return every - nonzero(net, n)


def kind_map(net, n):
    """The cells row by row and their kinds (`network.kind_grid` is flat)."""
    return [(r, c) for r in range(n) for c in range(n)], network.kind_grid(net, n, n)


def swap_keeps_connected(net, other, n):
    """Sound test that swapping `net`'s edges at the changed cells for
    `other`'s keeps any network connected that agrees with `net` there. H is
    `other`'s edges at the changed cells. Each removed edge's ends are joined
    in H, so a path through it reroutes; each H component holds a cell with
    an arm in `net`, so no new track is cut off."""
    changed = {c for e in net ^ other for c in e}
    h = [e for e in other if e[0] in changed or e[1] in changed]
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in h:
        parent[find(a)] = find(b)
    for a, b in net - other:
        if find(a) != find(b):
            return False
    track = {c for e in net for c in e}
    roots = {find(c) for e in h for c in e}
    good = {find(c) for e in h for c in e if c in track}
    return roots <= good


def map_net(f, net):
    return frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net)


class Engine:
    """One clingo control over the plain rules, `master` part optional."""

    def __init__(self, n, master_facts=None, nearest_seconds=None, args=()):
        self.n = n
        self.ctl = clingo.Control(["--warn=none", *args])
        facts = [f"n({n})."]
        facts += [f"grid({r},{c})." for r in range(n) for c in range(n)]
        self.edges = network.all_edges(n, n)
        facts += [f"edge({r},{c},{r2},{c2})." for (r, c), (r2, c2) in self.edges]
        # Facts first: the program ends inside its `#program master.` part.
        self.ctl.add("base", [], "\n".join(facts) + "\n" + PROGRAM)
        parts = [("base", [])]
        if master_facts is not None:
            self.ctl.add("master", [], "\n".join(master_facts))
            parts.append(("master", []))
        self.nearest_seconds = nearest_seconds
        if nearest_seconds is not None:
            parts.append(("check", []))
            self.ctl.configuration.solve.opt_mode = "opt"
        self.ctl.ground(parts)
        atoms = self.ctl.symbolic_atoms
        self.on = {}
        for (r, c), (r2, c2) in self.edges:
            sym = clingo.Function("on", [clingo.Number(v) for v in (r, c, r2, c2)])
            self.on[(r, c), (r2, c2)] = atoms[sym].literal
        self.has = {}
        for x in "rc":
            for i in range(n):
                for k in range(4):
                    sym = clingo.Function(
                        "has", [clingo.Function(x), clingo.Number(i), clingo.Number(k)]
                    )
                    a = atoms[sym]
                    if a is not None:
                        self.has[x, i, k] = a.literal
        self.kind = {}
        for r in range(n):
            for c in range(n):
                for k in range(4):
                    sym = clingo.Function("kind", [clingo.Number(v) for v in (r, c, k)])
                    a = atoms[sym]
                    if a is not None:
                        self.kind[(r, c), k] = a.literal
        self.aux = {}

    def solve(self, assumptions=()):
        """The first answer's network, or None."""
        found = []

        def keep(model):
            found.append(
                frozenset(e for e, lit in self.on.items() if model.is_true(lit))
            )
            return False

        self.ctl.solve(assumptions=list(assumptions), on_model=keep)
        return found[0] if found else None

    def forbid(self, body):
        with self.ctl.backend() as b:
            b.add_rule([], body)

    def bar_pattern(self, pattern):
        """No network has exactly this nonzero set. False when some kind it
        holds cannot occur, so the cut is void."""
        if not pattern <= set(self.has):
            return False
        self.forbid([lit if p in pattern else -lit for p, lit in self.has.items()])
        return True

    def keep_away(self, net, cells):
        """Bar every network that differs from `net` in fewer than `cells`
        cells (a cell differs when one of its arms does)."""
        n = self.n
        with self.ctl.backend() as b:
            differ = []
            for r in range(n):
                for c in range(n):
                    atom = b.add_atom()
                    for e, lit in self.on.items():
                        if (r, c) in e:
                            b.add_rule([atom], [-lit if e in net else lit])
                    differ.append(atom)
            near = b.add_atom()
            b.add_weight_rule([near], n * n - cells + 1, [(-d, 1) for d in differ])
            b.add_rule([], [near])

    def share_cap(self, zeros, pct):
        """Bar every answer that shares more than pct% of its zeros with
        `zeros`. The border lines' cross 0s, true of every network, are left
        out on both sides (Chris, 2026-12-14). With a = shared zeros and
        b = the answer's other zeros, 100a <= pct(a + b) is
        (100 - pct)a + pct * (nonzero numbers outside `zeros`) <= pct * |outside|."""
        n = self.n
        forced = {(x, i, 3) for x in "rc" for i in (0, n - 1)}
        inside = [q for q in self.has if q in zeros and q not in forced]
        outside = [q for q in self.has if q not in zeros and q not in forced]
        with self.ctl.backend() as b:
            bad = b.add_atom()
            terms = [(-self.has[q], 100 - pct) for q in inside]
            terms += [(self.has[q], pct) for q in outside]
            b.add_weight_rule([bad], pct * len(outside) + 1, terms)
            b.add_rule([], [bad])

    def bar_network(self, net):
        self.forbid([lit if e in net else -lit for e, lit in self.on.items()])

    def second(self, net, pattern):
        """The network nearest `net` (fewest edges differ) with `pattern` as
        its nonzero set, the best found in `nearest_seconds`, or None when
        there is none. Raises TimeoutError when no answer came in time."""
        for e in self.edges:
            sym = clingo.Function("nedge", [clingo.Number(v) for v in (*e[0], *e[1])])
            self.ctl.assign_external(sym, e in net)
        assume = [lit if p in pattern else -lit for p, lit in self.has.items()]
        best = []

        def keep(model):
            best.append(
                frozenset(e for e, lit in self.on.items() if model.is_true(lit))
            )

        with self.ctl.solve(assumptions=assume, on_model=keep, async_=True) as h:
            if not h.wait(self.nearest_seconds):
                h.cancel()
            result = h.get()
        if best:
            return best[-1]
        if result.unsatisfiable:
            return None
        raise TimeoutError

    def has_outside(self, line, k, skip):
        """An atom true when line `line` holds kind k off the cells `skip`;
        None when no such cell can hold it."""
        key = (line, k, skip)
        if key not in self.aux:
            x, i = line
            cells = [(i, c) if x == "r" else (c, i) for c in range(self.n)]
            lits = [
                self.kind[cell, k]
                for cell in cells
                if cell not in skip and (cell, k) in self.kind
            ]
            atom = None
            if lits:
                with self.ctl.backend() as b:
                    atom = b.add_atom()
                    for lit in lits:
                        b.add_rule([atom], [lit])
            self.aux[key] = atom
        return self.aux[key]

    def local_cut(self, net, other):
        """Bar every network N' that `other` beats the way it beats `net`,
        at every offset where the swap fits on the board: N' has `net`'s
        arms on each cell where the two differ (moved by the offset), and
        each kind the swap adds to or takes from a line is on that line
        elsewhere. The swap of N' is then a network with N''s 0s, if the swap
        keeps it connected (`swap_keeps_connected`, which reads only the arms
        at the changed cells, so it holds at every offset). Returns how many
        offsets were cut, or the reason none was: "connected" or "outside"."""
        n = self.n
        if not swap_keeps_connected(net, other, n):
            return "connected"
        changed = frozenset(c for e in net ^ other for c in e)
        kn = dict(zip(*kind_map(net, n), strict=True))
        km = dict(zip(*kind_map(other, n), strict=True))
        steps = [(0, 1), (1, 0), (0, -1), (-1, 0)]
        arms = {
            (c, d): tuple(sorted((c, (c[0] + d[0], c[1] + d[1])))) in net
            for c in changed
            for d in steps
        }
        toggles = []
        for x, i in {("r", r) for r, _ in changed} | {("c", c) for _, c in changed}:
            on_line = [c for c in changed if (c[0] if x == "r" else c[1]) == i]
            before = {kn[c] for c in on_line} - {network.BLANK}
            after = {km[c] for c in on_line} - {network.BLANK}
            toggles += [(x, i, k) for k in before ^ after]
        rows = [r for r, _ in changed]
        cols = [c for _, c in changed]
        cut = 0
        for dr in range(-min(rows), n - max(rows)):
            for dc in range(-min(cols), n - max(cols)):
                body = self._placed(changed, arms, toggles, dr, dc)
                if body is not None:
                    self.forbid(body)
                    cut += 1
        return cut or "outside"

    def _placed(self, changed, arms, toggles, dr, dc):
        """The local cut's body with the swap moved by (dr, dc), or None when
        it cannot occur there (an arm off the board, a kind with no cell)."""
        moved = frozenset((r + dr, c + dc) for r, c in changed)
        body = []
        for ((r, c), (sr, sc)), present in arms.items():
            a, b = (r + dr, c + dc), (r + dr + sr, c + dc + sc)
            lit = self.on.get(tuple(sorted((a, b))))
            if lit is None:
                if present:
                    return None
                continue
            body.append(lit if present else -lit)
        for x, i, k in toggles:
            atom = self.has_outside((x, i + (dr if x == "r" else dc)), k, moved)
            if atom is None:
                return None
            body.append(atom)
        return body


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--log", required=True)
    ap.add_argument("--from", dest="lo", type=int, default=0)
    ap.add_argument("--to", type=int, default=64)
    ap.add_argument("--all-kinds", action="store_true")
    ap.add_argument("--asymmetric", action="store_true")
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    ap.add_argument("--cross-rows", type=int, help="crosses on at most R rows")
    ap.add_argument("--cross-cols", type=int, help="crosses on at most C columns")
    ap.add_argument(
        "--cascade", type=int, help="a clash cell with a blank cascade of length L"
    )
    ap.add_argument(
        "--squeeze", type=int, help="squeezed runs of at least L cells from a border"
    )
    ap.add_argument("--squeeze-lines", type=int, default=1, help="on at least M lines")
    ap.add_argument("--no-clash", action="store_true", help="no clash cell")
    ap.add_argument(
        "--ban-run", type=int, help="no run of L squeezed cells from a border"
    )
    ap.add_argument(
        "--max-found",
        type=int,
        default=1000,
        help="stop once this many puzzles are listed",
    )
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument(
        "--no-flips",
        action="store_true",
        help="leave out the one-edge flip rules (a control)",
    )
    ap.add_argument(
        "--no-local",
        action="store_true",
        help="cut each second network's zero pattern only (a control)",
    )
    ap.add_argument("--nearest-seconds", type=float, default=2.0)
    ap.add_argument(
        "--descend",
        action="store_true",
        help="start at K = --to; after each puzzle drop K below its zeros; "
        "a K with none proves the minimum, then list every puzzle there",
    )
    ap.add_argument("--near", help="a log whose first found network is the centre")
    ap.add_argument("--radius", type=int, help="edges that may differ from it")
    ap.add_argument(
        "--far",
        nargs="+",
        help="logs of known puzzles: every answer differs from each, in all 8 "
        "images, in at least --far-cells cells; each new find joins them",
    )
    ap.add_argument("--far-cells", type=int, default=20)
    ap.add_argument(
        "--zero-share",
        type=int,
        help="with --far: share at most P%% of the zeros (border cross 0s left "
        "out) with each puzzle in the logs, in all 8 images, and each found since",
    )
    ap.add_argument(
        "--clingo-seed",
        type=int,
        help="the master's random seed, so parallel runs propose different networks",
    )
    ap.add_argument("--rand-freq", type=float, default=0.05)
    ap.add_argument(
        "--witness",
        help="a control: a log of known puzzles; each minute, check the master "
        "still allows each one not yet found, and stop with verdict 'cut' if not",
    )
    a = ap.parse_args(argv)
    n = a.n
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    config = {k: v for k, v in vars(a).items() if k not in ("log", "minutes")}

    flags = []
    if a.all_kinds:
        flags.append("all_kinds.")
    if a.no_lame:
        flags.append("no_lame.")
    if a.max_zeros is not None:
        flags.append(f"max_zeros({a.max_zeros}).")
    if a.cross_rows is not None:
        flags.append(f"cross_rows({a.cross_rows}).")
    if a.cross_cols is not None:
        flags.append(f"cross_cols({a.cross_cols}).")
    if a.cascade is not None:
        flags.append(f"cascade({a.cascade}).")
    if a.squeeze is not None:
        flags.append(f"squeeze({a.squeeze},{a.squeeze_lines}).")
    if a.no_clash:
        flags.append("no_clash.")
    if a.ban_run is not None:
        flags.append(f"ban_run({a.ban_run}).")
    if not a.no_flips:
        flags.append("flips.")
    if a.near:
        centre = next(
            json.loads(raw)
            for raw in Path(a.near).read_text().splitlines()
            if json.loads(raw).get("verdict") == "found"
        )
        seed = network.from_drawing(centre["drawing"])
        flags += [f"seed({r},{c},{r2},{c2})." for (r, c), (r2, c2) in seed]
        flags.append(
            f":- #count {{ R,C,R2,C2 : on(R,C,R2,C2), not seed(R,C,R2,C2) ; "
            f"R,C,R2,C2 : seed(R,C,R2,C2), not on(R,C,R2,C2) }} > {a.radius}."
        )
    rand = []
    if a.clingo_seed is not None:
        rand = [f"--seed={a.clingo_seed}", f"--rand-freq={a.rand_freq}"]
    master = Engine(n, flags, args=rand)
    away = []

    def push_away(net):
        for f in cell_maps(n):
            master.keep_away(map_net(f, net), a.far_cells)
        if a.zero_share is not None:
            for img in pattern_images(zeros_of(net, n), n):
                master.share_cap(img, a.zero_share)
        away.append(net)

    for log_path in a.far or ():
        for raw in Path(log_path).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") == "found":
                push_away(network.from_drawing(rec["drawing"]))
    witnesses = []
    if a.witness:
        for raw in Path(a.witness).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") == "found":
                witnesses.append(network.from_drawing(rec["drawing"]))
    found_patterns = set()
    check = Engine(n, nearest_seconds=a.nearest_seconds)
    counts = {"rounds": 0, "cuts": 0, "local": 0, "symmetric": 0, "found": 0}
    last = time.monotonic()

    def log(**line):
        line = {**config, **counts, "seconds": round(time.monotonic() - t0, 1), **line}
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    def set_bound(k):
        for b in range(65):
            master.ctl.assign_external(
                clingo.Function("bound", [clingo.Number(b)]), b == k
            )

    # Ascending: K from --from to --to. Descending: K = --to, lowered below
    # each puzzle found; the first K with none proves the minimum is K + 1,
    # and K + 1 is then searched again to list every puzzle there (the ones
    # already found are barred, so each is listed once).
    plan = iter(range(a.lo, a.to + 1)) if not a.descend else None
    k = a.to if a.descend else next(plan)
    listing = False
    sizes = collections.Counter()
    fails = collections.Counter()
    while True:
        set_bound(k)
        lowered = False
        while True:
            if time.monotonic() >= deadline:
                return log(k=k, verdict="timeout")
            net = master.solve()
            if net is None:
                log(k=k, verdict="none", nearest=sorted(sizes.items()))
                break
            counts["rounds"] += 1
            if a.asymmetric and shape_symmetric(net, n):
                counts["symmetric"] += 1
                master.bar_network(net)
                continue
            pattern = nonzero(net, n)
            try:
                other = check.second(net, pattern)
            except TimeoutError:
                return log(k=k, verdict="timeout", where="checker")
            for image in pattern_images(pattern, n):
                if master.bar_pattern(image):
                    counts["cuts"] += 1
            if other is not None:
                sizes[len({c for e in net ^ other for c in e})] += 1
            if time.monotonic() - last >= 60:
                last = time.monotonic()
                for w in witnesses:
                    if any(
                        img in found_patterns
                        for img in pattern_images(nonzero(w, n), n)
                    ):
                        continue
                    if len(zeros_of(w, n)) > k:
                        continue
                    lits = [lit if e in w else -lit for e, lit in master.on.items()]
                    if master.solve(lits) is None:
                        return log(k=k, verdict="cut", witness=network.drawing(w, n, n))
                log(
                    k=k,
                    verdict="running",
                    nearest=sorted(sizes.items()),
                    local_fails=dict(fails),
                )
            if other is not None:
                if not a.no_local:
                    for f in cell_maps(n):
                        got = master.local_cut(map_net(f, net), map_net(f, other))
                        if isinstance(got, int):
                            counts["local"] += got
                        else:
                            fails[got] += 1
                continue
            counts["found"] += 1
            found_patterns.add(pattern)
            zeros = sorted(
                f"{x}{i + 1}:{NAMES[kd]}=0"
                for x, i in [("r", i) for i in range(n)] + [("c", i) for i in range(n)]
                for kd in range(4)
                if (x, i, kd) not in pattern
            )
            log(
                k=k,
                verdict="found",
                givens=zeros,
                zeros=len(zeros),
                drawing=network.drawing(net, n, n),
            )
            if a.far:
                push_away(net)
            if counts["found"] >= a.max_found:
                return log(k=k, verdict="max-found")
            if a.descend and not listing:
                k, lowered = len(zeros) - 1, True
                break
        if not a.descend:
            k = next(plan, None)
            if k is None:
                return log(verdict="done")
        elif lowered:
            continue
        elif listing or k == a.to:
            return log(verdict="done")
        else:
            log(k=k + 1, verdict="minimum", note=f"none at {k}: the fewest is {k + 1}")
            k, listing = k + 1, True


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
