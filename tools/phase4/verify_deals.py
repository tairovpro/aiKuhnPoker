"""Check that a replica tournament dealt exactly the official cards.

Compares, hand by hand, the official replays of one tournament seed with the
replays of a benchmark run on the same seed and seating (players, hand seed,
hole cards, board). A full match shows that the official configuration (seed,
table sizes, schedule, stacks, blinds, hands) was reconstructed exactly.

    python tools/phase4/verify_deals.py OFFICIAL_REPLAY_DIR REPLICA_REPLAY_DIR
"""

import json
import sys
from pathlib import Path


def load(folder):
    out = {}
    for path in sorted(Path(folder).glob("*.jsonl")):
        for line in path.open(encoding="utf-8"):
            h = json.loads(line)
            out[h["hand_id"]] = (
                tuple(h["players"]),
                h.get("seed"),
                tuple(map(tuple, h["private_cards"])),
                tuple(h["board"]),
                tuple(h["starting_stacks"]),
                h["small_blind"],
                h["big_blind"],
                h["button_seat"],
            )
    return out


def same_deal(a, b):
    """Identical deal: everything but the board must match; the boards must
    agree on the cards both hands revealed (a hand that ends early shows fewer)."""
    if b is None or a[:3] != b[:3] or a[4:] != b[4:]:
        return False
    k = min(len(a[3]), len(b[3]))
    return a[3][:k] == b[3][:k]


official, replica = load(sys.argv[1]), load(sys.argv[2])
same = sum(same_deal(official[k], replica.get(k)) for k in official)
print(f"official hands {len(official)}, replica hands {len(replica)}, identical {same}")
diff = [k for k in official if not same_deal(official[k], replica.get(k))][:3]
for k in diff:
    print("differs:", k, official[k][:2], replica.get(k, (None,))[:2])
sys.exit(0 if same == len(official) == len(replica) else 1)
