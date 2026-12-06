"""Compact model-based Hold'em agent: positional range charts (6- and 9-handed),
a learned opponent-raise-frequency model, push/fold for short stacks.
Postflop: multiway showdown equity (multiway.py) against the price of calling."""
import math
from collections import defaultdict

from arena import Call, Check, Fold, RaiseTo

from cards import PERCENTILE, hand_class
from multiway import (
    call_cost,
    call_ev,
    closes_betting,
    improves_board,
    live_opponents,
    made_or_draw,
    showdown_equity,
)
from safeguards import DEADLINE_ERRORS, Budget

R = "23456789TJQKA"
V = {r: i for i, r in enumerate(R)}


def hc(cards):
    """('As','Kh') -> 'AKo'."""
    a, b = sorted(cards, key=lambda c: -V[c[0]])
    return a[0] + b[0] + ("" if a[0] == b[0] else "s" if a[1] == b[1] else "o")


def ex(spec):
    """Range string -> set of hand classes.

    Examples: '77+', 'ATs+', 'A5s-A2s', '98s-65s', '55-22'.
    """
    out = set()
    for t in filter(None, (x.strip() for x in spec.split(","))):
        plus = t.endswith("+")
        a, _, b = t.rstrip("+").partition("-")
        b = b or a
        (h1, l1), (h2, l2), k = a[:2], b[:2], a[2:]
        if h1 == l1:
            out |= {
                R[v] * 2
                for v in range(
                    min(V[h1], V[h2]), 13 if plus else max(V[h1], V[h2]) + 1
                )
            }
        elif h1 == h2:
            out |= {
                h1 + R[v] + k
                for v in range(
                    min(V[l1], V[l2]), V[h1] if plus else max(V[l1], V[l2]) + 1
                )
            }
        else:
            g = V[h1] - V[l1]
            out |= {
                R[v] + R[v - g] + k
                for v in range(min(V[h1], V[h2]), max(V[h1], V[h2]) + 1)
            }
    return frozenset(out)


def chen(c):
    """Chen-formula strength (AA=20)."""
    a, b = sorted(c, key=lambda x: -V[x[0]])
    def p(r):
        return {"A": 10, "K": 8, "Q": 7, "J": 6, "T": 5}.get(r, (V[r] + 2) / 2)

    if a[0] == b[0]:
        return math.ceil(max(2 * p(a[0]), 5))
    g = V[a[0]] - V[b[0]] - 1
    return math.ceil(p(a[0]) + 2 * (a[1] == b[1]) - {0: 0, 1: 1, 2: 2, 3: 4}.get(g, 5)
                     + (g <= 1 and V[a[0]] < V["Q"]))


# ---- charts (simplified ~100bb, raise-or-fold) -----------------------------
_S = {"CO": "22+, A2s+, K6s+, Q8s+, J8s+, T8s+, 97s+, 86s+, 75s+, 65s, 54s, "
            "A8o+, KTo+, QTo+, JTo",
      "BTN": "22+, A2s+, K2s+, Q4s+, J6s+, T6s+, 96s+, 85s+, 74s+, 64s+, 54s, "
             "A2o+, K8o+, Q9o+, J9o+, T9o, 98o",
      "SB": "22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 76s, 65s, 54s, "
            "A4o+, K9o+, QTo+, JTo"}
OPEN = {6: {"UTG": "66+, A8s+, A5s-A4s, KTs+, QTs+, JTs, T9s, 98s, 87s, ATo+, KQo",
            "HJ": "55+, A2s+, K9s+, Q9s+, J9s+, T9s, 98s, 87s, 76s, "
                  "ATo+, KJo+, QJo", **_S},
        9: {"UTG": "77+, ATs+, KJs+, QJs, AQo+",
            "UTG1": "66+, A9s+, A5s, KTs+, QTs+, JTs, AJo+, KQo",
            "MP": "55+, A8s+, A5s-A4s, KTs+, QTs+, JTs, T9s, ATo+, KQo",
            "LJ": "44+, A7s+, A5s-A2s, K9s+, Q9s+, J9s+, T9s, 98s, ATo+, KJo+",
            "HJ": "33+, A2s+, K8s+, Q9s+, J9s+, T9s, 98s, 87s, 76s, "
                  "ATo+, KJo+, QJo", **_S}}
OPEN = {n: {p: ex(s) for p, s in t.items()} for n, t in OPEN.items()}
B = ("early", "mid", "late")  # raiser buckets
TB = dict(zip(B, map(ex, ("QQ+, AKs, AKo", "JJ+, AQs+, AKo",
                          "TT+, AJs+, AKo, KQs, A5s-A4s")), strict=True))  # 3-bet
CALL = dict(zip(B, map(ex, (
    "JJ-77, AQs-AJs, KQs, QJs, JTs, T9s",
    "TT-55, AQs-ATs, KQs-KJs, QJs, JTs, T9s, 98s, AQo",
    "99-22, AQs-A9s, KQs-KTs, QJs-QTs, JTs, T9s, 98s, 87s, 76s, AQo, KQo")),
    strict=True))
BBC = dict(zip(B, map(ex, (  # big-blind defence
    "JJ-55, AQs-ATs, A5s-A4s, KQs-KTs, QJs-QTs, JTs, T9s, 98s, 87s, AQo",
    "TT-22, AQs-A2s, KQs-K9s, QJs-Q9s, JTs, J9s, T9s, T8s, 98s, 97s, 87s, 76s, "
    "65s, AQo-ATo, KQo-KJo, QJo",
    "99-22, AQs-A2s, KQs-K4s, QJs-Q7s, JTs-J7s, T9s-T7s, 98s-96s, 87s-85s, "
    "76s-74s, 65s, 54s, "
    "AQo-A5o, KQo-K9o, QJo-Q9o, JTo-J9o, T9o, 98o")),
    strict=True))
ISO, PREM = ex("TT+, AQs+, AKo"), ex("QQ+, AKs, AKo")
F4O, C3O, F4C, C3C = (ex("QQ+, AKs, AKo"), ex("JJ-99, AQs, AJs, KQs"),
                      ex("KK+, AKs"), ex("QQ-TT, AKo, AQs"))
JAM = ex("KK+, AKs")
BUCKET = {"UTG": 0, "UTG1": 0, "MP": 0, "LJ": 1, "HJ": 1, "CO": 2, "BTN": 2,
          "SB": 2, "BB": 1}
PUSH = {"BTN": 5, "SB": 5, "BB": 5, "CO": 6.5, "HJ": 7.5, "LJ": 7.5}


# ---- table model -------------------------------------------------------------
def position(seat, dealer, n):
    off = (seat - dealer) % n
    if n == 2:
        return "SB" if off == 0 else "BB"
    if off in (1, 2):
        return ("SB", "BB")[off - 1]
    d = (dealer - seat) % n
    return "BTN" if d == 0 else "UTG" if d == n - 3 else (
        ["BTN", "CO", "HJ", "LJ", "MP", "UTG1"] if n >= 7 else ["BTN", "CO", "HJ"])[d]


def has_position(a, b, dealer, n):
    return (a - dealer - 1) % n > (b - dealer - 1) % n


def pick(L, *types):
    for t in types:
        for a in L:
            if isinstance(a, t):
                return a


def rz(o, L, target, tot, jf=0.4):
    """RaiseTo(target) clamped to legal range (jam if it commits >= jf of stack)."""
    lo, hi = o.min_raise_to, o.max_raise_to
    if lo is None or hi is None or not pick(L, RaiseTo):
        return None
    amt = int(round(hi if target >= jf * tot else min(max(target, lo), hi)))
    return next(
        (a for a in L if isinstance(a, RaiseTo) and a.amount == amt), None
    ) or RaiseTo(amt)


# ---- after the flop ------------------------------------------------------------
# Equity is our share of the pot against every live opponent holding a
# uniformly random hand (no hand reading yet), so it overstates our chances
# against players who bet. The thresholds are therefore strict: heads-up,
# 0.80 is reached by roughly the stronger half of top pairs and overpairs and
# by most straights or better, and 0.92 mostly by straights or better; against
# two or more opponents a single pair almost never reaches 0.80. Bet and raise
# sizes are unchanged.
BET_EQ = 0.80  # bet 60% of the pot when nobody has bet
RAISE_EQ = 0.92  # raise 75% of pot + call when facing a bet, once per street
CALL_MARGIN = 0.03  # equity margin required when betting can continue

# Experimental action-conditioned ranges (instead of uniform hands): a player
# who raised preflop holds mostly the top 30% of hands, any other live player
# mostly the top 80% (heads-up ranking, cards.PERCENTILE); the player whose bet
# we face holds air (no pair, no strong draw) less often. Thresholds above are
# unchanged, so this isolates the effect of the range model.
RAISER_WIDTH = 0.30
CALLER_WIDTH = 0.80
OUTSIDE_WEIGHT = 0.05  # weight of hands outside a player's width
# C2: the player whose bet we face holds mostly made hands: a pair or better
# that improves on the board weighs 1, a flush or open-ended straight draw
# 0.6, anything else 0.15.
AIR_WEIGHT = 0.15  # weight of air for the player whose bet we face
DRAW_WEIGHT = 0.6  # weight of a draw (no made hand) for that player


def range_weight(width, bettor, board):
    cache = {}

    def weigh(hand):
        key = tuple(sorted(hand))
        if key not in cache:
            w = 1.0 if PERCENTILE[hand_class(list(hand))] <= width else OUTSIDE_WEIGHT
            if bettor and not made_or_draw(hand, board):
                w *= AIR_WEIGHT
            elif bettor and not improves_board(hand, board):
                w *= DRAW_WEIGHT
            cache[key] = w
        return cache[key]

    return weigh


class RangeChartAgent:
    def __init__(self):
        # player id -> [hands seen, hands raised preflop]. Keyed by player, not
        # seat: the arena moves every player to a new seat each hand.
        self.st = defaultdict(lambda: [0, 0])
        self.new_hand()
        self.budget = Budget()

    def new_hand(self, observation=None):
        self.flag, self.seen = {}, 0
        self.raised = None  # (hand id, street) of our last postflop raise

    hand_finished = new_hand

    def pfr(self, player_id):  # raise frequency, smoothed toward a 17% prior
        h, r = self.st[player_id]
        return (r + 0.17 * 20) / (h + 20)

    def act(self, o, L):
        self.budget = Budget()
        try:
            if o.street == "preflop" and len(o.action_history) < self.seen:
                self.new_hand()
            a = self.pre(o, L) if o.street == "preflop" else self.post(o, L)
        except DEADLINE_ERRORS:
            raise  # the arena's deadline: the referee must see it
        except Exception:
            a = None
        return a if a is not None else pick(L, Check, Call, Fold) or L[0]

    def pre(self, o, L):
        h, bb, to = list(o.action_history), o.big_blind, o.amount_to_call
        # Update the opponent model from public actions not yet seen. pre() runs
        # only on preflop decisions, so every action read here is preflop.
        # self.seen skips actions already counted and self.flag counts each
        # player once per hand; both reset in new_hand(). Actions after our last
        # preflop decision of a hand are never seen (history has no streets).
        for e in h[self.seen:]:
            pid = e.player_id
            if pid != o.player_id:
                if pid not in self.flag:
                    self.flag[pid] = False
                    self.st[pid][0] += 1
                if isinstance(e.action, RaiseTo) and not self.flag[pid]:
                    self.flag[pid] = True
                    self.st[pid][1] += 1
        self.seen = len(h)

        n, me = len(o.players), o.players[o.seat]
        pos, hand, cs = (
            position(o.seat, o.dealer_seat, n),
            hc(o.private_cards),
            chen(o.private_cards),
        )
        tot = me.stack + o.current_bet - to
        opp = [
            p.stack + p.committed
            for p in o.players
            if p.seat != o.seat and not p.folded
        ]
        eff = min(me.stack + me.committed, max(opp or [tot])) / bb
        ri = [i for i, e in enumerate(h) if isinstance(e.action, RaiseTo)]
        k, i0 = len(ri) or int(o.current_bet > bb), (ri[0] if ri else len(h))
        limp = sum(isinstance(e.action, Call) for e in h[:i0])
        cold = sum(isinstance(e.action, Call) for e in h[i0 + 1:])
        rs = h[ri[-1]].seat if ri else None  # last raiser's seat, for position
        rid = h[ri[-1]].player_id if ri else None  # ... and identity, for history
        def R_(t, jf=0.4):
            return rz(o, L, t, tot, jf)

        def jam():
            return rz(o, L, 1e9, tot)

        fold, call = pick(L, Check, Fold), pick(L, Call, Check, Fold)

        if n == 2:  # heads-up: wide, Chen-based
            if k == 0:
                return (R_(2.5 * bb) or call) if pos == "SB" and cs >= 3 else fold
            if cs >= 11:
                return R_(3 * o.current_bet) or call
            return call if cs >= 4 and to <= 0.25 * tot else fold
        if eff <= 12:  # push / fold
            if k == 0:
                thr = PUSH.get(pos, 8.5) + max(0, eff - 10) * 0.5
                return fold if (pos == "BB" and not to) or cs < thr else jam() or call
            if pos == "BB" and to <= 2.5 * bb and cs >= 5:
                return call
            if cs >= 10:
                return jam() or call
            return call if cs >= 8.5 and to <= 0.5 * tot else fold

        if k == 0:  # first in (or limped pot)
            if pos == "BB":
                return (R_((3 + limp) * bb) if hand in ISO else None) or fold
            c = OPEN[9 if n >= 7 else 6].get(pos)
            if c and hand in c:
                return R_(((2.5 if pos in ("BTN", "CO") else 3) + limp) * bb) or call
            return fold
        if k == 1:  # facing one raise
            b = max(0, min(2, BUCKET[position(rs, o.dealer_seat, n)]
                           + (1 if self.pfr(rid) > 0.255
                              else -1 if self.pfr(rid) < 0.102 else 0)))
            cs_ = (BBC[B[b]] if pos == "BB"
                   else CALL[B[max(0, b - 1) if pos == "SB" else b]])
            if hand in TB[B[b]]:
                mult = (
                    3 if has_position(o.seat, rs, o.dealer_seat, n) else 4
                ) + min(cold, 2)
                return R_(mult * o.current_bet) or call
            return call if hand in cs_ and (to <= 0.25 * tot or hand in PREM) else fold
        if k == 2:  # facing a 3-bet / squeeze
            op = h[ri[0]].seat == o.seat
            if hand in (F4O if op else F4C):
                return R_(2.3 * o.current_bet, 0.35) or call
            return call if hand in (C3O if op else C3C) and to <= 0.25 * tot else fold
        # 4-bet+
        return (jam() or call) if hand in JAM else call if hand in PREM else fold

    def equity(self, o):
        """Our share of the pot at showdown against every opponent still in
        the hand, all-in players included (None if out of time)."""
        opponents = live_opponents(o)
        bettor = None
        if o.amount_to_call:
            bettor = next(
                (
                    e.player_id
                    for e in reversed(o.action_history)
                    if isinstance(e.action, RaiseTo)
                ),
                None,
            )
        weights = [
            range_weight(
                RAISER_WIDTH if self.flag.get(p.player_id) else CALLER_WIDTH,
                p.player_id == bettor,
                o.board_cards,
            )
            for p in opponents
        ]
        eq, _ = showdown_equity(
            o.private_cards,
            o.board_cards,
            len(opponents),
            f"{o.hand_id}:{o.seat}:{len(o.action_history)}",
            self.budget,
            weights=weights,
        )
        return eq

    def post(self, o, L):
        eq = self.equity(o)
        if eq is None:
            return None  # out of time before an estimate: act() falls back
        to, st = o.amount_to_call, o.players[o.seat].stack
        if not to:
            return (
                rz(o, L, o.current_bet + 0.6 * o.pot, st, 0.6) if eq >= BET_EQ else None
            ) or pick(L, Check, Fold)
        street = (o.hand_id, o.street)
        if eq >= RAISE_EQ and self.raised != street:
            r = rz(o, L, o.current_bet + 0.75 * (o.pot + to), st, 0.6)
            if r:
                self.raised = street
                return r
        # Call when it gains chips: exactly so when the call ends the betting,
        # with a margin when later streets or players behind can add bets.
        cost = call_cost(o)
        margin = 0.0 if closes_betting(o) else CALL_MARGIN * (o.pot + cost)
        if call_ev(eq, o.pot, cost) > margin:
            return pick(L, Call, Check, Fold)
        return pick(L, Check, Fold)


def create_agent():
    return RangeChartAgent()