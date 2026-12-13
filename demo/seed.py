"""Create fictional exercises in the dedicated offline simulator only."""
import time
import httpx

with httpx.Client(base_url="http://127.0.0.1:18001/api/",
                  headers={"Authorization": "Bearer demo-reviewer-0001"}, timeout=10) as client:
    def request(path, method="GET"):
        return client.request(method, path).raise_for_status().json()

    if not request("config").get("offline_demo") or request("incidents"):
        raise RuntimeError("Expected an empty offline session")
    for scenario in ("S01", "S10"):
        case = request("lab/start/" + scenario, "POST")["incident"]
        print(scenario, case, flush=True)
        if scenario == "S10":
            break
        request(f"incidents/{case}/investigate", "POST")
        for _ in range(60):
            record = request(f"incidents/{case}")
            if record["status"] == "diagnosed":
                break
            time.sleep(0.25)
        if record["status"] != "diagnosed" or record["metrics"]["api_requests"]:
            raise RuntimeError("Offline diagnosis failed")
        request(f"lab/{case}/clear", "POST")
