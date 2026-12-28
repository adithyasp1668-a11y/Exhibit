"""Runs validated remediation commands with kubectl.

Only RemediationCommand objects (see remediation.py) reach this module, so the
argv is always rebuilt from validated fields. The decision of *whether* an action
may run (dry run first, approval, who approves) lives in cases.py.
"""

from __future__ import annotations

import os
import subprocess
from typing import Callable, List, Optional, Tuple

import httpx

from .remediation import RemediationCommand

class OutcomeUnknown(RuntimeError):
    """The command was sent, but no answer came back. It may have taken effect."""


# (argv, timeout_seconds) -> (exit_code, output)
Executor = Callable[[List[str], int], Tuple[int, str]]


def subprocess_executor(argv: List[str], timeout: int) -> Tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, shell=False)
    except FileNotFoundError:
        raise RuntimeError("kubectl was not found on PATH")
    except subprocess.TimeoutExpired:
        raise OutcomeUnknown(f"kubectl did not finish within {timeout}s")
    return proc.returncode, (proc.stdout or proc.stderr or "").strip()


def simulator_url() -> Optional[str]:
    """Base URL of the cluster simulator, or None when Exhibit is pointed at a real cluster."""
    return os.getenv("EXHIBIT_SIMULATOR_URL", "").rstrip("/") or None


def simulator_executor(argv: List[str], timeout: int) -> Tuple[int, str]:
    """Run the command on the simulated cluster. In this mode the real kubectl is never started."""
    try:
        with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
            resp = client.post(f"{simulator_url()}/sim/kubectl", json={"argv": argv})
        resp.raise_for_status()
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.HTTPStatusError) as exc:
        raise RuntimeError(f"The cluster simulator did not answer: {exc}")
    except httpx.HTTPError as exc:
        raise OutcomeUnknown(f"The cluster simulator stopped answering: {exc}")
    body = resp.json()
    return int(body["exit_code"]), str(body["output"])


class ActionRunner:
    def __init__(self, executor: Optional[Executor] = None, kubeconfig: Optional[str] = None) -> None:
        self.executor = executor or (simulator_executor if simulator_url() else subprocess_executor)
        # Kubeconfig of the separate, narrowly scoped remediation service account.
        self.kubeconfig = kubeconfig if kubeconfig is not None else os.getenv("REMEDIATION_KUBECONFIG") or None

    def _run(self, cmd: RemediationCommand, dry_run: bool, timeout: int) -> str:
        if os.getenv("EXIBIT_LAB") == "1" and self.executor is subprocess_executor and not self.kubeconfig:
            raise RuntimeError("No scoped remediation identity configured. Use the lab approval workflow.")
        argv = cmd.argv(dry_run=dry_run, kubeconfig=self.kubeconfig)
        code, output = self.executor(argv, timeout)
        shown = " ".join(cmd.argv(dry_run=dry_run))  # never echo the kubeconfig path
        if code != 0:
            raise RuntimeError(f"$ {shown}\n{output or f'kubectl exited with code {code}'}")
        return f"$ {shown}\n{output}"

    def dry_run(self, cmd: RemediationCommand) -> str:
        return self._run(cmd, dry_run=True, timeout=15)

    def execute(self, cmd: RemediationCommand) -> str:
        return self._run(cmd, dry_run=False, timeout=30)
