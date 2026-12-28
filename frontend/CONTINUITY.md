# Frontend Continuity Snapshot

**Last Updated**: 2026-12-27
**Branch**: `frontend` (branched from `main` at `a4a9e26`)  
**Last Task**: Connected the workspace to the backend routes that run today (`/api`).

## Architecture & Stack (`frontend/`)
- **Framework**: Next.js 16.5.3 (App Router, Turbopack, Cache Components, Partial Prefetching), React 19.3.1, TypeScript 5, Port 3000.
- **UI & Viz**: Tailwind CSS v4, `tw-animate-css`, shadcn/ui (`components.json`, `radix-ui`, `cva`, `clsx`, `tailwind-merge`), `lucide-react`, `@xyflow/react`, `recharts`.
- **Proxy**: `next.config.ts` rewrites the `/api` sections the screens use, and `/api/v1/:path*`, to `API_INTERNAL_URL` (default `http://127.0.0.1:8000`). The address is fixed at build time, so rebuild after changing it. The Alertmanager webhook is not passed on.
- **Assets**: `public/brand/` (logo assets derived from the supplied lockup), `src/app/icon.jpg` (tab favicon). All starter SVGs and `favicon.ico` removed.

## Active routes

- `/` serves the public landing page. The intro animation plays once per browser session, has no skip button (Escape ends it) and is left out under reduced motion. The hero eye shows simulator log lines from `src/components/landing/hero-logs.ts`. In the example answer, solid lettering means a finding has evidence and outlined lettering means it is a guess. The service map is an illustration, and the example answer comes from the recorded S10 checkout run described in `src/components/landing/case-data.ts`. Nothing on the page is live data.
- `/overview`, `/incidents`, `/investigations`, `/services`, `/fault-dna`, `/recovery`, `/reports`, `/integrations` and `/settings` are the primary workspace destinations.
- `/business-recovery` shows `GET /api/v1/recovery` beside service health from `GET /api/v1/services`. Rules and milestones are in `src/lib/recovery.ts` (tested in `tests/recovery.test.mjs`). The API tells most timeline events apart only by their text, so changing a sentence in `recovery_api.py` or `cases.py` means changing the patterns there. Unknown values stay unknown: only service readings from the last minute count as health.
- `/incidents/[id]` retains the case selection across evidence tabs and the Fault DNA round trip.
- `/transactions`, `/approvals` and `/evaluation` open the corresponding recovery or reporting views.
- Page search, navigation, tabs, source details and reduced-motion preferences work locally. The screens show live records from `/api`. Without a backend they say so and keep trying. Matching orders to payments is not built in the backend, so no screen shows it.

## Core Modules
- `src/lib/live/` — the connection in use: `client.ts` (requests and live steps), `types.ts` (mirrors `backend/app/schemas.py`), `cases.ts` (plain labels and rules, tested in `tests/live-cases.test.mjs`), `reviewer.ts` (token kept in this tab only)
- `src/components/live/` — the provider (refreshes every 10 s, 2.5 s during an investigation) and the connected panels
- The next four entries are for the planned `/api/v1` contract. No screen uses them yet.
- `src/types/contracts.ts` — canonical v1.0 snake_case types (`Exhibit_Team_Integration_v1.0.md` §§09–15, §21)
- `src/lib/api.ts` — typed `/api/v1` client (CSRF header, `Idempotency-Key`, normalized `ApiError`)
- `src/lib/format.ts` — UTC timestamps, ms durations, per-currency minor units (never summed)
- `src/hooks/use-incident-stream.ts` — SSE subscriber (`Last-Event-ID` dedup, gap/reset refetch, stale state)
- `src/components/ui/` — `button`, `badge`, `card`, `separator`
- `src/components/shared/` — `status-pill` (icon+text+color), `empty-state`, `stale-banner`
- `src/components/graph/service-graph.tsx` — React Flow wrapper (`partial` trace badge)
- `src/components/charts/exposure-chart.tsx` — Recharts bar chart by currency
- `src/components/layout/` — `app-shell`, `sidebar-nav` (collapsible + logos), `top-bar`

## Dev & Verification Commands
- Dev server: `npm --prefix frontend run dev`
- Typecheck: `frontend/node_modules/.bin/tsc -p frontend/tsconfig.json --noEmit`
- Lint: `npm --prefix frontend run lint`
- Build: `npm --prefix frontend run build`

## Key Quirks & Gotchas
- Next.js 16 `cacheComponents: true`: wrap `usePathname()` / `useParams()` / `useSearchParams()` in `<Suspense>`.
- Turbopack uses a local worker during the build. Fonts are bundled locally from the locked Fontsource packages.
- React 19 ESLint rule `react-hooks/set-state-in-effect`: never call `setState` synchronously inside `useEffect`.
- `@xyflow/react` props in this installed version do not accept `colorMode="dark"`.
- Node `v24.20.0`, npm `12.0.2`.

## Member 1 scope after dashboard brief reconciliation

The [team integration agreement](../docs/Exhibit_Team_Integration_v1.0.md) defines data semantics, ownership and acceptance. The dashboard brief defines presentation and navigation. Member 1 owns the public landing page, preloader, dashboard, browser client, UI tests and npm lockfile. M2 owns sessions, case persistence, event replay and action authorization. M3 supplies findings through M2. M4 supplies telemetry and lab operations through M2.

### Destination map

These criteria cover both the disconnected UI and the later live integration.

| Destination | Assigned workflow and design decision |
| --- | --- |
| Landing and preloader | Reserve `/` for the public introduction and link to `/overview`. Use a loading boundary while content is pending. Respect reduced motion and keep any cinematic assets in landing-only chunks. |
| Overview | Use up to four primary metrics for health and freshness, active incidents, online/affected services, and exposure by currency. Show recent incidents, a supported priority finding and an investigation shortcut. Link to details. |
| Incidents | Keep `/incidents` for manual intake, keyboard-accessible search, sorting, filtering and history. A row opens a preview drawer with a link to the durable case URL. |
| Investigations | Use an investigation index leading to the existing `/incidents/[id]` workspace. Keep steps, observed graph/evidence and finding/review in three panes on desktop and tabs on mobile. Summary, Evidence, Logs, Metrics, Traces and Timeline share the same incident and evidence version. |
| Service Map | Keep `/services` for the searchable observed graph and service inspector. Draw caller-to-callee edges from spans, label partial traces, and tie waterfall, selection, zoom and full-screen view to the selected trace. |
| Fault DNA | Provide a dedicated case-scoped view of M3's hypotheses, support, contradictions, missing checks and sensitivity. Link citations to retained evidence. Display history and numeric confidence only when supplied with provenance. |
| Recovery | Group existing transactions and approvals under Recovery. Preserve direct transaction and approval URLs. Show receipt, shipping eligibility, currency and revision alongside preview, approve, block, execute and verification. Keep restricted lab controls role-scoped. |
| Reports | Include the existing evaluation view, paired attempts and misses. Compute trends and resolution time only from sufficiently complete, dated lifecycle records. Show unavailable measures explicitly. |
| Integrations and Settings | Place these in secondary navigation. Distinguish last successful sample from current connection. Store browser preferences locally where appropriate. Workspace configuration, identity and notification delivery need corresponding server support. |

### Shared interaction and delivery

Use the supplied brand tokens with Geist interface text, Space Grotesk headings and IBM Plex Mono technical text. Reserve Aquire for a licensed asset. The shell needs breadcrumbs, searchable navigation and case lookup (Cmd/Ctrl+K), environment, connection status, notifications, profile and on-demand contextual assistance. Keep scope visible when switching cases or environments. Use compact navigation on tablets, a drawer on mobile, visible focus and reduced-motion alternatives.

Keep server state in TanStack Query when wiring the versioned API. Key cached data by environment, incident and evidence version as applicable. Refresh authoritative data after writes and on SSE gaps. Bound reconnect polling and display stale status. Load topology, charts and long log views on demand and virtualize long logs. CSS transitions cover simple motion without a runtime animation dependency.

### Integration discrepancies and acceptance

| Current checkout | Integration decision |
| --- | --- |
| Next forwards `/api/v1` as specified. FastAPI serves `/api/incidents`, returns arrays with offset pagination, and accepts a different alert body. | The screens use `/api` through `src/lib/live/client.ts` until M2 supplies the versioned routes, session and response envelopes. The v1 client is kept for that move. |
| The backend streams `/stream`; the browser expects named, numbered `/events` and replay. | The screens use `/stream` and drop repeated steps; regular refreshes cover gaps. The stream must keep `Cache-Control: no-transform`, or Next compresses it and holds every step until the end. |
| Legacy `POST .../approve` executes the action. The v1 operator workflow has separate approval and execution requests. | The screens use the legacy route. One button, "Approve and run", says in its confirmation that the command runs straight away. It needs an accepted cause, a passed safety check and a second reviewer. The accepted cause is enforced only in the browser on this branch. Split the button when M2 separates the two requests. |
| The case model and the standalone M3 Finding differ. | M2 exposes the versioned finding and retained evidence through the case API. Show unknown or unavailable while evidence is missing. |

The first connected proof is opening a case by URL, refreshing mid-investigation, inspecting a citation and rejecting a diagnosis with execution still unavailable. Test an empty inbox separately from a failed request. Add a mobile keyboard and focus check. Measure LCP ≤2.5 s, INP ≤200 ms, CLS ≤0.1, cached reads ≤200 ms, investigation acknowledgement ≤500 ms and Lighthouse performance ≥90. These remain targets until measured.
