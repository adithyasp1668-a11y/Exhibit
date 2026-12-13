from eval.offline_compare import compare, inputs


def test_blind_and_missing():
    case = dict(id="test",data_source="simulated",tool_log=[],causes=[dict(service="cart",cause_type="latency")])
    truth = case["causes"][0]
    assert not compare(dict(case, inconclusive=True), truth)["exhibit"]["top3"]
    assert inputs(case) == []
    assert compare(case, truth)["abstained"]
    case["tool_log"] = [dict(tool="get_metrics",args={"service":"cart","metric":"p95_latency"},
                             status="unavailable",summary="ANOMALY from 10:00",exhibits=["MET-1"])]
    assert compare(case, truth)["abstained"]
    case["tool_log"][0]["status"]="ok"
    assert compare(case,truth)["first_metric_anomaly"]["top1"]
    assert not compare(case,dict(service="cart",cause_type="oom"))["first_metric_anomaly"]["top3"]
    case["tool_log"][0]["summary"]="no anomaly"
    assert compare(case,truth)["abstained"]
