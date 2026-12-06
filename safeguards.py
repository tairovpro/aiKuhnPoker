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
"""

try:
    from arena.match.timeout import ActionTimeoutError
except ImportError:  # pragma: no cover - an arena without this module
    ActionTimeoutError = TimeoutError

# Both, in case a later arena stops deriving its class from TimeoutError.
DEADLINE_ERRORS = (ActionTimeoutError, TimeoutError)
