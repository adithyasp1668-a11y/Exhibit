# Local fault manager

Use an Ubuntu terminal in the repository root. This operator tool does not register a route, install a service or change the dashboard. Keep it outside model tools. It requires the [existing lab](../guard/README.md) for guarded orders and the [prepared rehearsal images](../rehearsal/README.md) for disposable runs.

## Read-only commands

```bash
python3 -B faults/manager/manage.py list
python3 -B faults/manager/manage.py check
python3 -B faults/manager/manage.py preview F08
python3 -B faults/manager/manage.py preview F04
python3 -B faults/manager/test_manager.py
```

Check validates the existing guard's deployment and endpoint preflight. Run the Windows lab doctor for detailed telemetry status. Preview explains the scope and creates no reservation.

## Human-operated runs

Use `python3 -B faults/manager/manage.py run CASE` only with explicit approval for that case. The human operating the terminal must read and type the requested phrases. Empty input cancels. There is no noninteractive approval switch.

- **healthy** places one synthetic USD checkout after confirmation.
- **F08** requires a confirmed control on the same deployment revisions in the previous 30 minutes. Reservation and execution are separate prompts. The journal binds the exact UUID, deployment revisions and duration. A pending reservation expires in 180 seconds. The approved rejection only affects the matching ShipOrder for at most 60 seconds and leaves a paid order open. Expiry restores normal dispatch eligibility for subsequent orders. The backend may automatically investigate the refusal. The manager cannot approve or send a recovery.
- **F01–F07, F11 and F12** run one selected case plus baseline and postcheck in a disposable Docker Compose network. The rehearsal handles cleanup. These cases are isolated from the live checkout. Inspect cleanup after interruption using the rehearsal runbook.
- **F09 and F10** are missing-evidence variants produced by the rehearsal export. They do not require live fault injection.

If any command ends ambiguously, do not repeat the purchase. Use `python3 -B faults/manager/manage.py inspect UUID` for a guarded order. A missing response does not prove a shipment failed. For full private evidence follow the guard verification runbook. Never share private proof files or the operator answer key.
