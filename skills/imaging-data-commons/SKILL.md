---
name: imaging-data-commons
description: "How to call IDCAgent's tools to explore NCI Imaging Data Commons."
license: Apache-2.0
user-invocable: false
---

# Calling IDCAgent

This skill says how to call the IDCAgent extension's tools. For imaging study
design, DICOM handling and image analysis, use the BAAM skill
`biomedical-imaging-pathology`.

IDCAgent is a bridge to the official NCI Imaging Data Commons (IDC) MCP server at
`api.imaging.datacommons.cancer.gov/mcp`. IDC's data is public and needs no key.
Every tool reads; nothing changes data, so Biorouter runs them without asking.

## Order of work

1. Ground first. Call `list_attributes`, then `get_attribute_values` for the
   attribute you want to filter on, so filter values are real ones. Before SQL,
   call `list_tables` and `get_table_schema`.
2. Use `build_cohort` for attribute filters (`terms` such as
   `{"collection_id": ["nlst"], "Modality": ["CT"]}`, `ranges` for numbers) and
   `run_sql` for joins and aggregates (read-only DuckDB over `index` and the
   per-modality tables such as `seg_index`, `ct_index`, `sm_index`).
3. For clinical attributes (staging, demographics, therapy) call
   `list_clinical_tables`, then `get_clinical_table_schema` and `get_clinical_table`,
   or `run_sql` against `clinical.<table>`.
4. IDC is over 100 TB. Report patients, series and `size_TB` before anything is
   downloaded, and download only with the person's go-ahead. `get_cohort_urls`
   returns public S3 URLs; the data moves straight from the public buckets.
5. Use `get_viewer_url` to let the person look at images without downloading,
   `get_licenses` before reuse (CC BY versus CC BY-NC), and `get_citations` for the
   papers to cite.

## Rules

- Trust a result's `filters_applied`, not your intent, and pass on any `warnings`.
- `idc_status` shows the endpoint, the IDC data release this bridge was reviewed
  against, whether IDC answers now and the last error. Call it when a tool reports
  that IDC is unreachable or rate limited (HTTP 429); then wait and try again rather
  than repeating the call at once.
- Quote IDC identifiers (`collection_id`, `SeriesInstanceUID`, `StudyInstanceUID`)
  and the IDC version in anything you report, so the query can be repeated.
