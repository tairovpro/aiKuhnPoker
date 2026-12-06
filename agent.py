"""Team agent: heads-up tables go to HeadsUpAgent, bigger tables to the 6-9 agent."""

import importlib.util
from pathlib import Path

from headsup_table import HeadsUpAgent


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

