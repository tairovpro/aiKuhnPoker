"""Regression tests for the Phase 2A reliability safeguards."""

import pytest
from arena import Call, Check
from arena.match import referee
from arena.match.runner import run_match
from arena.match.timeout import ActionTimeoutError
from conftest import (
    CallingAgent,
    decision,
    heads_up_flop,
    is_legal,
    six_seat_preflop,
)

DEADLINES = [ActionTimeoutError("simulated SIGALRM"), TimeoutError("deadline")]


def boom(error):
    def raise_it(*args, **kwargs):
        raise error

    return raise_it


# ---- the arena's deadline must reach the referee ------------------------------
def test_deadline_errors_include_the_class_the_referee_catches(loaded):
    module, _ = loaded
    safeguards = module._MODULES["safeguards"]
    assert referee.ActionTimeoutError in safeguards.DEADLINE_ERRORS
    assert issubclass(referee.ActionTimeoutError, TimeoutError)


@pytest.mark.parametrize("error", DEADLINES, ids=type)
def test_heads_up_lets_the_deadline_through(loaded, monkeypatch, error):
    module, team = loaded
    o, legal = decision(heads_up_flop())
    monkeypatch.setattr(module._MODULES["headsup_table"], "evaluate", boom(error))
    with pytest.raises(type(error)):
        team.act(o, legal)


def test_heads_up_still_falls_back_on_other_errors(loaded, monkeypatch):
    module, team = loaded
    hand = heads_up_flop()
    o, legal = decision(hand)
    monkeypatch.setattr(
        module._MODULES["headsup_table"], "evaluate", boom(ValueError("bug"))
    )
    action = team.act(o, legal)
    assert isinstance(action, Check) and is_legal(hand, action)


@pytest.mark.parametrize("error", DEADLINES, ids=type)
def test_ring_lets_the_deadline_through(loaded, monkeypatch, error):
    _, team = loaded
    o, legal = decision(six_seat_preflop())
    monkeypatch.setattr(team.ring, "pre", boom(error))
    with pytest.raises(type(error)):
        team.act(o, legal)


def test_ring_still_falls_back_on_other_errors(loaded, monkeypatch):
    _, team = loaded
    hand = six_seat_preflop()
    o, legal = decision(hand)
    monkeypatch.setattr(team.ring, "pre", boom(ValueError("bug")))
    action = team.act(o, legal)
    assert isinstance(action, Call) and is_legal(hand, action)


@pytest.mark.parametrize("seats", [2, 6])
def test_referee_records_a_timeout_not_our_fallback(loaded, seats):
    """Simulate the POSIX alarm firing mid-decision in a real match."""
    _, team = loaded
    alarm = boom(ActionTimeoutError("simulated SIGALRM"))
    team.hu.equity = alarm  # heads-up: interrupt the Monte Carlo
    team.ring.post = alarm  # ring: interrupt any postflop decision
    team.ring.pre = alarm  # ... and preflop
    agents = {"hero": team, **{f"v{i}": CallingAgent() for i in range(seats - 1)}}
    result = run_match(
        agents, game="holdem", hands=12, seed=5, action_timeout_seconds=0.5
    )
    i = result.players.index("hero")
    assert result.timeouts[i] > 0
    assert result.crashes[i] == 0 and result.invalid_actions[i] == 0
