from __future__ import annotations

from typing import Any, Dict, Optional

from ..schemas import is_valid_service_name


def invalid_service(service: str, exhibit_id: str = "") -> Optional[Dict[str, Any]]:
    """Refuse a service name before it is put into a LogQL, PromQL or Jaeger query.

    Valid names are Kubernetes DNS labels ([a-z0-9-]), so they cannot close a quoted
    label matcher or add regex syntax. ('-' is literal in a PromQL regex outside a
    character class, so no escaping is needed, and PromQL strings reject '\\-'.)
    Returns a tool result to send back to Gemini, or None if the name is fine.
    """
    if is_valid_service_name(service):
        return None
    return {
        "status": "invalid_request",
        "summary": f"Refused: {service!r} is not a valid Kubernetes service name. Use one of the services from get_service_graph.",
        "exhibit_id": None,
    }
