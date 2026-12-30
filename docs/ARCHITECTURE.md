# Exhibit architecture

**Built and planned · 29 December 2026**

Exhibit investigates failures in cloud services, shows the evidence, and repairs the ones it can prove. This document separates what runs today from what is only planned.

| Label | Meaning |
|---|---|
| **Built** | In the code, with automated tests |
| **Practice only** | Built, but works only on the simulated shop or the team's Kubernetes lab |
| **Planned** | Not built. No code exists unless this document says so |

In the diagrams, solid green boxes are built, solid amber boxes are practice only, and dashed gray boxes are planned.

## 1. The whole picture

```mermaid
flowchart LR
    subgraph APP["Your application"]
        TEL["Metrics, logs,<br/>traces, changes"]
        GIT["GitHub<br/>repository"]
        RUN["Running<br/>service"]
    end
    subgraph EX["Exhibit"]
        COL["1. Collect<br/>evidence and code"]
        MEM{"2. Solved<br/>before?"}
        AI["3. Ask Gemini<br/>once"]
        CHECK["4. Check every<br/>citation"]
        FIX["6. Dry run"]
        VER["8. Read the service<br/>and the code again"]
    end
    P1["5. Reviewer accepts<br/>the cause"]
    P2["7. Second person<br/>approves"]

    TEL --> COL
    GIT -->|"exact commit"| COL
    COL --> MEM
    MEM -->|"no"| AI --> CHECK
    MEM -->|"yes, 0 AI requests"| CHECK
    CHECK --> P1 --> FIX --> P2
    P2 -->|"code: pull request"| GIT
    P2 -->|"command"| RUN
    GIT -->|"your own pipeline deploys"| RUN
    RUN --> VER
    VER -.->|"proven fix is remembered"| MEM

    classDef built fill:#d7f0e2,stroke:#1f7a4d,color:#10261b
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    classDef area fill:#f7f7f5,stroke:#b5b5b0,color:#222222
    class COL,MEM,AI,CHECK,FIX,VER built
    class TEL,GIT,RUN,P1,P2 outside
    class APP,EX area
```

There are two kinds of fix. A **command** (rollback, restart, scale, memory limit) repairs a running service. A **code fix** changes one file through a pull request, which Exhibit never merges. Memory covers rollbacks that recovered the service, and code fixes that a person saw working after the deployment.

One rule holds the design together: **the AI suggests, plain rules and people decide.** The AI model can only ask for read-only data. It has no way to run a command.

## 2. What is built today

```mermaid
flowchart TB
    WEB["Website"]
    subgraph API["Backend, one process"]
        AUTH["Sign-in and roles"]
        AUTO["Automatic fixes<br/>and limits"]
        CASES["Case rules"]
        ORCH["Investigation and<br/>evidence checks"]
        GATE["Command gate"]
        WATCH["Recovery watch"]
        LEDGER["Order ledger and<br/>shipping retry"]
        V2["Workflow<br/>tracking"]
    end
    AM["Alertmanager"]
    AI["Gemini or OpenAI"]
    OBS["Prometheus, Loki,<br/>Jaeger, Kubernetes"]
    CL["Cluster or simulator"]
    DB[("SQLite<br/>cases, evidence,<br/>audit trail")]

    WEB --> AUTH --> CASES
    AUTH --> LEDGER --> DB
    AUTH --> V2 --> DB
    AUTO --> CASES
    AM -->|"alerts with a token"| CASES
    CASES --> DB
    CASES --> ORCH
    CASES --> GATE
    CASES --> WATCH
    ORCH -->|"text with secrets removed"| AI
    ORCH -->|"reads"| OBS
    GATE -->|"changes"| CL
    WATCH -->|"reads, simulator only"| CL

    classDef built fill:#d7f0e2,stroke:#1f7a4d,color:#10261b
    classDef practice fill:#fde9c4,stroke:#a86a00,color:#2b1d00
    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    classDef area fill:#f7f7f5,stroke:#b5b5b0,color:#222222
    class WEB,AUTH,CASES,ORCH,GATE,V2,DB built
    class AUTO,WATCH,LEDGER practice
    class AM,AI,OBS,CL outside
    class API area
```

| Part and code | What it does |
|---|---|
| Investigation, `orchestrator.py` | Lets the model request metrics, logs, traces and changes, within a limit on calls and text |
| Evidence checks, `proof_linker.py` | Drops citations that don't exist, and marks claims without evidence as unproven |
| Source code, `tools/source.py` | Reads the repository set for the service, at one exact commit, and saves the lines closest to the report as evidence |
| Code fix, `code_fix.py` | Dry run, approval by a second person, pull request, tests, and a check of the running version after the merge |
| Case rules, `cases.py` | Decide which step may follow which, whoever asks for it: a person or automation |
| Command gate, `remediation.py`, `action_gate.py` | Rebuilds each command from checked fields. Only rollback, restart, scale and memory limit exist |
| Automatic fixes, `autopilot.py`, `autopilot_policy.py` | Take a clear incident from alert to recovery. See section 3 |
| Related incidents, `linking.py` | Links incidents with the same root cause and allows one fix at a time across them |
| Recovery watch, `watch.py` | Reads the service every 15 seconds for five minutes after a fix |
| Order ledger, `purchases.py`, `shipping.py` | Follows each lab order from payment to shipment, and guards against shipping twice |
| Workflow tracking, `v2/` | Follows any multi-step process from a workflow file. Off by default. It only records and shows |

## 3. How an automatic fix works

```mermaid
flowchart LR
    A["Alert"] --> B["AI<br/>investigates"] --> C{"All limits<br/>met?"}
    C -->|"yes"| G["Deploy the<br/>fix, once"] --> H{"Healthy after<br/>five minutes?"}
    H -->|"yes"| I["Close<br/>as fixed"]
    C -->|"no"| P["A person continues<br/>with the evidence"]
    H -->|"no or unknown"| P

    classDef built fill:#d7f0e2,stroke:#1f7a4d,color:#10261b
    classDef practice fill:#fde9c4,stroke:#a86a00,color:#2b1d00
    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    classDef area fill:#f7f7f5,stroke:#b5b5b0,color:#222222
    class A,B built
    class C,G,H,I practice
    class P outside
```

The limits are checked in this order, and most of them again right before the command runs:

1. One clear cause, with at least 80% confidence and two kinds of evidence.
2. An allowed fix, on the service that caused the problem.
3. Exhibit can measure the recovery, and no related fix is in progress.
4. The fix worked on a copy of the cluster.
5. The cluster accepted a dry run.

**Around it**

- Off by default. Any operator can stop it, and only a reviewer can turn it on again.
- One try per incident, and no second automatic fix on the same service within 30 minutes.
- The audit trail names `Exhibit autopilot`, never a person.
- A paid order is never retried automatically. A person always approves that.

The full list of limits is in the [README](../README.md#automatic-fixes).

## 4. Where each ability works

| Ability | Simulated shop | Real Kubernetes |
|---|---|---|
| Investigate with evidence | Yes | Built. Used on refused orders in the team's lab. Other alerts still to be validated |
| Link related incidents | Yes | Built, not yet tried there |
| Dry run and run a fix after approval | Yes | Built. Still to be validated on a real target |
| Try a fix on a copy first | Yes | **No.** A real cluster can't be copied this way |
| Measure recovery and close the incident | Yes | **No.** A person records the result |
| Deploy a fix automatically | Yes | **No.** Exhibit investigates and hands the fix to a person |
| Read the code and open a pull request | Yes, for a service with a repository | Built and tested against real CustomWorks code. Opening a pull request was tested with GitHub's write answers simulated |
| Retry a refused shipment | No | Lab shop only, with a person's approval |

The demo uses simple local rules in place of an AI model. We make no accuracy claim for the AI yet, because repeated measurements are still open in the [roadmap](MASTER_ROADMAP.md).

## 5. Safety boundaries

| Risk | What prevents it today |
|---|---|
| The AI runs something harmful | It has read-only tools. Its suggestion must match one of four command shapes, or it is discarded |
| Text in logs tricks the AI | The rules outside the AI still decide, and every citation must exist |
| Secrets reach the AI provider | Tokens, passwords, keys and email addresses are removed by pattern. Unusual formats could slip through |
| Investigation changes the cluster | Separate Kubernetes accounts: one reads, one can change deployments only |
| Two fixes at once | One command at a time per case and across linked incidents |
| No answer after a command | Recorded as unknown, never as failed. A person checks before anything runs again |
| An order ships twice | Six checks when a retry is prepared, approved and sent |
| A false alert is sent in | Alertmanager must send its own token |

## 6. Planned architecture

This is the target for real customers, from the [V2 plan](EXHIBIT_V2.md). Dashed boxes are Exhibit parts that are not built as shown here. White boxes belong to the customer or a provider.

```mermaid
flowchart TB
    SRC["Metrics, logs, traces,<br/>deployments"]
    GIT["Git repositories"]
    CON["Read-only connector<br/>configured in the customer environment"]
    MAP["Service map<br/>service, code, version"]
    API["Workspaces, sign-in<br/>and alerts"]
    JOBS["Investigation worker<br/>and evidence checks"]
    MODEL["Claude, Gemini<br/>or OpenAI"]
    PERSON["Engineer reviews<br/>and approves"]
    TEST["Test the fix in an<br/>isolated copy"]
    CI["Customer's own build<br/>and deployment"]
    VER["Verify the service and<br/>the customer's workflow"]

    SRC -.-> CON -.->|"outbound HTTPS"| API -.-> JOBS
    GIT -.->|"approved repositories"| MAP -.-> JOBS
    JOBS <-.->|"redacted evidence"| MODEL
    JOBS -.->|"cited causes"| PERSON
    PERSON <-.->|"test result"| TEST
    PERSON -.->|"approved pull request"| CI
    CI -.-> VER

    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    class CON,API,MAP,JOBS,TEST,VER planned
    class SRC,GIT,CI,MODEL,PERSON outside
```

### What changes, and why

| Today | Planned | Why |
|---|---|---|
| Exhibit reads monitoring tools directly | Connector in the customer's network, outbound only | No open ports, and customers choose what leaves |
| An operator sets the repository of each service | Service map that does this by itself, with the deployed version | Less setup, and the code always matches what runs |
| A person writes the code fix. The repository's own tests run on the pull request | Exhibit suggests the change and tests it in an isolated copy first | Less work before the approval |
| Recovery means healthy numbers | Also check that the customer's workflow finishes | A healthy service can still leave orders unfinished |
| Gemini or OpenAI | Claude as well | Customers choose their provider |
| SQLite file, work inside one process | PostgreSQL and durable background jobs, under evaluation | Several customers and servers, and no lost work on a restart |
| Reviewer codes in a settings file | Company sign-in with MFA and workspace roles | People join, leave and change roles |
| V2 keeps customers apart for tracking only | Separation covers incidents, evidence, AI input and exports | One customer must never see another's data |

A first version of the connector, which sends request rate, error rate and response time from Prometheus, is in development.

## 7. Automatic fixes for real customers

The two kinds of fix answer different needs:

| | Quick repair | Lasting fix |
|---|---|---|
| What | Roll back, restart, scale or raise a memory limit | Change code or settings through a pull request |
| Purpose | Stop the failure now | Stop it from coming back |
| Today | Automatic on the simulator, approved by a person elsewhere | Built. A person writes it and a second person approves |
| Planned default | A person approves | A person approves |

The V2 plan starts with approval for both. Automatic deployment is then agreed with each customer as a policy. The steps below are **our proposal** for getting quick repairs there. They are not part of the V2 plan yet.

```mermaid
flowchart LR
    S1["1. Measure recovery<br/>from Prometheus"] -.-> S2["2. Shadow Mode<br/>decide, but never deploy"]
    S2 -.-> S3["3. Rehearse on<br/>a staging copy"]
    S3 -.-> S4["4. Deploy to one instance,<br/>then the rest"]
    S4 -.-> S5["5. Customer turns on<br/>automatic fixes"]

    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    class S1,S2,S3,S4,S5 planned
```

1. **Measure recovery.** Exhibit already reads Prometheus on a real cluster. The recovery check has to use it, and must report missing data as unknown.
2. **Shadow Mode.** Exhibit records what it would have done. The customer compares that with what their engineers did.
3. **Rehearse.** A staging environment replaces the simulator's copy as the trial. The V2 plan needs the same environment for pull requests.
4. **Limit the damage.** The fix reaches one instance first and continues only if it helps. This suits changes to settings and versions, but not scaling.
5. **Opt in.** Each customer chooses which services and which kinds of fix may be automatic.

## 8. Build order

| Stage | Deliverable | Done when |
|---|---|---|
| **0 · Today** | Investigation, limits, automatic fixes on the simulator, workflow tracking | A clear fault is fixed and an unclear one goes to a person, on the simulator |
| **1 · Read-only pilot** | API key setup, connector, Git access, service map, separate customers | An existing application on two hosting providers is connected, with sources and separation verified |
| **2 · Controlled changes** | Isolated tests, approved pull requests, verified deployment | An alert leads to an approved pull request and a verified deployment in staging, and expired approvals, failed checks and rollback are tested |
| **3 · Production rollout** | Customer policies, access removal, audit export, backups | Recovery time and wrong diagnoses are measured before automation grows |

Stages 1 to 3 are the [release gates of the V2 plan](EXHIBIT_V2.md#pilot-and-release-gates). In section 7, steps 1 and 2 fit into stage 1, step 3 into stage 2, and steps 4 and 5 into stage 3. No dates are set.

## 9. Known limits and open decisions

**Limits today**
- One backend process and one database file. If it stops, investigations in progress must be started again.
- A person writes each code fix. Exhibit opens the pull request but does not run its tests, merge it or deploy it.
- Exhibit can tell that the fix is running only if the service reports its commit. Otherwise it says so.
- The code it reads is the newest on the default branch, which may differ from what is deployed.
- Exhibit does not undo a fix that didn't help. It calls a person.
- Automatic fixes need an alert on error rate or response time with a clear limit.

**Still to decide**
- Whether automatic quick repairs become part of the V2 plan, as section 7 proposes.
- What replaces the trial where a customer has no staging environment. We suggest that a person approves in that case.
- How long evidence is kept, and in which region.
