"""Heads-up (2 seat) table logic.

Each decision we estimate our equity with Monte Carlo against the range we think
the opponent has, then compare it to pot odds. The opponent's range comes from
what they did this hand plus stats we keep on them during the match (how often
they open, fold, bet, and what they showed down with).
"""

import random
import re

from arena import Call, Check, Fold, RaiseTo

from cards import DECK, PERCENTILE, VAL, evaluate, hand_class
from safeguards import CHECK_EVERY, DEADLINE_ERRORS, Budget

SAMPLES = 500
MIN_ACCEPTED = 40  # fewer accepted draws: rerun without range weights
# Work limit per decision: the weighted pass (at most 8 draws per sample)
# plus the unweighted rerun. It equals the most the two passes ever use.
MAX_DRAWS = 8 * SAMPLES + SAMPLES
MIN_PARTIAL = 20  # least accepted draws to use an estimate cut short


def rate(k, n, prior, m=8):
    return (k + prior * m) / (n + m)


def split_streets(history):
    """Cut a heads-up action history into preflop/flop/turn/river lists."""
    streets, cur = [], []
    for e in history:
        cur.append(e)
        a = e.action
        first_preflop = not streets and len(cur) == 1
        closes = (isinstance(a, Call) and not first_preflop) or (
            isinstance(a, Check) and (not streets or len(cur) >= 2)
        )
        if closes or isinstance(a, Fold):
            streets.append(cur)
            cur = []
    streets.append(cur)
    return streets


def facing_raise(street, i):
    """Was the actor at street[i] facing a bet/raise from the other player?"""
    for e in reversed(street[:i]):
        if isinstance(e.action, RaiseTo):
            return e.player_id != street[i].player_id
    return False


def has_something(hole, board):
    """Pair or better that uses a hole card, or a flush / open-ended draw."""
    if evaluate(hole + board)[0] > evaluate(board)[0]:
        return True
    if len(board) >= 5:
        return False
    cards = hole + board
    for s in {c[1] for c in hole}:
        if sum(c[1] == s for c in cards) >= 4:
            return True
    mask = 0
    for c in cards:
        mask |= 1 << VAL[c[0]]
    if mask & (1 << 14):
        mask |= 2
    hole_bits = sum(1 << VAL[c[0]] for c in hole)
    for lo in range(1, 12):
        run = 15 << lo
        if mask & run == run and hole_bits & run:
            return True
    return False


def parse_cards(s):
    # arena gives "KING OF SPADES (Ks)DEUCE OF SPADES (2s)", sometimes just "Ks2s"
    if not s:
        return []
    found = re.findall(r"\(([2-9TJQKA][cdhs])\)", s)
    return found or [s[i:i + 2] for i in range(0, len(s), 2)]


class Opp:
    def __init__(self):
        self.hands = 0
        self.open_n = self.open_r = 0
        self.vpip = 0
        self.faced_pre = self.fold_pre = self.raise_pre = 0
        self.faced_post = self.fold_post = 0
        self.agg = self.passive = 0
        self.shown_pre = []
        self.shown_bets = self.shown_air = 0

    def open_width(self):
        w = rate(self.open_r, self.open_n, 0.55)
        return max(w, self.shown_width())

    def reraise_width(self):
        w = rate(self.raise_pre, self.faced_pre, 0.12)
        return max(w, self.shown_width() * 0.6)

    def shown_width(self):
        # if they raise with random junk, the cards they show will say so
        if len(self.shown_pre) < 3:
            return 0.0
        mean = sum(self.shown_pre) / len(self.shown_pre)
        return min(1.0, 2 * mean) * len(self.shown_pre) / (len(self.shown_pre) + 4)

    def fold_to_bet(self):
        return rate(self.fold_post, self.faced_post, 0.4)

    def fold_pre_rate(self):
        return rate(self.fold_pre, self.faced_pre, 0.4)

    def bluff_weight(self):
        x = rate(self.shown_air, self.shown_bets, 0.3, m=6)
        x = min(x, 0.9)
        return min(1.2, max(0.1, 0.667 * x / (1 - x)))


class HeadsUpAgent:
    def __init__(self):
        self.opps = {}
        self.me = None
        self.board = ()
        self.begin_decision()

    def begin_decision(self, seconds=None):
        """Reset the work limit and start the wall-clock budget for a decision."""
        self.draws = 0
        self.budget = Budget() if seconds is None else Budget(seconds)

    def new_hand(self, observation=None):
        self.board = ()
        if observation is not None:
            # Known before our first action, so a hand we never act in (the
            # small blind folds to us) still updates the opponent model.
            self.me = observation.player_id

    def opp(self, pid):
        if pid not in self.opps:
            self.opps[pid] = Opp()
        return self.opps[pid]

    # ---- learning from finished hands ---------------------------------------
    def hand_finished(self, result):
        if self.me not in result.players:
            return
        oid = next(p for p in result.players if p != self.me)
        st = self.opp(oid)
        st.hands += 1
        streets = split_streets(result.action_history)
        raised_pre = False
        bet_streets = []
        for si, street in enumerate(streets):
            for i, e in enumerate(street):
                if e.player_id != oid:
                    continue
                a, facing = e.action, facing_raise(street, i)
                if si == 0:
                    if i == 0:
                        st.open_n += 1
                        st.open_r += isinstance(a, RaiseTo)
                    if facing:
                        st.faced_pre += 1
                        st.fold_pre += isinstance(a, Fold)
                        st.raise_pre += isinstance(a, RaiseTo)
                    if isinstance(a, RaiseTo):
                        raised_pre = True
                else:
                    if facing:
                        st.faced_post += 1
                        st.fold_post += isinstance(a, Fold)
                    if isinstance(a, RaiseTo):
                        st.agg += 1
                        bet_streets.append(si)
                    else:
                        st.passive += not isinstance(a, Fold)
        if any(isinstance(e.action, (Call, RaiseTo)) for e in streets[0]
               if e.player_id == oid):
            st.vpip += 1

        shown = parse_cards(result.revealed_cards[result.players.index(oid)])
        if len(shown) != 2:
            return
        if raised_pre:
            st.shown_pre.append(PERCENTILE[hand_class(shown)])
        board = list(self.board)
        for si in set(bet_streets):
            b = board[:si + 2]
            if len(b) >= 3:
                st.shown_bets += 1
                st.shown_air += not has_something(shown, b)

    # ---- opponent range for the current hand ---------------------------------
    def range_weight(self, o, oid, streets):
        st = self.opp(oid)
        pre = streets[0]
        width = 1.0
        for i, e in enumerate(pre):
            if e.player_id != oid:
                continue
            facing = facing_raise(pre, i)
            if isinstance(e.action, RaiseTo):
                if not facing:
                    width = min(width, st.open_width())
                elif sum(isinstance(x.action, RaiseTo) for x in pre[:i]) > 1:
                    width = min(width, st.reraise_width() * 0.5)
                else:
                    width = min(width, st.reraise_width())
            elif isinstance(e.action, Call):
                if facing:
                    width = min(width, max(0.15, 1 - st.fold_pre_rate()))
                else:
                    width = min(width, 0.9)
        width = max(width, 0.03)

        board = list(o.board_cards)
        bluff_w = st.bluff_weight()
        call_w = 0.35 if st.fold_to_bet() > 0.3 else 0.7
        checks = []
        for si, street in enumerate(streets[1:], 1):
            b = board[:si + 2]
            if len(b) < 3:
                break
            mine = [e for e in street if e.player_id == oid]
            if any(isinstance(e.action, RaiseTo) for e in mine):
                checks.append((b, bluff_w))
            elif any(isinstance(e.action, Call) for e in mine):
                checks.append((b, call_w))

        cache = {}

        def weight(hole):
            key = tuple(sorted(hole))
            if key in cache:
                return cache[key]
            w = 1.0 if PERCENTILE[hand_class(hole)] <= width else 0.04
            for b, f in checks:
                if not has_something(list(hole), b):
                    w *= f
            cache[key] = w
            return w

        return weight

    def equity(self, o, weight, n=SAMPLES):
        rng = random.Random(f"{o.hand_id}:{o.seat}:{len(o.action_history)}")
        hole, board = list(o.private_cards), list(o.board_cards)
        known = set(hole + board)
        deck = [c for c in DECK if c not in known]
        need = 5 - len(board)
        score = done = tries = 0
        while done < n and tries < n * 8 and self.draws < MAX_DRAWS:
            if tries % CHECK_EVERY == 0 and self.budget.expired():
                break
            tries += 1
            self.draws += 1
            s = rng.sample(deck, 2 + need)
            if weight is not None and rng.random() > weight(s[:2]):
                continue
            full = board + s[2:]
            me, op = evaluate(hole + full), evaluate(s[:2] + full)
            score += 1 if me > op else 0.5 if me == op else 0
            done += 1
        if done < MIN_ACCEPTED:
            if self.budget.fired or self.draws >= MAX_DRAWS:
                # Out of time or work: no rerun. Use what we have, if enough.
                return score / done if done >= MIN_PARTIAL else None
            return self.equity(o, None, n) if weight is not None else 0.5
        return score / done

    # ---- actions ----------------------------------------------------------------
    def act(self, o, legal):
        self.me = o.player_id
        self.board = o.board_cards
        self.begin_decision()
        try:
            a = self.decide(o, legal)
        except DEADLINE_ERRORS:
            raise  # the arena's deadline: the referee must see it
        except Exception:
            a = None
        if a is None or not self.legal(o, a, legal):
            a = pick(legal, Check, Fold) or legal[0]
        return a

    def legal(self, o, a, legal):
        if a in legal:
            return True
        return (isinstance(a, RaiseTo) and o.min_raise_to is not None
                and o.min_raise_to <= a.amount <= o.max_raise_to)

    def raise_to(self, o, legal, target):
        lo, hi = o.min_raise_to, o.max_raise_to
        if lo is None or hi is None:
            return None
        if target >= 0.55 * hi:
            target = hi
        return RaiseTo(int(min(max(round(target), lo), hi)))

    def bet(self, o, legal, frac):
        size = frac * (o.pot + o.amount_to_call)
        return self.raise_to(o, legal, o.current_bet + size)

    def decide(self, o, legal):
        if len(o.players) != 2:
            return None
        oid = next(p.player_id for p in o.players if p.seat != o.seat)
        st = self.opp(oid)
        streets = split_streets(o.action_history)
        rng = random.Random(f"b:{o.hand_id}:{len(o.action_history)}")
        to, bb = o.amount_to_call, o.big_blind
        odds = to / (o.pot + to) if to else 0.0
        ip = o.seat == o.dealer_seat  # button acts last after the flop
        call = pick(legal, Call, Check)
        fold = pick(legal, Check, Fold)

        if o.street == "preflop":
            pre = streets[0]
            raises = sum(isinstance(e.action, RaiseTo) for e in pre)
            p = PERCENTILE[hand_class(o.private_cards)]

            if raises == 0 and to > 0:  # small blind, first in
                width = 0.75
                if st.fold_pre_rate() > 0.6:
                    width = 0.95
                elif st.reraise_width() > 0.3:
                    width = 0.6
                if p <= width:
                    return self.raise_to(o, legal, 2.5 * bb) or call
                return fold
            if raises == 0:  # big blind after a limp
                if p <= 0.3:
                    return self.raise_to(o, legal, 4 * bb) or call
                return fold

            eq = self.equity(o, self.range_weight(o, oid, streets))
            if eq is None:
                return None  # out of time before an estimate: act() falls back
            need = (0.58, 0.62, 0.55)[min(raises, 3) - 1]
            if eq >= need:
                mult = (3.5 if ip else 4, 2.3, 99)[min(raises, 3) - 1]
                r = self.raise_to(o, legal, mult * o.current_bet)
                if r:
                    return r
            if (raises == 1 and st.fold_pre_rate() > 0.55 and p <= 0.45
                    and rng.random() < 0.4):
                r = self.raise_to(o, legal, (3.5 if ip else 4) * o.current_bet)
                if r:
                    return r
            realize = 0.9 if ip else 0.8
            return call if eq * realize >= odds else fold

        eq = self.equity(o, self.range_weight(o, oid, streets))
        if eq is None:
            return None  # out of time before an estimate: act() falls back
        folds = st.fold_to_bet()
        station = folds < 0.25
        river = o.street == "river"
        last_raiser = next((e.player_id for e in reversed(streets[0])
                            if isinstance(e.action, RaiseTo)), None)
        aggressor = last_raiser == o.player_id

        if not to:
            if eq >= 0.72:
                frac = 1.0 if river and eq >= 0.85 else 0.8 if station else 0.66
                return self.bet(o, legal, frac) or fold
            if eq >= 0.58:
                return self.bet(o, legal, 0.45) or fold
            if station:
                return fold
            chance = 0.0
            if o.street == "flop" and aggressor:
                chance = 0.35 + 0.4 * folds
            elif eq < 0.4 or (not river and eq < 0.5):
                chance = max(0.0, folds - 0.3) * (1.3 if ip else 0.9)
            if rng.random() < chance:
                return self.bet(o, legal, 0.5) or fold
            return fold

        strong = 0.88 if river else 0.82
        if eq >= strong:
            r = self.bet(o, legal, 0.8)
            if r:
                return r
        adj = eq if river or ip else eq * 0.93
        return call if adj >= odds else fold


def pick(legal, *types):
    for t in types:
        for a in legal:
            if isinstance(a, t):
                return a
    return None


def create_agent():
    return HeadsUpAgent()
