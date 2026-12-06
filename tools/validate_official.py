"""Run the official submission validator against a committed revision.

Reproduces exactly what the course template documents: copy our submission
into the root of PokerAgentSubmissionTemplate, create a Python 3.12 virtual
environment with uv, install the template's ``requirements-dev.txt`` (which
pins the grading arena commit), and run ``uv run python validate_submission.py``
(ruff, the public pytest suite, then ``arena test`` for the game named in
metadata.json). Nothing in the template is modified.

    python tools/validate_official.py --template PATH/TO/PokerAgentSubmissionTemplate \
        --uv PATH/TO/uv --rev HEAD --out .work/validation/HEAD

With ``--submission DIR`` the files of an already built submission directory
(see ``tools/build_submission.py``) are overlaid instead of a git revision.
The staging directory must be new or disposable; it is recreated.
"""

from __future__ import annotations

import argparse
import io
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=True
    ).stdout


def export(repo: Path, rev: str, destination: Path) -> str:
    commit = git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()
    archive = io.BytesIO(git(repo, "archive", "--format=tar", commit))
    with tarfile.open(fileobj=archive) as tar:
        tar.extractall(destination, filter="data")
    return commit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--uv", default="uv")
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--rev", default="HEAD")
    parser.add_argument(
        "--submission", type=Path, help="overlay this directory instead of --rev"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    template_commit = export(args.template.resolve(), "HEAD", out)
    pin = re.search(
        r"AIPokerArena\.git@([0-9a-f]{40})",
        (out / "requirements-dev.txt").read_text(encoding="utf-8"),
    )
    if args.submission:  # overlay a built submission directory
        shutil.copytree(args.submission.resolve(), out, dirs_exist_ok=True)
        agent_commit = f"directory {args.submission.name}"
    else:
        agent_commit = export(args.repo.resolve(), args.rev, out)  # overlays root
    print(f"template {template_commit}; grading arena pin {pin and pin.group(1)}")
    print(f"agent revision {agent_commit}; staged in {out}", flush=True)

    for command in (
        [args.uv, "venv", "--python", "3.12"],
        [args.uv, "pip", "install", "-r", "requirements-dev.txt"],
    ):
        subprocess.run(command, cwd=out, check=True)
    done = subprocess.run(
        [args.uv, "run", "python", "validate_submission.py"], cwd=out, check=False
    )
    print(f"\nvalidate_submission.py exit code: {done.returncode}")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
