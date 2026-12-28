from .models import Evidence as Evidence
from .models import Finding as Finding
from .models import InvestigationInput as InvestigationInput

__all__ = ["Evidence", "Finding", "InvestigationInput", "investigate"]


def __getattr__(name: str):
    if name == "investigate":
        from .engine import investigate

        return investigate
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
