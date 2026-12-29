# Exhibit operator workspace

Member 1 owns this Next.js website: the landing page, login, sign-up request and the dashboard. It shows only what the backend answers. A dash, "unknown" or an empty page means there is no reading. The [handoff](HANDOFF.md) is an early record and describes the state before V2.

## Run from a clone

Use Node 24 LTS and npm with the checked-in lockfile. From the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open [the landing page](http://localhost:3000) or [the dashboard](http://localhost:3000/overview). The production workflow is `npm run build` followed by `npm start`. Both run from `frontend/`. The local npm configuration preserves the lockfile's legacy peer resolution for the existing ESLint toolchain.

## Configuration

| Variable | When it is read | Needed | Meaning |
|---|---|---|---|
| `API_INTERNAL_URL` | **Build and run time** | In production | Origin of the FastAPI backend as this server reaches it, without a path. Default `http://127.0.0.1:8000`. The build stores it in the proxy rules; the service metrics route reads it again on each request. Give both the same value |
| `NEXT_PUBLIC_EXHIBIT_V2` | **Build time only** | For V2 | `1` adds V2 Incidents, Workflows, API keys, service snapshots and the GitHub service map. Anything else leaves them out |

Neither is a secret. Changing either one needs a new build. Put no token, password or model key here: `NEXT_PUBLIC_` values are sent to every visitor. For local work copy `.env.example` to `.env.local`.

### Production build

Node 24 and npm, from `frontend/`:

```sh
npm ci
API_INTERNAL_URL=https://YOUR-BACKEND NEXT_PUBLIC_EXHIBIT_V2=1 npm run build
API_INTERNAL_URL=https://YOUR-BACKEND npm start
```

On a host such as Vercel, use `frontend` as the root directory and set both variables before the build. A server on the internet cannot reach the `127.0.0.1` default, so the public pages work without a backend but login does not.

### What the backend must have

- `FRONTEND_ORIGIN` is the exact address people open, with scheme and port. Otherwise login and every change is refused. Use HTTPS: for every address except `http://localhost:3000` and `http://127.0.0.1:3000` the session cookie is marked secure.
- `EXHIBIT_REVIEWERS` and `EXHIBIT_ROLES` decide who can log in, approve and execute.
- V2 also needs `EXHIBIT_V2=1`, `EXHIBIT_V2_WORKFLOWS` and `EXHIBIT_V2_MEMBERS`. Plans need `EXHIBIT_V2_POLICY` and an executor. If V2 is on here but off there, the V2 pages open and say that they are not available.
- The browser only talks to this website. The proxy passes on the routes in `next.config.ts`. It does not pass on `/api/v2/events`, `/api/v2/observations` or `POST /api/v2/service-snapshots`, so connected systems must call the backend directly.
- The proxy waits up to 120 seconds, because a plan is tested before it answers. A load balancer in between must not stop sooner.

## Verify

```sh
npm test
npm run lint
npm run typecheck
npm run build
```

The unit tests use synthetic inputs solely to exercise formatting, trace direction, event replay and lifecycle presentation. UI pages do not load these fixtures. The V2 tests read the samples in `docs/contracts/v2-samples`, so a contract change shows up here. Exact dependency versions are in `package-lock.json`. The handoff records the versions used for verification.

### API onboarding and incident transparency

Open Data sources with an existing workspace account. A workspace operator can create a key for an application, choose its environment and grant event intake, service snapshots, or both. A connected backend reads the key from its server-side environment. The copyable API example uses a variable in the authorization header. Verify reception uses the last reading returned by the backend.

The environment policy controls Observe, Recommend and Controlled recovery. Changing a policy requires a workspace administrator. Grants, source reception and service health are displayed separately. Older V2 deployments retain their default-environment key flow when the connection route returns 404.

Workspace activity links recorded operations to incident evidence and review. The incident view uses reported model request counts, memory decisions, verified resolutions and prevention advice. A missing request count is unknown. Sandbox experiments require a server-supplied scenario, a healthy baseline, an authorized operator, a duration and explicit consent. An associated incident is a time match. Its verification remains independently visible on the incident page.

Build with `NEXT_PUBLIC_EXHIBIT_V2=1`. Set `API_INTERNAL_URL` to the Member 2 backend implementing [the shared contract](../docs/contracts/final-integration.md). The sandbox also needs Member 4’s registered adapter, a staging allowlist and the operator roles listed in the contract.
