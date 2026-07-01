# IDCAgent

MCP access to NCI Imaging Data Commons metadata endpoints for cancer imaging cohort discovery, DICOM collection review, and reproducible image-data queries.

This repository follows the BioRouter `.brxt` extension convention used by `SPOKEAgent` and `UCSFOMOPAgent`: a root `manifest.json`, Python package under `src/`, and optional bundled skills under `skills/`.

## Tools

- `get_idcagent_status`: report configured environment variables without revealing secrets.
- `get_idcagent_request_plan`: explain whether an API request is read-only or requires explicit mutation approval.
- `call_idcagent_api`: call a platform API endpoint with write methods blocked unless `allow_mutation=true`.
- `summarize_idcagent_resource`: summarize a JSON export or API payload without making a network call.

## Configuration

| Variable | Required | Secret | Purpose |
|---|---:|---:|---|
| `IDC_API_BASE_URL` | false | false | IDC API base URL |
| `IDC_API_TOKEN` | false | true | Optional IDC bearer token for authenticated resources |
| `IDC_LOG_LEVEL` | false | false | Logging level |


## Build

```bash
uv sync
scripts/build_brxt.sh
```

The bundle is written to `dist/idcagent.brxt`.

## Install in BioRouter

```bash
biorouter extension install dist/idcagent.brxt
```

Add the required secrets with `--secret KEY=value` or configure them in the BioRouter UI.

## License

Apache-2.0. See `LICENSE`.
