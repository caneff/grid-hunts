"""The zero-given U-Bahn on clingo, on the shared cut loop (#248).

Chris, 2026-12-13: a U-Bahn, only 0 givens, with the added rule that all 0s
are given, so a number not shown is not 0. A network N is then a puzzle
exactly when no other network has the same zero pattern (which of the 4n x 4
piece numbers are 0). This is `docs/research/2026-12-13-ubahn-zero-all-given/
zero_all.py`'s loop (clingo master and checker over `zero_all.lp`) handed to
`finders/hunt/cegar.py`, which refuses to start until each cut rule has
matched `brute.py`'s exhaustive list on a 4x4 board.

- the master proposes N under the answer conditions with at most K zeros;
- the checker looks for the network M != N nearest N with N's zero pattern;
- the pattern cut bars N's pattern, in its 8 images, from the master: a
  pattern that holds no unique network is gone, and a unique N is logged and
  its pattern barred, so each puzzle is listed once per symmetry class;
- two cut rules, each switchable off, bar whole families when a second network
  M exists: `flips` (`zero_all_flips.lp`: a one-edge flip that leaves N's 0s
  makes N no puzzle) and `local` (`Clingo.local_cut`: every offset of the
  swap from N to M).

K rises from `--from` to `--to`; a K whose master has no answer is a proof
that every puzzle with at most K givens is listed (or none exists).

Answer conditions: `--all-kinds` (turn, straight, branch and cross each in the
answer), `--asymmetric` (the shape, moved to the top-left corner, equals none
of its 7 other images), `--no-lame` (no border turn 0), `--max-zeros Z` (at
most Z of a line's four numbers are 0). The check runs under the same
conditions. A run leaves `OUT/cegar.jsonl`: one record per puzzle
(`verdict` "found"), per K proved empty ("none") and a last "done",
"timeout" or "max-found"; a rerun with the same flags resumes.

`--rounds-estimate N` is required: the run prints each round's seconds and cuts
and stops (exit 2) after 2N rounds since its start or last find; rerun with a
larger N to go on. The rounds are `{"round": ...}` records of the same log. A
rerun rebuilds the master from the puzzles found so far, so it runs again the
no-find rounds of the K that was not yet proved, and the budget counts them
again.

    uv run finders/ubahn/zero_all.py --n 6 --out DIR [--from K] [--to K]
        [--all-kinds] [--asymmetric] [--no-lame] [--max-zeros Z]
        [--max-found F] [--minutes M] [--audit-seconds S]
        --rounds-estimate N
"""

import argparse
import sys
import time
from pathlib import Path

import clingo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
# isort: split
import brute
import cegar
import network
import zero_pattern
from zero_pattern import (
    Conditions,
    canon,
    cell_maps,
    map_net,
    nonzero,
    pattern_images,
    shape_symmetric,
    zeros_of,
)

PROGRAM = (HERE / "network.lp").read_text() + (HERE / "zero_all.lp").read_text()
FLIPS = (HERE / "zero_all_flips.lp").read_text()
NAMES = network.KIND_NAMES
AUDIT_SIZE = 4
NEAREST_SECONDS = 2.0
# The check waits this long for the checker's nearest network, so a loaded box
# never turns a slow call into a refusal.
AUDIT_NEAREST_SECONDS = 600.0
# The cut rules `ZeroAll` can switch off, each a `cegar.CutRule` of `make_hunt`.
SWITCHES = ("flips", "local")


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


class Clingo:
    """One clingo control over the plain rules; the `master` part (the
    answer conditions and the cut rules in the program) is optional."""

    def __init__(self, n, master_facts=None, nearest_seconds=None):
        self.n = n
        self.ctl = clingo.Control(["--warn=none"])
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
        """No network has exactly this nonzero set. Nothing to bar when a kind
        it holds cannot occur on the board. Returns whether a rule was added."""
        if pattern <= set(self.has):
            self.forbid([lit if p in pattern else -lit for p, lit in self.has.items()])
            return True
        return False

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


class ZeroAll:
    """`cegar.Engine` over a master and a checker `Engine`. `off` names the
    cut rules switched off (`flips` leaves the one-edge flip rules out of the
    master's program, `local` skips `Clingo.local_cut`); `extra` maps a name
    to a further cut `apply(master, net, other, n)`, which a test plants."""

    def __init__(
        self,
        n,
        conditions,
        off=frozenset(),
        nearest_seconds=NEAREST_SECONDS,
        extra=None,
    ):
        self.extra = extra or {}
        unknown = off - set(SWITCHES) - set(self.extra)
        if unknown:
            raise ValueError(f"no cut rule named {sorted(unknown)}")
        self.n = n
        self.asymmetric = conditions.asymmetric
        self.off = off
        self.local_cuts = 0
        facts = []
        if conditions.all_kinds:
            facts.append("all_kinds.")
        if conditions.no_lame:
            facts.append("no_lame.")
        if conditions.max_zeros is not None:
            facts.append(f"max_zeros({conditions.max_zeros}).")
        if "flips" not in off:
            facts.append(FLIPS)
        self.master = Clingo(n, facts)
        self.check = Clingo(n, nearest_seconds=nearest_seconds)

    def set_bound(self, k):
        for b in range(8 * self.n + 1):
            self.master.ctl.assign_external(
                clingo.Function("bound", [clingo.Number(b)]), b == k
            )

    def propose(self):
        while True:
            net = self.master.solve()
            if net is None or not (self.asymmetric and shape_symmetric(net, self.n)):
                return net
            self.master.bar_network(net)

    def counter(self, net):
        return self.check.second(net, nonzero(net, self.n))

    def cut(self, net, other):
        """Bar the pattern's images and, with a second network, the local cuts
        and each extra cut; returns how many rules that added to the master
        (an extra cut rule counts as one, whatever it adds)."""
        n = self.n
        added = sum(
            self.master.bar_pattern(image)
            for image in pattern_images(nonzero(net, n), n)
        )
        if other is None:
            return added
        if "local" not in self.off:
            for f in cell_maps(n):
                got = self.master.local_cut(map_net(f, net), map_net(f, other))
                if isinstance(got, int):
                    self.local_cuts += got
                    added += got
        for name, apply in self.extra.items():
            if name not in self.off:
                apply(self.master, net, other, n)
                added += 1
        return added

    def klass(self, net):
        return canon(net, self.n)


def make_hunt(conditions, extra_cuts=None):
    """The zero-given hunt for `cegar`: the two cut rules, `flips` and
    `local`, then each of `extra_cuts` (name -> `apply`), checked on a 4x4
    board against `brute.zero_given_classes`."""
    extra_cuts = extra_cuts or {}

    def oracle(size, expired):
        try:
            return brute.zero_given_classes(size, conditions, expired)
        except TimeoutError as error:
            raise cegar.AuditTimeout from error

    def build(size, off):
        engine = ZeroAll(size, conditions, off, AUDIT_NEAREST_SECONDS, extra_cuts)
        engine.set_bound(8 * size)
        return engine

    def show(klass):
        rows = network.drawing(frozenset(klass), AUDIT_SIZE, AUDIT_SIZE)
        return "\n" + "\n".join(rows)

    switch_code = {
        "flips": (FLIPS,),
        "local": (
            Clingo.local_cut,
            Clingo._placed,
            Clingo.has_outside,
            swap_keeps_connected,
            kind_map,
        ),
    }
    rules = (
        *(cegar.CutRule(name, switch_code[name]) for name in SWITCHES),
        *(cegar.CutRule(name, (apply,)) for name, apply in extra_cuts.items()),
    )
    return cegar.CutHunt(
        "zero_all",
        rules,
        build,
        cegar.Audit(AUDIT_SIZE, oracle, conditions.as_json()),
        shared_code=(
            PROGRAM,
            ZeroAll,
            Clingo,
            zero_pattern,
            network,
            brute.zero_given_classes,
            brute.networks,
            brute.no_dead_end,
        ),
        show=show,
    )


class Enough(Exception):
    """`--max-found` puzzles are listed."""


def search(log, budget, a, conditions, extra_cuts):
    """K from `--from` to `--to` on the real board, resuming from `log`."""
    n = a.n
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    engine = ZeroAll(n, conditions, nearest_seconds=a.nearest_seconds, extra=extra_cuts)
    proved = {r["k"] for r in log.lines if r.get("verdict") == "none"}
    found = [r for r in log.lines if r.get("verdict") == "found"]
    if any(r.get("verdict") == "done" for r in log.lines):
        print(f"{log.path}: this run is done")
        return
    for rec in found:
        engine.cut(network.from_drawing(rec["drawing"]), None)

    def say(**line):
        record = {
            **line,
            "found": len(found),
            "local": engine.local_cuts,
            "seconds": round(time.monotonic() - t0, 1),
        }
        log.append(record)
        print(record, flush=True)

    def on_found(net):
        zeros = sorted(
            f"{x}{i + 1}:{NAMES[kind]}=0" for x, i, kind in sorted(zeros_of(net, n))
        )
        rec = {
            "verdict": "found",
            "k": k,
            "givens": zeros,
            "zeros": len(zeros),
            "drawing": network.drawing(net, n, n),
        }
        found.append(rec)
        say(**rec)
        if len(found) >= a.max_found:
            raise Enough

    k = a.lo
    try:
        if len(found) >= a.max_found:
            raise Enough
        for k in range(a.lo, a.to + 1):
            if k in proved:
                continue
            engine.set_bound(k)
            status, _ = cegar.drive(
                engine, deadline=deadline, on_found=on_found, budget=budget
            )
            if status == "timeout":
                say(k=k, verdict="timeout")
                return
            say(k=k, verdict="none")
    except Enough:
        say(k=k, verdict="max-found")
        return
    say(verdict="done")


def main(argv, extra_cuts=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--out", required=True, help="the run's directory")
    ap.add_argument("--from", dest="lo", type=int, default=0)
    ap.add_argument("--to", type=int)
    ap.add_argument("--all-kinds", action="store_true")
    ap.add_argument("--asymmetric", action="store_true")
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    ap.add_argument("--max-found", type=int, default=1000)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--nearest-seconds", type=float, default=NEAREST_SECONDS)
    cegar.add_audit_args(ap)
    cegar.add_round_args(ap)
    a = ap.parse_args(argv)
    if a.to is None:
        a.to = 8 * a.n
    conditions = Conditions(a.all_kinds, a.asymmetric, a.no_lame, a.max_zeros)
    hunt = make_hunt(conditions, extra_cuts)
    config = {
        k: v
        for k, v in vars(a).items()
        if k
        not in ("out", "minutes", "audit_seconds", "nearest_seconds", "rounds_estimate")
    }
    return cegar.run(
        hunt,
        a.out,
        config,
        lambda log, budget: search(log, budget, a, conditions, extra_cuts),
        rounds_estimate=a.rounds_estimate,
        audit_seconds=a.audit_seconds,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
