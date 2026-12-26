# Frontend Continuity Snapshot

**Last Updated**: 2026-12-27T00:23:36+05:30  
**Branch**: `frontend` (branched from `main` at `a4a9e26`)  
**Last Task**: Scaffolded fresh Next.js 16 + TypeScript + Tailwind v4 frontend architecture and replaced default SVGs/favicon with Exibit brand logos.

## Architecture & Stack (`frontend/`)
- **Framework**: Next.js 16.5.3 (App Router, Turbopack, Cache Components, Partial Prefetching), React 19.3.1, TypeScript 5, Port 3000.
- **UI & Viz**: Tailwind CSS v4, `tw-animate-css`, shadcn/ui (`components.json`, `radix-ui`, `cva`, `clsx`, `tailwind-merge`), `lucide-react`, `@xyflow/react`, `recharts`.
- **Proxy**: `next.config.ts` rewrites `/api/v1/:path*` to `API_INTERNAL_URL` (default `http://127.0.0.1:8000` in `.env.example`).
- **Assets**: `public/logo.jpg` (expanded sidebar), `public/logo-mark.jpg` (collapsed sidebar), `src/app/icon.jpg` (tab favicon). All starter SVGs and `favicon.ico` removed.

## Active Routes (`src/app/(app)/`)
- `/` → redirects to `/overview`
- `/overview` — source freshness, open incidents, exposure per currency (`ExposureChart`)
- `/incidents` — alert inbox & manual alert entry (empty state)
- `/incidents/[id]` — 3-pane workspace (steps | React Flow `ServiceGraph` + evidence | Fault DNA + review)
- `/services` — observed dependency map (`ServiceGraph`)
- `/transactions` — incomplete paid orders & retry eligibility
- `/approvals` — separated dry-run, approve, block, execute controls
- `/evaluation` — matched baseline & Fault DNA comparisons
- `/integrations` — source connection status vs last sample

## Core Modules
- `src/types/contracts.ts` — canonical v1.0 snake_case types (`Exibit_Team_Integration_v1.0.md` §§09–15, §21)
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
- `next build` requires `BypassSandbox: true` (Turbopack loopback + `next/font/google`).
- React 19 ESLint rule `react-hooks/set-state-in-effect`: never call `setState` synchronously inside `useEffect`.
- `@xyflow/react` props in this installed version do not accept `colorMode="dark"`.
- Node `v24.20.0`, npm `12.0.2`.

## Pending Next Steps
- Wire **Overview & Incidents** inbox to M2 `/api/v1` (with manual alert submission modal & search/filters).
- Build interactive **3-pane Incident Workspace** (Fault DNA matrix, challenge toggle, trace waterfall, review form).
- Build **Transactions**, **Approvals & Lab**, **Evaluation**, and **Integrations** live views.
