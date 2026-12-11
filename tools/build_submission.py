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
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ALWAYS = ("agent.py", "metadata.json", "requirements.txt")
REQUIRED = ("agent.py", "metadata.json")


def runtime_files(agent_source: str) -> list[str]:
    """agent.py plus every helper it loads: the names passed to any
    ``_load_local(...)`` call, ``_RING``, and files found with
    ``with_name("x.py")`` (older revisions)."""
    names = []
    for args in re.findall(r"_load_local\(([^)]*)\)", agent_source):
        names += re.findall(r'"([A-Za-z0-9_]+)"', args)
    names += re.findall(r'^_RING = "([A-Za-z0-9_]+)"', agent_source, re.MULTILINE)
    files = [f"{name}.py" for name in names]
    files += re.findall(r'with_name\("([A-Za-z0-9_]+\.py)"\)', agent_source)
    return list(ALWAYS) + sorted(set(files) - set(ALWAYS))


def check_loads(out: Path) -> str | None:
    """Load the built directory with the arena's own loader, if installed."""
    try:
        from arena.submissions import load_submission
    except ImportError:
        return "arena not installed: load check skipped"
    agent = load_submission(out).agent
    return f"loads with the arena loader: {type(getattr(agent, 'delegate', agent))}"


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
    agent_source = subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:agent.py"],
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    wanted = runtime_files(agent_source)
    archive = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=tar",
            commit,
            "--",
            *wanted,
        ],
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
            [
                "git",
                "-C",
                str(repo),
                "-c",
                "core.autocrlf=false",
                "archive",
                "--format=tar",
                commit,
                "--",
            ]
            + [name for name in wanted if name in present],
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
    try:
        print(check_loads(out))
    except Exception as exc:  # the build is unusable: say so and fail
        print(f"BUILD DOES NOT LOAD: {exc}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(out / "__pycache__", ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
