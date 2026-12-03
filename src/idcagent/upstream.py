"""Talk to the NCI Imaging Data Commons hosted MCP server.

The endpoint is fixed: IDC serves it at api.imaging.datacommons.cancer.gov/mcp
with no authentication, so the bridge holds no credential and reads no setting
that could point it at another host. Redirects are not followed.
"""

from __future__ import annotations

import datetime
import json
from contextvars import ContextVar
from importlib import resources
from typing import Any, Optional

import httpx2
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from idcagent import __version__

ENDPOINT = "https://api.imaging.datacommons.cancer.gov/mcp"
CLIENT_NAME = "Biorouter Imaging Data Commons"
CALL_TIMEOUT_SECONDS = 180.0
USER_AGENT = f"BiorouterImagingDataCommons/{__version__} (Biorouter extension; https://github.com/BaranziniLab/biorouter-imaging-data-commons)"


# The MCP client turns an HTTP error into a generic JSON-RPC error, so the bridge
# records the status itself. A call sets a fresh dict here; the request tasks the
# client starts inherit the context and write the last error status into it.
http_errors: ContextVar[Optional[dict[str, Any]]] = ContextVar("idc_http_errors", default=None)


async def _record_status(response: httpx2.Response) -> None:
    record = http_errors.get()
    if record is not None and response.status_code >= 400:
        record["status"] = response.status_code
        record["retry_after"] = response.headers.get("retry-after")


def http_client(**kwargs: Any) -> httpx2.AsyncClient:
    kwargs.setdefault("timeout", httpx2.Timeout(60.0, read=CALL_TIMEOUT_SECONDS))
    headers = dict(kwargs.pop("headers", None) or {})
    headers["User-Agent"] = USER_AGENT
    kwargs["follow_redirects"] = False
    hooks = dict(kwargs.pop("event_hooks", None) or {})
    hooks["response"] = [*hooks.get("response", []), _record_status]
    return httpx2.AsyncClient(headers=headers, event_hooks=hooks, **kwargs)


def client(endpoint: str = ENDPOINT) -> Client:
    """A new client for one call: each call opens its own short MCP session."""

    transport = StreamableHttpTransport(endpoint, httpx_client_factory=http_client)
    return Client(transport, name=CLIENT_NAME, timeout=CALL_TIMEOUT_SECONDS, init_timeout=60.0)


def load_snapshot() -> dict[str, Any]:
    """The reviewed tool definitions, taken from the hosted server (see scripts/refresh_snapshot.py)."""

    text = resources.files("idcagent").joinpath("tools_snapshot.json").read_text(encoding="utf-8")
    return json.loads(text)


async def fetch_definitions(endpoint: str = ENDPOINT) -> dict[str, Any]:
    """What the hosted server says now: instructions, tools and data release."""

    async with client(endpoint) as session:
        init = session.initialize_result
        tools = await session.list_tools()
        version = await session.call_tool("get_idc_version", {})
    info = getattr(init, "server_info", None) or getattr(init, "serverInfo", None)
    release: Any = version.structured_content
    if release is None:
        release = "\n".join(getattr(part, "text", "") for part in version.content)
        try:
            release = json.loads(release)
        except ValueError:
            pass
    return {
        "endpoint": endpoint,
        "taken": datetime.date.today().isoformat(),
        "server": {"name": getattr(info, "name", None), "version": getattr(info, "version", None)},
        "release": release,
        "instructions": getattr(init, "instructions", None),
        "tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "description": tool.description,
                "input_schema": tool.input_schema,
                "output_schema": tool.output_schema,
            }
            for tool in tools
        ],
    }
