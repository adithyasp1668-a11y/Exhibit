
def test_opening_prompts_exclude_scenario_answers(tmp_path):
    from app.cases import CaseService
    from app.orchestrator import Evidence, InvestigationOrchestrator
    from app.schemas import AlertmanagerAlert
    from app.store import CaseStore
    from simulator.app import alert_for, load_scenarios

    store = CaseStore(str(tmp_path / "blind.db"))
    cases = CaseService(store)
    orchestrator = InvestigationOrchestrator(store)
    specs = load_scenarios()
    assert len(specs) == 12
    for spec in specs.values():
        spec["ground_truth"]["secret"] = "ANSWER_KEY_CANARY"
        alert = alert_for(spec, 1780000000)
        alert["fingerprint"] = "PRIVATE_FINGERPRINT_" + spec["id"]
        case = cases.receive_alertmanager([AlertmanagerAlert(**alert)])[0]
        evidence = Evidence(store, case, "default", 12, 30000)
        prompt = orchestrator._opening(case, evidence)[0].parts[0].text
        assert case.alert_name in prompt
        for marker in ["ANSWER_KEY_CANARY", "PRIVATE_FINGERPRINT", "ground_truth", spec["id"]]:
            assert marker not in prompt
