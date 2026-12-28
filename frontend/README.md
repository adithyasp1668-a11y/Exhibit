# Exhibit operator workspace

Member 1 owns the Next.js frontend. The nine operator sections, public landing page and Curious Eye intro run without a backend. The frontend consumes no live data until Member 2 confirms and publishes the versioned contract. A dash or an unavailable state means there is no authoritative reading. See the [pre-integration handoff](HANDOFF.md) for endpoints, screenshots, coverage and outstanding decisions.

## Run from a clone

Use Node 24 LTS and npm with the checked-in lockfile. From the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open [the landing page](http://localhost:3000) or [the dashboard](http://localhost:3000/overview). The production workflow is `npm run build` followed by `npm start`. Both run from `frontend/`. The local npm configuration preserves the lockfile's legacy peer resolution for the existing ESLint toolchain.

## Configuration

No environment file is required for disconnected use. The only application setting is the server-side `API_INTERNAL_URL`. Copy `.env.example` to `.env.local` to override the proxy origin. Set it before building or starting development. The loopback default assumes Next and FastAPI share a host. On separate machines use the approved protected origin reachable from Next. Setting the origin alone does not enable any live controls. Browser code uses same-origin paths. Sessions, cluster credentials and model keys are owned by other components.

## Verify

```sh
npm test
npm run lint
npm run typecheck
npm run build
```

The unit tests use synthetic inputs solely to exercise formatting, trace direction, event replay and lifecycle presentation. UI pages do not load these fixtures. Exact dependency versions are in `package-lock.json`. The handoff records the versions used for verification.
