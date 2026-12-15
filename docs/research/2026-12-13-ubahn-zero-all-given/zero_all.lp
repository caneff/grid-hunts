% Plain U-Bahn, every 0 given (2026-12-13). The network rules are
% `finders/ubahn/hybrid_clingo.lp`'s, word for word (its choice, network,
% kinds and connectivity sections); nothing of Choco-Banana. `zero_all.py`
% gives the board as `grid/2` and `edge/4` facts and `n/1`.

{ on(R,C,R2,C2) } :- edge(R,C,R2,C2).
adj(R,C,R2,C2) :- on(R,C,R2,C2).
adj(R2,C2,R,C) :- on(R,C,R2,C2).

:- not on(_,_,_,_).
arms(R,C,N) :- grid(R,C), N = #count { R2,C2 : adj(R,C,R2,C2) }.
:- arms(R,C,1).

straight(R,C) :- adj(R,C,R,C-1), adj(R,C,R,C+1).
straight(R,C) :- adj(R,C,R-1,C), adj(R,C,R+1,C).
kind(R,C,0) :- arms(R,C,2), not straight(R,C).
kind(R,C,1) :- arms(R,C,2), straight(R,C).
kind(R,C,2) :- arms(R,C,3).
kind(R,C,3) :- arms(R,C,4).
kind(R,C,4) :- arms(R,C,0).

track(R,C) :- grid(R,C), not arms(R,C,0).
after_track(R,C) :- track(R2,C2), grid(R,C), (R2,C2) < (R,C).
root(R,C) :- track(R,C), not after_track(R,C).
reached(R,C) :- root(R,C).
reached(R2,C2) :- reached(R,C), adj(R,C,R2,C2).
:- track(R,C), not reached(R,C).

% A line's number for piece kind K is not 0: the line holds a cell of kind K.
% The four piece numbers only; no blank strip.
has(r,R,K) :- kind(R,C,K), K < 4.
has(c,C,K) :- kind(R,C,K), K < 4.

#show on/4.
#show has/3.

% The second network M, nearest the first: `nedge` holds N's edges, M differs
% from N in at least one edge, and as few as can be. `zero_all.py` adds this
% part to the checker only.
#program check.
#external nedge(R,C,R2,C2) : edge(R,C,R2,C2).
diff(R,C,R2,C2) :- on(R,C,R2,C2), not nedge(R,C,R2,C2).
diff(R,C,R2,C2) :- nedge(R,C,R2,C2), not on(R,C,R2,C2).
:- not diff(_,_,_,_).
#minimize { 1,R,C,R2,C2 : diff(R,C,R2,C2) }.

% The first network N, under the answer conditions. `zero_all.py` adds this
% part to the master only.
#program master.
line(r,0..N-1) :- n(N).
line(c,0..N-1) :- n(N).
piece(0..3).
border(0).
border(N-1) :- n(N).
zero(X,I,K) :- line(X,I), piece(K), not has(X,I,K).

% At most B numbers are 0: every one is a given.
#external bound(B) : B = 0..64.
:- bound(B), #count { X,I,K : zero(X,I,K) } > B.

% Every piece kind somewhere in the answer.
:- all_kinds, piece(K), not kind(_,_,K).
% No border turn 0. A track cell on a border line has an arm along it, so
% every stretch there ends in a turn: border turn 0 means an empty line.
:- no_lame, line(X,I), border(I), not has(X,I,0).
% At most Z of a line's four numbers are 0.
:- max_zeros(Z), line(X,I), #count { K : zero(X,I,K) } > Z.
% Crosses on at most R rows (and at most C columns): every other row shows
% cross 0, so a line that needs a cross must place it in that band.
:- cross_rows(R), #count { I : has(r,I,3) } > R.
:- cross_cols(C), #count { I : has(c,I,3) } > C.
% A clash cascade of length L (Chris, the 13's column 5): a cell whose row
% and column zeros together cover all four kinds is blank from two clues; on
% a line with turn 0 and straight 0 (branches and crosses only), each of the
% next L cells along it whose crossing line has branch 0 can only be a cross,
% whose arm would reach the blank, so it is blank too.
open(R,C,K) :- grid(R,C), piece(K), not zero(r,R,K), not zero(c,C,K).
clash(R,C) :- grid(R,C), not open(R,C,K) : piece(K).
jline(X,I) :- line(X,I), zero(X,I,0), zero(X,I,1).
cascade_at(R,C) :- cascade(L), clash(R,C), jline(c,C), n(N), R+L < N,
    zero(r,R+D,2) : D = 1..L.
cascade_at(R,C) :- cascade(L), clash(R,C), jline(c,C), R-L >= 0,
    zero(r,R-D,2) : D = 1..L.
cascade_at(R,C) :- cascade(L), clash(R,C), jline(r,R), n(N), C+L < N,
    zero(c,C+D,2) : D = 1..L.
cascade_at(R,C) :- cascade(L), clash(R,C), jline(r,R), C-L >= 0,
    zero(c,C-D,2) : D = 1..L.
:- cascade(L), not cascade_at(_,_).
% Squeezed runs (Chris, the 13's columns 5 and 7): a cell whose row and
% column zeros rule out turn and branch is a straight, a cross or blank, so
% along either line it has both arms or neither. On the border it cannot
% have both, so it has none, and the squeezed cell next to it inward has none
% either, and so on. At least M lines (a line counted once from each end)
% hold a run of at least L squeezed cells from a border.
sq(R,C) :- grid(R,C), not open(R,C,0), not open(R,C,2).
srun(c,C,up) :- squeeze(L,_), line(c,C), n(N), sq(N-1-D,C) : D = 0..L-1.
srun(c,C,down) :- squeeze(L,_), line(c,C), sq(D,C) : D = 0..L-1.
srun(r,R,left) :- squeeze(L,_), line(r,R), n(N), sq(R,N-1-D) : D = 0..L-1.
srun(r,R,right) :- squeeze(L,_), line(r,R), sq(R,D) : D = 0..L-1.
:- squeeze(_,M), #count { X,I,S : srun(X,I,S) } < M.
% The bans (Chris, 2026-12-14: "different from that" cascade): no clash cell,
% and no run of L squeezed cells from a border.
:- no_clash, clash(_,_).
brun :- ban_run(L), line(c,C), n(N), sq(N-1-D,C) : D = 0..L-1.
brun :- ban_run(L), line(c,C), sq(D,C) : D = 0..L-1.
brun :- ban_run(L), line(r,R), n(N), sq(R,N-1-D) : D = 0..L-1.
brun :- ban_run(L), line(r,R), sq(R,D) : D = 0..L-1.
:- brun.

% One-edge flips. Turning edge E on or off changes the kinds of its two end
% cells only. Two flips always leave a network: adding an edge between two
% track cells (no dead end, nothing cut off), and removing an edge that is no
% bridge, when both ends keep two arms (a path without it still joins its
% ends; `rr(E,R,C)`: (R,C) is reached from E's first end without E). If such
% a flip leaves every line through E holding the same piece kinds, the
% flipped network has N's 0s and N is no puzzle. `ep(E,R,C,DR,DC)`: (R,C) is
% an end of E and (DR,DC) points along E.
dir(0,1). dir(1,0). dir(0,-1). dir(-1,0).
arm(R,C,DR,DC) :- adj(R,C,R+DR,C+DC), dir(DR,DC).
ep(e(R,C,R2,C2),R,C,R2-R,C2-C) :- edge(R,C,R2,C2).
ep(e(R,C,R2,C2),R2,C2,R-R2,C-C2) :- edge(R,C,R2,C2).
isep(E,R,C) :- ep(E,R,C,_,_).
add(e(R,C,R2,C2)) :- edge(R,C,R2,C2), not on(R,C,R2,C2).
rem(e(R,C,R2,C2)) :- on(R,C,R2,C2).
narm(E,R,C,DR,DC) :- ep(E,R,C,D1,D2), arm(R,C,DR,DC), (DR,DC) != (D1,D2).
narm(E,R,C,D1,D2) :- ep(E,R,C,D1,D2), add(E).
nn(E,R,C,N) :- isep(E,R,C), N = #count { DR,DC : narm(E,R,C,DR,DC) }.
nstraight(E,R,C) :- narm(E,R,C,DR,DC), narm(E,R,C,-DR,-DC).
nkind(E,R,C,0) :- nn(E,R,C,2), not nstraight(E,R,C).
nkind(E,R,C,1) :- nn(E,R,C,2), nstraight(E,R,C).
nkind(E,R,C,2) :- nn(E,R,C,3).
nkind(E,R,C,3) :- nn(E,R,C,4).
rr(e(R,C,R2,C2),R,C) :- on(R,C,R2,C2).
rr(E,R2,C2) :- rr(E,R,C), adj(R,C,R2,C2), E != e(R,C,R2,C2), E != e(R2,C2,R,C).
cyc(e(R,C,R2,C2)) :- rr(e(R,C,R2,C2),R2,C2).
badend(E) :- add(E), isep(E,R,C), not track(R,C).
badend(E) :- rem(E), isep(E,R,C), nn(E,R,C,N), N < 2.
badend(E) :- rem(E), not cyc(E).
flip(e(R,C,R2,C2)) :- edge(R,C,R2,C2), not badend(e(R,C,R2,C2)).
eline(E,r,R) :- isep(E,R,C).
eline(E,c,C) :- isep(E,R,C).
oncell(r,R,R,C) :- grid(R,C).
oncell(c,C,R,C) :- grid(R,C).
after(E,X,I,K) :- eline(E,X,I), oncell(X,I,R,C), not isep(E,R,C), kind(R,C,K), K < 4.
after(E,X,I,K) :- eline(E,X,I), oncell(X,I,R,C), nkind(E,R,C,K).
differs(E) :- eline(E,X,I), piece(K), has(X,I,K), not after(E,X,I,K).
differs(E) :- after(E,X,I,K), not has(X,I,K).
:- flips, flip(E), not differs(E).
