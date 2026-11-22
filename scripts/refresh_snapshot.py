"""Fetch the hosted server's tool definitions into src/idcagent/tools_snapshot.json.

    uv run python scripts/refresh_snapshot.py           # write the snapshot
    uv run python scripts/refresh_snapshot.py --diff    # show what changed, write nothing

The bridge lists the tools in the snapshot, so a change upstream reaches
people only when a release reviews it: run --diff, read the changes, then
write the snapshot, update tests/expected_tools.json and tools_count, and bump
the version with scripts/version.py.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from idcagent import upstream  # noqa: E402

SNAPSHOT = ROOT / "src" / "idcagent" / "tools_snapshot.json"


def differences(old: dict, new: dict) -> list[str]:
    before = {t["name"]: t for t in old.get("tools", [])}
    after = {t["name"]: t for t in new.get("tools", [])}
    lines = [f"added: {name}" for name in sorted(set(after) - set(before))]
    lines += [f"removed: {name}" for name in sorted(set(before) - set(after))]
    for name in sorted(set(before) & set(after)):
        for key in ("description", "input_schema", "output_schema", "title"):
            if before[name].get(key) != after[name].get(key):
                lines.append(f"changed: {name} {key}")
    if old.get("instructions") != new.get("instructions"):
        lines.append("changed: server instructions")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diff", action="store_true")
    args = parser.parse_args()
    new = asyncio.run(upstream.fetch_definitions())
    old = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.is_file() else {}
    changes = differences(old, new)
    print("\n".join(changes) or "no change in tools or instructions")
    if not args.diff:
        SNAPSHOT.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {SNAPSHOT.relative_to(ROOT)} ({len(new['tools'])} tools)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
