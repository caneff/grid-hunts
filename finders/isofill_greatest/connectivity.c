/* One digit's connectivity on an n x n board (n <= 11), for the propagator
 * in sat_model.py. Cells are bits of a 128-bit mask, cell (r, c) at bit
 * r * n + c. `open` holds the cells that may still take the digit, `sure`
 * the cells that hold it. From each sure cell the component grows through
 * open cells. Returns 0 (every sure cell in one component of n or more
 * cells), 1 (a component short of n cells: out[0] = its sure cell,
 * out[1..2] = the component, low and high words), or 2 (two components
 * hold sure cells: out[0] and out[3] = one sure cell of each, out[1..2] =
 * the first component). */
#include <stdint.h>

typedef unsigned __int128 u128;

static u128 mk(uint64_t lo, uint64_t hi) { return ((u128)hi << 64) | lo; }

static int ctz128(u128 v) {
    uint64_t lo = (uint64_t)v;
    return lo ? __builtin_ctzll(lo) : 64 + __builtin_ctzll((uint64_t)(v >> 64));
}

static int pop128(u128 v) {
    return __builtin_popcountll((uint64_t)v) +
           __builtin_popcountll((uint64_t)(v >> 64));
}

int refuse(int n, uint64_t open_lo, uint64_t open_hi, uint64_t sure_lo,
           uint64_t sure_hi, uint64_t *out) {
    int cells = n * n;
    u128 full = cells == 128 ? ~(u128)0 : (((u128)1 << cells) - 1);
    u128 left = 0, right = 0;
    for (int r = 0; r < n; r++) {
        left |= (u128)1 << (r * n);
        right |= (u128)1 << (r * n + n - 1);
    }
    u128 not_left = full & ~left, not_right = full & ~right;
    u128 open = mk(open_lo, open_hi), sure = mk(sure_lo, sure_hi);
    int first = -1;
    u128 first_comp = 0;
    while (sure) {
        u128 low = sure & (~sure + 1);
        u128 comp = low;
        for (;;) {
            u128 grown = comp | ((comp << 1) & not_left) |
                         ((comp >> 1) & not_right) | ((comp << n) & full) |
                         (comp >> n);
            grown &= open;
            if (grown == comp) break;
            comp = grown;
        }
        sure &= ~comp;
        int cell = ctz128(low);
        if (pop128(comp) < n) {
            out[0] = cell;
            out[1] = (uint64_t)comp;
            out[2] = (uint64_t)(comp >> 64);
            return 1;
        }
        if (first < 0) {
            first = cell;
            first_comp = comp;
        } else {
            out[0] = first;
            out[1] = (uint64_t)first_comp;
            out[2] = (uint64_t)(first_comp >> 64);
            out[3] = cell;
            return 2;
        }
    }
    return 0;
}
