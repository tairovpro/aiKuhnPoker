"""Write coordination/candidate_manifest.json atomically.

Reads a JSON description of the candidates (written by hand from the
experiment log) and adds, for each candidate commit, the runtime file list
and SHA-256 of each runtime file as built by ``tools/build_submission.py``.
The file is written to a temporary name and renamed, so a reader never sees
a partial manifest.

    python tools/phase4/write_manifest.py SPEC.json OUT_DIR/candidate_manifest.json
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from build_submission import runtime_files  # noqa: E402


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, check=True, text=True
    ).stdout


def runtime(commit: str) -> dict:
    files = {}
    for name in runtime_files(git("show", f"{commit}:agent.py")):
        try:
            blob = subprocess.run(
                ["git", "-C", str(ROOT), "show", f"{commit}:{name}"],
                capture_output=True,
                check=True,
            ).stdout
        except subprocess.CalledProcessError:
            continue
        files[name] = hashlib.sha256(blob).hexdigest()
    return files


def main() -> int:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    for cand in spec["candidates"]:
        full = git("rev-parse", "--verify", cand["commit"] + "^{commit}").strip()
        cand["commit"] = full
        cand["runtime_files"] = runtime(full)
    spec["written"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(
        json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, out)
    print(f"wrote {out} ({len(spec['candidates'])} candidates)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
