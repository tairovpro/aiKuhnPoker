"""Betting rounds recovered from the public action history.

``HandResult.action_history`` (like ``Observation.action_history``) lists every
public action of a hand in order as (seat, player_id, action). It has no
street markers and no blind posts. The rounds can be recovered exactly by
replaying the betting rules: the two seats after the button post the blinds
(heads-up the button posts the small blind), and a round ends when every
player who can still act has acted since the last raise. That needs only the
starting stacks, the button and the blinds, which every ``new_hand``
observation gives (a player's starting stack is ``stack + committed`` there).
``RaiseTo(amount)`` is the player's total bet on the current street.
"""


def blind_seats(n, dealer):
    """(small blind seat, big blind seat) for ``n`` players."""
    if n == 2:
        return dealer, (dealer + 1) % 2
    return (dealer + 1) % n, (dealer + 2) % n


def split_rounds(history, stacks, dealer, small_blind, big_blind):
    """The betting rounds of a hand: a list of lists of actions, preflop first.

    Rounds with no action (after an all-in, nobody can bet) are not listed.
    """
    n = len(stacks)
    remaining = list(stacks)
    bets = [0] * n
    for seat, blind in zip(blind_seats(n, dealer), (small_blind, big_blind),
                           strict=True):
        posted = min(blind, remaining[seat])
        bets[seat] += posted
        remaining[seat] -= posted
    folded = [False] * n
    current = max(bets)
    to_act = {s for s in range(n) if remaining[s] > 0}
    rounds = [[]]
    for e in history:
        seat, name = e.seat, type(e.action).__name__
        if name == "Fold":
            folded[seat] = True
        elif name == "RaiseTo":
            remaining[seat] -= e.action.amount - bets[seat]
            bets[seat] = e.action.amount
            current = max(current, bets[seat])
            to_act = {
                s for s in range(n) if s != seat and not folded[s] and remaining[s] > 0
            }
        elif name == "Call":
            paid = min(current - bets[seat], remaining[seat])
            bets[seat] += paid
            remaining[seat] -= paid
        to_act.discard(seat)
        rounds[-1].append(e)
        if not to_act:  # the round is over; the next one starts empty
            bets, current = [0] * n, 0
            to_act = {s for s in range(n) if not folded[s] and remaining[s] > 0}
            if len(to_act) < 2 or sum(not f for f in folded) < 2:
                to_act = set()  # no more betting: hand over or all-in runout
            rounds.append([])
    return [r for r in rounds if r]


def preflop_actions(history, stacks, dealer, small_blind, big_blind):
    """The first betting round's actions (empty if nobody acted)."""
    rounds = split_rounds(history, stacks, dealer, small_blind, big_blind)
    return rounds[0] if rounds else []
