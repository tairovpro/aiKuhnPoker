"""Phase 1 engineering audit checks for the DJMM Hold'em submission.

Read-only checks against a submission directory (normally a ``git archive``
export of a committed revision). Each check prints PASS / FAIL / INFO with the
evidence behind it. Known defects are *reported*, not hidden: the exit code is
nonzero only if the audit itself cannot run.

Agent code is only ever given public observations. The ground truth used to
validate parsers (street of each action, a player's own hole cards) comes from
driving the official ``HoldemHand`` engine in this offline harness; it is never
made available to the agent.

Usage (arena environment's interpreter)::

    python tools/audit_checks.py --submission PATH --arena PATH/TO/AIPokerArena \
        [--markdown benchmarks/baseline/audit_checks.md]
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import random
import subprocess
import sys
import textwrap
import time
import traceback
from pathlib import Path

RESULTS: list[tuple[str, str, str]] = []
RANKS = "23456789TJQKA"
DECK = [r + s for r in RANKS for s in "cdhs"]
STREETS = ("preflop", "flop", "turn", "river")
LABELS = {
    "High card": 0,
    "One pair": 1,
    "Two pair": 2,
    "Three of a kind": 3,
    "Straight": 4,
    "Flush": 5,
    "Full house": 6,
    "Four of a kind": 7,
    "Straight flush": 8,
}


def record(status: str, name: str, detail: str) -> None:
    RESULTS.append((status, name, detail))
    print(f"[{status}] {name}: {detail}", flush=True)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cmp(a, b) -> int:
    return (a > b) - (a < b)


# --------------------------------------------------------------------------
# A. hand evaluation vs PokerKit
# --------------------------------------------------------------------------
def check_evaluator(cards_mod, samples: int) -> None:
    from pokerkit import StandardHighHand

    evaluate = cards_mod.evaluate
    rng = random.Random(20261206)
    for board_size in (3, 4, 5):
        order_bad = cat_bad = 0
        example = None
        for _ in range(samples):
            dealt = rng.sample(DECK, 4 + board_size)
            h1, h2, board = dealt[:2], dealt[2:4], dealt[4:]
            ours1, ours2 = evaluate(h1 + board), evaluate(h2 + board)
            pk1 = StandardHighHand.from_game("".join(h1), "".join(board))
            pk2 = StandardHighHand.from_game("".join(h2), "".join(board))
            if cmp(ours1, ours2) != cmp(pk1, pk2):
                order_bad += 1
                example = example or (h1, h2, board, ours1, ours2)
            if ours1[0] != LABELS[pk1.entry.label.value]:
                cat_bad += 1
        status = "PASS" if order_bad == cat_bad == 0 else "FAIL"
        record(
            status,
            f"evaluate() vs PokerKit, {board_size + 2}-card hands",
            f"{samples} random head-to-head comparisons: {order_bad} ordering "
            f"mismatches, {cat_bad} category mismatches"
            + (f"; first mismatch {example}" if example else ""),
        )
    edge_cases = [
        ("wheel straight", "As2d", "3c4h5s9dKc", 4),
        ("steel wheel", "As2s", "3s4s5s9dKc", 8),
        ("flush beats straight on same board", "Ah9h", "Th8h7h6c5d", 5),
        ("full house from two trips", "9s9d", "9c5h5d5s2c", 6),
        ("quads with kicker", "AsKd", "QcQhQdQs2c", 7),
        ("two pair, kicker from third pair", "KsQd", "KcQh3d3s2c", 2),
    ]
    bad = []
    for name, hole, board, expected in edge_cases:
        hole_l = [hole[i : i + 2] for i in (0, 2)]
        board_l = [board[i : i + 2] for i in range(0, len(board), 2)]
        got = evaluate(hole_l + board_l)[0]
        pk = LABELS[StandardHighHand.from_game(hole, board).entry.label.value]
        if got != expected or pk != expected:
            bad.append(f"{name}: ours={got} pokerkit={pk} expected={expected}")
    record(
        "PASS" if not bad else "FAIL",
        "evaluate() edge cases",
        "all categories correct" if not bad else "; ".join(bad),
    )


# --------------------------------------------------------------------------
# B. preflop tables
# --------------------------------------------------------------------------
def all_classes() -> set[str]:
    out = set()
    for i, a in enumerate(RANKS[::-1]):
        for b in RANKS[::-1][i:]:
            out |= {a + b} if a == b else {a + b + "s", a + b + "o"}
    return out


def check_preflop_tables(cards_mod, ring_mod) -> None:
    classes = all_classes()
    order = cards_mod.HU_ORDER
    combos = {
        cards_mod.hand_class([a, b])
        for i, a in enumerate(DECK)
        for b in DECK[i + 1 :]
    }
    ok = len(order) == 169 and set(order) == classes and combos <= set(order)
    record(
        "PASS" if ok else "FAIL",
        "HU preflop ranking (cards.HU_ORDER)",
        f"{len(order)} entries, {len(set(order))} unique, covers all 169 classes: "
        f"{set(order) == classes}; every one of 1326 combos maps to a class: "
        f"{combos <= set(order)}",
    )
    ring_hc = {
        ring_mod.hc([a, b]) for i, a in enumerate(DECK) for b in DECK[i + 1 :]
    }
    charts = {}
    for n, table in ring_mod.OPEN.items():
        for pos, rng_set in table.items():
            charts[f"OPEN[{n}][{pos}]"] = rng_set
    for name in ("TB", "CALL", "BBC"):
        for bucket, rng_set in getattr(ring_mod, name).items():
            charts[f"{name}[{bucket}]"] = rng_set
    for name in ("ISO", "PREM", "F4O", "C3O", "F4C", "C3C", "JAM"):
        charts[name] = getattr(ring_mod, name)
    invalid = {k: sorted(v - classes) for k, v in charts.items() if v - classes}
    sizes = {k: len(v) for k, v in charts.items()}
    record(
        "PASS" if not invalid and ring_hc == classes else "FAIL",
        "6-9 seat range charts parse to valid hand classes",
        f"{len(charts)} charts; invalid classes: {invalid or 'none'}; hc() covers "
        f"169 classes: {ring_hc == classes}; open-range sizes (classes): "
        + ", ".join(f"{k}={v}" for k, v in sizes.items() if k.startswith("OPEN")),
    )


# --------------------------------------------------------------------------
# C. positions
# --------------------------------------------------------------------------
def check_positions(ring_mod) -> None:
    from arena import Call, Check
    from arena.games.holdem import HoldemHand

    expected = {
        2: ["BB", "SB"],
        6: ["SB", "BB", "UTG", "HJ", "CO", "BTN"],
        9: ["SB", "BB", "UTG", "UTG1", "MP", "LJ", "HJ", "CO", "BTN"],
    }
    bad = []
    for n, labels in expected.items():
        dealer = n - 1
        got = [ring_mod.position(seat, dealer, n) for seat in range(n)]
        if got != labels:
            bad.append(f"n={n}: {got} != {labels}")
        hand = HoldemHand([f"P{i}" for i in range(n)], seed=n, hand_id=f"pos-{n}")
        first = hand.current_player
        if n == 2 and first != dealer:
            bad.append("heads-up: button should act first preflop")
        if n > 2 and got[first] != "UTG":
            bad.append(f"n={n}: first actor labelled {got[first]}")
        while hand.observe(0).street == "preflop":
            seat = hand.current_player
            legal = hand.legal_actions(seat)
            hand.apply_action(
                seat, next(a for a in legal if isinstance(a, (Call, Check)))
            )
        flop_first = hand.current_player
        offsets = [(s - dealer - 1) % n for s in range(n)]
        if offsets[flop_first] != 0:
            bad.append(f"n={n}: postflop first actor offset {offsets[flop_first]}")
        # has_position(): later postflop offset acts later
        for a in range(n):
            for b in range(n):
                if a != b and ring_mod.has_position(a, b, dealer, n) != (
                    offsets[a] > offsets[b]
                ):
                    bad.append(f"n={n}: has_position({a},{b}) wrong")
    record(
        "PASS" if not bad else "FAIL",
        "position labels / action order (2, 6, 9 seats)",
        "labels match engine seating (button = last seat, heads-up button posts "
        "SB and acts first preflop, last postflop)"
        if not bad
        else "; ".join(bad[:5]),
    )


# --------------------------------------------------------------------------
# helpers: drive the engine with a seeded random policy, record street truth
# --------------------------------------------------------------------------
def random_hands(n_players: int, hands: int, seed: int, allin_bias: float):
    from arena import Call, Check, Fold, RaiseTo
    from arena.games.holdem import HoldemHand

    rng = random.Random(seed)
    for h in range(hands):
        players = [f"P{i}" for i in range(n_players)]
        hand = HoldemHand(players, seed=rng.getrandbits(63), hand_id=f"t{h}")
        truth = []  # street of each action, from the acting player's own view
        own = {s: hand.observe(s).private_cards for s in range(n_players)}
        while not hand.finished:
            seat = hand.current_player
            street = hand.observe(seat).street
            legal = hand.legal_actions(seat)
            raises = [a for a in legal if isinstance(a, RaiseTo)]
            roll = rng.random()
            if raises and roll < allin_bias:
                action = max(raises, key=lambda a: a.amount)
            elif raises and roll < allin_bias + 0.2:
                action = min(raises, key=lambda a: a.amount)
            elif roll < 0.85:
                action = next(a for a in legal if isinstance(a, (Check, Call)))
            else:
                action = next(
                    (a for a in legal if isinstance(a, Fold)),
                    next(a for a in legal if isinstance(a, (Check, Call))),
                )
            truth.append(street)
            hand.apply_action(seat, action)
        yield hand, truth, own


def streets_of(split) -> list[str]:
    labels = []
    for index, street in enumerate(split):
        labels += [STREETS[min(index, 3)]] * len(street)
    return labels


def check_street_parsers(hu_mod, reader_mod) -> None:
    for bias in (0.02, 0.15):
        bad_hu = total = 0
        for hand, truth, _ in random_hands(2, 3000, 7 + int(bias * 100), bias):
            total += 1
            got = streets_of(hu_mod.split_streets(hand.result().action_history))
            bad_hu += got != truth
        record(
            "PASS" if bad_hu == 0 else "FAIL",
            f"headsup_table.split_streets (all-in bias {bias})",
            f"{total} engine-driven heads-up hands: {bad_hu} with a misassigned "
            "action street",
        )
    for n in (2, 6, 9):
        bad_plain = total = 0
        for hand, truth, _ in random_hands(n, 1500, 100 + n, 0.04):
            total += 1
            result = hand.result()
            players = list(result.players)
            got = streets_of(reader_mod.street_split(result.action_history, players))
            bad_plain += got != truth
        record(
            "PASS" if bad_plain == 0 else "FAIL",
            f"table_reader.street_split, {n} seats",
            f"{total} engine-driven hands (4% all-in raises): {bad_plain} hands with "
            "a misassigned action street (finished-hand mode, no all-in info)",
        )


def check_showdown_parsing(hu_mod) -> None:
    showdowns = revealed = mismatches = contested = 0
    for n in (2, 6, 9):
        for hand, _, own in random_hands(n, 1000, 300 + n, 0.03):
            result = hand.result()
            if not result.showdown:
                continue
            showdowns += 1
            for seat, text in enumerate(result.revealed_cards):
                if text is None:
                    continue
                revealed += 1
                if hu_mod.parse_cards(text) != list(own[seat]):
                    mismatches += 1
            folded = {
                e.player_id
                for e in result.action_history
                if type(e.action).__name__ == "Fold"
            }
            contested += len(set(result.players) - folded)
    record(
        "PASS" if mismatches == 0 else "FAIL",
        "parse_cards() on HandResult.revealed_cards",
        f"{revealed} revealed hands at {showdowns} showdowns parsed back to the "
        f"player's own hole cards with {mismatches} mismatches",
    )
    record(
        "INFO",
        "showdown reveal rate",
        f"{revealed} of {contested} non-folded hands were revealed "
        f"({100 * revealed / max(contested, 1):.1f}%): PokerKit mucks some losing "
        "hands, so showdown-based opponent stats are biased toward shown winners",
    )


# --------------------------------------------------------------------------
# G. swallowed exceptions, determinism, seat-keyed stats
# --------------------------------------------------------------------------
def field_agents(arena_root: Path, count: int):
    from arena.submissions import load_submission

    root = arena_root / "examples" / "holdem_random_tournament"
    dirs = sorted(p for p in root.iterdir() if p.is_dir())[:count]
    return [(load_submission(p).metadata["team"], p) for p in dirs]


def instrument(team_agent, log):
    """Record exceptions that the agent's own broad handlers would swallow."""

    def wrap(obj, name, label):
        original = getattr(obj, name)

        def wrapper(*args, **kwargs):
            try:
                return original(*args, **kwargs)
            except Exception as exc:  # recorded, then re-raised unchanged
                frame = traceback.extract_tb(exc.__traceback__)[-1]
                log[(label, type(exc).__name__, f"{Path(frame.filename).name}:"
                     f"{frame.lineno}", str(exc)[:80])] += 1
                raise

        setattr(obj, name, wrapper)

    wrap(team_agent.hu, "decide", "HeadsUpAgent.decide")
    if team_agent.ring is not None:
        wrap(team_agent.ring, "pre", "RangeChartAgent.pre")
        wrap(team_agent.ring, "post", "RangeChartAgent.post")


def check_matches(submission: Path, arena_root: Path, hands: int) -> None:
    from arena.match.runner import run_match
    from arena.submissions import load_submission

    field = field_agents(arena_root, 8)
    swallowed: collections.Counter = collections.Counter()
    decisions = collections.Counter()
    faults = []
    seat_keys = None
    for size, seed in ((2, 11), (6, 12), (9, 13)):
        ours = load_submission(submission).agent
        instrument(ours, swallowed)
        original_act = ours.act

        def counting_act(o, legal, original_act=original_act):
            decisions[len(o.players)] += 1
            return original_act(o, legal)

        ours.act = counting_act
        agents = {"DJMM": ours}
        for team, path in field[: size - 1]:
            agents[team] = load_submission(path).agent
        result = run_match(
            agents, game="holdem", hands=hands, seed=seed, action_timeout_seconds=5
        )
        i = result.players.index("DJMM")
        faults.append(
            f"{size} seats: {result.timeouts[i]}/{result.invalid_actions[i]}/"
            f"{result.crashes[i]}"
        )
        if size == 6 and ours.ring is not None:
            seat_keys = sorted(ours.ring.st)
    total = sum(swallowed.values())
    detail = (
        f"{sum(decisions.values())} decisions over {hands} hands at each of 2/6/9 "
        f"seats; arena-visible faults (timeouts/invalid/crashes): "
        f"{', '.join(faults)}; exceptions swallowed by act(): {total}"
    )
    if total:
        detail += " -> " + "; ".join(
            f"{n}x {label} {etype} at {where} ({msg})"
            for (label, etype, where, msg), n in swallowed.most_common(6)
        )
    record("PASS" if total == 0 else "FAIL", "broad exception handlers", detail)
    if seat_keys is not None:
        by_seat = all(isinstance(k, int) for k in seat_keys)
        record(
            "FAIL" if by_seat else "PASS",
            "RangeChartAgent opponent stats key",
            f"after a 6-seat match the stats dict is keyed by {seat_keys}: "
            + (
                "seat numbers, while the arena rotates every player through every "
                "seat each hand, so each entry mixes several opponents"
                if by_seat
                else "player ids, which stay with each opponent as seats rotate"
            ),
        )


def check_determinism(submission: Path, arena_root: Path) -> None:
    from arena.match.runner import run_match
    from arena.submissions import load_submission

    field = field_agents(arena_root, 8)
    for size in (6, 9):
        totals = []
        for _ in range(2):
            agents = {"DJMM": load_submission(submission).agent}
            for team, path in field[: size - 1]:
                agents[team] = load_submission(path).agent
            res = run_match(
                agents, game="holdem", hands=60, seed=99 + size,
                action_timeout_seconds=5,
            )
            totals.append(res.total_payouts)
        record(
            "PASS" if totals[0] == totals[1] else "FAIL",
            f"determinism, {size} seats",
            f"two fresh loads, same seed: payouts {totals[0]} vs {totals[1]}",
        )


def check_timeout_swallowing(submission: Path) -> None:
    """Simulate POSIX SIGALRM: ActionTimeoutError raised inside agent code."""
    from arena import Call, Check, Fold
    from arena.games.holdem import HoldemHand
    from arena.match.timeout import ActionTimeoutError
    from arena.submissions import load_submission

    agent = load_submission(submission).agent
    hu = sys.modules[type(agent.hu).__module__]  # the module the agent really uses
    hand = HoldemHand(["DJMM", "X"], seed=5, hand_id="sig")
    # play to a flop decision for DJMM
    while hand.observe(0).street == "preflop":
        seat = hand.current_player
        legal = hand.legal_actions(seat)
        hand.apply_action(seat, next(a for a in legal if isinstance(a, (Call, Check))))
    seat = hand.current_player
    obs, legal = hand.observe(seat), hand.legal_actions(seat)

    def alarm(*_a, **_k):
        raise ActionTimeoutError("simulated 500 ms SIGALRM")

    original = hu.evaluate
    hu.evaluate = alarm
    try:
        try:
            action = agent.act(obs, legal)
            outcome = (
                f"act() returned {action!r}; the timeout never reached the referee"
            )
            status = "FAIL"
        except ActionTimeoutError:
            outcome = "act() propagated ActionTimeoutError to the referee"
            status = "PASS"
    finally:
        hu.evaluate = original
    why = (
        "HeadsUpAgent.act/RangeChartAgent.act catch `Exception`, so a timed-out "
        "decision becomes the agent's own check/fold fallback and no timeout "
        "fault is logged"
        if status == "FAIL"
        else "the agent re-raises it, so the referee records the timeout and "
        f"plays its own {Check.__name__}/{Call.__name__}/{Fold.__name__} fallback"
    )
    record(
        status,
        "deadline interrupt (POSIX SIGALRM) handling",
        f"{outcome}. On Linux/macOS the arena raises ActionTimeoutError inside "
        f"act() at the deadline; {why}",
    )


COLLISION_SCRIPT = textwrap.dedent(
    """
    import sys
    from pathlib import Path
    from arena.submissions import SubmissionError, load_submission
    root = Path(sys.argv[1])
    for path in sorted(p for p in root.iterdir() if p.is_dir()):
        try:
            load_submission(path)
            print(f"{path.name}: loaded")
        except SubmissionError as exc:
            message = str(exc).replace(str(root.parent), "<scratch>")
            print(f"{path.name}: FAILED -> {message.splitlines()[0][:170]}")
    """
)


def check_module_collision(submission: Path, scratch: Path) -> None:
    import shutil

    outputs = []
    for label, other_name in (("other team loaded first", "aaa_team"),
                              ("other team loaded second", "zzz_team")):
        root = scratch / f"collision-{other_name}"
        if root.exists():
            shutil.rmtree(root)
        shutil.copytree(submission, root / "djmm")
        other = root / other_name
        other.mkdir()
        (other / "metadata.json").write_text(
            '{"team": "Other", "agent_name": "Other", "game": "holdem"}',
            encoding="utf-8",
        )
        (other / "cards.py").write_text(
            "def deal():\n    return []\n", encoding="utf-8"
        )
        (other / "agent.py").write_text(
            "from arena import Check, Fold\nfrom cards import deal\n\n"
            "class A:\n    def act(self, o, legal):\n"
            "        return next(a for a in legal if isinstance(a, (Check, Fold)))\n\n"
            "def create_agent():\n    return A()\n",
            encoding="utf-8",
        )
        done = subprocess.run(
            [sys.executable, "-I", "-c", COLLISION_SCRIPT, str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        text = done.stdout.replace(str(scratch), "<scratch>")
        outputs.append(f"{label}: " + " | ".join(text.split("\n")[:2]))
        shutil.rmtree(root)
    failed = any("FAILED" in o for o in outputs)
    record(
        "FAIL" if failed else "PASS",
        "cross-submission module-name collision (in-process loader)",
        "the arena imports every team into one process and helper modules are "
        "cached in sys.modules by bare name; with another team that also ships "
        "`cards.py`: " + "; ".join(outputs),
    )


def check_latency_stress(submission: Path) -> None:
    from arena import Call, Check, RaiseTo
    from arena.games.holdem import HoldemHand
    from arena.submissions import load_submission

    agent = load_submission(submission).agent
    rng = random.Random(4242)
    times = []
    for h in range(250):
        hand = HoldemHand(["DJMM", "V"], seed=rng.getrandbits(63), hand_id=f"lat{h}")
        while not hand.finished:
            seat = hand.current_player
            legal = hand.legal_actions(seat)
            if hand.players[seat] == "DJMM":
                obs = hand.observe(seat)
                started = time.perf_counter()
                action = agent.act(obs, legal)
                times.append((time.perf_counter() - started) * 1000)
                if not any(action == a for a in legal) and not isinstance(
                    action, RaiseTo
                ):
                    action = legal[0]
            else:  # a sticky caller keeps hands going to later streets
                action = next(a for a in legal if isinstance(a, (Call, Check)))
            hand.apply_action(seat, action)
    times.sort()
    hu_module = sys.modules[type(agent.hu).__module__]
    limits = (
        f"work limit {hu_module.MAX_DRAWS} draws plus a wall-clock budget per "
        "decision"
        if hasattr(hu_module, "MAX_DRAWS")
        else "a fixed 500-sample budget, no clock check"
    )
    record(
        "INFO",
        "heads-up decision latency vs. a calling station (single process)",
        f"{len(times)} decisions: p50 {times[len(times) // 2]:.1f} ms, p99 "
        f"{times[int(len(times) * 0.99)]:.1f} ms, max {times[-1]:.1f} ms "
        f"(Monte Carlo equity: {limits})",
    )


def check_lifecycle(submission: Path) -> None:
    from arena.submissions import load_submission

    agent = load_submission(submission).agent
    hooks = ("new_match", "new_hand", "act", "hand_finished", "match_finished")
    rows = []
    for label, obj in (("TeamAgent", agent), ("HeadsUpAgent", agent.hu),
                       ("RangeChartAgent", agent.ring)):
        present = [h for h in hooks if callable(getattr(obj, h, None))]
        rows.append(f"{label}: {', '.join(present)}")
    missing = [h for h in ("new_match", "match_finished") if not hasattr(agent, h)]
    record(
        "INFO" if missing else "PASS",
        "lifecycle hooks",
        "; ".join(rows)
        + (f". TeamAgent does not forward {', '.join(missing)}" if missing else ""),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--arena", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=20000)
    parser.add_argument("--hands", type=int, default=400)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--scratch", type=Path, default=Path(".work/tmp/audit"))
    args = parser.parse_args()
    submission = args.submission.resolve()
    args.scratch.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(submission))
    cards_mod = __import__("cards")
    hu_mod = __import__("headsup_table")
    reader_mod = __import__("table_reader")
    ring_mod = load_module("djmm_audit_table6to9", submission / "6to9table.py")
    sys.path.pop(0)

    checks = [
        lambda: check_evaluator(cards_mod, args.samples),
        lambda: check_preflop_tables(cards_mod, ring_mod),
        lambda: check_positions(ring_mod),
        lambda: check_street_parsers(hu_mod, reader_mod),
        lambda: check_showdown_parsing(hu_mod),
        lambda: check_lifecycle(submission),
        lambda: check_timeout_swallowing(submission),
        lambda: check_module_collision(submission, args.scratch.resolve()),
        lambda: check_matches(submission, args.arena.resolve(), args.hands),
        lambda: check_determinism(submission, args.arena.resolve()),
        lambda: check_latency_stress(submission),
    ]
    for check in checks:
        try:
            check()
        except Exception as exc:  # report the audit failure itself, keep going
            record("ERROR", getattr(check, "__name__", "check"), repr(exc))
            traceback.print_exc()

    if args.markdown:
        lines = [
            "# Audit checks",
            "",
            "Generated by `tools/audit_checks.py`. FAIL marks a defect found in the "
            "audited code, not a failure of the audit.",
            "",
            "| Status | Check | Evidence |",
            "| :--- | :--- | :--- |",
        ]
        for status, name, detail in RESULTS:
            lines.append(
                f"| {status} | {name} | {detail.replace('|', '/')} |"
            )
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if any(s == "ERROR" for s, _, _ in RESULTS) else 0


if __name__ == "__main__":
    raise SystemExit(main())
