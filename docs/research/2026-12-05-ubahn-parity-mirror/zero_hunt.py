"""Fewest 0 givens of plain U-Bahn, any board size, faster (2026-12-07).

The same question and proof as `zero_cegar.py`: a master picks at most K
positions and a network N with 0 at each; a second network M with 0 at
every chosen position adds the cut "the chosen set holds a position where M
is not 0", valid for every N and every K. A master with no answer at K is a
proof that no puzzle has K or fewer givens. Faster by:

- Every cut in the 8 images of M under the board's symmetries (the four
  piece numbers and the blank number are unchanged by rotation and
  reflection, so each image is a network too).
- Cuts seeded up front from every rectangle loop, the networks with the most
  0s and so the second networks the search meets first.
- The master holds only the choice of positions (a hitting set over the
  cuts); a separate solve builds N under the conditions with 0 at the chosen
  positions, and when there is none its failed assumptions name a core of
  positions that no such N can all hold at 0, cut in its 8 images.
- One master for all K: the count bound is an assumption on an incremental
  totalizer, so learned clauses carry from one K to the next.
- Cuts appended to `--cuts FILE` and read back on a restart.

`--interesting` restricts N only (the uniqueness check still ranges over every
network): N touches every row and column, holds at least one cross and at
least `--branches` branches (3 unless given). Chris, 2026-12-07.

`--cross-branch` restricts N to at least one cross and one branch, and
`--turn-free-rows` makes `turn=0` on every row but the first and last a given
of every puzzle (counted in K), so N has no turn off those two rows. Chris,
2026-12-08.

`--answer-cuts` (with `--sound`) adds the answer conditions `--asymmetric`
(the shape equals none of its 7 other images, moved off-centre too) and
`--min-cols W` (N touches at least W columns). A first network that fails
them is barred from the shape solver. A second network M that fails them
(cross, branch, shape, columns) can never be the answer, so every wanted
puzzle's givens rule it out: its cut is M's nonzero set alone, as in the
unsound run, and the rectangle loops (no cross) seed sound cuts again.
Chris, 2026-12-08.

`--all` lists every puzzle up to `--to`, one per symmetry class: each found
set is barred with its images and their supersets, so each is minimal.

`--forced-box`: the givens leave exactly two rows and two columns that can
be the network's edge (see `Hunt.forced_box`), so they fix its bounding
box before any case split. Chris, 2026-12-09. `--box-lines B` loosens it to at most B
rows and B columns (2 still forces the box: the network needs a top and a
bottom); `--box-lines 0` with `--max-boxes K` drops the line count for
the sharper test: at most K boxes (T, B, L, R), T above B and L left of R,
where each of the four edge lines holds a piece inside the box (the top
row's piece runs between L and R, and so on); `--min-box M` makes the
givens rule out every box smaller than M by M ("so boring": thin strips).
`--max-turn-zeros T` caps
the turn=0 givens at T among the rows and T among the columns, so lines are
also ruled out as edges by a cell where straight and branch are both 0
("I was hoping to avoid the all 0 rows thing").

`--double-style`: a column holding two givens has `turn=0` among them, and
a row holding two has `branch=0` and not `turn=0`.

`--max-doubles D` (with `--max-zeros 2`): at most D lines hold two givens.

    uv run zero_hunt.py --n 7 --log LOG --cuts CUTS [--with-blank] [--no-lame]
        [--max-zeros Z] [--interesting] [--branches B] [--cross-branch]
        [--turn-free-rows] [--from K] [--to K]
"""

import argparse
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt
import links
import network
import sat_check
import sat_model
from pysat.card import CardEnc, EncType, ITotalizer
from pysat.formula import IDPool
from pysat.solvers import Cadical195


def cell_maps(n):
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


def images(net, n):
    return {
        frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net) for f in cell_maps(n)
    }


def rectangle_loops(n):
    for r1, r2 in itertools.combinations(range(n), 2):
        for c1, c2 in itertools.combinations(range(n), 2):
            edges = set()
            for c in range(c1, c2):
                edges |= {((r1, c), (r1, c + 1)), ((r2, c), (r2, c + 1))}
            for r in range(r1, r2):
                edges |= {((r, c1), (r + 1, c1)), ((r, c2), (r + 1, c2))}
            yield frozenset(edges)


class Hunt:
    def __init__(self, a):
        self.a = a
        self.finder = hunt.MirrorFinder(a.n, "diag", "none", a.with_blank, 60)
        self.n = n = a.n
        # `shape` builds N under the conditions; `check` looks for a second
        # network under the plain rules. The master is a bare solver over the
        # pick variables: no network in it.
        self.shape = sat_check.SatMirror(self.finder)
        self.check = sat_check.SatMirror(self.finder)
        m = self.shape
        self.pool = IDPool()
        self.master = Cadical195()
        self.positions = [
            p
            for p in m.at
            if p[2] in self.finder.kinds
            and not (a.no_lame and p[2] == network.TURN and p[1] in (0, n - 1))
        ]
        self.pick = {p: self.pool.id(p) for p in self.positions}
        add = self.master.add_clause
        if a.max_zeros is not None:
            for line in {p[:2] for p in self.pick}:
                on = [v for p, v in self.pick.items() if p[:2] == line]
                for c in CardEnc.atmost(
                    on, bound=a.max_zeros, vpool=self.pool, encoding=EncType.seqcounter
                ).clauses:
                    add(c)
        if getattr(a, "max_doubles", None) is not None:
            # A line holding two givens sets its flag; at most D flags.
            flags = []
            for line in {p[:2] for p in self.pick}:
                on = [v for p, v in self.pick.items() if p[:2] == line]
                d = self.pool.id(("double", line))
                flags.append(d)
                for x, y in itertools.combinations(on, 2):
                    add([-x, -y, d])
            for c in CardEnc.atmost(
                flags, bound=a.max_doubles, vpool=self.pool, encoding=EncType.seqcounter
            ).clauses:
                add(c)
        if getattr(a, "double_style", False):
            # A column with two givens has turn among them; a row with two
            # has branch and not turn (Chris, 2026-12-09).
            for line in {p[:2] for p in self.pick}:
                on = {p[2]: v for p, v in self.pick.items() if p[:2] == line}
                for k1, k2 in itertools.combinations(sorted(on), 2):
                    pair = {k1, k2}
                    bad = (
                        (network.TURN not in pair)
                        if line[0] == "c"
                        else (network.BRANCH not in pair or network.TURN in pair)
                    )
                    if bad:
                        self.master.add_clause([-on[k1], -on[k2]])
        if getattr(a, "forced_box", False):
            self.forced_box()
        if getattr(a, "max_turn_zeros", None) is not None:
            for x in "rc":
                on = [
                    v
                    for p, v in self.pick.items()
                    if p[0] == x and p[2] == network.TURN
                ]
                for c in CardEnc.atmost(
                    on,
                    bound=a.max_turn_zeros,
                    vpool=self.pool,
                    encoding=EncType.seqcounter,
                ).clauses:
                    self.master.add_clause(c)
        if getattr(a, "row_turns", None) is not None:
            # Exactly R inner rows have turn=0 given; the others, and rows 1
            # and n, are then the only rows that can hold the network's top
            # and bottom (Chris, 2026-12-09).
            on = [
                v for p, v in self.pick.items() if p[0] == "r" and p[2] == network.TURN
            ]
            for c in CardEnc.equals(
                on, bound=a.row_turns, vpool=self.pool, encoding=EncType.seqcounter
            ).clauses:
                self.master.add_clause(c)
        if getattr(a, "max_col_turns", None) is not None:
            on = [
                v for p, v in self.pick.items() if p[0] == "c" and p[2] == network.TURN
            ]
            for c in CardEnc.atmost(
                on, bound=a.max_col_turns, vpool=self.pool, encoding=EncType.seqcounter
            ).clauses:
                self.master.add_clause(c)
        add = m.solver.add_clause
        cells = [(r, c) for r in range(n) for c in range(n)]
        if getattr(a, "all_kinds", False):
            for kd in (network.TURN, network.STRAIGHT, network.BRANCH, network.CROSS):
                add([m.kind[cell, kd] for cell in cells])
        self.forced = []
        if getattr(a, "turn_free_rows", False):
            self.forced = [("r", i, network.TURN) for i in range(1, n - 1)]
            for p in self.forced:
                add([-m.at[p][1]])
        if getattr(a, "cross_branch", False):
            add([m.kind[cell, network.CROSS] for cell in cells])
            add([m.kind[cell, network.BRANCH] for cell in cells])
        if a.interesting:
            for axis in "rc":
                for i in range(n):
                    add([-m.at[axis, i, network.BLANK][n]])  # line not empty
            cells = [(r, c) for r in range(n) for c in range(n)]
            add([m.kind[cell, network.CROSS] for cell in cells])
            for c in CardEnc.atleast(
                [m.kind[cell, network.BRANCH] for cell in cells],
                bound=a.branches,
                vpool=m.pool,
                encoding=EncType.seqcounter,
            ).clauses:
                add(c)
        top = self.pool.top
        self.tot = ITotalizer(lits=list(self.pick.values()), ubound=a.to, top_id=top)
        self.pool.occupy(top + 1, self.tot.top_id)
        for c in self.tot.cnf.clauses:
            self.master.add_clause(c)
        for p in self.forced:
            self.master.add_clause([self.pick[p]])
        self.seen = set()  # nonzero sets already cut

    def forced_box(self):
        """Exactly two rows and two columns can be the network's edge.

        Each piece of an edge row runs turn, then straights or branches,
        then turn (nothing above or below it), so a row can be an edge only
        if one such piece (a, b) survives the givens: no turn 0 on the row
        or on columns a and b, and no column between where straight and
        branch are both 0 (each 0 from the row or that column). Columns
        alike. The row's edge flag is defined exactly from the picks."""
        n, pool, add = self.n, self.pool, self.master.add_clause
        false = pool.id(("false",))
        add([-false])

        def lit(x, i, k):
            return self.pick.get((x, i, k), false)

        def either(u, v):  # w <-> u or v
            w = pool.id(("or", u, v))
            add([-w, u, v])
            add([w, -u])
            add([w, -v])
            return w

        flags = {"r": [], "c": []}
        runvar = {}
        for x, y in (("r", "c"), ("c", "r")):
            for i in range(n):
                runs = []
                for a_, b_ in itertools.combinations(range(n), 2):
                    dead = [
                        lit(x, i, network.TURN),
                        lit(y, a_, network.TURN),
                        lit(y, b_, network.TURN),
                    ]
                    for j in range(a_ + 1, b_):
                        st = either(
                            lit(x, i, network.STRAIGHT), lit(y, j, network.STRAIGHT)
                        )
                        br = either(
                            lit(x, i, network.BRANCH), lit(y, j, network.BRANCH)
                        )
                        both = pool.id(("and", st, br))
                        add([-both, st])
                        add([-both, br])
                        add([both, -st, -br])
                        dead.append(both)
                    run = pool.id(("run", x, i, a_, b_))
                    for d in dead:
                        add([-run, -d])
                    add([run] + dead)
                    runs.append(run)
                    runvar[x, i, a_, b_] = run
                e = pool.id(("edge", x, i))
                add([-e] + runs)
                for r_ in runs:
                    add([e, -r_])
                flags[x].append(e)
        lines = getattr(self.a, "box_lines", 2) or None  # 0: no line count
        for x in "rc":
            if lines is None:
                break
            for c in CardEnc.atmost(
                flags[x], bound=lines, vpool=pool, encoding=EncType.seqcounter
            ).clauses:
                add(c)
        k = getattr(self.a, "max_boxes", None)
        if k is None:
            return

        def piece(x, i, lo, hi):  # line i holds a piece between lo and hi
            v = pool.id(("piece", x, i, lo, hi))
            inside = [
                runvar[x, i, a_, b_]
                for a_ in range(lo, hi + 1)
                for b_ in range(a_ + 1, hi + 1)
            ]
            add([-v] + inside)
            for r_ in inside:
                add([v, -r_])
            return v

        boxes = []
        for t, b in itertools.combinations(range(n), 2):
            for l, r in itertools.combinations(range(n), 2):
                parts = [
                    piece("r", t, l, r),
                    piece("r", b, l, r),
                    piece("c", l, t, b),
                    piece("c", r, t, b),
                ]
                v = pool.id(("box", t, b, l, r))
                small = getattr(self.a, "min_box", None)
                if small and (b - t + 1 < small or r - l + 1 < small):
                    add([-v])  # the givens must rule this box out
                for q in parts:
                    add([-v, q])
                add([v] + [-q for q in parts])
                boxes.append(v)
        for c in CardEnc.atmost(
            boxes, bound=k, vpool=pool, encoding=EncType.seqcounter
        ).clauses:
            add(c)

    def nonzero(self, net):
        rows, cols = network.outside_numbers(net, self.n, self.n)
        return frozenset(
            (x, i, k)
            for x, nums in (("r", rows), ("c", cols))
            for i in range(self.n)
            for k in self.finder.kinds
            if nums[i][k] != 0
        )

    def cut(self, net, store=True, found=None):
        """Cut every image of `net`; return how many cuts were new. With
        `found` (the first network N, for `--sound`), the cut is the union of
        both nonzero sets, each pair mapped by the same symmetry: S must not
        fit both N and M. Without it the cut also bans every puzzle whose
        answer is M."""
        new = 0
        for f in cell_maps(self.n):
            image = frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net)
            nz = self.nonzero(image)
            if found is not None:
                nz |= self.nonzero(
                    frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in found)
                )
            if found is not None and self.a.answer_cuts and not self.answer_ok(image):
                nz = self.nonzero(image)  # M can never be the answer
            if nz in self.seen:
                continue
            self.seen.add(nz)
            self.master.add_clause([self.pick[p] for p in nz if p in self.pick])
            new += 1
            if store and self.a.cuts and found is None:
                with Path(self.a.cuts).open("a") as f:
                    f.write(json.dumps(sorted(map(list, image))) + "\n")
        return new

    def answer_ok(self, net):
        """N meets the answer conditions (all are kept by the 8 symmetries
        except the column count, so each image is judged on its own)."""
        import zero_pernet  # it imports this module

        a = self.a
        if getattr(a, "cross_branch", False):
            kinds = set(network.kind_grid(net, self.n, self.n))
            if network.CROSS not in kinds or network.BRANCH not in kinds:
                return False
        if getattr(a, "all_kinds", False):
            kinds = set(network.kind_grid(net, self.n, self.n))
            if (
                not {network.TURN, network.STRAIGHT, network.BRANCH, network.CROSS}
                <= kinds
            ):
                return False
        if getattr(a, "min_cols", None):
            if len({c for e in net for _, c in e}) < a.min_cols:
                return False
        if getattr(a, "asymmetric", False) and zero_pernet.shape_symmetric(net, self.n):
            return False
        return True

    def bar(self, net):
        """Keep `net` out of the shape solver for good."""
        m = self.shape
        m.solver.add_clause([-v if e in net else v for e, v in m.edge.items()])

    def build(self, chosen, deadline):
        """N under the conditions with 0 at every chosen position:
        (True, N), (False, core positions) or (None, None) on the deadline."""
        m = self.shape
        lit = {-m.at[p][1]: p for p in chosen}
        answer = m._solve(list(lit), deadline)
        if answer is None:
            return None, None
        if answer:
            return True, sat_model.edges_on(m.solver, m.edge)
        core = [lit[x] for x in (m.solver.get_core() or []) if x in lit]
        return False, core or list(chosen)

    def cut_core(self, core, found=False):
        """Forbid choosing all of `core` or of an image of it.

        A found set: every superset of an image is unique, so none is minimal.
        A core where no conditioned network fits: an image is safe only under
        a map that keeps the shape solver's conditions. Turn-free rows, and
        the min-cols bars, are not kept by a transpose, so then only the four
        maps that send rows to rows are used."""
        maps = cell_maps(self.n)
        a = self.a
        if not found and (
            getattr(a, "turn_free_rows", False)
            or (a.answer_cuts and getattr(a, "min_cols", None))
        ):
            maps = [maps[0], maps[2], maps[4], maps[5]]
        new = 0
        for f in maps:
            image = set()
            for x, i, k in core:
                # A line's image: map one of its cells and read the line off.
                r, c = (i, 0) if x == "r" else (0, i)
                r2, c2 = f(r, c)
                r3, _ = f(*((i, 1) if x == "r" else (1, i)))
                image.add(("r", r2, k) if r2 == r3 else ("c", c2, k))
            key = ("core", frozenset(image))
            if key in self.seen or not image <= set(self.pick):
                continue
            self.seen.add(key)
            self.master.add_clause([-self.pick[p] for p in image])
            new += 1
        return new

    def second(self, found, chosen, deadline):
        c = self.check
        assume = [lit for p in chosen for lit in c._exactly(c.at[p], 0)]
        sel = c._var()
        c.solver.add_clause(
            [-sel] + [-v if e in found else v for e, v in c.edge.items()]
        )
        answer = c._solve([*assume, sel], deadline)
        other = sat_model.edges_on(c.solver, c.edge) if answer else None
        c.solver.add_clause([-sel])
        return answer, other


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--log", required=True)
    ap.add_argument("--cuts", help="append cuts here and read them back on start")
    ap.add_argument("--from", dest="lo", type=int, default=1)
    ap.add_argument("--to", type=int, default=30)
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    ap.add_argument("--with-blank", action="store_true")
    ap.add_argument("--interesting", action="store_true")
    ap.add_argument("--branches", type=int, default=3)
    ap.add_argument("--cross-branch", action="store_true")
    ap.add_argument("--turn-free-rows", action="store_true")
    ap.add_argument("--no-seed", action="store_true", help="skip the rectangle loops")
    ap.add_argument(
        "--sound",
        action="store_true",
        help="cut with N's and M's nonzero sets together; no seeds, no cuts file",
    )
    ap.add_argument("--answer-cuts", action="store_true")
    ap.add_argument(
        "--forced-box",
        action="store_true",
        help="exactly two rows and two columns can be the network's edge",
    )
    ap.add_argument(
        "--max-boxes",
        type=int,
        help="with --forced-box: at most K boxes (top, bottom, left, right) "
        "whose four edge lines each hold a piece inside the box",
    )
    ap.add_argument(
        "--min-box",
        type=int,
        help="with --max-boxes: every possible box is at least M by M",
    )
    ap.add_argument(
        "--box-lines",
        type=int,
        default=2,
        help="with --forced-box: at most B rows and B columns can be an edge",
    )
    ap.add_argument(
        "--resume",
        action="store_true",
        help="bar the sets --log lists and go on from its last clue count",
    )
    ap.add_argument("--row-turns", type=int, help="exactly R rows given turn=0")
    ap.add_argument("--max-col-turns", type=int, help="at most C columns given turn=0")
    ap.add_argument("--all-kinds", action="store_true", help="N has every kind")
    ap.add_argument(
        "--max-turn-zeros",
        type=int,
        help="at most T turn=0 givens among the rows, and T among the columns",
    )
    ap.add_argument(
        "--double-style",
        action="store_true",
        help="a column's two givens include turn; a row's include branch, not turn",
    )
    ap.add_argument("--all", action="store_true", help="list every minimal puzzle")
    ap.add_argument("--max-doubles", type=int, help="at most D lines hold two givens")
    ap.add_argument("--asymmetric", action="store_true")
    ap.add_argument("--min-cols", type=int)
    ap.add_argument("--minutes", type=float, default=60)
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    h = Hunt(a)
    n, name = h.n, network.KIND_NAMES
    config = {k: v for k, v in vars(a).items() if k not in ("log", "cuts", "minutes")}

    def log(**line):
        line = {
            **config,
            "cuts": len(h.seen),
            "seconds": round(time.monotonic() - t0, 1),
            **line,
        }
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    if a.sound:
        a.no_seed, a.cuts = True, None
    if a.cuts and Path(a.cuts).exists():
        for raw in Path(a.cuts).read_text().splitlines():
            try:
                net = frozenset(tuple(map(tuple, e)) for e in json.loads(raw))
            except json.JSONDecodeError:
                continue  # a torn last line
            h.cut(net, store=False)
        log(event="cuts read")
    if not a.no_seed:
        for net in rectangle_loops(n):
            h.cut(net)
        log(event="seeded")
    elif a.sound and a.answer_cuts:
        for net in rectangle_loops(n):
            if not h.answer_ok(net):
                h.cut(net, store=False)
        log(event="seeded")

    if getattr(a, "resume", False) and Path(a.log).exists():
        # Bar every set the log already lists (its images and supersets) and
        # start at the last clue count it reached. The other cuts only save
        # time, so leaving them out loses no puzzle.
        last, seen = a.lo, 0
        for raw in Path(a.log).read_text().splitlines():
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError:
                continue  # a torn last line
            if "k" in rec:
                last = max(last, rec["k"])
            if rec.get("verdict") == "found":
                h.cut_core([links.parse(g)[0] for g in rec["givens"]], found=True)
                seen += 1
        a.lo = last
        log(event="resumed", listed=seen, k=last)

    for k in range(a.lo, a.to + 1):
        rounds = 0
        bound = [-h.tot.rhs[k]] if k < len(h.tot.rhs) else []
        while True:
            if time.monotonic() >= deadline:
                return log(k=k, rounds=rounds, verdict="timeout")
            if not h.master.solve(assumptions=bound):
                log(k=k, rounds=rounds, verdict="none")
                break
            true = {lit for lit in h.master.get_model() if lit > 0}
            chosen = [p for p, var in h.pick.items() if var in true]
            built, found = h.build(chosen, deadline)
            rounds += 1
            if built is None:
                return log(k=k, rounds=rounds, verdict="timeout")
            if not built:
                h.cut_core(found)
                continue
            if a.answer_cuts and not h.answer_ok(found):
                h.bar(found)
                continue
            answer, other = h.second(found, chosen, deadline)
            if answer is None:
                return log(k=k, rounds=rounds, verdict="timeout")
            if not answer:
                line = dict(
                    k=k,
                    rounds=rounds,
                    verdict="found",
                    givens=[f"{x}{i + 1}:{name[kd]}=0" for x, i, kd in chosen],
                    drawing=network.drawing(found, n, n),
                )
                if not a.all:
                    return log(**line)
                # List every one: bar this set, its images and every superset.
                log(**line)
                h.cut_core(chosen, found=True)
                continue
            h.cut(other, found=found if a.sound else None)
            if rounds % 2000 == 0:
                log(k=k, rounds=rounds, verdict="running")
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
