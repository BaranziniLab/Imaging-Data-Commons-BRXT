# Imaging Data Commons

A Biorouter extension for NCI Imaging Data Commons.

NCI [Imaging Data Commons](https://portal.imaging.datacommons.cancer.gov/) (IDC) for
Biorouter, through IDC's official hosted MCP server: find public cancer imaging
collections, build cohorts from DICOM attributes, read clinical tables, run read-only
SQL over the IDC index, and get viewer and download URLs.

Current version: **0.2.1**

This is a Biorouter extension (a `.brxt` bundle). Install it from BAAM in Biorouter, or
from a file:

```bash
biorouter extension install dist/idcagent.brxt
```

## What changed in 0.2.0

Version 0.1.0 called IDC's v1 REST API, which IDC has retired (it answers 410). 0.2.0
is a stdio bridge to the hosted MCP server IDC now runs at
`https://api.imaging.datacommons.cancer.gov/mcp`. IDC's data is public, so the bridge
holds no key: `IDC_API_TOKEN` and `IDC_API_BASE_URL` are gone and the endpoint is fixed.

## How the bridge works

- **The tool list is local.** The bridge lists the definitions in
  `src/idcagent/tools_snapshot.json`, reviewed against IDC v25 (API 3.0.0b7), and
  forwards each call to the hosted server. Starting the extension never needs the
  network, so it never comes up with zero tools.
- **Failures are results.** When IDC is unreachable or rate limits the bridge
  (HTTP 429), the call returns a message saying so, with the wait IDC asked for, and
  `idc_status` keeps the last error.
- **Read only.** Every IDC tool reads public data, so each is marked read only and
  Biorouter's Smart approval runs it without asking.
- **No redirects.** The bridge never follows a redirect off the endpoint.

## Tools

IDC's 19 tools: `get_idc_version`, `get_stats`, `get_release_changes`,
`list_collections`, `get_collection`, `list_analysis_results`, `list_attributes`,
`get_attribute_values`, `list_tables`, `get_table_schema`, `list_clinical_tables`,
`get_clinical_table_schema`, `get_clinical_table`, `build_cohort`, `run_sql`,
`get_cohort_urls`, `get_viewer_url`, `get_citations` and `get_licenses`. The bridge adds
`idc_status`: the endpoint, the reviewed IDC release, whether IDC answers now and the
last error.

## Settings

| Variable | Required | Secret | Purpose |
| --- | --- | --- | --- |
| `IDC_LOG_LEVEL` | no | no | Logging level |

## Development

```bash
uv sync --locked
uv run python -m unittest discover -s tests -v   # BRXT_OFFLINE=1 skips the hosted tests
uv run python scripts/build_brxt.py --previous previous/idcagent.brxt
```

When IDC changes its server, `tests/test_hosted.py` fails on the drift. Run
`uv run python scripts/refresh_snapshot.py --diff`, review the change, write the
snapshot, update `tests/expected_tools.json` and `tools_count`, and bump the version
with `scripts/version.py`. The release workflow publishes a pushed `vX.Y.Z` tag that
equals the manifest version.

## Provenance and credits

Bridges to IDC MCP server by Imaging Data Commons; extension by the Baranzini Lab.

The service below, run by its publisher, does the work; the Baranzini Lab wrote the extension that forwards calls to it.

### Sources

| Source | Version or commit | Licence | Credit and people | Use and what |
| --- | --- | --- | --- | --- |
| [IDC MCP server](https://github.com/ImagingDataCommons/IDC-REST-MCP) | version 3.0.0b7 | Apache-2.0 | Imaging Data Commons; people: Andrey Fedorov, Steve Pieper | text copied and run by its publisher, which the extension forwards calls to: src/idcagent/tools_snapshot.json copies the tool definitions and instructions that the hosted server (api.imaging.datacommons.cancer.gov/mcp) publishes, reviewed against API 3.0.0b7; every call is forwarded to that server, which Imaging Data Commons runs |
| [FastMCP](https://github.com/PrefectHQ/fastmcp) | version 4.2.4 | Apache-2.0 | Prefect | installed as a dependency: Python dependency: the MCP framework the bridge serves its tools with and forwards calls through |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | version 2.3.0 | MIT | Anthropic, PBC | installed as a dependency: Python dependency: the MCP types (mcp.types) the bridge builds its tools, results and annotations from; FastMCP installs it |
| [httpx2](https://github.com/pydantic/httpx2) | version 2.16.2 | BSD-3-Clause | Pydantic Services Inc. and individual contributors, and Encode OSS Ltd | installed as a dependency: Python dependency: the HTTP client the bridge sends every call to the hosted server with; FastMCP installs it |

Changes for Biorouter: The lab wrote the bridge around the hosted service. It lists the copied tool definitions, marks every tool read only, forwards each call and reports IDC's errors as results.

### Data and services

| Data or service | Kind | Provider | Terms | How it is used | Citation |
| --- | --- | --- | --- | --- | --- |
| [NCI Imaging Data Commons REST API (api.imaging.datacommons.cancer.gov)](https://api.imaging.datacommons.cancer.gov) | service | National Cancer Institute Imaging Data Commons | each collection carries its own data licence, which get_licenses reports (see `NOTICE`); IDC asks users of its data to cite the per-dataset citations and the IDC paper (IDC-REST-MCP's README at 3.0.0b7) | read at run time | Fedorov et al., the IDC paper, doi:10.1148/rg.230180 (as IDC-REST-MCP's README asks), with the per-dataset citations get_citations returns |

### Earlier versions

| Idea | Credit and people | What it shaped | Citation |
| --- | --- | --- | --- |
| [Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills) | K-Dense Inc. | the choice of service for version 0.1.0 followed K-Dense's skill list one for one (its imaging-data-commons skill) | Timothy Kassis, Vinayak Agarwal, Yuhuan He, Darshil Patel and Aubrey M. Brueckner. Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents. arXiv:2609.00065 (2026). doi:10.48550/arXiv.2609.00065 |

### Contributors

- Wanjun Gu, Baranzini Lab, UCSF: author

The copyright lines and licences of the components above are in `NOTICE`.

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.

## License

Apache-2.0. See `NOTICE`.
