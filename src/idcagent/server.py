"""IDCAgent: a stdio bridge to the NCI Imaging Data Commons hosted MCP server.

IDC runs an official MCP server at api.imaging.datacommons.cancer.gov/mcp (no
authentication). Biorouter starts extensions over stdio, so this bridge offers
IDC's tools locally and forwards each call to the hosted server.

The tool list comes from tools_snapshot.json, the definitions reviewed for this
release, not from the network. Starting the extension therefore never fails
and never advertises zero tools: when IDC is unreachable or rate limits the
bridge (HTTP 429), each call returns that as a tool result the model can read,
and ``idc_status`` reports it. Every IDC tool reads public data, so each is
marked read only and Biorouter's Smart approval runs it without asking.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Optional

import mcp.types as mcp_types
from fastmcp import Client, FastMCP
from fastmcp.server.providers.proxy import ProxyTool
from fastmcp.tools import ToolResult

from idcagent import __version__, upstream

LOG_LEVEL_ENV = "IDC_LOG_LEVEL"
logger = logging.getLogger("idcagent")

BRIDGE_NOTE = (
    "IDCAgent is a Biorouter bridge to IDC's hosted MCP server; the data is public and needs no "
    "key. If a call reports that IDC is unreachable or rate limited, wait and try again, and "
    "call idc_status to see the last error. Never download imaging data without the person's "
    "go-ahead: report counts and size_TB first."
)
READ_ONLY = mcp_types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)


class BridgeState:
    def __init__(self) -> None:
        self.last_error: Optional[str] = None
        self.last_ok: Optional[str] = None


def describe_failure(error: BaseException, endpoint: str, http: Optional[dict[str, Any]] = None) -> str:
    status = (http or {}).get("status")
    if status == 429:
        retry = (http or {}).get("retry_after")
        wait = f" Retry after {retry} seconds." if retry else " Wait a minute before trying again."
        return f"IDC's hosted MCP server is rate limiting requests (HTTP 429).{wait}"
    if isinstance(status, int):
        return f"IDC's hosted MCP server answered HTTP {status}. Try again later; if it persists, IDC may be down."
    text = str(error).strip() or type(error).__name__
    return f"Could not reach IDC's hosted MCP server at {endpoint}: {text[:300]}"


class BridgedTool(ProxyTool):
    """A snapshot tool that forwards to the hosted server and reports failures as results."""

    def bind_state(self, state: BridgeState, endpoint: str) -> "BridgedTool":
        object.__setattr__(self, "_state", state)
        object.__setattr__(self, "_endpoint", endpoint)
        return self

    async def run(self, arguments: dict[str, Any], context: Any = None) -> ToolResult:
        state: BridgeState = getattr(self, "_state")
        http: dict[str, Any] = {}
        token = upstream.http_errors.set(http)
        try:
            result = await super().run(arguments, context)
        except Exception as error:  # noqa: BLE001 - every failure becomes a readable result
            message = describe_failure(error, getattr(self, "_endpoint"), http)
            state.last_error = f"{self.name}: {message}"
            logger.warning("IDC call %s failed: %s", self.name, message)
            return ToolResult(content=[mcp_types.TextContent(type="text", text=message)], is_error=True)
        finally:
            upstream.http_errors.reset(token)
        state.last_ok = self.name
        return result


def build_tools(
    snapshot: dict[str, Any], factory: Callable[[], Client], state: BridgeState, endpoint: str
) -> list[BridgedTool]:
    tools = []
    for item in snapshot["tools"]:
        definition = mcp_types.Tool(
            name=item["name"],
            title=item.get("title"),
            description=item.get("description"),
            input_schema=item["input_schema"],
            output_schema=item.get("output_schema"),
            annotations=READ_ONLY,
        )
        tools.append(BridgedTool.from_mcp_tool(factory, definition).bind_state(state, endpoint))
    return tools


def create_server(endpoint: str = upstream.ENDPOINT) -> FastMCP:
    snapshot = upstream.load_snapshot()
    state = BridgeState()
    instructions = f"{BRIDGE_NOTE}\n\n{snapshot.get('instructions') or ''}".strip()
    mcp = FastMCP(name="IDCAgent", instructions=instructions, version=__version__)

    def factory() -> Client:
        return upstream.client(endpoint)

    for tool in build_tools(snapshot, factory, state, endpoint):
        mcp.add_tool(tool)

    release = snapshot.get("release") or {}

    @mcp.tool(name="idc_status", annotations=READ_ONLY)
    async def idc_status(check: bool = True) -> dict[str, Any]:
        """Report the IDC endpoint, the data release this bridge was reviewed against, and whether IDC answers now.

        With check=true (the default) it calls IDC's get_idc_version once. It never sends any credential:
        IDC needs none.
        """

        report: dict[str, Any] = {
            "extension": f"IDCAgent {__version__}",
            "endpoint": endpoint,
            "reviewed_against": {"taken": snapshot.get("taken"), **(release if isinstance(release, dict) else {"release": release})},
            "tools": len(snapshot["tools"]),
            "last_error": state.last_error,
        }
        if check:
            http: dict[str, Any] = {}
            token = upstream.http_errors.set(http)
            try:
                async with factory() as session:
                    live = await session.call_tool("get_idc_version", {}, raise_on_error=False)
                text = "\n".join(getattr(part, "text", "") for part in live.content)
                report["reachable"] = not live.is_error
                report["live_release"] = live.structured_content or text[:500]
            except Exception as error:  # noqa: BLE001
                report["reachable"] = False
                report["error"] = describe_failure(error, endpoint, http)
                state.last_error = f"idc_status: {report['error']}"
            finally:
                upstream.http_errors.reset(token)
        return report

    return mcp


def main() -> None:
    level = os.getenv(LOG_LEVEL_ENV, "INFO").upper()
    logging.basicConfig(level=getattr(logging, level, logging.INFO))
    create_server().run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
