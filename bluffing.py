"""Bluffing.

Bluffer decides *whether*, *how big* and *how often* to bluff. It never fires
blindly: a spot has to be profitable against the opponents TableReader sees,
the hand has to be a sensible bluff candidate (air, draws, blockers; never a
hand with showdown value), and the final decision is a seeded random draw so
the bot mixes instead of bluffing every time the spot looks good.

    reader  = TableReader()
    bluffer = Bluffer(reader)

    decision = bluffer.decide(o, legal, equity=eq)   # equity optional
    if decision:
        return decision.action

Frequency target: a bet of f x pot should be a bluff about f/(1+2f) of the
time (1/3 for pot, 1/4 for half pot), the same 1/3 baseline used in
`math strategy.py`. Bluffing is shifted up against folders and down against
stations, and nudged by the session score like the old StrategyMath did.
"""

from __future__ import annotations

import contextlib
import random
from dataclasses import dataclass

from arena import RaiseTo

try:
    from cards import PERCENTILE, hand_class
except Exception:  # pragma: no cover
    PERCENTILE = hand_class = None

from table_reader import VAL, TableRead, TableReader

FRACS = (0.33, 0.5, 0.75, 1.0)   # bet sizes considered (x pot)
MIN_EFF_BB = 12                  # below this the game is push/fold, no bluffs
MAX_PROB = 0.65


# ---------------------------------------------------------------------------
# hand analysis
# ---------------------------------------------------------------------------
@dataclass
class HandInfo:
    made: bool            # pair or better using a hole card (showdown value)
    outs: float           # approximate outs (draws + 0.6 x overcards)
    equity: float         # rough equity from outs (0 on the river)
    flush_draw: bool
    straight_draw: bool
    blocker: bool         # holds an ace / the nut-flush card

    @property
    def semi(self):
        return self.flush_draw or self.straight_draw or self.outs >= 6


def _run_outs(ranks, holeset):
    """Ranks that would complete a 5-run containing a hole card."""
    outs = 0
    for r in range(2, 15):
        if r in ranks:
            continue
        rs = set(ranks) | {r}
        if 14 in rs:
            rs.add(1)
        if any(all(x in rs for x in range(lo, lo + 5)) and
               any(x in holeset for x in range(lo, lo + 5))
               for lo in range(1, 11)):
            outs += 4
    return outs


def analyze_hand(hole, board):
    hv = [VAL[c[0]] for c in hole]
    bv = [VAL[c[0]] for c in board]
    holeset = set(hv) | ({1} if 14 in hv else set())
    ranks = set(hv) | set(bv)
    if 14 in ranks:
        ranks.add(1)

    made = hv[0] == hv[1] or any(v in bv for v in hv)
    # made straight / flush using a hole card also counts as showdown value
    if any(all(x in ranks for x in range(lo, lo + 5)) and
           any(x in holeset for x in range(lo, lo + 5)) for lo in range(1, 11)):
        made = True
    flush_draw = nut_blocker = False
    for s in "cdhs":
        total = sum(c[1] == s for c in hole + board)
        mine = [c for c in hole if c[1] == s]
        if total >= 5 and mine:
            made = True
        if total == 4 and mine and len(board) < 5:
            flush_draw = True
        if sum(c[1] == s for c in board) >= 3 and \
                any(c[0] == "A" for c in mine):
            nut_blocker = True

    outs = 0.0
    straight = _run_outs(ranks, holeset) if not made and len(board) < 5 else 0
    if flush_draw:
        outs += 9
    outs += straight
    if flush_draw and straight:
        outs -= 2
    if bv and not made:
        over = sum(v > max(bv) for v in hv)
        outs += {0: 0, 1: 1.8, 2: 3.6}[over]
    outs = min(outs, 17)

    k = len(board)
    if k == 3:
        eq = 1 - ((47 - outs) / 47) * ((46 - outs) / 46)
    elif k == 4:
        eq = outs / 46
    else:
        eq = 0.0
    eq = max(eq, 0.04)
    return HandInfo(made, outs, min(eq, 0.55), flush_draw, bool(straight),
                    nut_blocker or 14 in hv)


def bet_ev(pot, frac, fe, eq):
    """EV of betting frac x pot: wins pot if they fold, else plays it out."""
    b = frac * pot
    return fe * pot + (1 - fe) * (eq * (pot + b) - (1 - eq) * b)


# ---------------------------------------------------------------------------
@dataclass
class BluffDecision:
    action: object
    kind: str
    frac: float
    fold_equity: float
    ev: float
    prob: float


class Bluffer:
    def __init__(self, reader: TableReader | None = None, seed="djmm",
                 score_threshold_bb=20):
        self.reader = reader or TableReader()
        self.seed = seed
        self.score_threshold_bb = score_threshold_bb
        self.session = 0.0           # chips won (+) / lost (-) this match
        self.bets_total = 0          # our postflop bets/raises so far
        self.bets_bluff = 0          # ...of which were bluffs
        self._bluffs_hand = 0
        self.last = None

    # ---- match / hand bookkeeping ------------------------------------------
    def new_match(self, context=None):
        self.session = 0.0
        self.bets_total = self.bets_bluff = self._bluffs_hand = 0
        if context is not None:
            self.seed = f"{getattr(context, 'seed', self.seed)}:" \
                        f"{getattr(context, 'player_id', '')}"

    def new_hand(self, observation=None):
        self._bluffs_hand = 0

    def hand_finished(self, result):
        me = self.reader.me
        if hasattr(result, "payout_for") and me is not None:
            with contextlib.suppress(Exception):
                self.session += result.payout_for(me)
        from table_reader import street_split
        streets = street_split(result.action_history, list(result.players))
        mine = sum(isinstance(e.action, RaiseTo) and e.player_id == me
                   for st in streets[1:] for e in st)
        self.bets_total += mine
        self.bets_bluff += min(self._bluffs_hand, mine)
        self._bluffs_hand = 0

    # ---- frequency control ----------------------------------------------------
    @staticmethod
    def target_share(frac):
        """Fraction of our bets that should be bluffs for a frac x pot bet."""
        return frac / (1 + 2 * frac)

    def score_adjust(self):
        bb = self.reader.big_blind or 1
        s = self.session / bb
        if s >= self.score_threshold_bb:
            return 0.10          # ahead: can afford to fire more
        if s <= -self.score_threshold_bb:
            return -0.10         # behind: tighten up
        return 0.0

    def balance_mult(self, frac):
        if self.bets_total < 6:
            return 1.0
        share = self.bets_bluff / self.bets_total
        target = self.target_share(frac)
        if share > target * 1.4:
            return 0.4
        if share < target * 0.6:
            return 1.3
        return 1.0

    # ---- decision ----------------------------------------------------------------
    def decide(self, o, legal, equity=None, read: TableRead | None = None):
        """Return a BluffDecision (with .action) or None = don't bluff."""
        if o.min_raise_to is None or o.max_raise_to is None:
            return None
        read = read or self.reader.read(o)
        if read.n_opponents == 0 or read.any_all_in:
            return None
        if read.eff_stack_bb < MIN_EFF_BB or read.spr < 1.0:
            return None
        if o.street == "preflop":
            return self._preflop(o, read)
        return self._postflop(o, read, equity)

    def _postflop(self, o, read, equity):
        hole, board = list(o.private_cards), list(o.board_cards)
        info = analyze_hand(hole, board)
        if info.made:
            return None                       # has showdown value: not a bluff
        if equity is not None and equity >= 0.45:
            return None
        eq = info.equity if equity is None else max(0.04, min(equity, 0.55))
        facing = read.to_call > 0

        # never bluff stations once we have the sample to know they are one
        profs = [read.profiles[p] for p in read.opponents]
        if any(p.confident and p.fold_to_bet < 0.22 for p in profs):
            return None
        if facing:
            if not info.semi or read.n_opponents > 1 or o.street == "river" \
                    or read.raises_this_street > 1:
                return None
        elif read.n_opponents > 2:
            return None

        pot = read.pot + read.to_call
        best = None
        for f in FRACS:
            fe = self.reader.fold_equity(read, f, raising=facing)
            ev = bet_ev(pot, f, fe, eq)
            if best is None or ev > best[0]:
                best = (ev, f, fe)
        ev, frac, fe = best
        if ev <= 0.02 * pot:
            return None

        # ---- how often --------------------------------------------------------
        share = self.target_share(frac)
        p = min(MAX_PROB, 2 * share)                      # candidates are a subset
        p *= {"flop": 0.85, "turn": 0.65, "river": 0.55}.get(o.street, 0.6)
        if info.semi:
            p *= 1.3
        if o.street == "river" and not info.blocker:
            p *= 0.6
        if facing:
            p *= 0.5
        if (not facing and read.i_am_pre_aggressor and o.street == "flop"
                and read.texture.dry and read.n_opponents == 1):
            p *= 1.25                                     # classic c-bet spot
        if not read.in_position and not read.i_am_pre_aggressor and not facing:
            p *= 0.7                                      # probe from OOP is weaker
        avg_fold = read.avg_fold_to_bet
        p *= min(1.8, max(0.4, 1 + 1.5 * (avg_fold - 0.40)))
        p *= self.balance_mult(frac)
        p = max(0.0, min(MAX_PROB, p + self.score_adjust()))

        rng = random.Random(f"{self.seed}:bluff:{o.hand_id}:{o.seat}:"
                            f"{len(o.action_history)}")
        if rng.random() >= p:
            return None
        action = self._raise(o, frac, read)
        if action is None:
            return None
        kind = ("raise" if facing else
                "cbet" if read.i_am_pre_aggressor and o.street == "flop" else
                "barrel" if read.i_am_pre_aggressor else "probe")
        self._bluffs_hand += 1
        self.last = BluffDecision(action, kind, frac, fe, ev, p)
        return self.last

    def _preflop(self, o, read):
        """Light 3-bet bluff: facing one raise, heads-up, vs a raiser who folds
        a lot."""
        if PERCENTILE is None or read.n_opponents != 1 or read.to_call <= 0:
            return None
        raisers = sum(1 for e in o.action_history
                      if e.action.__class__.__name__ == "RaiseTo")
        if raisers != 1 or read.last_bettor is None:
            return None
        villain = read.profiles.get(read.pre_aggressor)
        if villain is None or villain.faced_3bet < 6:
            return None
        pct = PERCENTILE[hand_class(list(o.private_cards))]
        suited_or_ace = any(c[0] == "A" for c in o.private_cards) or \
            o.private_cards[0][1] == o.private_cards[1][1]
        if not (0.30 <= pct <= 0.65 and suited_or_ace):
            return None
        f3 = villain.fold_to_3bet
        if f3 < 0.60:
            return None
        p = min(0.35, 0.2 + (f3 - 0.60))
        rng = random.Random(f"{self.seed}:3b:{o.hand_id}:{o.seat}:"
                            f"{len(o.action_history)}")
        if rng.random() >= p:
            return None
        action = self._target(o, 3.2 * o.current_bet)
        if action is None:
            return None
        self.last = BluffDecision(action, "3bet", 3.2, f3, 0.0, p)
        return self.last

    # ---- sizing -------------------------------------------------------------------
    def _target(self, o, target):
        lo, hi = o.min_raise_to, o.max_raise_to
        if lo is None or hi is None:
            return None
        if target >= 0.55 * hi:
            target = hi
        return RaiseTo(int(min(max(round(target), lo), hi)))

    def _raise(self, o, frac, read):
        size = frac * (read.pot + read.to_call)
        return self._target(o, o.current_bet + size)
