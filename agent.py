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
_SIBLINGS = ("cards", "headsup_table", "table_reader", "bluffing")


def _load_local(*names):
    """Execute helper files from this directory as fresh, team-private modules.

    While they load, each helper is also visible under its bare name, so a
    sibling import such as ``from cards import evaluate`` binds our file. The
    previous ``sys.modules`` entries (possibly another team's) are restored.
    """
    saved = {name: sys.modules.pop(name, None) for name in _SIBLINGS}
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


HeadsUpAgent = _load_local("cards", "headsup_table")["headsup_table"].HeadsUpAgent


def _load_ring_agent():
    path = Path(__file__).with_name("6to9table.py")
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("table6to9", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.create_agent()


class TeamAgent:
    def __init__(self):
        self.hu = HeadsUpAgent()
        self.ring = _load_ring_agent()

    def pick(self, n):
        return self.hu if n == 2 or self.ring is None else self.ring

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
