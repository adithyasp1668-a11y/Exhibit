"""Service Map investigation tests. No network, production data, or model quota."""
import json
from types import SimpleNamespace

import pytest

from app.cases import CaseService
from app.orchestrator import InvestigationOrchestrator
from app.schemas import AlertIn
from app.store import CaseStore
from app.tools import mapped_source, source

REPO = "shop/store"
SHA = "3" * 40
FILES = {
    "backend/package.json": '{"dependencies":{"express":"1"}}',
    "backend/routes.js": "const password = 'removeThisPassword';\nif (!id) return res.status(400).json({code: 'CART_ID_REQUIRED'});",
    "client/package.json": '{"dependencies":{"react":"1"}}',
    "client/orders.js": "const unrelated = 'CART_ID_REQUIRED';",
}


@pytest.fixture
def public(monkeypatch):
    def read(repo, public=False):
        assert public
        return SHA, FILES
    monkeypatch.setattr(source, "_read", read)
    monkeypatch.setenv("EXHIBIT_SOURCE_REPOS", f"shop-checkout={REPO}")
    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")


def test_single_workspace_wiring(public, tmp_path, monkeypatch):
    from app.factory import create_app
    monkeypatch.setenv("EXHIBIT_V2", "1")
    monkeypatch.setenv("EXHIBIT_V2_MEMBERS", "reviewer:default")
    monkeypatch.setenv("EXHIBIT_WORKSPACE", "default")
    monkeypatch.setenv("EXHIBIT_V2_GITHUB_REPOS", "")
    store = CaseStore(str(tmp_path / "wiring.sqlite"))
    try:
        assert create_app(store).state.orchestrator.mapped_repos() == [REPO]
        monkeypatch.setenv("EXHIBIT_V2_MEMBERS", "reviewer:default,other:second")
        assert create_app(store).state.orchestrator.mapped_repos is None
    finally:
        store.engine.dispose()


def test_only_unique_mapped_services_and_permitted_repositories(public):
    apps = SimpleNamespace(binding=lambda workspace: {"repositories": json.dumps([{"full_name": "someone/else"}])})
    assert mapped_source.configured(apps, "shop") == []
    assert mapped_source.lookup("back", "cart", "CODE-1", [REPO]) is None
    ambiguous = mapped_source.lookup("backend", "cart", "CODE-1", [REPO, "team/other"])
    assert not ambiguous.get("exhibit_id")
    assert source.repository("backend") is None  # reading never grants a GitHub write target


@pytest.mark.parametrize("signal,confirmed", [("CART_ID_REQUIRED", True), ("UNRELATED_ERROR", False)])
def test_source_and_runtime_citations_are_required(tmp_path, monkeypatch, public, signal, confirmed):
    def empty(*args, **kwargs):
        return dict(status="ok", summary="No other data")
    for name in ("get_metrics", "get_traces", "get_service_graph", "get_recent_changes", "get_k8s_events"):
        monkeypatch.setattr("app.orchestrator." + name, empty)

    def logs(service, start, end, level, ref):
        return dict(status="ok", exhibit_id=ref, exhibit=dict(id=ref, service=service, type="log"),
                    summary="Checkout failed with "+signal)
    monkeypatch.setattr("app.orchestrator.get_logs", logs)
    prompts = []

    class Model:
        total_tokens = peak_prompt_tokens = retries = 0
        calls, cost_usd, model_label = 1, 0.0, "test"

        def generate(self, prompt, config):
            prompts.append(prompt)
            return SimpleNamespace(text=json.dumps(dict(causes=[dict(rank=1, service="backend", cause_type="bad_config",
                confidence=.94, summary="Missing cart id", claims=[
                    dict(text="routes.js checks id", exhibits=["CODE-1"]),
                    dict(text="Checkout failed", exhibits=["LOG-1"])])],
                proposed_action=dict(description="Pass the cart id and repeat the test.", command=None))))

    store = CaseStore(str(tmp_path / "test.sqlite"))
    try:
        app = InvestigationOrchestrator(store, Model)
        app.mapped_repos = lambda: [REPO]
        item = CaseService(store).create_incident(AlertIn(service="backend", alert_name="Failed checkout",
                                                          summary="A shopper reports CART_ID_REQUIRED"))
        result = app.investigate(item.id)
        assert len(prompts) == 1 and "backend/routes.js" in prompts[0]
        assert "client/orders.js" not in prompts[0] and "removeThisPassword" not in prompts[0]
        assert result.source_ref.revision == SHA and result.source_ref.repository == REPO
        assert result.source_review.line == 2
        assert result.source_review.runtime == (["LOG-1"] if confirmed else [])
        assert result.source_review.suggestion == "Pass the cart id and repeat the test."
        assert result.inconclusive is not confirmed
        assert bool(result.proposed_action) == confirmed
        assert not result.proposed_action or result.proposed_action.command is None
        assert store.get_incident(item.id).source_review == result.source_review
    finally:
        store.engine.dispose()
