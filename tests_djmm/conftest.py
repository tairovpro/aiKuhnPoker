"""Shared helpers for the DJMM regression tests.

Run with ``python -m pytest tests_djmm`` from the repository root, in an
environment where the arena is installed. The template's validator collects
only ``tests/``, so these tests never run as part of the official check, and
tests that need nine seats skip themselves on the template-pinned arena.
"""

import importlib.util
import itertools
import shutil
from pathlib import Path

import pytest
from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand

ROOT = Path(__file__).resolve().parents[1]
_loads = itertools.count()


def load_agent_module():
    """Execute agent.py the way the arena does: a fresh module every time."""
    name = f"djmm_agent_under_test_{next(_loads)}"
    spec = importlib.util.spec_from_file_location(name, ROOT / "agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stage_submission(destination):
    """Copy the top-level Python files and metadata into ``destination``.

    The arena's loader parses every JSON file under the submission directory,
    so tests load a staged copy rather than the working tree (whose ``.work/``
    holds benchmark output).
    """
    for path in ROOT.iterdir():
        if path.is_file() and (
            path.suffix == ".py" or path.name in ("metadata.json", "requirements.txt")
        ):
            shutil.copy2(path, destination / path.name)
    return destination


@pytest.fixture
def loaded():
    """(agent module, fresh TeamAgent)."""
    module = load_agent_module()
    return module, module.create_agent()


def play(hand, *actions):
    """Apply each action for whichever seat is to act."""
    for action in actions:
        hand.apply_action(hand.current_player, action)
    return hand


def decision(hand):
    seat = hand.current_player
    return hand.observe(seat), hand.legal_actions(seat)


def heads_up_flop(seed=7):
    """Heads-up hand on the flop with seat 0 (big blind, 'hero') to act."""
    hand = HoldemHand(["hero", "villain"], seed=seed, hand_id=f"hu-flop-{seed}")
    play(hand, Call(), Check())  # the small blind limps, the big blind checks
    assert hand.current_player == 0
    return hand


def six_seat_preflop(seed=11):
    hand = HoldemHand(
        [f"p{i}" for i in range(6)], seed=seed, hand_id=f"ring-pre-{seed}"
    )
    assert hand.current_player == 2  # first to act preflop
    return hand


class CallingAgent:
    """Opponent for match tests: checks when it can, otherwise calls."""

    def act(self, observation, legal_actions):
        for kind in (Check, Call, Fold):
            for action in legal_actions:
                if isinstance(action, kind):
                    return action
        return legal_actions[0]


def is_legal(hand, action):
    return isinstance(action, Check | Call | Fold | RaiseTo) and hand.is_legal_action(
        action
    )
