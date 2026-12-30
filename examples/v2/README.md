# V2 example: two products, one set of code

Exhibit V2 follows a transaction through steps named in a file. These two workflows share every line of backend and screen code. This example only records and shows. Incidents, plans and approvals are in [the V2 contract](../../docs/contracts/v2.md).

## Try it without setting anything up

```bash
backend/.venv/bin/python examples/v2/replay.py
```

It uses a temporary database and deletes it. The events are sent twice, so the second delivery is all duplicates. Expected ending:

```text
checkout v1 / order-201: INCOMPLETE
  shipping was explicitly rejected. Already succeeded: payment.
subscription v1 / sub-104: INCOMPLETE
  activation was explicitly rejected. Already succeeded: payment.
```

## See it on the website

Create two different codes with `openssl rand -hex 32`. In `.env`, use a disposable database:

```bash
EXHIBIT_DB_PATH=/tmp/exhibit-v2-demo.db
EXHIBIT_REVIEWERS=alice:FIRST_CODE
EXHIBIT_V2=1
EXHIBIT_V2_WORKFLOWS=examples/v2/workflows
EXHIBIT_V2_SOURCES=demo/fixtures:SECOND_CODE
EXHIBIT_V2_MEMBERS=alice:demo
NEXT_PUBLIC_EXHIBIT_V2=1
```

Start both parts with `./run.sh`, then send the events:

```bash
EXHIBIT_V2_TOKEN=SECOND_CODE backend/.venv/bin/python examples/v2/replay.py --url http://127.0.0.1:8000
```

Sign in as `alice` and open **Workflows**. `NEXT_PUBLIC_EXHIBIT_V2` is fixed when the website is built, so rebuild after changing it.

**Cleanup.** Stop both parts, remove those lines from `.env` and delete `/tmp/exhibit-v2-demo.db*`.

## Add a workflow

1. Add a file to `workflows/` with an `id`, a `version` and ordered `steps`. Restart the backend.
2. Send events to `POST /api/v2/events` with `Authorization: Bearer <source token>`. See `events/` for complete ones.

A published version cannot change. Raise `version` to change the steps. Existing transactions keep the version they started with.

## What the states mean

| State | Meaning |
|---|---|
| `complete` | Every step succeeded |
| `incomplete` | A step was explicitly rejected. Earlier successes stay recorded |
| `in_progress` | A step has not reported yet. That does not prove it failed |
| `uncertain` | A timeout, a missing sequence number or contradictory events. A person must look |

`status` is `succeeded`, `rejected` or `timed_out`. Send `rejected` only when the operation definitely did not happen. A later definitive event settles a timeout. A second report after a definitive one is treated as a contradiction, because it may be a repeated charge.

| Answer | When |
|---|---|
| 202 | Stored, or `"duplicate": true` for an identical replay |
| 401 | Unknown integration credential |
| 409 | The event ID or sequence number was used with other content, or the workflow version differs from the one the transaction started with. The original stays and the transaction becomes `uncertain` |
| 422 | Outside the contract. The answer names the field and never repeats its value |

Send opaque references only: no credentials, payment details or personal data. Exhibit never opens an `evidence_ref`.

## Limits of this milestone

- Workflow files, sources and members are set by whoever runs the backend and read at start. All workspaces share the workflow files.
- A person belongs to one workspace.
- A contradiction cannot be cleared, so that transaction stays `uncertain`. A reviewer can record its real outcome from the receipt, which settles it for its incident.
