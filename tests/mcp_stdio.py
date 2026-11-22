"""A small MCP client over stdio, with no dependencies beyond the standard library.

Biorouter starts an installed bundle as ``uv run --directory <dir> <entry_point>``
and speaks MCP over the child's stdin and stdout, one JSON-RPC message per
line. The tests and scripts/build_brxt.py use this client to do the same, so a
launcher extension that has no Python dependencies needs none to be tested.

    with McpStdio([sys.executable, "-m", "pkg"], env=clean_env()) as client:
        tools = client.list_tools()
        result = client.call_tool("name", {"arg": 1})
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

PROTOCOL_VERSION = "2025-06-18"

# Variables a child process needs to start on every platform, and nothing else.
_PASSTHROUGH = (
    "PATH",
    "HOME",
    "USERPROFILE",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "COMSPEC",
    "WINDIR",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "UV_CACHE_DIR",
    "UV_PYTHON_INSTALL_DIR",
    "XDG_CACHE_HOME",
    "APPDATA",
    "LOCALAPPDATA",
    "PROGRAMFILES",
    "NPM_CONFIG_CACHE",
    "PLAYWRIGHT_BROWSERS_PATH",
)


def clean_env(extra: Optional[Mapping[str, str]] = None) -> dict[str, str]:
    """The environment a child gets: the passthrough list plus ``extra``, nothing else."""

    env = {k: os.environ[k] for k in _PASSTHROUGH if k in os.environ}
    env["PYTHONUNBUFFERED"] = "1"
    env["FASTMCP_SHOW_SERVER_BANNER"] = "false"
    env["FASTMCP_SHOW_CLI_BANNER"] = "false"
    if extra:
        env.update(extra)
    return env


class McpError(RuntimeError):
    pass


class McpStdio:
    def __init__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str],
        cwd: Optional[str] = None,
        timeout: float = 120.0,
        stderr_path: Optional[Path] = None,
    ) -> None:
        self.command = list(command)
        self.env = dict(env)
        self.cwd = cwd
        self.timeout = timeout
        self.stderr_path = stderr_path
        self._next_id = 0
        self._messages: "queue.Queue[Optional[dict[str, Any]]]" = queue.Queue()
        self.initialize_result: dict[str, Any] = {}
        self.notifications: list[dict[str, Any]] = []

    def __enter__(self) -> "McpStdio":
        stderr = open(self.stderr_path, "wb") if self.stderr_path else subprocess.DEVNULL
        self._stderr_handle = stderr
        self.process = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            env=self.env,
            cwd=self.cwd,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        self.initialize_result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "brxt-wrapper-tests", "version": "1"},
            },
        )
        self.notify("notifications/initialized", {})
        return self

    def __exit__(self, *exc: Any) -> None:
        try:
            if self.process.stdin:
                self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.terminate()
            self.process.wait(timeout=10)
        except Exception:
            self.process.kill()
            self.process.wait(timeout=10)
        for stream in (self.process.stdout,):
            try:
                if stream:
                    stream.close()
            except OSError:
                pass
        if self.stderr_path:
            self._stderr_handle.close()

    def _read(self) -> None:
        assert self.process.stdout is not None
        for raw in self.process.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                # Anything that is not a JSON-RPC line on stdout breaks the protocol.
                self._messages.put({"__malformed__": line})
                continue
            self._messages.put(message)
        self._messages.put(None)

    def _send(self, message: dict[str, Any]) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method: str, params: dict[str, Any], timeout: Optional[float] = None) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + (timeout or self.timeout)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise McpError(f"{method}: no answer within {timeout or self.timeout} s")
            try:
                message = self._messages.get(timeout=remaining)
            except queue.Empty:
                continue
            if message is None:
                raise McpError(f"{method}: the server exited (code {self.process.poll()})")
            if "__malformed__" in message:
                raise McpError(f"the server wrote a line that is not JSON-RPC: {message['__malformed__'][:200]}")
            if "method" in message and "id" in message:
                # A request from the server (roots/list, ping, sampling): answer it.
                if message["method"] == "roots/list":
                    self._send({"jsonrpc": "2.0", "id": message["id"], "result": {"roots": []}})
                elif message["method"] == "ping":
                    self._send({"jsonrpc": "2.0", "id": message["id"], "result": {}})
                else:
                    self._send(
                        {
                            "jsonrpc": "2.0",
                            "id": message["id"],
                            "error": {"code": -32601, "message": "not supported by the test client"},
                        }
                    )
                continue
            if "method" in message:
                self.notifications.append(message)
                continue
            if message.get("id") != request_id:
                continue
            if "error" in message:
                raise McpError(f"{method}: {message['error']}")
            return message.get("result") or {}

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        cursor: Optional[str] = None
        while True:
            result = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools.extend(result.get("tools") or [])
            cursor = result.get("nextCursor")
            if not cursor:
                return tools

    def call_tool(self, name: str, arguments: dict[str, Any], timeout: Optional[float] = None) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)


def text_of(result: Mapping[str, Any]) -> str:
    """The text parts of a tools/call result, joined."""

    return "\n".join(part.get("text", "") for part in result.get("content") or [] if part.get("type") == "text")
