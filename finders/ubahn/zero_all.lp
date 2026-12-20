% Plain U-Bahn, every 0 given, on the network core `network.lp` (#247), loaded
% ahead of this file. Nothing of Choco-Banana. `zero_all.py` gives the board as
% `grid/2` and `edge/4` facts and `n/1`.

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
#external bound(B) : n(N), B = 0..8*N.
:- bound(B), #count { X,I,K : zero(X,I,K) } > B.

% Every piece kind somewhere in the answer.
:- all_kinds, piece(K), not kind(_,_,K).
% No border turn 0. A track cell on a border line has an arm along it, so
% every stretch there ends in a turn: border turn 0 means an empty line.
:- no_lame, line(X,I), border(I), not has(X,I,0).
% At most Z of a line's four numbers are 0.
:- max_zeros(Z), line(X,I), #count { K : zero(X,I,K) } > Z.
