# Project Continuity Snapshot

**Last Updated**: 2026-12-13T03:08:00+05:30
**Last Task**: Made `SubmitAlertForm` accept any custom service/product (`datalist` + free text), made `ServiceBlastRadius` dynamic for custom services, and prioritized `Submit New Alert` in `Sidebar` + `Inbox`.

## Architecture & Subsystems
- `frontend/` — Next.js 16.5.1 (App Router, React 19, Tailwind v4, Port 3000). Skeuomorphic zero-gradient UI, Plus Jakarta Sans + JetBrains Mono, `NEXT_PUBLIC_MOCK=1` demo mode.
- `backend/` — FastAPI + SQLite (`exhibit.db`, Port 8000), `google-genai` tool-calling orchestrator, proof linker, action gate, read-only telemetry tools (`prometheus`, `jaeger`, `logs`, `k8s`, `changes`).

## Dev Run Commands
- Both: `./a.sh` (or `NEXT_PUBLIC_MOCK=1 ./a.sh`)
- Frontend (mock): `cd frontend && NEXT_PUBLIC_MOCK=1 npm run dev`
- Frontend (lint/build): `npm --prefix frontend run lint && npm --prefix frontend run build`
- Backend: `cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000`
- Backend tests: `backend/.venv/bin/pytest backend/tests`

## Key Architectural Quirks & Gotchas
- Next.js 16 Cache Components enabled: `usePathname()` / `useParams()` must be wrapped in `<Suspense>`.
- `next build` requires `BypassSandbox: true` (Turbopack child loopback TCP + `next/font/google`).
- Python 3.9.6 on host: keep `from __future__ import annotations` + `typing` generics.

## Recent Changes & Touchpoints
- `.env.example`, `backend/requirements.txt`
- `backend/app/{main,orchestrator,gemini_client,proof_linker,action_gate,schemas,store}.py`
- `backend/app/tools/{redact,prometheus,jaeger,logs,k8s,changes}.py`
- `backend/tests/test_backend.py`

## Active / Pending Next Steps
- Architecture deepening candidates ready for user pick (`mp-improve-codebase-architecture`).
- Infra (`infra/`), fault scenarios (`faults/`), baseline (`baseline/`), evaluator (`eval/`).
