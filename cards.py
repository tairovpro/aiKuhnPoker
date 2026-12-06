"""Card helpers: 7-card hand evaluator and a heads-up preflop ranking."""

RANKS = "23456789TJQKA"
VAL = {r: i + 2 for i, r in enumerate(RANKS)}
DECK = tuple(r + s for r in RANKS for s in "cdhs")


def _straight(mask):
    if mask & (1 << 14):
        mask |= 1 << 1
    for hi in range(14, 4, -1):
        if (mask >> (hi - 4)) & 31 == 31:
            return hi
    return 0


def evaluate(cards):
    """Bigger tuple = better hand. Works for 3 to 7 cards."""
    vals = [VAL[c[0]] for c in cards]
    suits = [c[1] for c in cards]

    flush = None
    for s in "cdhs":
        if suits.count(s) >= 5:
            fv = [v for v, t in zip(vals, suits, strict=True) if t == s]
            fv.sort(reverse=True)
            mask = 0
            for v in fv:
                mask |= 1 << v
            sf = _straight(mask)
            if sf:
                return (8, sf)
            flush = (5, *fv[:5])
            break

    counts = {}
    mask = 0
    for v in vals:
        counts[v] = counts.get(v, 0) + 1
        mask |= 1 << v
    groups = sorted(((n, v) for v, n in counts.items()), reverse=True)
    top_n, top_v = groups[0]

    if top_n == 4:
        return (7, top_v, max((v for v in vals if v != top_v), default=0))
    if top_n == 3 and len(groups) > 1 and groups[1][0] >= 2:
        return (6, top_v, groups[1][1])
    if flush:
        return flush
    st = _straight(mask)
    if st:
        return (4, st)

    singles = sorted((v for n, v in groups if n == 1), reverse=True)
    if top_n == 3:
        return (3, top_v, *singles[:2])
    if top_n == 2 and len(groups) > 1 and groups[1][0] == 2:
        p2 = groups[1][1]
        kick = max((v for v in vals if v not in (top_v, p2)), default=0)
        return (2, top_v, p2, kick)
    if top_n == 2:
        return (1, top_v, *singles[:3])
    return (0, *singles[:5])


def hand_class(cards):
    a, b = sorted(cards, key=lambda c: -VAL[c[0]])
    if a[0] == b[0]:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


# all 169 starting hands, best to worst by heads-up equity vs a random hand
# (ran 40k sims per hand with evaluate() above)
_ORDER = """
    AA KK QQ JJ TT 99 88 AKs 77 AQs AJs AKo ATs AQo 66 AJo KQs ATo A9s KJs A8s KTs
    A7s KQo A9o KJo QJs 55 A8o A6s K9s A5s KTo QTs A7o A4s K8s A3s QJo Q9s K7s K9o
    A6o A5o JTs QTo A2s 44 A4o K6s Q8s K5s A3o K8o J9s K7o JTo Q9o A2o K4s K6o T9s
    J8s Q7s 33 Q8o K3s Q6s K2s J9o K5o T8s Q5s K4o J7s Q4s K3o Q7o T9o J8o Q6o Q2s
    Q3s K2o 22 98s T7s J6s Q5o T8o J5s J7o 97s J4s Q4o 98o T6s Q3o J3s J6o T7o 87s
    96s Q2o J2s T5s J5o J4o 86s T4s 97o T6o T3s 76s 95s 87o J3o T2s 85s 96o T5o J2o
    75s 93s T4o 86o 94s 65s 84s 95o T3o 76o 92s 54s 85o 74s T2o 83s 64s 94o 82s 75o
    73s 63s 65o 53s 93o 84o 43s 92o 74o 72s 54o 64o 83o 62s 52s 82o 42s 73o 63o 53o
    32s 43o 72o 62o 52o 42o 32o
"""
HU_ORDER = tuple(_ORDER.split())


def _percentiles():
    out, seen = {}, 0
    for h in HU_ORDER:
        combos = 6 if len(h) == 2 else 4 if h[2] == "s" else 12
        out[h] = (seen + combos / 2) / 1326
        seen += combos
    return out


# 0.0 = best hand, 1.0 = worst
PERCENTILE = _percentiles()
