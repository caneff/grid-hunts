"""Pins `render.GridCanvas`: board size, cell shading, box lines and marks drawn at the pixels they belong to."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import GridCanvas


def test_a_4x4_board_at_cell_20_margin_10_is_100x100():

    canvas = GridCanvas(4, 4, cell=20, margin=10)
    assert canvas.image.size == (100, 100), (
        "a 4x4 board at cell=20, margin=10 is 100x100"
    )


def test_a_non_square_3_rows_5_cols_board_sizes_width_and_height():

    canvas_rect = GridCanvas(3, 5, cell=10, margin=4)
    assert canvas_rect.image.size == (5 * 10 + 2 * 4, 3 * 10 + 2 * 4), (
        "a non-square (3 rows, 5 cols) board sizes width and height independently"
    )


def test_an_undrawn_cell_is_white_by_default():

    canvas_default_bg = GridCanvas(2, 2, cell=10, margin=0)
    assert canvas_default_bg.image.getpixel((5, 5)) == (255, 255, 255), (
        "an undrawn cell is white by default"
    )


def test_a_shaded_cell_s_centre_pixel_is_that_colour():

    canvas_shaded = GridCanvas(3, 3, cell=30, margin=0, background="white")
    canvas_shaded.shade_cell(1, 1, (200, 0, 0))
    assert canvas_shaded.image.getpixel((45, 45)) == (200, 0, 0), (
        "a shaded cell's centre pixel is that colour"
    )
    assert canvas_shaded.image.getpixel((15, 15)) == (255, 255, 255), (
        "an untouched cell's centre pixel is still the background colour"
    )


def test_shade_cell_targets_row_col_not_col_row():

    canvas_row_col = GridCanvas(2, 4, cell=10, margin=5, background="white")
    canvas_row_col.shade_cell(1, 3, (0, 150, 0))
    assert canvas_row_col.image.getpixel((5 + 3 * 10 + 5, 5 + 1 * 10 + 5)) == (
        0,
        150,
        0,
    ), "shade_cell targets (row, col), not (col, row)"


def test_a_box_boundary_line_is_thick_enough_to_cover_a_pixel_a():

    canvas_lines = GridCanvas(4, 4, cell=20, margin=0, background="white")
    canvas_lines.box_lines(box_rows=2, box_cols=2, thin=1, thick=5, color="black")
    assert canvas_lines.image.getpixel((10, 2)) == (0, 0, 0), (
        "a box-boundary line is thick enough to cover a pixel a thin line would miss"
    )
    assert canvas_lines.image.getpixel((22, 10)) == (255, 255, 255), (
        "a non-boundary line is thin: a pixel just past it is background"
    )


def test_the_bottom_edge_is_thick_even_when_n_rows_box_rows_0():

    canvas_uneven = GridCanvas(5, 5, cell=20, margin=0, background="white")
    canvas_uneven.box_lines(box_rows=3, box_cols=3, thin=1, thick=5)
    assert canvas_uneven.image.getpixel((10, 98)) == (0, 0, 0), (
        "the bottom edge is thick even when n_rows % box_rows != 0"
    )
    assert canvas_uneven.image.getpixel((98, 10)) == (0, 0, 0), (
        "the right edge is thick even when n_cols % box_cols != 0"
    )


def test_box_lines_box_rows_0_raises_valueerror_not_a_bare():

    value_error_raised = False
    try:
        GridCanvas(4, 4, cell=10).box_lines(box_rows=0, box_cols=4)
    except ValueError:
        value_error_raised = True
    assert value_error_raised, (
        "box_lines(box_rows=0, ...) raises ValueError, not a bare ZeroDivisionError"
    )


def test_a_circle_s_ring_pixel_top_of_the_circle_is_the_given():

    canvas_circle = GridCanvas(2, 2, cell=40, margin=0, background="white")
    canvas_circle.circle(0, 0, color=(0, 0, 255), width=4, radius_frac=0.4)
    assert canvas_circle.image.getpixel((20, 4)) == (0, 0, 255), (
        "a circle's ring pixel (top of the circle) is the given colour"
    )
    assert canvas_circle.image.getpixel((20, 20)) == (255, 255, 255), (
        "a circle's own centre is untouched when it has no fill"
    )


def test_a_filled_circle_s_centre_pixel_is_the_fill_colour():

    canvas_circle_fill = GridCanvas(1, 1, cell=40, margin=0, background="white")
    canvas_circle_fill.circle(0, 0, color="black", fill=(255, 0, 0), radius_frac=0.4)
    assert canvas_circle_fill.image.getpixel((20, 20)) == (255, 0, 0), (
        "a filled circle's centre pixel is the fill colour"
    )


def test_drawing_a_digit_changes_at_least_one_pixel_in_its_cell():

    # Anti-aliasing makes an exact pixel match unreliable: check the cell changed.

    canvas_digit = GridCanvas(1, 1, cell=40, margin=0, background="white")
    canvas_digit.digit(0, 0, "5", color="black")
    cell_pixels = [
        canvas_digit.image.getpixel((x, y)) for x in range(40) for y in range(40)
    ]
    assert any(p != (255, 255, 255) for p in cell_pixels), (
        "drawing a digit changes at least one pixel in its cell"
    )


def test_path_draws_along_the_first_leg_cell_centre_to_cell():

    canvas_path = GridCanvas(3, 3, cell=20, margin=0, background="white")
    canvas_path.path([(0, 0), (0, 2), (2, 2)], color=(0, 128, 0), width=3)
    assert canvas_path.image.getpixel((20, 10)) == (0, 128, 0), (
        "path draws along the first leg, cell centre to cell centre"
    )
    assert canvas_path.image.getpixel((50, 30)) == (0, 128, 0), (
        "path turns at the middle cell's centre and draws the second leg"
    )
    assert canvas_path.image.getpixel((10, 30)) == (255, 255, 255), (
        "path leaves a cell it never crosses untouched"
    )
    assert canvas_path.image.getpixel((50, 58)) == (255, 255, 255), (
        "path stops at the last cell's centre"
    )
