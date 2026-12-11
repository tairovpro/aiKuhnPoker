"""Replay-calibrated opponent for benchmarks; not part of the submission.

The benchmark stages this file as ``agent.py`` with a ``MODEL = {...}`` line
appended (one JSON model per opponent, built offline by
``tools/phase4/replay_analysis.py`` from the official tournament replays).

The model is a table of observed action frequencies: for a decision context
(table size, position, street, preflop raise count or the bet faced, number of
opponents, hand-strength bucket) it stores how often the modelled player
folded, checked or called, or raised, and the raise sizes it chose (as a
fraction of the pot after calling). The agent looks up the most specific
context with enough observations and samples an action from it.

It sees only its own hole cards and public information. Hand strength is the
same function the offline analysis used: a percentile rank preflop and a
deterministic Monte Carlo equity against one random hand after the flop. The
evaluator below is a copy of the team's own ``cards.evaluate`` so that
analysis and benchmark compute identical features; no code from any other team
is used.
"""

from __future__ import annotations

import random

try:  # the arena is only needed when the clone actually plays
    from arena import Call, Check, Fold, RaiseTo
except ImportError:  # offline analysis imports the feature functions only
    Call = Check = Fold = RaiseTo = None

MODEL: dict = {}  # the benchmark appends a line that sets the model

RANKS = "23456789TJQKA"
VAL = {r: i + 2 for i, r in enumerate(RANKS)}
DECK = tuple(r + s for r in RANKS for s in "cdhs")
PRE_EDGES = (0.05, 0.15, 0.30, 0.50, 0.75)  # preflop percentile (0 = best)
POST_EDGES = (0.30, 0.50, 0.65, 0.80, 0.90)  # equity against one random hand
SIZE_EDGES = (0.35, 0.75)  # to_call / pot: small, medium, large
# Models built with --size-mode fraction (class field v2) store their own
# edges on the bet faced as a fraction of the pot before it, which separates
# 0.6-, 0.8- and 1.0-pot bets (v1 put all three in one band).
EQUITY_SAMPLES = 64
MIN_COUNT = 12


def _straight(mask):
    if mask & (1 << 14):
        mask |= 1 << 1
    for hi in range(14, 4, -1):
        if (mask >> (hi - 4)) & 31 == 31:
            return hi
    return 0


def evaluate(cards):
    """Bigger tuple = better hand (5 to 7 cards)."""
    vals = [VAL[c[0]] for c in cards]
    suits = [c[1] for c in cards]
    flush = None
    for s in "cdhs":
        if suits.count(s) >= 5:
            fv = sorted(
                (v for v, t in zip(vals, suits, strict=True) if t == s), reverse=True
            )
            mask = 0
            for v in fv:
                mask |= 1 << v
            sf = _straight(mask)
            if sf:
                return (8, sf)
            flush = (5, *fv[:5])
            break
    counts, mask = {}, 0
    for v in vals:
        counts[v] = counts.get(v, 0) + 1
        mask |= 1 << v
    groups = sorted(((n, v) for v, n in counts.items()), reverse=True)
    top_n, top_v = groups[0]
    if top_n == 4:
        return (7, top_v, max((v for v in vals if v != top_v), default=0))
    if top_n == 3 and len(groups) > 1 and groups[1][0] >= 2:
        return (6, top_v, groups[1][1])
    if flush:
        return flush
    st = _straight(mask)
    if st:
        return (4, st)
    singles = sorted((v for n, v in groups if n == 1), reverse=True)
    if top_n == 3:
        return (3, top_v, *singles[:2])
    if top_n == 2 and len(groups) > 1 and groups[1][0] == 2:
        p2 = groups[1][1]
        kick = max((v for v in vals if v not in (top_v, p2)), default=0)
        return (2, top_v, p2, kick)
    if top_n == 2:
        return (1, top_v, *singles[:3])
    return (0, *singles[:5])


_ORDER = """
    AA KK QQ JJ TT 99 88 AKs 77 AQs AJs AKo ATs AQo 66 AJo KQs ATo A9s KJs A8s KTs
    A7s KQo A9o KJo QJs 55 A8o A6s K9s A5s KTo QTs A7o A4s K8s A3s QJo Q9s K7s K9o
    A6o A5o JTs QTo A2s 44 A4o K6s Q8s K5s A3o K8o J9s K7o JTo Q9o A2o K4s K6o T9s
    J8s Q7s 33 Q8o K3s Q6s K2s J9o K5o T8s Q5s K4o J7s Q4s K3o Q7o T9o J8o Q6o Q2s
    Q3s K2o 22 98s T7s J6s Q5o T8o J5s J7o 97s J4s Q4o 98o T6s Q3o J3s J6o T7o 87s
    96s Q2o J2s T5s J5o J4o 86s T4s 97o T6o T3s 76s 95s 87o J3o T2s 85s 96o T5o J2o
    75s 93s T4o 86o 94s 65s 84s 95o T3o 76o 92s 54s 85o 74s T2o 83s 64s 94o 82s 75o
    73s 63s 65o 53s 93o 84o 43s 92o 74o 72s 54o 64o 83o 62s 52s 82o 42s 73o 63o 53o
    32s 43o 72o 62o 52o 42o 32o
"""


def _percentiles():
    out, seen = {}, 0
    for h in _ORDER.split():
        combos = 6 if len(h) == 2 else 4 if h[2] == "s" else 12
        out[h] = (seen + combos / 2) / 1326
        seen += combos
    return out


PERCENTILE = _percentiles()


def hand_class(cards):
    a, b = sorted(cards, key=lambda c: -VAL[c[0]])
    if a[0] == b[0]:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


def _bucket(value, edges):
    return sum(value >= e for e in edges)


def preflop_bucket(hole):
    """0 = bottom 25% of starting hands ... 5 = top 5%."""
    return 5 - _bucket(PERCENTILE[hand_class(hole)], PRE_EDGES)


def equity_vs_random(hole, board, samples=EQUITY_SAMPLES):
    """Deterministic Monte Carlo share of the pot against one random hand."""
    known = set(hole) | set(board)
    deck = [c for c in DECK if c not in known]
    rng = random.Random("".join(sorted(hole)) + "|" + "".join(sorted(board)))
    need = 5 - len(board)
    score = 0.0
    for _ in range(samples):
        draw = rng.sample(deck, 2 + need)
        full = list(board) + draw[2:]
        mine, theirs = evaluate(list(hole) + full), evaluate(draw[:2] + full)
        score += 1.0 if mine > theirs else 0.5 if mine == theirs else 0.0
    return score / samples


def postflop_bucket(hole, board):
    """0 = weakest ... 5 = strongest."""
    return _bucket(equity_vs_random(hole, board), POST_EDGES)


def position_class(seat, button, n):
    off = (seat - button) % n
    if n == 2:
        return "SB" if off == 0 else "BB"
    if off == 1:
        return "SB"
    if off == 2:
        return "BB"
    if off == 0 or off == n - 1:
        return "LP"
    return "EP"


def size_class(n):
    return "2" if n == 2 else "6" if n <= 6 else "9"


def keys(ctx):
    """Context keys from most to least specific (strings, JSON friendly)."""
    n = ctx["size"]
    ring = "hu" if n == "2" else "ring"
    if ctx["street"] == "preflop":
        k, pos, sb = ctx["k"], ctx["pos"], ctx["sb"]
        return [
            f"pre|{n}|{pos}|{k}|{sb}",
            f"pre|{ring}|{pos}|{k}|{sb}",
            f"pre|{ring}|{k}|{sb}",
            f"pre|*|{k}|{sb}",
            f"pre|*|{min(k, 1)}|{sb}",
        ]
    st, face, nopp, sb = ctx["street"], ctx["face"], ctx["nopp"], ctx["sb"]
    return [
        f"post|{n}|{st}|{face}|{nopp}|{sb}",
        f"post|{ring}|{st}|{face}|{nopp}|{sb}",
        f"post|{ring}|{st}|{face}|{sb}",
        f"post|{ring}|*|{face}|{sb}",
        f"post|*|*|{face}|{sb}",
        f"post|*|*|{min(face, 1)}|{sb}",
    ]


def facing_class(to_call, pot, mode="share", edges=SIZE_EDGES):
    """0 = nothing to call; 1.. = bands of the bet faced. ``share`` (v1): the
    amount to call over the pot including it; ``fraction`` (v2): the amount to
    call over the pot before it."""
    if to_call <= 0:
        return 0
    if mode == "fraction":
        return 1 + _bucket(to_call / max(pot - to_call, 1), edges)
    return 1 + _bucket(to_call / max(pot, 1), edges)


class CloneAgent:
    def __init__(self, model):
        self.model = model
        self.tables = model.get("tables", {})
        self.name = model.get("alias", "clone")

    def _context(self, o):
        n = len(o.players)
        ctx = {"size": size_class(n), "street": o.street}
        if o.street == "preflop":
            raises = sum(type(e.action).__name__ == "RaiseTo" for e in o.action_history)
            ctx.update(
                k=min(raises, 2),
                pos=position_class(o.seat, o.dealer_seat, n),
                sb=preflop_bucket(o.private_cards),
            )
        else:
            opp = sum(1 for p in o.players if p.seat != o.seat and not p.folded)
            ctx.update(
                face=facing_class(
                    o.amount_to_call,
                    o.pot,
                    self.model.get("size_mode", "share"),
                    tuple(self.model.get("size_edges", SIZE_EDGES)),
                ),
                nopp=min(opp, 2),
                sb=postflop_bucket(o.private_cards, o.board_cards),
            )
        return ctx

    def act(self, o, legal):
        ctx = self._context(o)
        cell = None
        for key in keys(ctx):
            cell = self.tables.get(key)
            if cell and cell["n"] >= MIN_COUNT:
                break
        rng = random.Random(f"{self.name}|{o.hand_id}|{o.seat}|{len(o.action_history)}")
        probs = cell["p"] if cell else [0.3, 0.6, 0.1]
        u, choice = rng.random(), 2
        if u < probs[0]:
            choice = 0
        elif u < probs[0] + probs[1]:
            choice = 1
        legal_types = {type(a).__name__: a for a in legal}
        if choice == 2 and "RaiseTo" in legal_types and o.min_raise_to is not None:
            fracs = (cell or {}).get("fr") or [0.66]
            frac = fracs[rng.randrange(len(fracs))]
            target = o.current_bet + frac * (o.pot + o.amount_to_call)
            amount = int(round(min(max(target, o.min_raise_to), o.max_raise_to)))
            return RaiseTo(amount)
        if choice == 0 and o.amount_to_call > 0 and "Fold" in legal_types:
            return legal_types["Fold"]
        for name in ("Check", "Call", "Fold"):
            if name in legal_types:
                return legal_types[name]
        return legal[0]

    def new_hand(self, observation=None):
        pass

    def hand_finished(self, result):
        pass


def create_agent():
    return CloneAgent(MODEL)
