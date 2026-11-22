"""The bridge without IDC: the tool list is local, and failures come back as results."""

import asyncio
import http.server
import json
import socket
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastmcp import Client  # noqa: E402

from idcagent import server, upstream  # noqa: E402


class _RateLimited(http.server.BaseHTTPRequestHandler):
    def _answer(self):
        self.send_response(429)
        self.send_header("Retry-After", "17")
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_POST = do_GET = do_DELETE = _answer  # noqa: N815

    def log_message(self, *args):
        pass


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _call(mcp, name, arguments):
    async with Client(mcp) as client:
        tools = await client.list_tools()
        result = await client.call_tool(name, arguments, raise_on_error=False)
        return tools, result


def _text(result) -> str:
    return "\n".join(getattr(part, "text", "") for part in result.content)


class Bridge(unittest.TestCase):
    def test_snapshot_tools_are_listed_read_only_without_the_network(self):
        mcp = server.create_server(f"http://127.0.0.1:{_closed_port()}/mcp")
        tools, _ = asyncio.run(_call(mcp, "idc_status", {"check": False}))
        names = sorted(t.name for t in tools)
        snapshot = upstream.load_snapshot()
        self.assertEqual(names, sorted([t["name"] for t in snapshot["tools"]] + ["idc_status"]))
        for tool in tools:
            self.assertTrue(tool.annotations.read_only_hint, tool.name)
            self.assertFalse(tool.annotations.destructive_hint, tool.name)

    def test_unreachable_server_is_a_readable_result(self):
        mcp = server.create_server(f"http://127.0.0.1:{_closed_port()}/mcp")
        _, result = asyncio.run(_call(mcp, "get_stats", {}))
        self.assertTrue(result.is_error)
        self.assertIn("Could not reach IDC", _text(result))

    def test_rate_limit_is_reported_with_the_wait(self):
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RateLimited)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            mcp = server.create_server(f"http://127.0.0.1:{httpd.server_address[1]}/mcp")
            _, result = asyncio.run(_call(mcp, "list_collections", {}))
            _, status = asyncio.run(_call(mcp, "idc_status", {"check": False}))
        finally:
            httpd.shutdown()
        self.assertTrue(result.is_error)
        self.assertIn("HTTP 429", _text(result))
        self.assertIn("17 seconds", _text(result))
        report = json.loads(_text(status))
        self.assertIn("list_collections", report["last_error"])

    def test_the_endpoint_is_fixed_and_https(self):
        self.assertEqual(upstream.ENDPOINT, "https://api.imaging.datacommons.cancer.gov/mcp")
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([v["key"] for v in manifest["env_vars"]], ["IDC_LOG_LEVEL"])
        self.assertFalse(any(v.get("secret") for v in manifest["env_vars"]))

    def test_redirects_are_not_followed(self):
        client = upstream.http_client(follow_redirects=True)
        self.assertFalse(client.follow_redirects)
        asyncio.run(client.aclose())


if __name__ == "__main__":
    unittest.main()
