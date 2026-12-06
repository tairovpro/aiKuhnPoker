"""Multiway showdown equity and call EV for the ring agent.

``showdown_equity`` estimates our share of the pot at showdown against every
opponent still in the hand (all-in players included), each holding a
uniformly random hand: the controlled experiment, with no hand reading yet.
Each Monte Carlo draw deals every opponent two cards and the missing board
cards from the unseen deck, all without replacement, and scores 1 for an
outright win, 0 for a loss and 1/k for a k-way tie. Hands are ranked by
``cards.evaluate``, which matched PokerKit in 60,000 audit comparisons, so
board-only hands, kickers, straights, flushes and full houses are all
handled by one validated evaluator. Heads-up on the river the equity is exact:
all 990 opponent hands are enumerated.

The random stream is seeded from the public state, so a decision is
reproducible. Work is bounded by ``MAX_DRAWS`` draws and by the decision's
wall-clock budget (see ``safeguards.py``).

``call_ev`` is the value of calling if the hand then goes straight to
showdown: ``equity * (pot + cost) - cost``, where ``pot`` already includes
the bet we face and ``cost`` is what calling actually costs (never more than
our stack). It assumes one pot that every live player is eligible for, and
no betting after the call:

* With the arena's equal 200-chip stacks no side pot can form (a called
  all-in leaves every caller all-in), so the single pot holds.
* "No more betting" holds only when ``closes_betting`` is true: on the river
  with nobody left to act after us, or when every opponent is already all-in,
  or when our call puts us all-in. Before that, later streets and players
  still to act can add bets in either direction, and the formula is only an
  approximation; the ring agent then asks for a margin.
"""

import random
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
        cards = rng.sample(deck, dealt + need)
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


def call_cost(o):
    """What calling actually costs: the amount to call, capped at our stack."""
    return min(o.amount_to_call, o.players[o.seat].stack)


def call_ev(equity, pot, cost):
    """Chips won by calling if the hand then goes straight to showdown."""
    return equity * (pot + cost) - cost


def live_opponents(o):
    """Opponents still in the hand, all-in players included."""
    return [p for p in o.players if p.seat != o.seat and not p.folded]


def closes_betting(o):
    """True when calling now ends all betting for this hand: nobody can act
    after our call, on this street or a later one."""
    me = o.players[o.seat]
    others = live_opponents(o)
    if not others or all(p.all_in for p in others):
        return True
    if o.amount_to_call >= me.stack:
        return True  # our call puts us all-in
    top = me.committed + o.amount_to_call
    pending = [p for p in others if not p.all_in and p.committed < top]
    return o.street == "river" and not pending
