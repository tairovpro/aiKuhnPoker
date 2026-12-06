"""Build a clean submission directory from a committed revision.

Copies only what the arena needs at runtime: ``agent.py``, the helper modules
it loads, ``metadata.json`` and ``requirements.txt``. Tests, tools, benchmarks,
documents, the Kuhn-era files and the not-yet-integrated helpers stay out. A
``MANIFEST.txt`` lists every file with its SHA-256 and the source commit
(plain text: the arena's loader parses every JSON file it finds).

    python tools/build_submission.py --rev HEAD --out .work/submission/HEAD

Then check the result independently of the repository, for example with
``python -m arena.cli test <out> --game holdem`` from another directory, and
``tools/validate_official.py --submission <out>``.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

RUNTIME = (
    "agent.py",
    "cards.py",
    "safeguards.py",
    "multiway.py",
    "headsup_table.py",
    "6to9table.py",
    "metadata.json",
    "requirements.txt",
)
REQUIRED = ("agent.py", "metadata.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--rev", default="HEAD")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    repo = args.repo.resolve()
    commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", f"{args.rev}^{{commit}}"],
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", commit, "--", *RUNTIME],
        capture_output=True,
        check=False,
    )
    if archive.returncode != 0:  # a revision without some optional module
        present = subprocess.run(
            ["git", "-C", str(repo), "ls-tree", "--name-only", commit],
            capture_output=True,
            check=True,
            text=True,
        ).stdout.split()
        archive = subprocess.run(
            ["git", "-C", str(repo), "archive", "--format=tar", commit, "--"]
            + [name for name in RUNTIME if name in present],
            capture_output=True,
            check=True,
        )
    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(out, filter="data")
    missing = [name for name in REQUIRED if not (out / name).exists()]
    if missing:
        print(f"missing required files: {missing}", file=sys.stderr)
        return 1
    lines = [f"source commit {commit}", ""]
    for path in sorted(out.iterdir()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
    (out / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
