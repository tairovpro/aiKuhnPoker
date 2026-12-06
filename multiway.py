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

from cards import DECK, evaluate
from safeguards import CHECK_EVERY

MAX_DRAWS = 600  # deterministic work limit per estimate (SE <= 0.021)
MIN_DRAWS = 100  # fewer when the clock fires: no estimate


def showdown_equity(hole, board, opponents, seed, budget, max_draws=MAX_DRAWS):
    """(equity, draws): our expected share of the pot at showdown against
    ``opponents`` uniformly random hands, or (None, draws) when the budget
    ran out before ``MIN_DRAWS`` draws."""
    hole, board = list(hole), list(board)
    if opponents <= 0:
        return 1.0, 0
    known = set(hole + board)
    deck = [c for c in DECK if c not in known]
    need = 5 - len(board)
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


def _river_heads_up(hole, board, deck, budget):
    """Exact equity against one uniformly random hand on a complete board."""
    mine = evaluate(hole + board)
    score = 0.0
    total = 0
    for a, b in combinations(deck, 2):
        if total % CHECK_EVERY == 0 and budget.expired():
            return None, total
        score += pot_share(mine, (evaluate([a, b] + board),))
        total += 1
    return score / total, total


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
