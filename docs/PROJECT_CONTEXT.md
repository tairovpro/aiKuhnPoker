# Project context: DJMM Texas Hold'em agent

CMSC 405 final project. This file records the facts the other documents rely
on: who owns what, which code and arena versions were used, the arena rules
that shape strategy, and how to reproduce every number. A fact marked
*probed* was measured by driving the arena's engine, not taken from
documentation.

## Goal and deadline

- Submit a reliable, explainable no-limit Hold'em agent that maximizes net
  chips and bb/100 against the class at 2-, 6- and 9-seat tables, with zero
  timeouts, invalid actions and crashes.
- Deadline: **December 6, 2026, 11:59 PM ET.**
- The submission template asks for the final work to be committed and pushed
  before the deadline. How this repository is collected is still open (see
  [Open questions](#open-questions)).

## Team ownership

| Member | Owns |
| :--- | :--- |
| Jonah | `6to9table.py` (3 to 9 seats) |
| Mukhammed | `headsup_table.py`, `cards.py`, `agent.py` |
| Dalton | `bluffing.py`, `table_reader.py` |
| Max | mathematical optimization, integration, validation, performance (`benchmarks/`, `tools/`, `docs/`) |

## Repositories and versions

| What | Where | Version used |
| :--- | :--- | :--- |
| Team repository | https://github.com/tairovpro/aiKuhnPoker | `main` = `e0e23a3` (the Phase 1 baseline); Phase 1 work is on `feature/math-integration` (pull request 2), Phase 2 on `feature/phase2-multiway` |
| Arena (tournament code) | https://github.com/grieggs/AIPokerArena | `6fcd8d3c84199ce27bf7f4396e981ba380cb33e2` (`main`, 2026-12-02), 2 to 9 seats |
| Submission template | https://github.com/DrGrieggs/PokerAgentSubmissionTemplate | `c3091ae988c6b36f9b1f64586cb14074f932ce4a` (2026-12-02) |
| Arena pinned by the template's `requirements-dev.txt`, used by its `validate_submission.py` | same arena repository | `42a81e9515fbf5111a555dec0445f41e148d6c8a`, 2 to 6 seats only |

The only other branch, `origin/heads-up-table` (`0d06255`), was merged into
`main` by pull request 1 (merge commit `9bcdfbc`).

The official validator therefore cannot exercise a 9-seat table. 9-seat play
is covered by the benchmark on arena `6fcd8d3`.

## Files in the submission

The repository root is the submission directory: the arena loads `agent.py`
and `metadata.json` from it.

| File | Role | Used at runtime |
| :--- | :--- | :--- |
| `agent.py` | `create_agent()` returns `TeamAgent`, which sends 2-seat hands to `HeadsUpAgent` and 3+ seats to `RangeChartAgent`; loads every helper below under a team-private name | yes |
| `headsup_table.py` | `HeadsUpAgent`: opponent model, Monte Carlo equity against the opponent's range, pot odds | yes, as `djmm_holdem_headsup_table` |
| `cards.py` | 7-card hand evaluator, heads-up preflop ranking (`HU_ORDER`, `PERCENTILE`) | yes, as `djmm_holdem_cards` |
| `6to9table.py` | `RangeChartAgent`: positional preflop charts; after the flop, multiway equity against the price of calling (Phase 2) | yes, as `djmm_holdem_6to9table` |
| `multiway.py` | multiway showdown equity, terminal call EV, when a call ends the betting (Phase 2) | yes, as `djmm_holdem_multiway` |
| `safeguards.py` | the arena's timeout class to re-raise, the 150 ms decision budget (Phase 2) | yes, as `djmm_holdem_safeguards` |
| `table_reader.py` | `TableReader`: per-player profiles, board texture, fold probabilities | **no** |
| `bluffing.py` | `Bluffer`: EV-based bluff choice and frequency control | **no** |
| `KingStrategy`, `jackfunction.py`, `queen_agent.py`, `math strategy.py` | earlier Kuhn-poker assignments | no |
| `metadata.json` | team `DJMM`, agent `DJMM Holdem`, game `holdem`, version `0.1.0` | parsed by the loader |
| `requirements.txt` | no extra packages | n/a |
| `benchmarks/`, `tools/`, `docs/`, `tests_djmm/` | measurement, audit and submission tooling, results, these documents, our regression tests | no |

## Arena rules that matter for strategy

Read from the source of arena `6fcd8d3`, or *probed*.

- **Game.** No-limit Hold'em refereed by PokerKit 0.7.8. Every hand starts
  with 200 chips per player (100 big blinds), blinds 1/2, no ante
  (`src/arena/games/holdem.py:45-48`). Stacks reset every hand, so the
  effective stack is always 100 bb when a hand starts.
- **Equal stacks.** A called all-in leaves every caller all-in: betting stops
  and no side pot can form.
- **Seating** (*probed*). Seats rotate every hand. Heads-up, `dealer_seat` is
  1: that seat posts the small blind and acts first preflop, and seat 0 (big
  blind) acts first after the flop. With 3 or more seats, seat 0 is the small
  blind, seat 1 the big blind, seat 2 acts first preflop and the button is
  seat n-1.
- **Score.** bb/100 = 100 x chips / (2 x hands); the big blind is 2 chips.
- **Deadline.** 500 ms per Hold'em action unless `--timeout-ms` is given
  (`scripts/run_tournament.py:101-105`). On Linux and macOS the arena
  interrupts a slow agent with SIGALRM, which raises `ActionTimeoutError` (a
  `TimeoutError`) *inside the agent's own code*. On Windows the call runs to
  completion and is rejected afterwards if it was late
  (`src/arena/match/timeout.py:15-54`).
- **Faults.** A timeout, an exception or an illegal action is counted against
  the agent, and the referee plays check, else call, else fold for it
  (`src/arena/match/referee.py:157-190, 219-225`). An exception in
  `new_hand`, `hand_finished` or another callback counts as a crash.
- **Lifecycle.** `new_match(context)`, `new_hand(observation)`,
  `act(observation, legal_actions)`, `hand_finished(result)`,
  `match_finished(result)`. Only `act` is required; the others are called
  only if the agent defines them (`src/arena/submissions.py:201-236`).
- **Loading.** `scripts/run_tournament.py` imports every team's `agent.py`
  into one Python process. The submission directory is on `sys.path` only
  while it is being imported (`src/arena/submissions.py:332-340`). A fresh
  agent is loaded for every match (`scripts/run_tournament.py:155`), so
  nothing learned survives from one match to the next. A submission that
  fails to load stops the whole tournament (`scripts/run_tournament.py:123,
  211`).
- **JSON.** The loader parses every `.json` file in the submission tree
  strictly: duplicate keys, `NaN` and `Infinity` are errors
  (`src/arena/submissions.py:300-301`). Results in this repository are kept
  as CSV and Markdown for that reason.
- **Hand results.** `HandResult` carries no board. Revealed hands arrive as
  text such as `KING OF SPADES (Ks)DEUCE OF SPADES (2s)`. PokerKit mucks some
  losing hands: in the audit, 88.2% of hands that reached showdown were
  revealed.

## Tournament scale used for benchmarks

The arena's defaults (`--hands 1000 --rounds 6`, every feasible table size)
with 10 teams give, per master seed:

| Table size | Matches | Hands per match | Hands per team |
| ---: | ---: | ---: | ---: |
| 2 | 30 | 171 | 1026 |
| 6 | 30 | 57 | 1026 |
| 9 | 60 | 19 | 1026 |

That is 120 matches and 3078 hands for each team per seed. The real field
size and hand counts are the instructor's choice.

## Environment

| Item | Value |
| :--- | :--- |
| Machine | Windows 11 Home 10.0.26200, AMD Ryzen 9 7945HX (16 cores, 32 threads), 31.2 GB RAM |
| Python | CPython 3.12.16, installed by uv |
| uv | 0.13.13, installed with pip into `.work/bootstrap` (a venv of the system Python 3.13.0) |
| Arena environment | `uv sync --extra dev --python 3.12 --locked` in the arena clone: PokerKit 0.7.8, pytest 9.1.1, ruff 0.16.5; `uv.lock` sha256 `52ccfe02a7b784a2b2c84cb815cec9432983722a468b8cf0a74ecb8246434ec9` |
| Template environment | template `requirements-dev.txt`: pytest 8.4.2, ruff 0.17.6, arena `42a81e9` |

Every project file stays under `D:\GitHub\aiKuhnPoker`. Scratch space is
`.work/`, ignored through `.git/info/exclude` so `.gitignore` is unchanged. It
holds the arena and template clones (`.work/external`), the uv cache and
Python installs, virtual environments, raw benchmark output
(`.work/bench-runs`) and temporary files.

## Reproducing

PowerShell, from the repository root. One-time setup:

```powershell
$w = "$PWD\.work"
$env:UV_CACHE_DIR = "$w\uv-cache"; $env:UV_PYTHON_INSTALL_DIR = "$w\uv-python"
$env:TEMP = "$w\tmp"; $env:TMP = "$w\tmp"
git clone https://github.com/grieggs/AIPokerArena.git .work/external/AIPokerArena
git -C .work/external/AIPokerArena checkout 6fcd8d3c84199ce27bf7f4396e981ba380cb33e2
git clone https://github.com/DrGrieggs/PokerAgentSubmissionTemplate.git .work/external/PokerAgentSubmissionTemplate
git -C .work/external/PokerAgentSubmissionTemplate checkout c3091ae988c6b36f9b1f64586cb14074f932ce4a
python -m venv .work/bootstrap
.work/bootstrap/Scripts/python.exe -m pip install uv==0.13.13
$uv = "$w\bootstrap\Scripts\uv.exe"
& $uv python install 3.12 --no-bin
Push-Location .work/external/AIPokerArena; & $uv sync --extra dev --python 3.12 --locked; Pop-Location
$py = "$w\external\AIPokerArena\.venv\Scripts\python.exe"
```

The checks, each on a committed revision (`HEAD` or any hash):

```powershell
# Official validator: the template plus this repository at --rev, in a fresh uv venv
& $py tools/validate_official.py --template .work/external/PokerAgentSubmissionTemplate --uv $uv --rev HEAD --out .work/validation/HEAD

# Field benchmark: 10 seeds against the arena's nine random agents
& $py benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev HEAD --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --raw-dir .work/bench-runs/NAME --results .work/bench-runs/NAME/results --jobs 10

# Did two runs make the same decisions? (compares every scoreboard and match)
& $py tools/compare_runs.py .work/bench-runs/baseline .work/bench-runs/NAME

# Audit checks on an exported revision
git archive --format=zip -o .work/tmp/rev.zip HEAD
Expand-Archive .work/tmp/rev.zip -DestinationPath .work/validation/rev-export
& $py tools/audit_checks.py --submission .work/validation/rev-export --arena .work/external/AIPokerArena --markdown .work/tmp/audit_checks.md --scratch .work/tmp/audit
```

Regression tests (outside `tests/`, so the template's validator never runs
them), under the current arena and under the template-pinned one:

```powershell
& $py -m pytest tests_djmm -q -p no:cacheprovider
& .work/validation/HEAD/.venv/Scripts/python.exe -m pytest tests_djmm -q -p no:cacheprovider
```

A clean submission directory (only the runtime files and a `MANIFEST.txt`),
checked independently of the repository:

```powershell
& $py tools/build_submission.py --rev HEAD --out .work/submission/HEAD
& $py tools/validate_official.py --template .work/external/PokerAgentSubmissionTemplate --uv $uv --submission .work/submission/HEAD --out .work/validation/clean-HEAD
& $py tools/fixture_1194.py .work/submission/HEAD
```

Benchmarks against other opponents use `--lineup` (see `LINEUPS` in
`benchmarks/run_field_benchmark.py`), and `tools/paired_compare.py CONTROL
CANDIDATE` gives paired bb/100 differences with standard errors.

## Open questions

1. **How is the final submission collected?** This repository was not created
   from the template. Its root already has `agent.py` and `metadata.json`, and
   the official validator passes when it is copied into the template. Confirm
   with the instructor whether `main` of this repository is collected as is,
   or must be copied into a template-based repository.
2. **Which arena and deadline are used for grading?** The template's validator
   uses arena `42a81e9` (2 to 6 seats); arena `main` (`6fcd8d3`) adds 9 seats.
   We pass on both. If grading runs on Linux, slow actions are interrupted
   (see finding A3 in [ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md)).
