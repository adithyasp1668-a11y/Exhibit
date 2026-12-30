# Start Exhibit

`run.py` checks the settings and starts the backend on port 8000 and the website on port 3000. It sends no event, causes no fault, approves nothing and deploys nothing. `run.sh` only finds Python and calls it.

| Command | Does |
|---|---|
| `python run.py` | Checks, then starts both. Ctrl+C stops both |
| `python run.py --build` | The same with a production build of the website |
| `python run.py check` | Only checks |
| `python run.py init FOLDER` | New codes, keys and settings for the [CustomWorks rehearsal](../integration/hybrid/V2_STAGING.md) |

`--env FILE` uses that file and ignores `.env`.

## Install once

You need Python 3.12 or newer (not 3.14.1), Node.js 22 or newer, and Git. Run everything from the repository folder.

**Windows 11, PowerShell**

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci --prefix frontend
```

**Ubuntu, also in WSL2**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
```

Windows and WSL2 cannot share `.venv` or `frontend/node_modules`. Use one clone for each, or keep both servers on one side. After a pull that changes `backend/requirements.txt` or `frontend/package-lock.json`, repeat the last two commands.

Only the CustomWorks rehearsal needs Docker Desktop. Turn on **Settings > Resources > WSL integration** for `Ubuntu-24.04`, and check with `wsl.exe -d Ubuntu-24.04 --exec docker version`.

## Start V1

```powershell
Copy-Item .env.example .env
.venv\Scripts\python.exe run.py
```

On Ubuntu: `cp .env.example .env`, then `./run.sh`. Before the start, put at least `EXHIBIT_REVIEWERS` into `.env`, or nobody can sign in. Everything else is explained in that file. V2 stays off while `EXHIBIT_V2` is empty.

## Start V2

Use a separate settings file and database. For the CustomWorks rehearsal `run.py init` writes both:

```powershell
.venv\Scripts\python.exe run.py init ..\exhibit-rehearsal
.venv\Scripts\python.exe run.py --build --env ..\exhibit-rehearsal\backend.env
```

| Setting | What it needs |
|---|---|
| `EXHIBIT_V2=1` | Adds the V2 routes and tables. `EXHIBIT_AUTOPILOT` must not be 1 |
| `EXHIBIT_DB_PATH` | A new file per rehearsal. The backend creates it and its tables |
| `EXHIBIT_REVIEWERS`, `EXHIBIT_V2_MEMBERS` | Two people in the workspace, because nobody approves a change that they proposed |
| `EXHIBIT_V2_SOURCES` | One code per source, 32 characters or more |
| `EXHIBIT_V2_POLICY`, `EXHIBIT_V2_EXECUTOR_TOKEN` | What may change, and the executor's own code |
| `APPROVAL_SIGNING_KEY_FILE` | Private Ed25519 key, for the backend only. The connector gets the public half |
| `EXHIBIT_V2_INVESTIGATOR` | `v2_investigation.integration:investigate` |
| `EXHIBIT_V2_PORT_BINDING` | Which source reports the running port and which one the intended port |
| `EXHIBIT_V2_MEMORY` | Optional. The module that recognises a failure that was solved before. Needs `EXHIBIT_V2_INVESTIGATOR` |
| `EXHIBIT_V2_SANDBOX`, `EXHIBIT_V2_SANDBOX_TOKEN` | Optional. The registered test faults, see [the contract](contracts/final-integration.md#sandbox). Whoever starts one also needs `lab_operator` in `EXHIBIT_ROLES` |
| `EXHIBIT_V2_WORKFLOWS` | Optional. A folder of workflow files, read at start. Monitoring incidents need none |
| `NEXT_PUBLIC_EXHIBIT_V2=1` | Shows the V2 pages. It is fixed when the website is built. `run.py` sets it whenever `EXHIBIT_V2=1` |

**Without `run.py`,** build the website with the last one set: `$env:NEXT_PUBLIC_EXHIBIT_V2="1"; npm.cmd run build --prefix frontend`, or `NEXT_PUBLIC_EXHIBIT_V2=1 npm run build --prefix frontend` on Ubuntu. `API_INTERNAL_URL` is the address of the backend, `http://127.0.0.1:8000` when empty. Building it once without V2 hides the pages until the next build.

**Gemini in V2** is off until all three are set in the backend's file: `EXHIBIT_V2_GEMINI_SCOPE=customworks/staging`, `EXHIBIT_V2_GEMINI_MODEL=gemini-3.5-flash-lite` and `GOOGLE_API_KEY`. `run.py` does not try the key or the model. Set the scope only after the owner of the data agreed. Without it, or when Gemini fails, the local rules answer and the incident says so. [Member 3's notes](../backend/v2_investigation/M2_HANDOFF.md) say what is sent.

## Is it running?

| Address | Healthy answer |
|---|---|
| `http://127.0.0.1:8000/health` | `{"status":"ok"}`. The process is up |
| `http://127.0.0.1:8000/ready` | `{"status":"ready"}`. The database answers |
| `http://localhost:3000/login` | The sign-in page. Use exactly the address in `FRONTEND_ORIGIN` |
| `http://localhost:3000/v2-incidents` | The V2 incidents. If the page does not exist, the website was built without V2 |

## When it does not start

An `ERROR` stops the start and names the setting. A `WARNING` does not. Neither ever shows a code.

| Message | Do this |
|---|---|
| `Python packages are missing` | Run the command in the message |
| `Port 8000 is in use` or `Port 3000` | Stop the program that uses it. `Get-NetTCPConnection -LocalPort 8000 -State Listen` shows its process |
| `entries cannot be used` | Each entry of `EXHIBIT_REVIEWERS` is `name:code`, and each code has 16 characters or more and is used once |
| `EXHIBIT_V2_PORT_BINDING names the source …` | List that source in `EXHIBIT_V2_SOURCES`, with the same workspace and environment |
| `EXHIBIT_V2_INVESTIGATOR cannot be loaded` | Compare the name with the table above. `integration.hybrid.cw_evidence` no longer exists |
| `APPROVAL_SIGNING_KEY_FILE must be …` | Check the path. `run.py init` makes a matching pair of keys |
| `no executor at … yet` | Normal until the connector runs |
| Signing in says `Untrusted origin` | Open the website under the address in `FRONTEND_ORIGIN` |
