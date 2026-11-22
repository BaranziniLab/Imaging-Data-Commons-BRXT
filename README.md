# IDCAgent

NCI [Imaging Data Commons](https://portal.imaging.datacommons.cancer.gov/) (IDC) for
Biorouter, through IDC's official hosted MCP server: find public cancer imaging
collections, build cohorts from DICOM attributes, read clinical tables, run read-only
SQL over the IDC index, and get viewer and download URLs.

Current version: **0.2.0**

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

## License

Apache-2.0. See `NOTICE`.
