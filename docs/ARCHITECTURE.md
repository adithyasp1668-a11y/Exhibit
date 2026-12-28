# Exhibit architecture

**Built and planned · 28 December 2026**

Exhibit investigates failures in cloud services, shows the evidence, and repairs the ones it can prove. This document separates what runs today from what is only planned.

| Label | Meaning |
|---|---|
| **Built** | In the code, with automated tests |
| **Practice only** | Built, but works only on the simulated shop or the team's Kubernetes lab |
| **Planned** | Not built. No code exists unless this document says so |

In the diagrams, solid green boxes are built, solid amber boxes are practice only, and dashed gray boxes are planned.

## 1. The whole picture

```mermaid
flowchart TB
    subgraph CUST["Customer's systems"]
        BIZ["Orders and other<br/>business steps"]
        TEL["Metrics, logs, traces,<br/>recorded changes"]
        CONN["Connector inside<br/>the customer's network"]
    end
    subgraph EX["Exhibit"]
        TRACK["Track unfinished<br/>transactions"]
        INV["Investigate<br/>AI with read-only tools"]
        LIM["Check the proof<br/>and the limits<br/>plain rules"]
        FIX["Try the fix, run it,<br/>watch the recovery"]
        REC["Recover transactions<br/>through adapters"]
    end
    PERSON["Reviewer"]

    TEL --> INV --> LIM
    TEL -.-> CONN -.-> INV
    LIM -->|"every limit met"| FIX
    LIM -->|"any doubt"| PERSON
    FIX <-->|"approves, or takes over"| PERSON
    BIZ --> TRACK -.-> REC
    PERSON -.-> REC

    classDef built fill:#d7f0e2,stroke:#1f7a4d,color:#10261b
    classDef practice fill:#fde9c4,stroke:#a86a00,color:#2b1d00
    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    classDef area fill:#f7f7f5,stroke:#b5b5b0,color:#222222
    class INV,LIM,TRACK built
    class FIX practice
    class CONN,REC planned
    class TEL,BIZ,PERSON outside
    class CUST,EX area
```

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

The full list of limits is in the [README](../README.md#automatic-fixes). To see it run: `./demo.sh auto`.

## 4. Where each ability works

| Ability | Simulated shop | Real Kubernetes |
|---|---|---|
| Investigate with evidence | Yes | Built. Used on refused orders in the team's lab. Other alerts still to be validated |
| Link related incidents | Yes | Built, not yet tried there |
| Dry run and run a fix after approval | Yes | Built. Still to be validated on a real target |
| Try a fix on a copy first | Yes | **No.** A real cluster can't be copied this way |
| Measure recovery and close the incident | Yes | **No.** A person records the result |
| Deploy a fix automatically | Yes | **No.** Exhibit investigates and hands the fix to a person |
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

This is the target for real customers. Everything dashed is still to be built.

```mermaid
flowchart TB
    subgraph NET["Customer's network"]
        SRC["Metrics, logs, traces,<br/>Kubernetes"]
        EVT["Business systems"]
        CON["Read-only connector<br/>removes secrets locally"]
        RUN["Fix runner<br/>separate, narrow permission"]
    end
    subgraph SVC["Exhibit service"]
        GWY["Entry point<br/>company sign-in and MFA"]
        WS["Workspaces, one per customer<br/>Trust Center"]
        JOBS["Durable background jobs"]
        CORE["Investigation, evidence<br/>checks and limits"]
        POL["Customer policies<br/>and approvals"]
        ADP["Recovery adapters<br/>preview, run, verify"]
        PG[("PostgreSQL and<br/>encrypted evidence")]
    end
    MODEL["AI provider"]

    SRC -.-> CON -.->|"outbound HTTPS"| GWY
    EVT -.->|"events"| GWY
    GWY -.-> WS -.-> JOBS -.-> CORE
    WS -.-> PG
    CORE -.->|"customer can turn off"| MODEL
    CORE -.-> POL
    POL -.->|"business steps"| ADP
    POL -.->|"service fixes"| RUN

    classDef built fill:#d7f0e2,stroke:#1f7a4d,color:#10261b
    classDef practice fill:#fde9c4,stroke:#a86a00,color:#2b1d00
    classDef planned fill:#eeeeee,stroke:#777777,color:#222222,stroke-dasharray:6 4
    classDef outside fill:#ffffff,stroke:#444444,color:#111111
    classDef area fill:#f7f7f5,stroke:#b5b5b0,color:#222222
    class CORE built
    class CON,RUN,GWY,WS,JOBS,POL,ADP,PG planned
    class SRC,EVT,MODEL outside
    class NET,SVC area
```

### What changes, and why

| Today | Planned | Why |
|---|---|---|
| SQLite file | PostgreSQL, with every query limited to one customer | Several servers and customers at once |
| Work runs in threads of one process | Durable job queue | A restart must not lose an investigation |
| Reviewer codes in a settings file | Company sign-in with MFA and five roles | People join, leave and change roles |
| Exhibit reads the customer's tools directly | Connector in the customer's network, outbound only | No open ports, and secrets are removed before data leaves |
| Fixed limits for everyone | Policies per customer, tested against past incidents | Each customer accepts different risks |
| Shipping retry for the lab shop | Common adapter for any business step | A second product without changing Exhibit's core |
| V2 keeps customers apart for tracking only | Separation covers incidents, evidence, AI input and exports | One customer must never see another's data |

A first version of the connector, which sends request rate, error rate and response time from Prometheus, is being developed on the `v2/integrations` branch.

## 7. Bringing automatic fixes to real Kubernetes

This closes the gap in section 4. It is our proposal, not yet an agreed plan.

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
3. **Rehearse.** A staging environment replaces the simulator's copy as the trial.
4. **Limit the damage.** The fix reaches one instance first and continues only if it helps. This suits changes to settings and versions, but not scaling.
5. **Opt in.** Each customer chooses which services and which kinds of fix may be automatic.

## 8. Build order

| Stage | Deliverable | Done when |
|---|---|---|
| **0 · Today** | Investigation, limits, automatic fixes on the simulator, V2 tracking | `./demo.sh auto` runs start to finish |
| **1 · Real recovery** | Steps 1 and 2 of section 7 | Correct recovered, came back and unknown results on the Kubernetes lab, with zero automatic writes |
| **2 · Private pilot** | Workspaces, connector, Shadow Mode, Trust Center | Two companies with the same transaction IDs can't see each other's data |
| **3 · Controlled recovery** | Customer policies, adapters, steps 3 to 5 of section 7 | A second adapter passes tests for duplicates, expired approvals, unknown results and revoked access |
| **4 · Commercial release** | Billing, regional hosting, support, security review | A backup is restored and isolation holds under load |

Stages 2 to 4 follow the [V2 plan](EXHIBIT_V2.md#commercial-roadmap). Stage 1 is new. No dates are set.

## 9. Known limits and open decisions

**Limits today**
- One backend process and one database file. If it stops, investigations in progress must be started again.
- Exhibit repairs running services. It does not write, test or ship application code.
- Exhibit does not undo a fix that didn't help. It calls a person.
- Automatic fixes need an alert on error rate or response time with a clear limit.

**Still to decide**
- What replaces the trial where a customer has no staging environment. We suggest that a person approves in that case.
- Whether Exhibit is hosted by us or by the customer first. The V2 plan suggests hosted.
- How long evidence is kept, and in which region.
