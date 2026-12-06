"""Regression tests for the Phase 2A reliability safeguards."""

import itertools

import pytest
from arena import Call, Check, Fold
from arena.api.results import MatchContext, MatchResult
from arena.games.holdem import HoldemHand
from arena.match import referee
from arena.match.runner import run_match
from arena.match.timeout import ActionTimeoutError
from conftest import (
    CallingAgent,
    decision,
    heads_up_flop,
    is_legal,
    play,
    six_seat_preflop,
    stage_submission,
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


# ---- work limit and wall-clock budget -------------------------------------------
def test_a_normal_decision_stays_inside_both_limits(loaded):
    module, team = loaded
    hand = heads_up_flop()
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert is_legal(hand, action)
    assert not team.hu.budget.fired
    assert 0 < team.hu.draws <= module._MODULES["headsup_table"].MAX_DRAWS


def test_work_limit_covers_the_unweighted_rerun(loaded):
    module, team = loaded
    max_draws = module._MODULES["headsup_table"].MAX_DRAWS
    o, _ = decision(heads_up_flop())
    team.hu.begin_decision()
    eq = team.hu.equity(o, lambda hole: 0.0)  # every weighted draw is rejected
    assert 0.0 <= eq <= 1.0
    assert team.hu.draws == max_draws  # 4000 rejected draws + the 500-draw rerun
    # The decision's work is spent, so another simulation is refused outright.
    assert team.hu.equity(o, None) is None
    assert team.hu.draws == max_draws


def test_slow_clock_stops_the_simulation_and_act_still_answers(loaded, monkeypatch):
    module, team = loaded
    safeguards = module._MODULES["safeguards"]
    ticks = itertools.count()
    monkeypatch.setattr(safeguards, "clock", lambda: 0.05 * next(ticks))
    hand = heads_up_flop()
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert is_legal(hand, action)
    assert team.hu.budget.fired
    assert team.hu.draws <= 3 * safeguards.CHECK_EVERY


def test_clock_firing_before_any_draw_means_the_safe_fallback(loaded, monkeypatch):
    module, team = loaded
    safeguards = module._MODULES["safeguards"]
    ticks = itertools.count()
    monkeypatch.setattr(safeguards, "clock", lambda: 1.0 * next(ticks))
    hand = heads_up_flop()
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert team.hu.draws == 0 and team.hu.budget.fired
    assert isinstance(action, Check) and is_legal(hand, action)

# ---- lifecycle hooks ----------------------------------------------------------------
CONTEXT = MatchContext(game="holdem", match_id="m1", player_id="hero", hands=3, seed=1)
RESULT = MatchResult(
    game="holdem",
    match_id="m1",
    seed=1,
    hands=3,
    players=("hero", "villain"),
    total_payouts=(4, -4),
    timeouts=(0, 0),
    invalid_actions=(0, 0),
    crashes=(0, 0),
)


class Spy:
    def __init__(self):
        self.calls = []

    def new_match(self, context):
        self.calls.append(("new_match", context))

    def match_finished(self, result):
        self.calls.append(("match_finished", result))


def test_lifecycle_hooks_reach_both_sub_agents(loaded):
    _, team = loaded
    team.hu, team.ring = Spy(), Spy()
    team.new_match(CONTEXT)
    team.match_finished(RESULT)
    expected = [("new_match", CONTEXT), ("match_finished", RESULT)]
    assert team.hu.calls == expected and team.ring.calls == expected


def test_lifecycle_hooks_are_safe_without_sub_agent_hooks(loaded):
    _, team = loaded
    team.new_match(CONTEXT)  # neither real sub-agent defines the hooks
    team.match_finished(RESULT)


def test_arena_loader_forwards_lifecycle_hooks(tmp_path, monkeypatch):
    from arena.submissions import load_submission

    agent = load_submission(stage_submission(tmp_path)).agent
    team = getattr(agent, "delegate", agent)
    spies = Spy(), Spy()
    monkeypatch.setattr(team, "hu", spies[0])
    monkeypatch.setattr(team, "ring", spies[1])
    agent.new_match(CONTEXT)
    agent.match_finished(RESULT)
    assert all(len(spy.calls) == 2 for spy in spies)

# ---- heads-up identity -------------------------------------------------------------
def test_new_hand_sets_heads_up_identity(loaded):
    _, team = loaded
    hand = HoldemHand(["villain", "hero"], seed=3, hand_id="hu-id")
    team.new_hand(hand.observe(1))
    assert team.hu.me == "hero"


def test_a_hand_we_never_act_in_still_teaches_the_opponent_model(loaded):
    _, team = loaded
    hand = HoldemHand(["hero", "villain"], seed=3, hand_id="hu-fold")
    team.new_hand(hand.observe(0))  # hero is the big blind (seat 0)
    play(hand, Fold())  # the small blind folds at once; hero never acts
    team.hand_finished(hand.result())
    stats = team.hu.opps["villain"]
    assert (stats.hands, stats.open_n, stats.open_r) == (1, 1, 0)