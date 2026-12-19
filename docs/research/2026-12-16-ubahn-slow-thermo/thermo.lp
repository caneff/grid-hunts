% U-Bahn with slow thermometers on the outside numbers (2026-12-16). The
% network rules are `finders/ubahn/hybrid_clingo.lp`'s, by way of
% `docs/research/2026-12-13-ubahn-zero-all-given/zero_all.lp` (its choice,
% network, kinds and connectivity sections), word for word; the outside numbers
% are order-encoded here (#252). `thermo_solve.py`
% gives the board as `grid/2`, `edge/4`, `line/2` and `strip/1` facts, each
% thermometer step as `step(T, A, B)` and each given as `given(G, A, V)`, a
% number cell A being `cell(L, I, K)`: line r or c, its index, its kind.
% Each thermometer and given holds only while its external `use/1` is true
% (free, so the assumptions `thermo_solve.py` passes set it; a false default
% would make every assumption a conflict),
% so an unsatisfiable board yields a core of them.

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

% The outside numbers: `atleast(A,V)` holds when line I has V or more cells of
% kind K, and `n(A,N)` is the count read off it. Order-encoded (#252): a
% thermometer step is then one short constraint per value, which clingo
% propagates far better than comparing two exact counts.
atleast(cell(L,I,K),0) :- line(L,I), strip(K).
atleast(cell(r,R,K),V) :- line(r,R), strip(K), grid(_,C0), V = C0+1,
    #count { C : kind(R,C,K) } >= V.
atleast(cell(c,C,K),V) :- line(c,C), strip(K), grid(R0,_), V = R0+1,
    #count { R : kind(R,C,K) } >= V.
n(A,N) :- atleast(A,N), not atleast(A,N+1).

#defined step/3.
#defined given/3.
#defined switch/1.
#external use(X) : switch(X). [free]
:- step(T,A,B), use(t(T)), atleast(A,V), not atleast(B,V).
:- given(G,A,V), use(g(G)), n(A,N), N != V.

% The bridge's light-blue marks, held as truth as SudokuMaker holds pencil
% marks: number cell A takes one of its marked values, and a marked line is
% on. Each mark is its own assumption, so a clash names it.
#defined mark/3.
#defined mark_line/5.
:- mark(M,A,_), use(m(M)), n(A,N), not mark(M,A,N).
:- mark_line(L,R,C,R2,C2), use(l(L)), not on(R,C,R2,C2).

#show on/4.
#show n/2.
