% Plain U-Bahn, every 0 given. The network rules are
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
