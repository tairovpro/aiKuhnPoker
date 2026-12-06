"""Reading the table.

TableReader watches every finished hand and keeps a running profile of each
opponent (how often they play, raise, fold to bets, c-bet, and what they show
down with). During a hand, read(o) turns the observation into a TableRead:
position, pot odds, SPR, board texture, who has been aggressive, and how likely
the remaining opponents are to fold to a bet.

Works heads-up and multiway. Players are keyed by player_id so stats survive
seat changes. Only needs the same fields the other agents already use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from arena import Call, Check, Fold, RaiseTo

try:  # optional: used only for showdown (bluff-frequency) tracking
    from cards import evaluate
except Exception:  # pragma: no cover
    evaluate = None

RANKS = "23456789TJQKA"
VAL = {r: i + 2 for i, r in enumerate(RANKS)}


def smooth(k, n, prior, m=8):
    """Shrink an observed rate k/n toward a prior worth m pseudo-samples."""
    return (k + prior * m) / (n + m)


def parse_cards(s):
    # arena gives "KING OF SPADES (Ks)DEUCE OF SPADES (2s)", sometimes "Ks2s"
    if not s:
        return []
    found = re.findall(r"\(([2-9TJQKA][cdhs])\)", s)
    return found or [s[i:i + 2] for i in range(0, len(s), 2)]


# ---------------------------------------------------------------------------
# street splitting (works for any number of players)
# ---------------------------------------------------------------------------
def street_split(history, player_ids, exempt=()):
    """Cut an action history into [preflop, flop, turn, river] lists.

    A street closes once every live player has acted since the last raise.
    `exempt` = players who cannot act (already all-in). Without stack info
    (finished hands) all-in runouts can merge streets; that only adds a little
    noise to postflop stats.
    """
    active = set(player_ids)
    exempt = set(exempt)
    pending = active - exempt
    streets = [[]]
    for e in history:
        p, a = e.player_id, e.action
        streets[-1].append(e)
        if isinstance(a, Fold):
            active.discard(p)
            pending.discard(p)
        elif isinstance(a, RaiseTo):
            pending = (active - exempt) - {p}
        else:
            pending.discard(p)
        if len(active) <= 1:
            break
        if not pending:
            streets.append([])
            pending = active - exempt
    return streets


# ---------------------------------------------------------------------------
# board texture
# ---------------------------------------------------------------------------
@dataclass
class Texture:
    paired: bool = False
    monotone: bool = False
    flush_level: float = 0.0     # how much flush potential the board has
    straight_level: float = 0.0  # how connected the board is
    wetness: float = 0.0         # 0 = bone dry, 1 = very draw-heavy
    high: int = 0                # highest board rank (2..14)

    @property
    def dry(self):
        return self.wetness < 0.25


_FLUSH = {0: 0.0, 1: 0.0, 2: 0.15, 3: 0.4, 4: 0.6, 5: 0.7}
_STRAIGHT = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.3, 4: 0.55, 5: 0.7}


def board_texture(board):
    if not board:
        return Texture()
    vals = [VAL[c[0]] for c in board]
    suits = [c[1] for c in board]
    s_max = max(suits.count(s) for s in set(suits))
    ranks = set(vals)
    if 14 in ranks:
        ranks.add(1)
    k = max(sum(x in ranks for x in range(lo, lo + 5)) for lo in range(1, 11))
    paired = len(set(vals)) < len(vals)
    fl, st = _FLUSH[min(s_max, 5)], _STRAIGHT[min(k, 5)]
    wet = min(1.0, fl + st) * (0.75 if paired else 1.0)
    return Texture(paired, s_max >= 3 and s_max == len(board), fl, st, wet,
                   max(vals))


# ---------------------------------------------------------------------------
# opponent profile
# ---------------------------------------------------------------------------
@dataclass
class PlayerProfile:
    pid: object
    hands: int = 0
    vpip_n: int = 0
    pfr_n: int = 0
    faced_raise_pre: int = 0
    fold_raise_pre: int = 0
    three_bet_opps: int = 0
    three_bet_n: int = 0
    faced_3bet: int = 0
    fold_3bet: int = 0
    saw_flop: int = 0
    showdowns: int = 0
    bets_post: int = 0
    calls_post: int = 0
    checks_post: int = 0
    faced_bet_post: int = 0
    fold_bet_post: int = 0
    cbet_opps: int = 0
    cbet_n: int = 0
    fold_cbet_opps: int = 0
    fold_cbet_n: int = 0
    shown_bets: int = 0   # showdowns where they had bet postflop
    shown_air: int = 0    # ...and the hand did not improve on the board

    # smoothed rates (priors = a typical, slightly loose player)
    @property
    def vpip(self):
        return smooth(self.vpip_n, self.hands, 0.35, 10)

    @property
    def pfr(self):
        return smooth(self.pfr_n, self.hands, 0.17, 10)

    @property
    def three_bet(self):
        return smooth(self.three_bet_n, self.three_bet_opps, 0.07, 10)

    @property
    def fold_to_raise_pre(self):
        return smooth(self.fold_raise_pre, self.faced_raise_pre, 0.45)

    @property
    def fold_to_3bet(self):
        return smooth(self.fold_3bet, self.faced_3bet, 0.55)

    @property
    def fold_to_bet(self):
        return smooth(self.fold_bet_post, self.faced_bet_post, 0.40)

    @property
    def cbet(self):
        return smooth(self.cbet_n, self.cbet_opps, 0.60)

    @property
    def fold_to_cbet(self):
        return smooth(self.fold_cbet_n, self.fold_cbet_opps, 0.45)

    @property
    def aggression(self):
        """(bets + raises) / calls, shrunk toward 1.0."""
        return (self.bets_post + 4) / (self.calls_post + 4)

    @property
    def wtsd(self):
        return smooth(self.showdowns, self.saw_flop, 0.28, 10)

    @property
    def bluff_rate(self):
        """How often their postflop bets turn out to be air at showdown."""
        return smooth(self.shown_air, self.shown_bets, 0.30, 6)

    @property
    def confident(self):
        return self.faced_bet_post >= 8

    @property
    def style(self):
        tight = "tight" if self.vpip < 0.25 else "loose" if self.vpip > 0.45 \
            else "average"
        agg = "aggressive" if self.aggression > 1.6 or self.pfr > 0.28 \
            else "passive" if self.aggression < 0.7 else "balanced"
        calls = "station" if self.fold_to_bet < 0.25 else \
            "folder" if self.fold_to_bet > 0.55 else ""
        return " ".join(x for x in (tight, agg, calls) if x)


# ---------------------------------------------------------------------------
# what the table looks like right now
# ---------------------------------------------------------------------------
@dataclass
class TableRead:
    street: str
    opponents: list
    pot: float
    to_call: float
    pot_odds: float
    eff_stack_bb: float
    spr: float
    in_position: bool
    checked_to_me: bool
    raises_this_street: int
    pre_aggressor: object
    i_am_pre_aggressor: bool
    last_bettor: object
    texture: Texture
    profiles: dict = field(default_factory=dict)
    any_all_in: bool = False

    @property
    def n_opponents(self):
        return len(self.opponents)

    @property
    def avg_fold_to_bet(self):
        ps = [self.profiles[p] for p in self.opponents]
        return sum(p.fold_to_bet for p in ps) / len(ps) if ps else 0.0

    @property
    def min_fold_to_bet(self):
        ps = [self.profiles[p] for p in self.opponents]
        return min(p.fold_to_bet for p in ps) if ps else 0.0

    @property
    def table_vpip(self):
        ps = [self.profiles[p] for p in self.opponents]
        return sum(p.vpip for p in ps) / len(ps) if ps else 0.0

    @property
    def table_style(self):
        v = self.table_vpip
        return "loose" if v > 0.45 else "tight" if v < 0.25 else "average"


class TableReader:
    def __init__(self):
        self.profiles = {}
        self.me = None
        self.big_blind = None
        self._board = []
        self.hands_seen = 0

    # ---- bookkeeping ------------------------------------------------------
    def profile(self, pid):
        if pid not in self.profiles:
            self.profiles[pid] = PlayerProfile(pid)
        return self.profiles[pid]

    def observe(self, o):
        """Call from act(); remembers who we are and the latest board."""
        self.me = o.player_id
        self.big_blind = getattr(o, "big_blind", self.big_blind)
        self._board = list(o.board_cards)

    # ---- learning from finished hands ---------------------------------------
    def hand_finished(self, result):
        players = list(result.players)
        streets = street_split(result.action_history, players)
        self.hands_seen += 1
        for p in players:
            self.profile(p).hands += 1
        bettors = self._tally(streets)
        self._tally_showdown(result, players, bettors)

    def _tally(self, streets):
        pre = streets[0]
        raises, first_raiser, last_raiser = 0, None, None
        vpip, pfr = set(), set()
        for e in pre:
            p, a = e.player_id, e.action
            pr = self.profile(p)
            if raises >= 1 and last_raiser != p:
                pr.faced_raise_pre += 1
                pr.fold_raise_pre += isinstance(a, Fold)
                if raises == 1:
                    pr.three_bet_opps += 1
                    pr.three_bet_n += isinstance(a, RaiseTo)
                if raises == 2 and first_raiser == p:
                    pr.faced_3bet += 1
                    pr.fold_3bet += isinstance(a, Fold)
            if isinstance(a, (Call, RaiseTo)) and p not in vpip:
                vpip.add(p)
                pr.vpip_n += 1
            if isinstance(a, RaiseTo):
                if p not in pfr:
                    pfr.add(p)
                    pr.pfr_n += 1
                if raises == 0:
                    first_raiser = p
                raises += 1
                last_raiser = p
        aggressor = last_raiser

        bettors, saw = set(), set()
        for si, street in enumerate(streets[1:], 1):
            bettor, cbet_live, responded, aggr_acted = None, False, set(), False
            for e in street:
                p, a = e.player_id, e.action
                pr = self.profile(p)
                if p not in saw:
                    saw.add(p)
                    pr.saw_flop += 1
                facing = bettor is not None and bettor != p
                if facing:
                    pr.faced_bet_post += 1
                    pr.fold_bet_post += isinstance(a, Fold)
                    pr.calls_post += isinstance(a, Call)
                    pr.bets_post += isinstance(a, RaiseTo)
                    if si == 1 and cbet_live and p != aggressor \
                            and p not in responded:
                        responded.add(p)
                        pr.fold_cbet_opps += 1
                        pr.fold_cbet_n += isinstance(a, Fold)
                else:
                    pr.checks_post += isinstance(a, Check)
                    pr.bets_post += isinstance(a, RaiseTo)
                    if si == 1 and p == aggressor and not aggr_acted:
                        pr.cbet_opps += 1
                        pr.cbet_n += isinstance(a, RaiseTo)
                if si == 1 and p == aggressor:
                    aggr_acted = True
                if isinstance(a, RaiseTo):
                    if si == 1 and bettor is None and p == aggressor:
                        cbet_live = True
                    bettor = p
                    bettors.add(p)
        return bettors

    def _tally_showdown(self, result, players, bettors):
        revealed = getattr(result, "revealed_cards", None)
        board = self._board
        if not revealed:
            return
        for i, pid in enumerate(players):
            try:
                shown = parse_cards(revealed[i])
            except (IndexError, TypeError):
                continue
            if len(shown) != 2:
                continue
            pr = self.profile(pid)
            pr.showdowns += 1
            if pid in bettors and evaluate and len(board) >= 5:
                pr.shown_bets += 1
                pr.shown_air += evaluate(shown + board)[0] <= evaluate(board)[0]

    # ---- reading the live table -------------------------------------------
    def read(self, o):
        self.observe(o)
        me = o.player_id
        n = len(o.players)
        live = [p for p in o.players if not p.folded]
        opps = [p for p in live if p.player_id != me]
        mine = next(p for p in o.players if p.player_id == me)
        pids = [p.player_id for p in o.players]
        exempt = {p.player_id for p in live if p.stack == 0}

        streets = street_split(o.action_history, pids, exempt)
        pre_aggr = None
        for e in streets[0]:
            if isinstance(e.action, RaiseTo):
                pre_aggr = e.player_id
        cur = streets[-1] if o.street != "preflop" else streets[0]
        raises = [e for e in cur if isinstance(e.action, RaiseTo)]
        last_bettor = raises[-1].player_id if raises else None

        def off(p):
            return (p.seat - o.dealer_seat - 1) % n

        in_pos = all(off(mine) > off(p) for p in opps) if opps else True
        to = o.amount_to_call or 0
        pot = o.pot
        bb = o.big_blind or 1
        eff = min(mine.stack, max((p.stack for p in opps), default=mine.stack))
        return TableRead(
            street=o.street,
            opponents=[p.player_id for p in opps],
            pot=pot,
            to_call=to,
            pot_odds=to / (pot + to) if to else 0.0,
            eff_stack_bb=eff / bb,
            spr=eff / pot if pot else float("inf"),
            in_position=in_pos,
            checked_to_me=(to == 0 and not raises),
            raises_this_street=len(raises),
            pre_aggressor=pre_aggr,
            i_am_pre_aggressor=(pre_aggr == me),
            last_bettor=last_bettor,
            texture=board_texture(list(o.board_cards)),
            profiles={p.player_id: self.profile(p.player_id) for p in opps},
            any_all_in=any(p.stack == 0 for p in opps),
        )

    # ---- fold equity ----------------------------------------------------------
    def fold_probability(self, pid, frac, texture, raising=False):
        """P(this opponent folds to a bet of `frac` x pot)."""
        pr = self.profile(pid)
        p = pr.fold_to_bet
        p += 0.25 * (frac - 0.5)               # bigger bets fold more
        p -= 0.20 * (texture.wetness - 0.30)   # wet boards fold less
        if raising:
            p -= 0.10                          # they already showed strength
        return min(0.92, max(0.02, p))

    def fold_equity(self, read, frac, raising=False):
        """P(every remaining opponent folds). 0 if anyone is all-in."""
        if read.any_all_in or not read.opponents:
            return 0.0
        fe = 1.0
        for pid in read.opponents:
            fe *= self.fold_probability(pid, frac, read.texture, raising)
        return fe
