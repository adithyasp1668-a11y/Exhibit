"""Explicit one-request verification with synthetic data. Run from backend."""

import argparse
import logging
import os
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-gemini", action="store_true", required=True)
    parser.parse_args()
    if not __debug__:
        parser.error("Run without Python optimization.")
    if not os.getenv("GOOGLE_API_KEY", "").strip() or not os.getenv(
        "EXHIBIT_V2_GEMINI_MODEL"
    ):
        parser.error("Set GOOGLE_API_KEY and EXHIBIT_V2_GEMINI_MODEL privately.")
    if os.getenv("EXHIBIT_V2_GEMINI_SCOPE") != "acme/staging":
        parser.error(
            "Authorize only the synthetic acme/staging workspace for this check."
        )
    if any(
        os.getenv(k)
        for k in (
            "GOOGLE_GEMINI_BASE_URL",
            "GOOGLE_VERTEX_BASE_URL",
            "GOOGLE_GENAI_USE_VERTEXAI",
            "GEMINI_API_KEY",
        )
    ):
        parser.error(
            "Use a clean Gemini Developer API session without provider overrides."
        )
    logging.disable(logging.CRITICAL)
    import pytest

    from .tests.test_verification import exercise

    try:
        with (
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,
            pytest.MonkeyPatch.context() as patch,
        ):
            print("LIVE Gemini / synthetic evidence and simulated executor", flush=True)
            exercise(patch, Path(folder), live=True)
    except Exception as exc:  # noqa: BLE001 - never print provider exceptions
        print("Verification incomplete:", type(exc).__name__)
        return 1
    print("PASS: one validated live explanation and no second model request.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
