from __future__ import annotations

from typing import Any

# Seconds to wait for the API server before reporting the source as unavailable.
REQUEST_TIMEOUT = 5


def kube_client() -> Any:
    """The kubernetes client module, configured for this environment.

    Outside a cluster it uses the standard KUBECONFIG. Point that at the read-only
    account from infra/rbac so the investigation cannot change anything.
    """
    from kubernetes import client, config

    try:
        config.load_incluster_config()
    except Exception:
        config.load_kube_config()
    return client
