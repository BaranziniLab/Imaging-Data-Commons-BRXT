"""Through IDC's hosted MCP server. Needs the network; set BRXT_OFFLINE=1 to skip.

It starts the bridge over stdio the way Biorouter does, checks the
initialization, runs one cohort search, and fails when the hosted server's
tool definitions drift from the reviewed snapshot (run
scripts/refresh_snapshot.py --diff to see what changed).
"""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_stdio import McpStdio, clean_env, text_of  # noqa: E402

from idcagent import upstream  # noqa: E402


@unittest.skipIf(os.environ.get("BRXT_OFFLINE") == "1", "BRXT_OFFLINE=1")
class Hosted(unittest.TestCase):
    def test_initialize_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            with McpStdio(
                [sys.executable, "-m", "idcagent"], env=clean_env(), cwd=tmp, timeout=240, stderr_path=Path(tmp) / "err.log"
            ) as client:
                info = client.initialize_result
                status = client.call_tool("idc_status", {})
                cohort = client.call_tool(
                    "build_cohort", {"terms": {"collection_id": ["nlst"], "Modality": ["CT"]}, "page_size": 2}
                )
        self.assertEqual(info["serverInfo"]["name"], "IDCAgent")
        self.assertIn("Imaging Data Commons", info.get("instructions", ""))
        report = json.loads(text_of(status))
        self.assertTrue(report["reachable"], report)
        self.assertFalse(cohort.get("isError"), text_of(cohort))
        body = text_of(cohort)
        self.assertIn("nlst", body)
        self.assertIn("size_TB", body)

    def test_hosted_definitions_match_the_snapshot(self):
        live = asyncio.run(upstream.fetch_definitions())
        snapshot = upstream.load_snapshot()
        want = {t["name"]: t["input_schema"] for t in snapshot["tools"]}
        got = {t["name"]: t["input_schema"] for t in live["tools"]}
        self.assertEqual(sorted(got), sorted(want), "IDC added or removed tools: review, then refresh the snapshot")
        for name in want:
            self.assertEqual(got[name], want[name], f"IDC changed the arguments of {name}: review, then refresh")


if __name__ == "__main__":
    unittest.main()
