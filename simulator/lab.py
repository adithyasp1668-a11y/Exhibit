"""Extra exercises kept outside the twelve standard benchmark cases."""
from copy import deepcopy


def catalog(standard):
    cases = dict(standard)
    for key, title in [
        ("V01", "Held-out frontend delay"),
        ("V02", "Misleading frontend rollout"),
        ("V03", "Healthy control with a false alert"),
        ("V04", "Catalog latency with conflicting metrics"),
        ("V05", "Catalog latency without traces"),
    ]:
        case = deepcopy(standard["S01"])
        case.update(id=key, name=title)
        spec = case["simulate"]
        spec.pop("decoys", None)
        if key == "V01":
            spec.update(service="frontend", added_ms=550)
            case["ground_truth"]["service"] = "frontend"
        elif key == "V02":
            spec["decoys"] = [dict(service="frontend", minutes_before=2, env={"LOG_LEVEL": "debug"})]
        elif key == "V03":
            case["ground_truth"] = {"service": "none", "cause_type": "healthy"}
        cases[key] = case
    return cases

