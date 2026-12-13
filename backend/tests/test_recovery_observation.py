from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from app.recovery import observe


@pytest.mark.parametrize("traffic,values,expected", [
    ([1, 2, 1], [1, 4, 3], True),
    ([1, 2, 1], [5, 4, 3], False),
    ([1, 0, 1], [1, 2, 3], None),
    ([1, 1, 1], [1, "NaN", 2], None),
    ([1, 1, 1], [1, 2], None),
])
def test_observations(monkeypatch, traffic, values, expected):
    def read(url, params, timeout):
        data = values if "STATUS_CODE_ERROR" in params["query"] else traffic
        series = {"values": list(zip([90, 95, 100], data))}
        return httpx.Response(200, request=httpx.Request("GET", url),
                              json={"status": "success", "data": {"result": [series]}})
    monkeypatch.setattr(httpx, "get", read)
    alert = SimpleNamespace(service="checkoutservice", metric="error_rate_pct", threshold="> 5% for 1m")
    args = ("http://sim", alert, datetime.fromtimestamp(80, timezone.utc), datetime.fromtimestamp(100, timezone.utc))
    if expected is None:
        with pytest.raises(ValueError, match="unverified"):
            observe(*args)
    else:
        assert observe(*args).below_limit is expected
