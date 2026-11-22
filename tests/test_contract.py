"""Contract tests every wrapper extension runs in CI.

Leave this file as it is so every wrapper keeps the same floor; put the
extension's own tests in other files next to it:

* uv.lock was made for this version of the project;
* every release rule of scripts/build_brxt.py holds;
* the server starts over stdio, writes nothing but JSON-RPC on stdout, and
  lists exactly the pinned tool set in tests/expected_tools.json, with the
  pinned annotations.
"""

import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_stdio import McpStdio, clean_env  # noqa: E402

MANIFEST = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
PACKAGE = MANIFEST["name"].replace("-", "_")
PINNED = json.loads((ROOT / "tests" / "expected_tools.json").read_text(encoding="utf-8"))


class WrapperContract(unittest.TestCase):
    def test_lock_is_for_this_version(self):
        lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
        own = [p for p in lock["package"] if p["name"] == MANIFEST["name"]]
        self.assertEqual(own[0]["version"], MANIFEST["version"])

    def test_release_rules_hold(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_brxt.py"), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=900,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_server_lists_the_pinned_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            with McpStdio(
                [sys.executable, "-m", PACKAGE],
                env=clean_env({k: str(v).replace("{tmp}", tmp) for k, v in (PINNED.get("probe_env") or {}).items()}),
                cwd=tmp,
                timeout=float(PINNED.get("probe_timeout", 300)),
                stderr_path=Path(tmp) / "stderr.log",
            ) as client:
                tools = {t["name"]: t for t in client.list_tools()}
                info = client.initialize_result.get("serverInfo") or {}
        self.assertEqual(sorted(tools), sorted(PINNED["tools"]))
        self.assertEqual(len(tools), MANIFEST["tools_count"])
        for name, annotations in (PINNED.get("annotations") or {}).items():
            got = tools[name].get("annotations") or {}
            for key, value in annotations.items():
                self.assertEqual(got.get(key), value, f"{name} annotation {key}")
        if PINNED.get("server_name"):
            self.assertEqual(info.get("name"), PINNED["server_name"])


if __name__ == "__main__":
    unittest.main()
