"""Multiway showdown equity and call classification for the ring agent.

``showdown_equity`` estimates our share of the pot at showdown against every
opponent still in the hand (all-in players included, folded players
excluded), each holding a uniformly random hand. Each Monte Carlo draw deals
every opponent two cards and the missing board cards from the unseen deck,
all without replacement, and scores 1 for an outright win, 0 for a loss and
1/k for a k-way tie. Hands are ranked by ``cards.evaluate``, which matched
PokerKit in 60,000 audit comparisons, so board-only hands, kickers,
straights, flushes and full houses are all handled by one validated
evaluator. Heads-up on the river the equity is exact: all 990 opponent hands
are enumerated. The random stream is seeded from the public state, so a
decision is reproducible; work is bounded by ``MAX_DRAWS`` draws and by the
decision's wall-clock budget (``safeguards.py``).

``classify_call`` describes what calling the current bet does, from public
information only (``Observation.players`` gives each player's total chips
committed this hand, remaining stack, folded and all-in flags):

* ``cost``: what calling actually costs, never more than our stack; the call
  is *partial* when our stack is smaller than the amount to call;
* ``eligible_pot``: the chips we can win if we call and win, the sum over
  every player (folded ones included) of their contribution capped at our own
  total after the call. A player's chips above our total form a side pot we
  cannot win;
* ``pending``: opponents who can still act in this betting round after our
  call (they have chips and have not matched the bet, or hold the big
  blind's preflop option);
* ``terminal``: no chip can enter the pot we contest after our call. That
  needs the round to close (nobody pending) and, unless calling puts us
  all-in, no later street with two players able to bet: the river, or every
  opponent all-in. When we are all-in, later betting among the others can
  only build side pots we are not part of.

``call_ev(equity, eligible_pot, cost) = equity * eligible_pot - cost`` is the
value of calling when the call is terminal. It still assumes every opponent
reaches showdown; an opponent who later folds in a side-pot fight can only
raise our share, so the formula is conservative there. In every non-terminal
spot the agent must not treat it as exact.
"""

import random
from dataclasses import dataclass
from itertools import combinations

from cards import DECK, PERCENTILE, evaluate, hand_class
from safeguards import CHECK_EVERY

MAX_DRAWS = 600  # deterministic work limit per estimate (SE <= 0.021)
MIN_DRAWS = 100  # fewer when the clock fires: no estimate


def showdown_equity(
    hole, board, opponents, seed, budget, max_draws=MAX_DRAWS, widths=None
):
    """(equity, draws): our expected share of the pot at showdown against
    ``opponents`` uniformly random hands, or (None, draws) when the budget
    ran out before ``MIN_DRAWS`` draws.

    ``widths`` (optional, one per opponent) narrows an opponent's hand to the
    best ``width`` share of starting hands (see ``range_hands``); 1.0 means a
    uniformly random hand. Without narrower widths the computation is exactly
    the uniform one (same random stream, same result)."""
    hole, board = list(hole), list(board)
    if opponents <= 0:
        return 1.0, 0
    known = set(hole + board)
    deck = [c for c in DECK if c not in known]
    need = 5 - len(board)
    if widths is not None and any(w < 1.0 for w in widths):
        ranged = [range_hands(w, known) if w < 1.0 else None for w in widths]
        return _ranged_equity(hole, board, deck, need, ranged, seed, budget, max_draws)
    if need == 0 and opponents == 1:
        return _river_heads_up(hole, board, deck, budget)

    rng = random.Random(seed)
    dealt = 2 * opponents
    score = 0.0
    draws = 0
    while draws < max_draws:
        if draws % CHECK_EVERY == 0 and budget.expired():
            break
        cards = rng.sample(deck, dealt + need)  # without replacement
        full = board + cards[dealt:]
        score += pot_share(
            evaluate(hole + full),
            (evaluate(cards[i : i + 2] + full) for i in range(0, dealt, 2)),
        )
        draws += 1
    if draws < MIN_DRAWS and draws < max_draws:
        return None, draws
    return score / draws, draws


def pot_share(mine, theirs):
    """Our share of the pot: 0 if any opponent's hand beats ours, else 1/k
    where k counts the players tied for best, ourselves included. ``theirs``
    may be a lazy iterable; it is consumed only until an opponent wins."""
    sharing = 1
    for value in theirs:
        if value > mine:
            return 0.0
        if value == mine:
            sharing += 1
    return 1.0 / sharing


def _river_heads_up(hole, board, deck, budget, hands=None):
    """Exact equity against one uniformly random hand on a complete board, or
    against each hand of ``hands`` (a narrowed range) with equal weight."""
    mine = evaluate(hole + board)
    score = 0.0
    total = 0
    for a, b in hands if hands is not None else combinations(deck, 2):
        if total % CHECK_EVERY == 0 and budget.expired():
            return None, total
        score += pot_share(mine, (evaluate([a, b] + board),))
        total += 1
    return score / total, total


_BY_STRENGTH = []  # all 1,326 two-card hands, best first (built on first use)


def range_hands(width, known=()):
    """The best ``width`` share of the 1,326 starting hands, ranked by
    ``cards.PERCENTILE`` (heads-up equity against a random hand), without the
    hands that use a known card. Never empty unless every hand is blocked."""
    if not _BY_STRENGTH:
        _BY_STRENGTH.extend(
            sorted(combinations(DECK, 2), key=lambda h: PERCENTILE[hand_class(h)])
        )
    top = max(1, min(len(_BY_STRENGTH), round(width * len(_BY_STRENGTH))))
    return [h for h in _BY_STRENGTH[:top] if h[0] not in known and h[1] not in known]


def _ranged_equity(hole, board, deck, need, ranged, seed, budget, max_draws):
    """Monte Carlo equity when some opponents hold hands from a narrowed range
    (``ranged``: one list of allowed hands per opponent, None = uniform).
    A draw whose ranged hands collide is redrawn; if too few draws succeed,
    the uniform estimate is returned instead."""
    if len(ranged) == 1 and need == 0 and ranged[0]:
        return _river_heads_up(hole, board, deck, budget, ranged[0])
    ranged = [r or None for r in ranged]  # a fully blocked range: uniform
    uniform = sum(r is None for r in ranged)
    rng = random.Random(seed)
    score = 0.0
    draws = tries = 0
    while draws < max_draws and tries < 4 * max_draws:
        if tries % CHECK_EVERY == 0 and budget.expired():
            break
        tries += 1
        used, hands = set(), []
        for r in ranged:
            if r is not None:
                a, b = r[rng.randrange(len(r))]
                if a in used or b in used:
                    break
                used.update((a, b))
                hands.append([a, b])
        else:
            rest = [
                c for c in rng.sample(deck, 2 * len(ranged) + need) if c not in used
            ]
            hands += [rest[i : i + 2] for i in range(0, 2 * uniform, 2)]
            full = board + rest[2 * uniform : 2 * uniform + need]
            theirs = (evaluate(h + full) for h in hands)
            score += pot_share(evaluate(hole + full), theirs)
            draws += 1
    if draws < MIN_DRAWS and draws < max_draws:
        if budget.fired:
            return None, draws
        return showdown_equity(hole, board, len(ranged), seed, budget, max_draws)
    return score / draws, draws


def live_opponents(o):
    """Opponents still in the hand, all-in players included."""
    return [p for p in o.players if p.seat != o.seat and not p.folded]


@dataclass(frozen=True)
class CallSituation:
    cost: int
    partial: bool
    hero_all_in: bool
    eligible_pot: int
    pending: tuple
    round_closes: bool
    terminal: bool
    reason: str


def _big_blind_seat(o):
    n = len(o.players)
    return (o.dealer_seat + 1) % n if n == 2 else (o.dealer_seat + 2) % n


def classify_call(o):
    """What calling the current bet does; see the module docstring."""
    me = o.players[o.seat]
    others = live_opponents(o)
    cost = min(o.amount_to_call, me.stack)
    partial = o.amount_to_call > me.stack
    hero_all_in = cost == me.stack
    our_total = me.committed + cost
    eligible = sum(
        min(our_total if p.seat == o.seat else p.committed, our_total)
        for p in o.players
    )
    bet_total = me.committed + o.amount_to_call  # what matching the bet means
    pending = [p for p in others if not p.all_in and p.committed < bet_total]
    if o.street == "preflop" and bet_total <= o.big_blind:
        bb = _big_blind_seat(o)
        acted = any(e.seat == bb for e in o.action_history)
        if bb != o.seat and not acted and not o.players[bb].folded:
            pending.append(o.players[bb])  # the big blind keeps its option
    pending_ids = tuple(sorted({p.player_id for p in pending}))
    round_closes = not pending
    can_bet_later = [p for p in others if not p.all_in]
    if not round_closes:
        terminal, reason = False, "opponents still to act this round"
    elif hero_all_in:
        terminal, reason = True, "our call puts us all-in and closes the round"
    elif not can_bet_later:
        terminal, reason = True, "every opponent is all-in"
    elif o.street == "river":
        terminal, reason = True, "our call closes the river"
    else:
        terminal, reason = False, "later streets can still be bet"
    return CallSituation(
        cost=cost,
        partial=partial,
        hero_all_in=hero_all_in,
        eligible_pot=eligible,
        pending=pending_ids,
        round_closes=round_closes,
        terminal=terminal,
        reason=reason,
    )


def call_ev(equity, eligible_pot, cost):
    """Chips won by calling if the hand then goes straight to showdown."""
    return equity * eligible_pot - cost
