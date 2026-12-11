from __future__ import annotations

import shlex
import subprocess
from typing import Tuple

from .schemas import ProposedAction

ALLOWED_PREFIXES = (
    ("kubectl", "rollout", "undo"),
    ("kubectl", "scale"),
    ("kubectl", "set", "resources"),
)


def _validate_command(command: str) -> list[str]:
    if any(meta in command for meta in ("|", "&", ";", ">", "<", "$(", "`")):
        raise ValueError("Shell metacharacters are not allowed in action gate commands")
    tokens = shlex.split(command)
    if not tokens:
        raise ValueError("Empty remediation command")
    if not any(tuple(tokens[: len(p)]) == p for p in ALLOWED_PREFIXES):
        raise ValueError(
            f"Command '{tokens[0]}' is outside the scoped remediation allowlist"
        )
    return tokens


def run_dry_run(action: ProposedAction) -> ProposedAction:
    """Execute a server-side kubectl dry run for a proposed remediation."""
    if not action.command:
        raise ValueError("No executable command attached to this action")

    tokens = _validate_command(action.command)
    dry_tokens = [*tokens, "--dry-run=server"]

    try:
        proc = subprocess.run(
            dry_tokens,
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0:
            raise RuntimeError(output or f"Dry run exited with code {proc.returncode}")
    except FileNotFoundError:
        raise RuntimeError("kubectl binary not found on PATH")

    return action.model_copy(
        update={
            "status": "dry_run_ready",
            "dry_run_output": f"$ {' '.join(dry_tokens)}\n{output}",
        }
    )


def approve_and_execute(action: ProposedAction) -> Tuple[ProposedAction, str]:
    """Execute an approved action only after dry-run has passed."""
    if action.status != "dry_run_ready":
        raise ValueError("Action must pass server-side dry-run before approval")
    if not action.command:
        raise ValueError("No executable command attached to this action")

    tokens = _validate_command(action.command)
    try:
        proc = subprocess.run(
            tokens,
            capture_output=True,
            text=True,
            timeout=20,
            shell=False,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode != 0:
            raise RuntimeError(output or f"Execution exited with code {proc.returncode}")
    except FileNotFoundError:
        raise RuntimeError("kubectl binary not found on PATH")

    return (
        action.model_copy(update={"status": "approved"}),
        output,
    )


def block_action(action: ProposedAction, reason: str = "Blocked by operator") -> ProposedAction:
    """Block a proposed action and record the reason."""
    return action.model_copy(
        update={
            "status": "blocked",
            "block_reason": reason,
        }
    )
