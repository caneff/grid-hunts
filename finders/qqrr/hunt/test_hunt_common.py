"""The shared hunt helpers (#605): the q34 criterion is one definition, a HIT block parses by
its markers rather than by line offsets, and chan_sweep is driven by a call, not by sys.argv.
Seams: hunt_common's public functions and chan_sweep.configure.

    uv run pytest finders/qqrr/hunt/test_hunt_common.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt_common as hc

# q34_accept: a QQRR-35 cell qualifies unless a QR-1 window sits in its zone.
n = 9

# parse_hits: the grid is found by its marker, however many tie lines precede it.
TIE_A = "  tie r3c2 1|2 = r3c5 3|4, number 1234567, QQRR 12"
TIE_B = "  tie r4c2 5|6 = r4c5 7|8, number 7654321, QQRR 34"
QQRR = "  QQRR cage 33 corner 5 QR r6c6 10 bounded cell 7"
G1 = "111111111/222222222/333333333/444444444/555555555/666666666/777777777/888888888/999999999"
G2 = "999999999/888888888/777777777/666666666/555555555/444444444/333333333/222222222/111111111"
# a log cut after a HIT line, or after HIT and one tie, parses to the complete blocks before it
done = "HIT 1 1s\n" + TIE_A + "\n" + QQRR + "\n  grid " + G1 + "\n"
# a malformed marker line makes its block incomplete, rather than crashing or reading as whole
BAD_TIES = [
    TIE_A + " trailing",
    "  tie r3c2 1|2 = r3c5",
    "  tie r3c2 1|2 = r3c5 3|4, number x, QQRR 12",
]
# logged_grids reads every grid line of a log file
import tempfile

# tie_line and grid_line are what parse_hits reads back.
# Not symmetric about the diagonal, so a grid line that swapped rows and
# columns would differ from the literal.
grid = [[(r * 3 + c) % 9 + 1 for c in range(9)] for r in range(9)]
import checker
import model
from ortools.sat.python import cp_model


def solved_with(hunt, tables=False):
    cage, target, seed = hc.HUNTS[hunt]
    pin = checker.CORNERS["br"]
    q = model.build(9, ranked_cells=[cage, pin])
    hc.post_rule(q, (5, 5), cage, target, pin)
    t, u = hc.digit_channel(q, 5, 5, tables=tables)
    for r, row in enumerate(hc.grid_rows(seed)):
        for c, d in enumerate(row):
            q.m.Add(q.x[r][c] == d)
    s = cp_model.CpSolver()
    s.parameters.num_workers = 1
    res = s.Solve(q.m)
    ok = res in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    return ok, (s.Value(t), s.Value(u)) if ok else None


# The band table only speeds the search (rank 10 alone forces tens 1), so no solve shows it is
# posted: read the model. `tables` adds one table over (top-left digit, tens), and for each
# digit the tens it allows are those of its leading-digit band.
def band_tables(tables):
    q = model.build(9)
    t, _u = hc.digit_channel(q, 5, 5, tables=tables)
    found = [
        c.table
        for c in q.m.Proto().constraints
        if c.has_table() and [t.Index()] in [list(e.vars) for e in c.table.exprs]
    ]
    return q, t, found


# chan_sweep is driven by a call: importing it runs nothing and reads no sys.argv.
import chan_sweep


def test_q34_zone_the_windows_sharing_a_cell_with_one_of_r_c_s():
    # q34_zone: the windows sharing a cell with one of (r, c)'s four windows, by hand.
    assert hc.q34_zone(9, 4, 4) == [
        (wr, wc) for wr in range(2, 6) for wc in range(2, 6)
    ]


def test_q34_zone_in_the_corner():
    assert hc.q34_zone(9, 1, 1) == [(wr, wc) for wr in range(3) for wc in range(3)]


def test_q34_accept_takes_the_counted_cells():
    ranks = [[5] * (n - 1) for _ in range(n - 1)]
    cr = [[100] * n for _ in range(n)]
    cr[3][3] = 35
    cr[6][6] = 34
    cr[2][2] = 40  # outside 34..36
    assert hc.q34_accept(ranks, cr) == [(3, 3), (6, 6)]
    ranks[1][1] = (
        1  # inside the zone of (3, 3) (windows rows 1..4, cols 1..4), not of (6, 6)
    )
    assert hc.q34_accept(ranks, cr) == [(6, 6)]
    ranks[6][6] = 1
    assert hc.q34_accept(ranks, cr) == []


def test_edge_cells_are_never_candidates():
    # edge cells are never candidates
    cr2 = [[100] * n for _ in range(n)]
    cr2[0][3] = 35
    cr2[8][8] = 35
    assert hc.q34_accept([[5] * 8 for _ in range(8)], cr2) == []


def test_parse_hits_reads_a_log():
    text = "\n".join(
        [
            "big: hunt=r5c1 ...",
            "  q34: r4c4=35",
            "HIT 1 3.0s",
            TIE_A,
            QQRR,
            "  grid " + G1,
            "HIT 2 9.0s",
            TIE_A,
            TIE_B,
            QQRR,
            "  grid " + G2,
            "timeout: hunt=r5c1 ...",
        ]
    )
    hits = hc.parse_hits(text)
    assert [h["grid"] for h in hits] == [G1, G2]
    assert [len(h["ties"]) for h in hits] == [1, 2]
    tie = hits[1]["ties"][1]
    assert (tie.a, tie.b, tie.number, tie.qqrr) == ("r4c2", "r4c5", "7654321", "34")


def test_parse_hits_of_no_hits_is_empty():
    assert hc.parse_hits("no hits here\n") == []


def test_parse_hits_drops_a_hit_with_no_grid():
    assert [h["grid"] for h in hc.parse_hits(done + "HIT 2 2s\n")] == [G1]


def test_parse_hits_drops_a_hit_cut_off_before_its_grid():
    assert [h["grid"] for h in hc.parse_hits(done + "HIT 2 2s\n" + TIE_B + "\n")] == [
        G1
    ]


def test_parse_hits_drops_a_lone_header():
    assert hc.parse_hits("HIT 1 1s\n") == []


def test_parse_hits_drops_bad_tie_lines():
    for bad in BAD_TIES:
        block = "HIT 2 2s\n" + bad + "\n  grid " + G2 + "\n"
        assert [h["grid"] for h in hc.parse_hits(done + block)] == [G1], bad
        # beside a good tie, so the block drops for the bad line and not for having no tie
        block = "HIT 2 2s\n" + TIE_B + "\n" + bad + "\n  grid " + G2 + "\n"
        assert [h["grid"] for h in hc.parse_hits(done + block)] == [G1], bad


def test_parse_hits_drops_bad_grid_lines():
    BAD_GRIDS = [G2[:-1], G2 + "/123456789", G2.replace("9", "x", 1), G2 + " extra"]
    for bad in BAD_GRIDS:
        block = "HIT 2 2s\n" + TIE_B + "\n  grid " + bad + "\n"
        assert [h["grid"] for h in hc.parse_hits(done + block)] == [G1], bad
        # followed by a good grid line, so the block drops for the bad line and not for a missing grid
        block += "  grid " + G2 + "\n"
        assert [h["grid"] for h in hc.parse_hits(done + block)] == [G1], bad


def test_logged_grids_reads_every_log():
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "big-x.log"
        log.write_text(
            "HIT 1 1s\n" + TIE_A + "\n  grid " + G1 + "\nHIT 2 2s\n  grid " + G2 + "\n"
        )
        assert hc.logged_grids(log) == [G1, G2]
        # a malformed grid line is skipped, not returned as a grid
        log.write_text(
            "  grid " + G1[:-1] + "\n  grid " + G1 + " extra\n  grid " + G2 + "\n"
        )
        assert hc.logged_grids(log) == [G2]


def test_grid_line():
    assert hc.grid_line(grid) == (
        "  grid 123456789/456789123/789123456/123456789/456789123"
        "/789123456/123456789/456789123/789123456"
    )


def test_tie_line_reads_back():
    line = hc.tie_line((2, 1), (2, 4), 1234567, [1, 2], [3, 4], 12)
    assert line == "  tie r3c2 1|2 = r3c5 3|4, number 1234567, QQRR 12", line
    assert hc.parse_hits("HIT 1 1s\n" + line + "\n" + hc.grid_line(grid))[0][
        "ties"
    ] == [("r3c2", "r3c5", "1234567", "12")]


def test_qqrr_line_is_the_cage_line_every_finder_prints_the_qr():
    # qqrr_line is the cage line every finder prints, the QR window named by its own cell.
    assert hc.qqrr_line(33, 5, (5, 5), 10, 7) == QQRR


def test_qqrr_line_names_the_window_given():
    assert hc.qqrr_line(33, 5, (4, 4), 10, 7) == QQRR.replace("r6c6", "r5c5")


def test_grid_rows_reads_what_grid_text_wrote():
    # grid_rows reads what grid_text wrote.
    assert hc.grid_rows(hc.grid_text(grid)) == grid


def test_grid_rows_reads_the_logged_grids():
    assert hc.grid_rows(G1)[0] == [1] * 9 and hc.grid_rows(G2)[8] == [1] * 9


def test_the_rule_s_four_numbers_and_the_posted_rule_a_grid():
    # The rule's four numbers, and the posted rule: a grid fixed cell by cell is feasible exactly
    # when it meets the rule. r1c5's seed meets all of it at (QR 10 at r6c6, corner br) but the tie;
    # r5c1's seed breaks only the bound (r4c1 = 8).
    assert (hc.WINDOW_RANK, hc.CAGE_QQRR, hc.CORNER_RANK, hc.BOUND_MAX) == (
        10,
        33,
        5,
        7,
    )


def test_the_r1c5_seed_meets_the_rule():
    assert solved_with("r1c5")[0]


def test_the_r5c1_seed_does_not_meet_that_rule():
    assert not solved_with("r5c1")[0]


def test_digit_channel_rank_10_reads_as_tens_1_units_0_with_the():
    # digit_channel: rank 10 reads as tens 1, units 0, with the band table too.
    assert solved_with("r1c5", tables=True) == (True, (1, 0))


def test_no_band_tables_when_off():
    assert band_tables(False)[2] == []


def test_band_tables_index_the_model_variables():
    q, t, found = band_tables(True)
    assert len(found) == 1 and [list(e.vars) for e in found[0].exprs] == [
        [q.x[5][5].Index()],
        [t.Index()],
    ]
    values = list(found[0].values)
    pairs = list(zip(values[::2], values[1::2], strict=True))
    for d in range(1, 10):
        lo, hi = model.leading_digit_band(9, d)
        assert sorted(tt for dd, tt in pairs if dd == d) == list(
            range(lo // 10, hi // 10 + 1)
        ), d


def test_hunts_is_not_empty():
    # HUNTS: one table, the seed a 9x9 grid of digits.
    assert hc.HUNTS


def test_every_hunt_seed_is_a_9x9_grid():
    for _cage, _target, seed in hc.HUNTS.values():
        assert len(seed.split("/")) == 9 and all(len(r) == 9 for r in seed.split("/"))


def test_configure_reads_workers():
    chan_sweep.configure(["tr", "1", "5", "/dev/null", "r1c5", "2", "lin2", "ten=r5c5"])
    assert chan_sweep.workers == 2


def test_configure_reads_the_flags():
    assert {"lin2"} == chan_sweep.FLAGS


def test_configure_reads_ten():
    assert chan_sweep.TEN == (4, 4)


def test_configure_picks_the_r1c5_cage():
    assert hc.HUNTS["r1c5"][0] == chan_sweep.CAGE


def test_a_second_configure_resets_workers():
    chan_sweep.configure(["tl", "1", "5", "/dev/null", "r5c1"])
    assert chan_sweep.workers == 1


def test_a_second_configure_resets_the_flags():
    assert set() == chan_sweep.FLAGS


def test_a_second_configure_resets_ten():
    assert chan_sweep.TEN == (5, 5)  # not carried over from the previous call


def test_configure_picks_the_r5c1_cage():
    assert hc.HUNTS["r5c1"][0] == chan_sweep.CAGE
