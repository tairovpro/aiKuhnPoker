"""Offline analysis of the official initial-tournament replays (Mission 04A).

Reads the instructor's report.json and replay files (kept outside the
repository), and writes:

* ``verify.json``: configuration and per-team results recomputed from the
  replays and compared with the official reports;
* ``djmm.json``: DJMM's results broken down by table size, position, street,
  hand strength, opponents, bet faced, pot odds and missed value;
* ``opponents.json``: each opponent's public tendencies (VPIP, PFR, aggression,
  folds to bets, showdown strength of bets);
* ``models/<alias>.json``: replay-calibrated benchmark opponents
  (``benchmarks/clone_opponent.py``).

Replays contain every player's hole cards. They are used here only for
offline analysis and to calibrate benchmark opponents; nothing from them is
read by the agent. Outputs stay under ``.work`` unless aggregated for a report.

Usage::

    python tools/phase4/replay_analysis.py --data DIR --out DIR [--jobs 8]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
import clone_opponent as co  # noqa: E402

RUNS = ("InitialRunFull1", "InitialRunFull2", "InitialRunFull3")
# facing-bet bands for the models: ("share", co.SIZE_EDGES) = class field v1;
# set from --size-mode/--size-edges and passed to worker processes.
SIZE_SETTING = ("share", co.SIZE_EDGES)
US = "DJMM"
ACT = {"fold": 0, "check": 1, "call": 1, "raise_to": 2}


def blind_seats(n, button):
    if n == 2:
        return button, (button + 1) % 2
    return (button + 1) % n, (button + 2) % n


def parse_hand(h):
    """Rebuild every decision's public state; check it against the payouts."""
    n = len(h["players"])
    button = h["button_seat"]
    stacks = list(h["starting_stacks"])
    committed, street_bet = [0] * n, [0] * n
    blinds = (h["small_blind"], h["big_blind"])
    for seat, amount in zip(blind_seats(n, button), blinds, strict=True):
        pay = min(amount, stacks[seat])
        stacks[seat] -= pay
        committed[seat] += pay
        street_bet[seat] += pay
    current, folded = h["big_blind"], [False] * n
    street, board, raises, pre_raises = "preflop", [], 0, 0
    decisions, finished = [], None
    for e in h["events"]:
        kind = e["type"]
        if kind == "street_advanced":
            street, board = e["street"], list(e["board"])
            street_bet, current, raises = [0] * n, 0, 0
        elif kind == "action":
            s, a = e["seat"], e["action"]
            typ = a["type"]
            to_call = current - street_bet[s]
            rec = {
                "seat": s,
                "street": street,
                "typ": typ,
                "to_call": to_call,
                "pot": sum(committed),
                "current": current,
                "stack": stacks[s],
                "raises": raises,
                "pre_raises": pre_raises,
                "nopp": sum(1 for i in range(n) if i != s and not folded[i]),
                "board": tuple(board),
                "amount": a.get("amount"),
            }
            if typ == "fold":
                folded[s] = True
            elif typ == "call":
                pay = min(to_call, stacks[s])
                stacks[s] -= pay
                committed[s] += pay
                street_bet[s] += pay
            elif typ == "raise_to":
                pay = a["amount"] - street_bet[s]
                stacks[s] -= pay
                committed[s] += pay
                street_bet[s] = a["amount"]
                current = a["amount"]
                raises += 1
                if street == "preflop":
                    pre_raises += 1
            decisions.append(rec)
        elif kind == "hand_finished":
            finished = e
    payouts = h["payouts"]
    consistent = (
        all(
            payouts[s] >= -committed[s]
            and (
                payouts[s] > 0
                or payouts[s] == -committed[s]
                or not folded[s]
                and payouts[s] == 0
            )
            for s in range(n)
        )
        and sum(payouts) == 0
    )
    return {
        "id": h["hand_id"],
        "seed": h.get("seed"),
        "n": n,
        "button": button,
        "players": h["players"],
        "cards": [tuple(c) for c in h["private_cards"]],
        "board": tuple(h["board"]),
        "payouts": payouts,
        "committed": committed,
        "folded": folded,
        "showdown": bool(finished and finished.get("showdown")),
        "stacks0": h["starting_stacks"],
        "blinds": (h["small_blind"], h["big_blind"]),
        "decisions": decisions,
        "consistent": consistent,
    }


def features(hand, d):
    """The clone model's context for one decision (and the strength value)."""
    n, s = hand["n"], d["seat"]
    hole = hand["cards"][s]
    ctx = {"size": co.size_class(n), "street": d["street"]}
    if d["street"] == "preflop":
        ctx.update(
            k=min(d["pre_raises"], 2),
            pos=co.position_class(s, hand["button"], n),
            sb=co.preflop_bucket(hole),
        )
        strength = 1.0 - co.PERCENTILE[co.hand_class(hole)]
    else:
        strength = co.equity_vs_random(hole, d["board"])
        ctx.update(
            face=co.facing_class(d["to_call"], d["pot"], *SIZE_SETTING),
            nopp=min(d["nopp"], 2),
            sb=co._bucket(strength, co.POST_EDGES),
        )
    return ctx, strength


def action_class(d):
    if d["typ"] == "fold" and d["to_call"] <= 0:
        return 1  # a fold that could have been a check: treat as passive
    return ACT[d["typ"]]


def raise_fraction(d):
    return (d["amount"] - d["current"]) / max(d["pot"] + d["to_call"], 1)


def process_file(path_str, size_setting=None):
    """Parse one replay file; return compact per-decision and per-hand rows."""
    global SIZE_SETTING
    if size_setting is not None:
        SIZE_SETTING = size_setting
    path = Path(path_str)
    table = path.stem
    hands, rows = [], []
    with path.open(encoding="utf-8") as f:
        for line in f:
            h = parse_hand(json.loads(line))
            hands.append(
                {
                    k: h[k]
                    for k in (
                        "id",
                        "seed",
                        "n",
                        "button",
                        "players",
                        "payouts",
                        "committed",
                        "folded",
                        "showdown",
                        "consistent",
                        "stacks0",
                        "blinds",
                    )
                }
                | {"cards": h["cards"], "board": h["board"]}
            )
            for d in h["decisions"]:
                ctx, strength = features(h, d)
                rows.append(
                    {
                        "hand": h["id"],
                        "table": table,
                        "n": h["n"],
                        "player": h["players"][d["seat"]],
                        "seat": d["seat"],
                        "pos": co.position_class(d["seat"], h["button"], h["n"]),
                        "street": d["street"],
                        "act": action_class(d),
                        "typ": d["typ"],
                        "to_call": d["to_call"],
                        "pot": d["pot"],
                        "stack": d["stack"],
                        "nopp": d["nopp"],
                        "raises": d["raises"],
                        "frac": raise_fraction(d) if d["typ"] == "raise_to" else None,
                        "allin": d["typ"] == "raise_to"
                        and d["amount"] == d["stack"] + (d["current"] - d["to_call"]),
                        "strength": strength,
                        "keys": co.keys(ctx),
                    }
                )
    return table, hands, rows


def bb100(chips, hands, bb=2):
    return 100.0 * chips / (bb * hands) if hands else float("nan")


def summarize_rate(rows, pred):
    sel = [r for r in rows if pred(r)]
    c = Counter(r["act"] for r in sel)
    total = len(sel)
    return {
        "n": total,
        "fold": c[0] / total if total else None,
        "passive": c[1] / total if total else None,
        "raise": c[2] / total if total else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--size-mode", choices=("share", "fraction"), default="share")
    ap.add_argument("--size-edges", default=None, help="comma-separated band edges")
    args = ap.parse_args()
    edges = (
        tuple(float(x) for x in args.size_edges.split(","))
        if args.size_edges
        else co.SIZE_EDGES
    )
    setting = (args.size_mode, edges)
    args.out.mkdir(parents=True, exist_ok=True)

    verify, all_hands, all_rows = {}, [], []
    for run in RUNS:
        report = json.loads(
            (args.data / run / "report.json").read_text(encoding="utf-8")
        )
        files = sorted((args.data / run / "replays").glob("*.jsonl"))
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            parsed = list(
                pool.map(process_file, map(str, files), [setting] * len(files))
            )
        hands = [dict(h, run=run, table=t) for t, hs, _ in parsed for h in hs]
        rows = [dict(r, run=run) for _, _, rs in parsed for r in rs]
        all_hands += hands
        all_rows += rows
        # recompute every team's result per table size from the replay payouts
        chips = defaultdict(lambda: defaultdict(int))
        count = defaultdict(lambda: defaultdict(int))
        for h in hands:
            for seat, team in enumerate(h["players"]):
                chips[team][h["n"]] += h["payouts"][seat]
                count[team][h["n"]] += 1
        teams = {}
        for a in report["agents"]:
            t = a["team"]
            mine = {
                str(k): {"hands": count[t][k], "chips": chips[t][k]} for k in (2, 6, 9)
            }
            off = {
                k: {"hands": v["hands"], "chips": v["chips"]}
                for k, v in a["table_sizes"].items()
            }
            teams[t] = {
                "rank": a["rank"],
                "chips": a["chips"],
                "bb_per_100": a["bb_per_100"],
                "sizes_official": off,
                "sizes_from_replays": mine,
                "match": all(
                    off[k]["chips"] == mine[k]["chips"]
                    and off[k]["hands"] == mine[k]["hands"]
                    for k in off
                ),
                "faults": [a["timeouts"], a["invalid_actions"], a["crashes"]],
            }
        sizes = Counter(h["n"] for h in hands)
        verify[run] = {
            "report_keys": sorted(report.keys()),
            "seed": report.get("seed"),
            "hands_total": len(hands),
            "hands_per_size_tables": {str(k): v for k, v in sorted(sizes.items())},
            "tables": len(files),
            "starting_stacks": sorted(
                {tuple(h["stacks0"]).__len__() and h["stacks0"][0] for h in hands}
            ),
            "blinds": sorted({tuple(h["blinds"]) for h in hands}),
            "inconsistent_hands": sum(not h["consistent"] for h in hands),
            "teams": teams,
            "config": {k: report[k] for k in report if k not in ("agents", "tables")},
        }
        print(
            run,
            "hands",
            len(hands),
            "inconsistent",
            verify[run]["inconsistent_hands"],
            "all teams match:",
            all(v["match"] for v in teams.values()),
            flush=True,
        )
    (args.out / "verify.json").write_text(
        json.dumps(verify, indent=1, default=str), encoding="utf-8"
    )

    # ---------------- DJMM breakdowns ----------------
    by_hand = {(h["run"], h["id"]): h for h in all_hands}
    dj = {}
    ours = [h for h in all_hands if US in h["players"]]

    def seat_of(h):
        return h["players"].index(US)

    def grp(keyf):
        acc = defaultdict(lambda: [0, 0])
        for h in ours:
            k = keyf(h)
            acc[k][0] += 1
            acc[k][1] += h["payouts"][seat_of(h)]
        return {
            str(k): {"hands": v[0], "chips": v[1], "bb100": round(bb100(v[1], v[0]), 2)}
            for k, v in sorted(acc.items(), key=lambda kv: str(kv[0]))
        }

    dj["by_run_size"] = grp(lambda h: (h["run"], h["n"]))
    dj["by_size"] = grp(lambda h: h["n"])
    dj["by_size_position"] = grp(
        lambda h: (h["n"], co.position_class(seat_of(h), h["button"], h["n"]))
    )
    dj["by_size_preflop_bucket"] = grp(
        lambda h: (h["n"], co.preflop_bucket(h["cards"][seat_of(h)]))
    )

    our_rows = [r for r in all_rows if r["player"] == US]
    rows_by_hand = defaultdict(list)
    for r in all_rows:
        rows_by_hand[(r["run"], r["hand"])].append(r)

    def end_state(h):
        rs = [r for r in rows_by_hand[(h["run"], h["id"])] if r["player"] == US]
        folds = [r for r in rs if r["typ"] == "fold"]
        if folds:
            st = folds[0]["street"]
            if st == "preflop":
                vol = h["committed"][seat_of(h)] > (
                    h["blinds"][1]
                    if co.position_class(seat_of(h), h["button"], h["n"]) == "BB"
                    else h["blinds"][0]
                    if co.position_class(seat_of(h), h["button"], h["n"]) == "SB"
                    else 0
                )
                return "fold-preflop-invested" if vol else "fold-preflop"
            return f"fold-{st}"
        return "showdown" if h["showdown"] else "won-uncontested"

    dj["by_size_end"] = grp(lambda h: (h["n"], end_state(h)))

    def flop_opps(h):
        rs = [
            r
            for r in rows_by_hand[(h["run"], h["id"])]
            if r["player"] == US and r["street"] == "flop"
        ]
        return min(rs[0]["nopp"], 4) if rs else "no-flop-decision"

    dj["by_size_flop_opponents"] = grp(lambda h: (h["n"], flop_opps(h)))

    # postflop decisions facing a bet / unopened
    def rate_table(rows, keyf):
        acc = defaultdict(list)
        for r in rows:
            acc[keyf(r)].append(r)
        out = {}
        for k, rs in sorted(acc.items(), key=lambda kv: str(kv[0])):
            c = Counter(r["act"] for r in rs)
            out[str(k)] = {
                "n": len(rs),
                "fold": round(c[0] / len(rs), 3),
                "passive": round(c[1] / len(rs), 3),
                "raise": round(c[2] / len(rs), 3),
                "mean_strength": round(sum(r["strength"] for r in rs) / len(rs), 3),
            }
        return out

    post = [r for r in our_rows if r["street"] != "preflop"]
    dj["post_facing_by_size_class"] = rate_table(
        [r for r in post if r["to_call"] > 0],
        lambda r: (r["n"], co.facing_class(r["to_call"], r["pot"])),
    )
    dj["post_facing_by_size_strength"] = rate_table(
        [r for r in post if r["to_call"] > 0],
        lambda r: (r["n"], co._bucket(r["strength"], co.POST_EDGES)),
    )
    dj["post_unopened_by_size_strength"] = rate_table(
        [r for r in post if r["to_call"] <= 0],
        lambda r: (r["n"], co._bucket(r["strength"], co.POST_EDGES)),
    )
    dj["pre_by_size_k_bucket"] = rate_table(
        [r for r in our_rows if r["street"] == "preflop"],
        lambda r: (
            r["n"],
            min(r["raises"], 2),
            co.preflop_bucket(by_hand[(r["run"], r["hand"])]["cards"][r["seat"]]),
        ),
    )

    # pot odds: price vs strength for postflop calls and folds
    def price(r):
        return r["to_call"] / (r["pot"] + r["to_call"])

    pod = defaultdict(lambda: [0, 0, 0])
    for r in post:
        if r["to_call"] <= 0:
            continue
        pb = min(int(price(r) * 10), 5)
        pod[(r["n"], pb)][r["act"]] += 1
    dj["post_price_bucket_actions"] = {
        str(k): {"fold": v[0], "call": v[1], "raise": v[2]}
        for k, v in sorted(pod.items())
    }
    # chip flow: our payout split among opponents in each hand
    flow = defaultdict(lambda: defaultdict(float))
    for h in ours:
        s = seat_of(h)
        p = h["payouts"][s]
        others = [(i, h["payouts"][i]) for i in range(h["n"]) if i != s]
        if p > 0:
            losers = [(i, -v) for i, v in others if v < 0]
            tot = sum(v for _, v in losers) or 1
            for i, v in losers:
                flow[h["n"]][h["players"][i]] += p * v / tot
        elif p < 0:
            winners = [(i, v) for i, v in others if v > 0]
            tot = sum(v for _, v in winners) or 1
            for i, v in winners:
                flow[h["n"]][h["players"][i]] += p * v / tot
    dj["chip_flow_by_size_opponent"] = {
        str(k): {t: round(v) for t, v in sorted(d.items())} for k, d in flow.items()
    }
    (args.out / "djmm.json").write_text(json.dumps(dj, indent=1), encoding="utf-8")

    # ---------------- opponent tendencies ----------------
    opp = {}
    for team in sorted({r["player"] for r in all_rows}):
        rs = [r for r in all_rows if r["player"] == team]
        stats = {}
        for size in (2, 6, 9):
            sr = [r for r in rs if r["n"] == size]
            pre = [r for r in sr if r["street"] == "preflop"]
            hands_seen = {(r["run"], r["hand"]) for r in sr}
            vpip_h = {
                (r["run"], r["hand"]) for r in pre if r["typ"] in ("call", "raise_to")
            }
            pfr_h = {(r["run"], r["hand"]) for r in pre if r["typ"] == "raise_to"}
            postr = [r for r in sr if r["street"] != "preflop"]
            aggr = sum(r["typ"] == "raise_to" for r in postr)
            calls = sum(r["typ"] == "call" for r in postr)
            facing = [r for r in postr if r["to_call"] > 0]
            bets = [r for r in postr if r["typ"] == "raise_to"]
            stats[str(size)] = {
                "hands": len(hands_seen),
                "vpip": round(len(vpip_h) / max(len(hands_seen), 1), 3),
                "pfr": round(len(pfr_h) / max(len(hands_seen), 1), 3),
                "post_af": round(aggr / max(calls, 1), 2),
                "post_fold_to_bet": round(
                    sum(r["typ"] == "fold" for r in facing) / max(len(facing), 1), 3
                ),
                "post_bets": len(bets),
                "post_bet_weak_share": round(
                    sum(r["strength"] < 0.5 for r in bets) / max(len(bets), 1), 3
                ),
                "post_bet_median_frac": round(
                    sorted(r["frac"] for r in bets)[len(bets) // 2], 2
                )
                if bets
                else None,
                "allin_share_of_raises": round(
                    sum(r["allin"] for r in sr if r["typ"] == "raise_to")
                    / max(sum(r["typ"] == "raise_to" for r in sr), 1),
                    3,
                ),
                "pre_open_median_frac": None,
            }
        opp[team] = stats
    (args.out / "opponents.json").write_text(
        json.dumps(opp, indent=1), encoding="utf-8"
    )

    # ---------------- clone models ----------------
    models = args.out / "models"
    models.mkdir(exist_ok=True)
    aliases = {}
    for i, team in enumerate(
        sorted(t for t in {r["player"] for r in all_rows} if t != US)
    ):
        alias = f"C{i + 1}"
        aliases[alias] = team
        tables = defaultdict(lambda: {"c": [0, 0, 0], "fr": []})
        for r in all_rows:
            if r["player"] != team:
                continue
            for key in r["keys"]:
                cell = tables[key]
                cell["c"][r["act"]] += 1
                if r["act"] == 2 and len(cell["fr"]) < 400:
                    cell["fr"].append(round(r["frac"], 3))
        out = {}
        for key, cell in tables.items():
            total = sum(cell["c"])
            out[key] = {
                "n": total,
                "p": [round(c / total, 4) for c in cell["c"]],
                "fr": cell["fr"],
            }
        model = {"alias": alias, "tables": out}
        if args.size_mode != "share" or args.size_edges:
            model["size_mode"], model["size_edges"] = args.size_mode, list(edges)
        (models / f"{alias}.json").write_text(json.dumps(model), encoding="utf-8")
    (args.out / "aliases.json").write_text(
        json.dumps(aliases, indent=1), encoding="utf-8"
    )
    print("models:", aliases)


if __name__ == "__main__":
    main()
