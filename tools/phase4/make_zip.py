"""Package a built submission directory as a ZIP (deterministic).

Writes only the runtime files listed in the build's MANIFEST.txt (not the
manifest itself) under one top-level folder, with fixed timestamps, then
re-reads the archive and checks every file's SHA-256 against the manifest.

    python tools/phase4/make_zip.py BUILD_DIR OUT.zip [--folder DJMM]
"""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("build", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--folder", default="DJMM")
    args = ap.parse_args()
    lines = (args.build / "MANIFEST.txt").read_text(encoding="utf-8").splitlines()
    expected = {}
    for line in lines[2:]:
        if line.strip():
            digest, name = line.split("  ", 1)
            if name != "MANIFEST.txt":
                expected[name] = digest
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(expected):
            info = zipfile.ZipInfo(
                f"{args.folder}/{name}", date_time=(2026, 12, 11, 0, 0, 0)
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, (args.build / name).read_bytes())
    with zipfile.ZipFile(args.out) as zf:
        assert zf.testzip() is None
        got = {
            Path(n).name: hashlib.sha256(zf.read(n)).hexdigest() for n in zf.namelist()
        }
    assert got == expected, (got, expected)
    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    print(
        f"{digest}  {args.out.name}  ({len(expected)} files: "
        f"{', '.join(sorted(expected))})"
    )
    print(lines[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
