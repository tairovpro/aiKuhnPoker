# Baseline benchmark: summary

Hand-written summary of the Phase 1 baseline. The other files in this folder
are generated: [report.md](report.md) (full report),
[results_by_seed.csv](results_by_seed.csv),
[field_pooled.csv](field_pooled.csv), [latency.csv](latency.csv),
[environment.csv](environment.csv) and [audit_checks.md](audit_checks.md).

## Setup

| Item | Value |
| :--- | :--- |
| Agent | `e0e23a33e42e5c9c93abdc95a78094424a646b81` (`main`), exported with `git archive` |
| Arena | `6fcd8d3c84199ce27bf7f4396e981ba380cb33e2`, official `run_table_tournament` and report code |
| Field | our agent plus the arena's nine seeded random agents (`examples/holdem_random_tournament`) |
| Schedule | table sizes 2, 6 and 9; `--hands 1000 --rounds 6`: 1,026 hands per team per size, 3,078 per seed, 120 matches per seed |
| Seeds | 1 to 10, each an independent tournament in a fresh process |
| Deadline | 500 ms per action |
| Software | CPython 3.12.16, PokerKit 0.7.8, Windows 11 (10.0.26200) |
| Hardware | AMD Ryzen 9 7945HX, 5 seeds in parallel |

Command (arena virtual environment, repository root):

```powershell
python benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev e0e23a33e42e5c9c93abdc95a78094424a646b81 --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --raw-dir .work/bench-runs/baseline --results benchmarks/baseline --jobs 5
```

## Headline

| Metric | Value |
| :--- | :--- |
| bb/100, pooled over 30,780 hands | **+269.98** |
| Spread across seeds | SD 70.75, standard error of the mean 22.37; t-based 95% interval +219 to +321 |
| Net chips | +166,199 |
| bb/100 by table size | 2 seats +340.42, 6 seats +255.15, 9 seats +214.37 |
| Rank in the 10-team field | 1st in 4 seeds, 2nd in 4, 3rd in 2 |
| Faults | 0 timeouts, 0 invalid actions, 0 crashes |
| Latency in `act()` | heads-up p99 29.5 ms, max 49.9 ms; 6 seats max 0.96 ms; 9 seats max 2.1 ms; 0 of 44,218 decisions above 250 ms |
| Action mix (44,218 decisions) | fold 55.4%, check 17.2%, call 7.4%, raise 19.9% |

## By seed

| Seed | Rank | bb/100 | Chips | 2 seats | 6 seats | 9 seats |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3 | +224.85 | +13,842 | +349.90 | +215.25 | +109.41 |
| 2 | 1 | +260.09 | +16,011 | +235.28 | +148.63 | +396.35 |
| 3 | 2 | +306.45 | +18,865 | +521.54 | +295.03 | +102.78 |
| 4 | 1 | +230.72 | +14,203 | +343.57 | +157.99 | +190.59 |
| 5 | 2 | +326.27 | +20,085 | +466.91 | +199.61 | +312.28 |
| 6 | 2 | +209.44 | +12,893 | +329.58 | +154.53 | +144.20 |
| 7 | 3 | +169.64 | +10,443 | +233.97 | +238.45 | +36.50 |
| 8 | 1 | +301.66 | +18,570 | +158.92 | +495.86 | +250.19 |
| 9 | 1 | +417.80 | +25,720 | +526.61 | +252.92 | +473.88 |
| 10 | 2 | +252.88 | +15,567 | +237.91 | +393.23 | +127.48 |

## Reading the numbers

- **Positive everywhere.** Every seed is positive at every table size (lowest:
  +36.50 bb/100, 9 seats, seed 7).
- **Rank is noisy.** We were not first in 6 of 10 seeds despite winning
  +170 to +326 bb/100 in them: random agents swing hugely (seed SDs of 87 to
  275 bb/100) and one of them can win a seed by luck. Over all 10 seeds the
  best random agent averaged +38.50 bb/100.
- **Weak benchmark.** Random agents do not adapt, play ranges or punish
  predictable lines. These numbers show the agent is reliable and beats
  noise. They say little about the class. See
  [docs/STRATEGY.md](../../docs/STRATEGY.md) for the opponent pool planned
  for Phase 2.
- **Error bars for comparisons.** Compare versions on the same seeds and use
  the per-seed differences; an unpaired comparison needs a difference well
  above 2 x 22 bb/100 to mean anything.

## Audit at baseline

[audit_checks.md](audit_checks.md): evaluator, preflop tables, positions,
street parsing, showdown parsing, determinism and normal-play exception
handling pass. Three defects fail: the POSIX deadline interrupt is swallowed,
helper modules collide with other teams' modules, and ring-table statistics
are keyed by seat. Details in
[docs/ENGINEERING_AUDIT.md](../../docs/ENGINEERING_AUDIT.md).

## After the Phase 1 fixes

Both fixes replay this benchmark identically; see
[../phase1-fixes/summary.md](../phase1-fixes/summary.md).
