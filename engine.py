"""Checkers engine (clear version, to be golfed): alpha-beta + fixed node
budget, transposition table, capture-first ordering, forced captures with
full multi-jump chains. Talks to the env at MAKEFUN_ENV_URL only.
Board: 32 dark squares, index i: rank = i//4, file = (i%4)*2 + rank%2.
Pieces: 0 empty, 1 black man, 2 black king, 3 white man, 4 white king.
"""
import http.client
import json
import os
import sys
import urllib.parse

ENV_URL = os.environ.get("MAKEFUN_ENV_URL") or sys.exit("MAKEFUN_ENV_URL is not set")
FILES = "abcdefgh"
NAMES = [FILES[(i % 4) * 2 + (i // 4) % 2] + str(i // 4 + 1) for i in range(32)]
IDX = {n: i for i, n in enumerate(NAMES)}

# Neighbor tables: STEP[i] = ((dest, dr), ...); JUMP[i] = ((mid, land, dr), ...)
STEP, JUMP = [], []
for _i in range(32):
    _r, _f = _i // 4, (_i % 4) * 2 + (_i // 4) % 2
    _st, _ju = [], []
    for _dr, _df in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        _r1, _f1 = _r + _dr, _f + _df
        if 0 <= _r1 < 8 and 0 <= _f1 < 8:
            _m = _r1 * 4 + (_f1 // 2 if _r1 % 2 == 0 else (_f1 - 1) // 2)
            _st.append((_m, _dr))
            _r2, _f2 = _r + 2 * _dr, _f + 2 * _df
            if 0 <= _r2 < 8 and 0 <= _f2 < 8:
                _l = _r2 * 4 + (_f2 // 2 if _r2 % 2 == 0 else (_f2 - 1) // 2)
                _ju.append((_m, _l, _dr))
    STEP.append(tuple(_st))
    JUMP.append(tuple(_ju))

# Mid square of a jump from a to b (both indices), -1 if not a jump.
MID = [[-1] * 32 for _ in range(32)]
for _a in range(32):
    for _m, _l, _ in JUMP[_a]:
        MID[_a][_l] = _m

# Evaluation tables: advancement bonus per square for a black man.
ADV = [0] * 32
for _i in range(32):
    _r = _i // 4
    ADV[_i] = 2 * _r
GUARD = [0] * 32  # back-rank guard bonus
for _i in range(4):
    GUARD[_i] = 4
    GUARD[31 - _i] = 10
CENTRE = [0] * 32
for _i in range(32):
    _r, _f = _i // 4, (_i % 4) * 2 + (_i // 4) % 2
    if 2 <= _r <= 5 and 2 <= _f <= 5:
        CENTRE[_i] = 2

MATE = 100000
BUDGET = 20000  # nodes per move (fixed: deterministic, no clock)
MAXD = 40
nodes = 0
TT = {}
PATH = set()  # positions on the current search path (repetition = draw)
KILL = [None] * 128  # killer move per ply
EXACT, LOWER, UPPER = 0, 1, 2


def parse(position):
    """'bbbb... b 0' -> (board list, side 1 black / 3 white)."""
    txt, side, _ = position.split()
    b = [0] * 32
    for i, ch in enumerate(txt):
        b[i] = {"b": 1, "B": 2, "w": 3, "W": 4}.get(ch, 0)
    return b, 1 if side == "b" else 3


def _caps(b, i, p, path, out):
    """Extend capture chains from square i (piece p); append maximal chains."""
    king = p in (2, 4)
    fwd = 1 if p == 1 else -1
    extended = False
    for m, l, dr in JUMP[i]:
        if not king and dr != fwd:
            continue
        q = b[m]
        if q and (q > 2) != (p > 2) and b[l] == 0:
            b[m] = 0
            b[i] = 0
            b[l] = p
            extended = True
            if (p == 1 and l >= 28) or (p == 3 and l < 4):
                out.append(path + (l,))  # crowned: move ends
            else:
                _caps(b, l, p, path + (l,), out)
            b[m] = q
            b[i] = p
            b[l] = 0
    if not extended and len(path) > 1:
        out.append(path)


def gen(b, side):
    """All legal moves (tuples of square indices); captures only if any."""
    caps, quiet = [], []
    mine = (1, 2) if side == 1 else (3, 4)
    for i, p in enumerate(b):
        if p not in mine:
            continue
        king = p in (2, 4)
        fwd = 1 if p == 1 else -1
        _caps(b, i, p, (i,), caps)
        for d, dr in STEP[i]:
            if (king or dr == fwd) and b[d] == 0:
                quiet.append((i, d))
    return caps if caps else quiet


def apply_move(b, mv):
    """Play move mv on board b; return list of (square, old) to undo."""
    undo = []
    p = b[mv[0]]
    for a, c in zip(mv, mv[1:]):
        m = MID[a][c]
        if m >= 0:
            undo.append((m, b[m]))
            b[m] = 0
    undo.append((mv[0], p))
    undo.append((mv[-1], b[mv[-1]]))
    b[mv[0]] = 0
    np = p
    if p == 1 and mv[-1] >= 28:
        np = 2
    elif p == 3 and mv[-1] < 4:
        np = 4
    b[mv[-1]] = np
    return undo


def undo_move(b, undo):
    for sq, old in reversed(undo):
        b[sq] = old


def _ev0(b, side):
    """Score from `side`'s perspective: house-style (king 130, small PST)."""
    s = 0
    n = 0
    for i, p in enumerate(b):
        if p == 1:
            s += 100 + ADV[i] + GUARD[i]
            n += 1
        elif p == 2:
            s += 130 + CENTRE[i]
            n += 1
        elif p == 3:
            s -= 100 + ADV[31 - i] + GUARD[i]
            n += 1
        elif p == 4:
            s -= 130 + CENTRE[i]
            n += 1
    if s:
        lead = 1 if s > 0 else -1
        s += lead * (24 - n) * 2
    return s if side == 1 else -s



# ---- NNUE eval (128->4->1, dequantized to float at import) ----
# Feature: type*32+sq, type 0=my man 1=my king 2=opp man 3=opp king;
# sq = i if side==1 else 31-i (180 deg rotation for White).
_W1 = [(c - 128) * 0.010240402747326948 for c in b'vyZ\x94xr[\x8f\x8epP\x9b\x82uR\x99zx\x86\x96~rh\x92\x8blg\x92\x81yX\x97wxu\x91z~{\x97wwQ\x8f{tv\x8c~|d\x9awxW\x93y~j\x97|rz\x8dzv]\x91}\x82j\xa0\x86w[\x99\x80{g\x98yxH\x99\x88|G\xa5{\x81T\xa2ypr\x8d{zp\x99zvA\x9awu=\x97qul\x91|\x89\x7f\x84\x85\x7f\x83\x85\x82{\x81\x86}\x7f~\x89\x8bY\x9c\xffer{\xa1]t\x9a\xa9ymc\xaa\x8als\x95\x8ey{\xac\x88\\V\x99\x81lS\x9a~v\x8f\xaajud\x9e\x87o\\\xa8\xa0bT\xb2:w\x81\xa5`\x84D\xae\x8bmP\xa2\xcazT\xdc\x88p\x81\xa4h{4\xa0q~>\xa5p~W\xa3ky)\x9eqsB\x97m|c\xa4o\x83O\xacreN\x87rw0\x9bl}L\xa3`y[\x98spS\x93qvG\x9bpzc\x9f]x\\\x98|yx\x83z~}\x80w\x81\x83\x80~\x80\x82rx\x9ew{|\x99\x83s+\xa3\x90y|\x98ru\x89\x97tzz\x97}up\x99\x90tt\x9b\x8fw\x80\x93{w\x8e\x94\x86\x80\x8b\x88smx\x9f~}\x85\x92\x86x\x88\x98\x9a\x81\x81\x95\x81x\x87\x9am\x80z\x95\x88v\x8c\x8e\x80w\x81\x95\x81z\x8e\x8aut\x85\x87\x8bm\x89\x87\xa8p\x84\x90|t\x85\x8e\x8as\x86\x8c\x86m\x83\x8e\x8dn\x82\x8exn\x83\x91\x84r\xa3\x8a\x89t\x8e\x94rp\x87\x90yhz\x9b\x87ry\x9d~p\x88\x94_k\x85\x99ln\x84\x9eKu\x94\x96\x9cr\x83\x99\xa3n\x85\x91\x83e\x8d\x91vf\x89\xa2\x89|\x8c\x8b\x90a\x8c\x88\x92\\\x8d\x8fSi\x8b\x85|W\x8b\x99\x9ap\x91\x90\x96ec\x94\xa7g}\x9b\xadm\xa5\x9e\x8e\x83\x84\x9d\xa0qz\x8c\xa5g\xa4\x93m\x82\xad\x97\xa3}\xb4\x8d\xa2\x94\x8b\x8e\x90m\xa7\x97\xb8\x89l\x85\xcf\x7f\x9b\x92y\x9b\x88\x84\xd7\x9c']
_W2 = [(c - 128) * 0.007232908658155306 for c in b'bN\x01\xab']
_B1 = [(c - 128) * 0.010240402747326948 for c in b'\x98\x9d\x90\x94']
_B2 = 0.1099547545874905
_H = 4
def _nnue(b, side):
    h = _B1[:]
    for i, p in enumerate(b):
        if not p:
            continue
        sq = i if side == 1 else 31 - i
        if side == 1:
            t = 0 if p == 1 else (1 if p == 2 else (2 if p == 3 else 3))
        else:
            t = 0 if p == 3 else (1 if p == 4 else (2 if p == 1 else 3))
        base = (t * 32 + sq) * _H
        for j in range(_H):
            h[j] += _W1[base + j]
    s = _B2
    for j in range(_H):
        hj = h[j]
        if hj < 0:
            hj = 0
        elif hj > 127:
            hj = 127
        s += hj * _W2[j]
    return s * 1200.0

def evaluate(b, side):
    return _ev0(b, side) + 0.5 * _nnue(b, side)

def order(moves, b, tt_move, ply):
    """TT move, captures by MVV-LVA (SEE-lite), killer, crowning first."""

    def key(mv):
        cap = 0
        for a, c in zip(mv, mv[1:]):
            m = MID[a][c]
            if m >= 0:
                q = b[m]
                cap += 130 if q in (2, 4) else 100
        p = b[mv[0]]
        crown = (p == 1 and mv[-1] >= 28) or (p == 3 and mv[-1] < 4)
        see = cap - (130 if p in (2, 4) else 100) // 8 if cap else 0
        return (0 if mv == tt_move else 1, -see,
                0 if mv == KILL[ply] else 1, 0 if crown else 1)

    return sorted(moves, key=key)


class Abort(Exception):
    pass


def qsearch(b, side, alpha, beta, ply):
    """Capture-only quiescence."""
    global nodes
    nodes += 1
    if nodes > BUDGET:
        raise Abort
    stand = evaluate(b, side)
    if stand >= beta:
        return beta
    if stand > alpha:
        alpha = stand
    moves = gen(b, side)
    if not moves:
        return -MATE + ply
    if abs(moves[0][1] // 4 - moves[0][0] // 4) != 2:
        return alpha  # no captures: stand pat
    foe = 3 if side == 1 else 1
    for mv in order(moves, b, None, ply):
        undo = apply_move(b, mv)
        sc = -qsearch(b, foe, -beta, -alpha, ply + 1)
        undo_move(b, undo)
        if sc >= beta:
            return beta
        if sc > alpha:
            alpha = sc
    return alpha


def search(b, side, depth, alpha, beta, ply):
    global nodes
    nodes += 1
    if nodes > BUDGET:
        raise Abort
    if depth <= 0:
        return qsearch(b, side, alpha, beta, ply)
    alpha0 = alpha
    key = (bytes(b), side)
    if key in PATH:  # repetition on this path: the 40-ply rule draws it
        return 0
    ent = TT.get(key)
    tt_move = None
    if ent and ent[0] >= depth:
        tt_move = ent[2]
        if ent[3] == EXACT:
            return ent[1]
        if ent[3] == LOWER and ent[1] > alpha:
            alpha = ent[1]
        if ent[3] == UPPER and ent[1] < beta:
            beta = ent[1]
        if alpha >= beta:
            return ent[1]
    moves = gen(b, side)
    if not moves:
        return -MATE + ply
    foe = 3 if side == 1 else 1
    best = -MATE
    PATH.add(key)
    try:
        for mv in order(moves, b, tt_move, ply):
            undo = apply_move(b, mv)
            sc = -search(b, foe, depth - 1, -beta, -alpha, ply + 1)
            undo_move(b, undo)
            if sc > best:
                best = sc
                tt_move = mv
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                if len(mv) == 2 and abs(mv[1] // 4 - mv[0] // 4) != 2:
                    KILL[ply] = mv
                break
    finally:
        PATH.discard(key)
    if best <= alpha0:
        flag = UPPER
    elif best >= beta:
        flag = LOWER
    else:
        flag = EXACT
    # replace only if deeper, or old is not exact and new is; never wipe TT
    old = TT.get(key)
    if old is None or depth >= old[0] or (old[3] != EXACT and flag == EXACT):
        if old is not None or len(TT) < 400000:
            TT[key] = (depth, best, tt_move, flag)
    return best


def root(depth, lo, hi, b, side, foe, legal, first):
    """Root moves under window (lo, hi); returns (best move, its score)."""
    alpha = lo
    cur = None
    for mv in order(legal, b, first, 0):
        undo = apply_move(b, mv)
        sc = -search(b, foe, depth - 1, -hi, -alpha, 1)
        undo_move(b, undo)
        if sc > alpha:
            alpha = sc
            cur = mv
    return cur, alpha


def best_move(b, side, legal):
    """Iterative deepening + aspiration window; returns a move tuple."""
    global nodes
    if len(legal) == 1:
        return legal[0]
    foe = 3 if side == 1 else 1
    best = legal[0]
    nodes = 0  # one cumulative budget per move, across all depths
    prev = 0
    for depth in range(1, MAXD + 1):
        try:
            lo, hi = prev - 40, prev + 40
            cur, sc = root(depth, lo, hi, b, side, foe, legal, best)
            if sc <= lo or sc >= hi:  # aspiration failed: re-search full
                cur, sc = root(depth, -MATE, MATE, b, side, foe, legal, best)
            if cur is not None:
                best = cur
                prev = sc
        except Abort:
            break
    return best


def main():
    u = urllib.parse.urlparse(ENV_URL)
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=15)
    cache = {}

    def post(path, body):
        conn.request("POST", path, json.dumps(body),
                     {"Content-Type": "application/json"})
        r = conn.getresponse()
        data = r.read()
        if r.status >= 400:
            raise RuntimeError(f"{path}: HTTP {r.status} {data!r}")
        return json.loads(data)

    while True:
        g = post("/game", {})
        if g["status"] == "done":
            break
        while g["status"] == "your_move":
            b, side = parse(g["position"])
            legal = [tuple(IDX[m[i:i + 2]] for i in range(0, len(m), 2))
                     for m in g["legal_moves"]]
            mv = best_move(b, side, legal)
            mvstr = "".join(NAMES[s] for s in mv)
            g = post("/move", {"game": g["game"], "move": mvstr})
        print(f"game {g['game']}: {g['outcome']} by {g['reason']}",
              file=sys.stderr)
    print(f"done: {g.get('wins')} won, {g.get('draws')} drawn, "
          f"{g.get('losses')} lost", file=sys.stderr)
    print(f"TT entries: {len(TT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
