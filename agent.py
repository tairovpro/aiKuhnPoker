"""Team agent: heads-up tables go to HeadsUpAgent, bigger tables to the 6-9 agent.

The arena imports every team's agent.py into one Python process. A helper
imported by bare name (``from cards import ...``) is cached in ``sys.modules``
under that name and shared with every other submission, so another team's
``cards.py`` could shadow ours, or ours could shadow theirs, and a submission
would fail to load. Our helpers are therefore executed from this directory
under team-unique module names, and ``sys.modules`` is restored afterwards.
"""

import importlib.util
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_PREFIX = "djmm_holdem_"
# Bare names our helper files use when they import each other.
_SIBLINGS = (
    "cards",
    "safeguards",
    "multiway",
    "history",
    "headsup_table",
    "table_reader",
    "bluffing",
)
_RING = "6to9table"  # the 3-9 seat agent; optional


def _load_local(*names):
    """Execute helper files from this directory as fresh, team-private modules.

    They load in the order given. While they load, each helper is also visible
    under its bare name, so a sibling import such as ``from cards import
    evaluate`` binds our file. Afterwards every bare name touched here gets its
    previous ``sys.modules`` entry back (possibly another team's, or none).
    """
    touched = dict.fromkeys((*_SIBLINGS, *names))
    saved = {name: sys.modules.pop(name, None) for name in touched}
    loaded = {}
    try:
        for name in names:
            spec = importlib.util.spec_from_file_location(
                _PREFIX + name, _HERE / f"{name}.py"
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[_PREFIX + name] = module
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[name] = module
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    return loaded


_MODULES = _load_local(
    "cards",
    "safeguards",
    "multiway",
    "history",
    "headsup_table",
    *([_RING] if (_HERE / f"{_RING}.py").exists() else []),
)
HeadsUpAgent = _MODULES["headsup_table"].HeadsUpAgent


def _load_ring_agent():
    ring = _MODULES.get(_RING)
    return ring.create_agent() if ring is not None else None


class TeamAgent:
    def __init__(self):
        self.hu = HeadsUpAgent()
        self.ring = _load_ring_agent()

    def pick(self, n):
        return self.hu if n == 2 or self.ring is None else self.ring

    def _broadcast(self, hook, value):
        for agent in (self.hu, self.ring):
            callback = getattr(agent, hook, None)
            if callable(callback):
                callback(value)

    def new_match(self, context):
        # MatchContext does not say how many seats the match has, so both
        # sub-agents hear about it; match_finished mirrors that.
        self._broadcast("new_match", context)

    def match_finished(self, result):
        self._broadcast("match_finished", result)

    def new_hand(self, observation):
        agent = self.pick(len(observation.players))
        if hasattr(agent, "new_hand"):
            agent.new_hand(observation)

    def act(self, observation, legal_actions):
        return self.pick(len(observation.players)).act(observation, legal_actions)

    def hand_finished(self, result):
        agent = self.pick(len(result.players))
        if hasattr(agent, "hand_finished"):
            agent.hand_finished(result)


def create_agent():
    return TeamAgent()
