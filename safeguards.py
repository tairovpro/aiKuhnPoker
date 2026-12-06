"""Reliability safeguards shared by the heads-up and ring agents.

The arena's deadline. On Linux and macOS the referee interrupts an agent that
is still deciding when the per-action deadline passes (500 ms by default) by
raising ``ActionTimeoutError`` inside the agent's own code. In both arena
versions this submission targets, 42a81e9 (pinned by the template) and 6fcd8d3
(the current tournament code), that class is defined in
``arena/match/timeout.py`` as a subclass of the built-in ``TimeoutError``, and
the referee catches exactly that class. An agent must let it through
(``except DEADLINE_ERRORS: raise`` ahead of any broad ``except Exception``), so
the referee records the timeout and plays its own fallback instead of ours.

Our own limits keep that deadline out of reach:

* a deterministic work limit: every simulation has a fixed maximum number of
  Monte Carlo draws per decision, the same on every machine, so decisions are
  reproducible;
* a secondary wall-clock budget, ``DECISION_BUDGET_S`` (150 ms) from the start
  of ``act``, read every ``CHECK_EVERY`` draws. It fires only on a machine slow
  enough to need it; the simulation then stops early and the agent uses the
  draws it already has, or its normal fallback action when it has too few.
"""

import time

try:
    from arena.match.timeout import ActionTimeoutError
except ImportError:  # pragma: no cover - an arena without this module
    ActionTimeoutError = TimeoutError

# Both, in case a later arena stops deriving its class from TimeoutError.
DEADLINE_ERRORS = (ActionTimeoutError, TimeoutError)

DECISION_BUDGET_S = 0.150  # internal deadline, far inside the arena's 500 ms
CHECK_EVERY = 16  # Monte Carlo draws between clock reads

clock = time.perf_counter  # tests replace this to simulate a slow machine


class Budget:
    """Wall-clock allowance for one decision, counted from its creation."""

    def __init__(self, seconds=DECISION_BUDGET_S):
        self.deadline = clock() + seconds
        self.fired = False

    def expired(self):
        if not self.fired and clock() >= self.deadline:
            self.fired = True
        return self.fired
