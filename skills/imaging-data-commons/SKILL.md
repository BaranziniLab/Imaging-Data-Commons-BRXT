---
name: imaging-data-commons
description: Use IDCAgent when working with NCI Imaging Data Commons platform data, API resources, provenance, or reproducibility checks from inside BioRouter.
license: Apache-2.0
user-invocable: false
---

# IDCAgent Skill

Use this extension to inspect public IDC collections, studies, series, and metadata before planning imaging-analysis downloads or cohorts.

## Operating rules

- Start with `get_idcagent_status` to confirm whether credentials and base URLs are configured.
- Use `get_idcagent_request_plan` before any endpoint that may create, update, launch, upload, or delete a resource.
- Prefer read-only `GET` requests through `call_idcagent_api` while exploring.
- Do not pass `allow_mutation=true` unless the user has explicitly approved the exact operation, target resource, and expected side effect.
- Preserve platform IDs, versions, owners/authors, timestamps, and URLs in any report.
- Never print API tokens, passwords, bearer headers, or session cookies.

## Useful starting endpoints

- `/collections`
- `/analysis_results`
- `/cohorts`
