from __future__ import annotations

import os
from typing import Any

# Seconds to wait for the API server before reporting the source as unavailable.
REQUEST_TIMEOUT = 5


def kube_client() -> Any:
    """The kubernetes client module, configured for this environment.

    Outside a cluster it uses the standard KUBECONFIG. Point that at the read-only
    account from infra/rbac so the investigation cannot change anything.
    """
    if os.getenv("EXIBIT_LAB") == "1" and not os.getenv("EXIBIT_READONLY_KUBECONFIG"):
        raise RuntimeError("Use the scoped observation service for this lab")
    from kubernetes import client, config
    if os.getenv("EXIBIT_LAB") == "1":
        config.load_kube_config(config_file=os.environ["EXIBIT_READONLY_KUBECONFIG"])
        return client

    try:
        config.load_incluster_config()
    except Exception:
        config.load_kube_config()
    return client
