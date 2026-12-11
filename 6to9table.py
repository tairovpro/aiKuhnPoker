"""Compact model-based Hold'em agent: positional range charts (6- and 9-handed),
a learned opponent-raise-frequency model, push/fold for short stacks.
Postflop: multiway showdown equity (multiway.py) against the price of calling."""
import math
from collections import defaultdict

from arena import Call, Check, Fold, RaiseTo

from cards import PERCENTILE
from history import preflop_actions
from multiway import call_ev, classify_call, live_opponents, showdown_equity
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
# uniformly random hand (multiway.py; it replaced a placeholder that scored a
# made straight 0.12 and discounted by 0.9 per extra opponent). The value policy
# keeps A2's thresholds; they are module constants so that experiments can vary
# one factor at a time.
BET_EQ = 0.50  # bet when nobody has bet (A2/H2: 0.55; P4-001: 0.50)
RAISE_EQ = 0.78  # raise 75% of pot + call when facing a bet (A2: 0.78)
RAISE_CAP = None  # most raises of ours per street; None = no limit (A2)
CALL_MARGIN = 0.03  # equity above the price required to call (A2: 0.03)
# When the call ends all betting into the pot we contest (multiway.classify_call),
# call on its exact showdown EV over the chips we can win; otherwise keep the
# margin rule. False reproduces E1 (margin rule everywhere).
TERMINAL_EV = True
# Sizes (fractions of the pot) and the all-in cutoff: H2's values, as constants
# so that experiments can vary each one alone (Mission 04).
BET_SIZE = 0.8  # bet = BET_SIZE * pot when nobody has bet (H2: 0.6)
RAISE_SIZE = 0.75  # raise to current bet + RAISE_SIZE * (pot + amount to call)
JAM_AT = 0.6  # move all-in when the target commits this share of our stack
# Extra equity demanded to call a bet, scaled by the bet's size relative to the
# pot before it (capped at one pot): opponents' betting ranges are stronger
# than the uniform-random ranges the equity assumes. 0 = H2.
FACE_PREMIUM = 0.0
# Opponent ranges (Mission 04): when True, the equity simulation deals a player
# who raised preflop this hand a hand from the best PFR share of starting hands
# and a player who called preflop one from the best VPIP share, using that
# player's own observed rates at this table, smoothed toward the priors with
# PRIOR_HANDS hands of weight. A player who put in no voluntary chips preflop
# (the big blind checking) keeps a uniformly random hand. False = H2.
RANGE_MODEL = True  # H2: False
# With RANGE_FACING_ONLY the narrowed ranges are used only when we face a bet
# (call, fold or raise); with nobody betting, equity stays against uniformly
# random hands, so value bets are judged as in H2.
RANGE_FACING_ONLY = True  # H2: False
VPIP_PRIOR = 0.70  # P4-001: 0.40 (start near random; narrow on evidence)
PFR_PRIOR = 0.30  # P4-001: 0.17
PRIOR_HANDS = 20
MIN_WIDTH = 0.05
# A player whose smoothed raise (or entry) rate reaches LOOSE_CUTOFF is not
# narrowed: someone raising that often is not raising mainly on hand strength
# (synthetic bluffers and maniacs raise random hands). None = no cutoff.
LOOSE_CUTOFF = 0.35  # P4-001: None
LOOSE_VPIP = 0.70  # cutoff for callers (LOOSE_CUTOFF then for raisers); P4-001: None
# Preflop defence against one raise (Mission 04): A2/H2 fold most hands
# outside fixed call charts, even strong ones against a loose raiser. With
# DEFEND_FACTOR > 0 we also call a single raise of at most DEFEND_MAX_BB big
# blinds with any hand in the best DEFEND_FACTOR * (raiser's smoothed PFR)
# share of starting hands. 0 = H2.
DEFEND_FACTOR = 0.0
DEFEND_MAX_BB = 4.0


class RangeChartAgent:
    def __init__(self):
        # player id -> [hands seen, hands raised preflop, hands entered
        # preflop with a call or raise]. Keyed by player, not seat: the arena
        # moves every player to a new seat each hand.
        self.st = defaultdict(lambda: [0, 0, 0])
        self.new_hand()
        self.budget = Budget()

    def new_hand(self, observation=None):
        self.seen = 0  # history length at our last preflop decision
        self.raises = {}  # street -> raises of ours this hand
        self.hand = None  # public facts needed to read the finished hand
        if observation is not None:
            self.hand = (
                observation.hand_id,
                observation.player_id,
                observation.dealer_seat,
                observation.small_blind,
                observation.big_blind,
                tuple(p.stack + p.committed for p in observation.players),
            )

    def hand_finished(self, result):
        """Count every opponent's hand and preflop raise from the complete
        public history of the finished hand, including the actions taken
        after we folded. Each hand is counted once: the facts saved by
        new_hand() are cleared here."""
        if self.hand is not None and self.hand[0] == result.hand_id:
            _, me, dealer, small, big, stacks = self.hand
            pre = preflop_actions(result.action_history, stacks, dealer, small, big)
            raisers = {e.player_id for e in pre if isinstance(e.action, RaiseTo)}
            entered = {
                e.player_id for e in pre if isinstance(e.action, (Call, RaiseTo))
            }
            for pid in result.players:
                if pid != me:
                    self.st[pid][0] += 1
                    self.st[pid][1] += pid in raisers
                    self.st[pid][2] += pid in entered
        self.new_hand()

    def pfr(self, player_id):  # raise frequency, smoothed toward a 17% prior
        h, r, _ = self.st[player_id]
        return (r + 0.17 * 20) / (h + 20)

    def widths(self, o):
        """Range width per live opponent (RANGE_MODEL), from this hand's
        public preflop actions and the player's observed rates; None when the
        hand's start was not recorded."""
        if self.hand is None or self.hand[0] != o.hand_id:
            return None
        _, _, dealer, small, big, stacks = self.hand
        pre = preflop_actions(o.action_history, stacks, dealer, small, big)
        raised = {e.player_id for e in pre if isinstance(e.action, RaiseTo)}
        called = {e.player_id for e in pre if isinstance(e.action, Call)}
        out = []
        for p in live_opponents(o):
            seen, r, v = self.st[p.player_id]
            cutoff = LOOSE_CUTOFF
            if p.player_id in raised:
                rate = (r + PFR_PRIOR * PRIOR_HANDS) / (seen + PRIOR_HANDS)
            elif p.player_id in called:
                rate = (v + VPIP_PRIOR * PRIOR_HANDS) / (seen + PRIOR_HANDS)
                if LOOSE_VPIP is not None:
                    cutoff = LOOSE_VPIP
            else:
                rate = 1.0
            if cutoff is not None and rate >= cutoff:
                rate = 1.0
            out.append(min(1.0, max(MIN_WIDTH, rate)))
        return out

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
        # The opponent model is updated in hand_finished() from the complete
        # history; here we only note how far this hand has gone.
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
            if hand in cs_ and (to <= 0.25 * tot or hand in PREM):
                return call
            if (
                DEFEND_FACTOR
                and o.current_bet <= DEFEND_MAX_BB * bb
                and PERCENTILE[hand] <= DEFEND_FACTOR * self.pfr(rid)
            ):
                return call
            return fold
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
        ranged = RANGE_MODEL and (o.amount_to_call > 0 or not RANGE_FACING_ONLY)
        ranges = {"widths": self.widths(o)} if ranged else {}
        eq, _ = showdown_equity(
            o.private_cards,
            o.board_cards,
            len(live_opponents(o)),
            f"{o.hand_id}:{o.seat}:{len(o.action_history)}",
            self.budget,
            **ranges,
        )
        return eq

    def post(self, o, L):
        eq = self.equity(o)
        if eq is None:
            return None  # out of time before an estimate: act() falls back
        to, st = o.amount_to_call, o.players[o.seat].stack
        if not to:
            return (
                rz(o, L, o.current_bet + BET_SIZE * o.pot, st, JAM_AT)
                if eq >= BET_EQ
                else None
            ) or pick(L, Check, Fold)
        raised = self.raises.get(o.street, 0)
        if eq >= RAISE_EQ and (RAISE_CAP is None or raised < RAISE_CAP):
            r = rz(o, L, o.current_bet + RAISE_SIZE * (o.pot + to), st, JAM_AT)
            if r:
                self.raises[o.street] = raised + 1
                return r
        return self.call_or_fold(o, L, eq)

    def call_or_fold(self, o, L, eq):
        c = classify_call(o)
        if FACE_PREMIUM:
            before = max(o.pot - o.amount_to_call, 1)  # pot before the bet faced
            eq -= FACE_PREMIUM * min(1.0, o.amount_to_call / before)
        gain = call_ev(eq, c.eligible_pot, c.cost)  # chips if it went to showdown
        if TERMINAL_EV and c.terminal:
            ok = gain > 0
        else:  # more betting can follow: A2's margin over the price
            ok = gain >= CALL_MARGIN * c.eligible_pot
        return pick(L, Call, Check, Fold) if ok else pick(L, Check, Fold)


def create_agent():
    return RangeChartAgent()