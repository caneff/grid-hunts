% The one-edge flip rules, a cut rule of the zero-given loop that `zero_all.py`
% grounds into the master's program unless the rule is switched off.
% Turning edge E on or off changes the kinds of its two end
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
:- flip(E), not differs(E).
