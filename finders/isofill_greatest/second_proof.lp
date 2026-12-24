% The second proof of isofill_finder.py verify (#315): isofill + greatest lines.
% Shares no code with sat_model.py. second_proof.py writes the facts.
% Facts: n(N). cell(I,R,C), I = R*N+C. adj(I,J). line(K). on(K,I).
digit(0..N-1) :- n(N).
{ x(I,D) : digit(D) } = 1 :- cell(I,_,_).
:- digit(D), n(N), #count { I : x(I,D) } != N.

% Order encoding: ge(I,V), cell I holds at least V.
ge(I,V) :- x(I,V), V > 0.
ge(I,V-1) :- ge(I,V), V > 1.

% Connectivity: all of a digit is reached from its first cell.
seen(I+1,D) :- x(I,D), cell(I+1,_,_).
seen(I+1,D) :- seen(I,D), cell(I+1,_,_).
reach(I,D) :- x(I,D), not seen(I,D).
reach(J,D) :- reach(I,D), adj(I,J), x(J,D).
:- x(I,D), not reach(I,D).

% Greatest line.
{ great(K,I) : on(K,I) } = 1 :- line(K).
part(K,I,A,B) :- on(K,I), on(K,A), on(K,B), A < B, A != I, B != I.
val(0..N-1) :- n(N).
:- part(K,I,A,B), great(K,I), val(V), val(W), n(N), V+W+1 < N,
   ge(A,V) : V > 0; ge(B,W) : W > 0; not ge(I,V+W+1).
:- part(K,I,A,B), great(K,I), val(V), val(W), n(N), V+W+1 = N,
   ge(A,V) : V > 0; ge(B,W) : W > 0.

% Redundant: kept by every isofill grid, and the finder uses the same three
% ideas (sat_model.py). Without them hit-1800 timed out at 600 s; with them it
% takes about 30 s (timing note, 2026-12-24). test_second_proof.py counts that
% they keep all 2,808 grids at 4x4.
:- n(N), N > 1, x(I,D), not x(J,D) : adj(I,J).
:- cell(I,R,C), cell(J,R,C+1), cell(K,R+1,C), cell(L,R+1,C+1),
   x(I,D), x(L,D), x(J,E), x(K,E), D != E.
:- n(N), cell(I,R,C), cell(J,R2,C2), I < J, |R-R2|+|C-C2| >= N, x(I,D), x(J,D).

#show x/2.
