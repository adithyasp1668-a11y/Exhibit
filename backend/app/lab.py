"""Local, single-exercise simulator. Never forwards requests to Kubernetes."""
import httpx
from fastapi import APIRouter, Depends, HTTPException

from .action_gate import simulator_url
from .auth import require_reviewer
from .schemas import AlertIn, AlertmanagerAlert


def lab_router(cases):
    router = APIRouter(prefix="/api/lab")

    def call(path="", method="GET"):
        url = simulator_url()
        if not url or httpx.URL(url).host not in {"127.0.0.1", "localhost", "::1"}:
            raise HTTPException(404, "Fault Lab needs a local simulator")
        try:
            response = httpx.request(method, url + "/lab" + path, timeout=5)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as err:
            if err.response.status_code == 409:
                raise HTTPException(409, "Simulator changed or busy. Refresh the lab.")
            raise HTTPException(502, "Simulator declined the exercise")
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Simulator unavailable. Refresh to check for an active exercise.")

    def current():
        state = call()
        run = state["run"]
        case = cases.store.find_by_fingerprint(run) if run else None
        return state, case

    @router.get("")
    def status(reviewer: str = Depends(require_reviewer)):
        state, inc = current()
        return {"active": bool(state["run"]), "options": state["options"],
                "incident": inc.id if inc else None, "status": inc.status if inc else None,
                "can_reveal": bool(inc and inc.status in ("diagnosed", "confirmed", "rejected") and inc.causes)}

    @router.post("/start/{choice}")
    def start(choice: str, reviewer: str = Depends(require_reviewer)):
        state = call()
        if choice != "blind" and choice not in state["options"]:
            raise HTTPException(422, "Unknown exercise")
        session = call("/start/" + choice, "POST")
        try:
            alert = AlertmanagerAlert.model_validate(session["alert"])
            # The random fingerprint connects this case to its simulator after reload.
            payload = AlertIn(alert_name=alert.labels["alertname"], service=alert.labels["service"],
                              firing_time=alert.startsAt, severity=alert.labels["severity"],
                              metric=alert.labels["metric"], summary=alert.annotations["summary"],
                              observed_value=alert.annotations["observed_value"],
                              threshold=alert.annotations["threshold"])
            inc = cases.create_incident(payload, submitted_by=reviewer, fingerprint=session["run"])
            cases.store.save_lab_answer(inc.id, {**session["truth"], **({} if choice == "blind" else {"picked": "1"})})
        except Exception:
            call("/clear/" + session["run"], "POST")
            raise
        return {"incident": inc.id}

    @router.post("/{incident}/clear")
    def clear(incident: str, reviewer: str = Depends(require_reviewer)):
        state, inc = current()
        if not state["run"] or incident != (inc.id if inc else "orphan") or (inc and inc.status == "investigating"):
            raise HTTPException(409, "Refresh the exercise or wait for investigation to finish")
        result = call("/clear/" + state["run"], "POST")
        if inc:
            cases.store.append_audit(inc.id, "lab_cleared", {"actor": reviewer})
        return result

    @router.get("/{incident}/result")
    def result(incident: str, reviewer: str = Depends(require_reviewer)):
        state, inc = current()
        if not inc or inc.id != incident or inc.status not in ("diagnosed", "confirmed", "rejected") or not inc.causes:
            raise HTTPException(409, "Complete the investigation before revealing the answer")
        truth = cases.store.lab_answer(inc.id)
        if not truth:
            raise HTTPException(409, "Exercise answer unavailable")
        truth.pop("picked", None)
        hit = next((c.rank for c in inc.causes if (c.service, c.cause_type) ==
                    (truth["service"], truth["cause_type"])), None)
        return {**truth, "rank": None if inc.inconclusive else hit, "inconclusive": inc.inconclusive}

    return router
