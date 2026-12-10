% The hybrid's rules as an ASP program (#220): U-Bahn with Choco-Banana laid
% over the grid cells and the number cells (spec #781). `hybrid_clingo.py`
% gives the board as facts; its docstring names them. The one choice is which
% edges are on; every other atom follows from the edges, so two answer sets
% are two networks.

{ on(R,C,R2,C2) } :- edge(R,C,R2,C2).
adj(R,C,R2,C2) :- on(R,C,R2,C2).
adj(R2,C2,R,C) :- on(R,C,R2,C2).

% The network (`network.py`): at least one edge, no dead end.
:- not on(_,_,_,_).
arms(R,C,N) :- grid(R,C), N = #count { R2,C2 : adj(R,C,R2,C2) }.
:- arms(R,C,1).

% Kinds, numbered as `network.KINDS`: turn 0, straight 1, branch 2, cross 3,
% blank 4.
straight(R,C) :- adj(R,C,R,C-1), adj(R,C,R,C+1).
straight(R,C) :- adj(R,C,R-1,C), adj(R,C,R+1,C).
kind(R,C,0) :- arms(R,C,2), not straight(R,C).
kind(R,C,1) :- arms(R,C,2), straight(R,C).
kind(R,C,2) :- arms(R,C,3).
kind(R,C,3) :- arms(R,C,4).
kind(R,C,4) :- arms(R,C,0).

% Connectivity, as reachability: every cell with an arm is reached from the
% first such cell in reading order.
track(R,C) :- grid(R,C), not arms(R,C,0).
after_track(R,C) :- track(R2,C2), grid(R,C), (R2,C2) < (R,C).
root(R,C) :- track(R,C), not after_track(R,C).
reached(R,C) :- root(R,C).
reached(R2,C2) :- reached(R,C), adj(R,C,R2,C2).
:- track(R,C), not reached(R,C).

% Values (`hybrid.values`): a grid cell's is its kind's, a number cell's the
% count of its kind over its row or column.
value(R,C,V) :- kind(R,C,K), kind_value(K,V).
value(R,C,V) :- counts(R,C,K), V = #count { R2,C2 : over(R,C,R2,C2), kind(R2,C2,K) }.
odd(R,C) :- value(R,C,V), V \ 2 = 1.
even(R,C) :- cell(R,C), not odd(R,C).
parity(R,C,1) :- odd(R,C).
parity(R,C,0) :- even(R,C).
neighbour(R,C,R+DR,C+DC) :- cell(R,C), cell(R+DR,C+DC), (DR,DC) = ((0,1);(1,0);(0,-1);(-1,0)).

% Chocolate: no 2x2 window holds exactly three even cells, a cell off the
% board counting as not even. Three even cells of a window are in one region,
% and a region is a rectangle exactly when no window holds three of its cells.
window(R-DR,C-DC) :- cell(R,C), DR = 0..1, DC = 0..1.
:- window(R,C), #count { DR,DC : even(R+DR,C+DC), DR = 0..1, DC = 0..1 } = 3.

% Banana: no odd region is a rectangle. `full(T,L,B,R)` is a rectangle of odd
% cells, top row T, left column L, bottom row B, right column R; `clear` is a
% run of cells none of them odd, a cell off the board counting as not odd.
column(T,T,C) :- odd(T,C).
column(T,B+1,C) :- column(T,B,C), odd(B+1,C).
full(T,L,B,L) :- column(T,B,L).
full(T,L,B,R+1) :- full(T,L,B,R), column(T,B,R+1).
near(R+DR,C+DC) :- cell(R,C), DR = -1..1, DC = -1..1.
not_odd(R,C) :- near(R,C), not odd(R,C).
across(R,L,L) :- not_odd(R,L).
across(R,L,C+1) :- across(R,L,C), not_odd(R,C+1).
down(T,T,C) :- not_odd(T,C).
down(T,B+1,C) :- down(T,B,C), not_odd(B+1,C).
:- full(T,L,B,R), across(T-1,L,R), across(B+1,L,R), down(T,B,L-1), down(T,B,R+1).

% Regions (`hybrid.regions`): `region(R,C,R2,C2)` is a cell of the region of
% (R,C), reached through neighbours that share its parity. It is grounded from
% the cells a condition asks about only: each circled cell, each odd cell under
% `min_bananas`, each number cell under `number_circles`.
region(R,C,R,C) :- circle(R,C).
region(R,C,R,C) :- odd(R,C), min_bananas(_).
region(R,C,R,C) :- counts(R,C,_), number_circles(_).
region(R,C,R3,C3) :- region(R,C,R2,C2), neighbour(R2,C2,R3,C3), parity(R2,C2,P), parity(R3,C3,P).

% Circles: a circled cell's value is the number of cells of its region.
:- circle(R,C), value(R,C,V), V != #count { R2,C2 : region(R,C,R2,C2) }.

% At least N banana regions (`hybrid.bananas`): a banana region is counted
% once, at its first cell in reading order.
later_banana(R,C) :- min_bananas(_), region(R,C,R2,C2), (R2,C2) < (R,C).
banana(R,C) :- odd(R,C), min_bananas(_), not later_banana(R,C).
:- min_bananas(N), #count { R,C : banana(R,C) } < N.

% At least N valid circles on number cells (`hybrid.number_cell_circles`): a
% number cell whose value is the number of cells of its region.
number_circle(R,C) :- counts(R,C,_), number_circles(_), value(R,C,V),
    V = #count { R2,C2 : region(R,C,R2,C2) }.
:- number_circles(N), #count { R,C : number_circle(R,C) } < N.

% The kind-count condition: exactly N cells of kind K among `exactly_cell`.
:- exactly(N,K), N != #count { R,C : exactly_cell(R,C), kind(R,C,K) }.

% Battenberg markings (spec #20): a marked window is a checkerboard window,
% its diagonal cells sharing a parity and its side-by-side cells differing.
% Under `battenberg_only`, the negative constraint, every checkerboard window
% wholly on the board carries a marking, the number strips included.
whole(R,C) :- cell(R,C), cell(R,C+1), cell(R+1,C), cell(R+1,C+1).
checker(R,C) :- whole(R,C), odd(R,C), odd(R+1,C+1), even(R,C+1), even(R+1,C).
checker(R,C) :- whole(R,C), even(R,C), even(R+1,C+1), odd(R,C+1), odd(R+1,C).
:- marked(R,C), not checker(R,C).
:- battenberg_only, checker(R,C), not marked(R,C).

#show on/4.
