"""Strict parsing of remediation commands proposed by Gemini.

The model's command text is never executed. It is parsed into a small,
fixed structure (verb, deployment, namespace, one numeric value), every other
token is rejected, and kubectl's argv is rebuilt from the validated fields.
Flags that could redirect kubectl (--kubeconfig, --context, --server, --token,
--all-namespaces, ...) therefore can never reach the command line.
"""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass
from typing import Dict, List, Optional

from .schemas import is_valid_service_name


class CommandRejected(ValueError):
    """The proposed command is outside what the action gate may run."""


@dataclass(frozen=True)
class _VerbSpec:
    words: tuple
    flag: Optional[str]  # the one value flag this verb accepts
    pattern: Optional[re.Pattern]  # how the flag value must look
    required: bool
    min_value: int = 0
    max_value: int = 0


VERBS: Dict[str, _VerbSpec] = {
    "rollout_undo": _VerbSpec(("rollout", "undo"), "--to-revision", re.compile(r"^(\d{1,4})$"), False, 1, 9999),
    "rollout_restart": _VerbSpec(("rollout", "restart"), None, None, False),
    "scale": _VerbSpec(("scale",), "--replicas", re.compile(r"^(\d{1,2})$"), True, 0, 20),
    "set_memory_limit": _VerbSpec(("set", "resources"), "--limits", re.compile(r"^memory=(\d{2,5})Mi$"), True, 64, 4096),
}

_RESOURCE_RE = re.compile(r"^(?:deployment|deploy|deployments)/(.+)$")


@dataclass(frozen=True)
class RemediationCommand:
    verb: str
    deployment: str
    namespace: str
    value: Optional[int] = None

    def argv(self, dry_run: bool = False, kubeconfig: Optional[str] = None) -> List[str]:
        spec = VERBS[self.verb]
        args = ["kubectl", *spec.words, f"deployment/{self.deployment}", "-n", self.namespace]
        if dry_run and self.verb == "rollout_restart":
            # `kubectl rollout restart` has no --dry-run. A restart only sets this annotation on the
            # pod template, so dry run that same patch. The timestamp is fixed: it is never applied.
            annotation = {"kubectl.kubernetes.io/restartedAt": "1970-01-01T00:00:00Z"}
            patch = {"spec": {"template": {"metadata": {"annotations": annotation}}}}
            args = ["kubectl", "patch", f"deployment/{self.deployment}", "-n", self.namespace, "-p", json.dumps(patch)]
        if self.value is not None and spec.flag:
            value = f"memory={self.value}Mi" if self.verb == "set_memory_limit" else str(self.value)
            args.append(f"{spec.flag}={value}")
        if dry_run:
            args.append("--dry-run=server")
        if kubeconfig:
            # Comes from server config (the scoped remediation account), never from the model.
            args.append(f"--kubeconfig={kubeconfig}")
        return args

    def display(self) -> str:
        return " ".join(self.argv())


def parse_command(command: str, namespace: str) -> RemediationCommand:
    """Parse a proposed kubectl command, or raise CommandRejected explaining why."""
    if not command or not command.strip():
        raise CommandRejected("Empty remediation command")
    if len(command) > 300:
        raise CommandRejected("Command is too long")
    try:
        tokens = shlex.split(command)
    except ValueError as exc:
        raise CommandRejected(f"Command could not be parsed: {exc}") from exc

    if not tokens or tokens[0] != "kubectl":
        raise CommandRejected("Only kubectl commands are allowed")
    rest = tokens[1:]

    verb = next((name for name, spec in VERBS.items() if tuple(rest[: len(spec.words)]) == spec.words), None)
    if verb is None:
        allowed = ", ".join("kubectl " + " ".join(s.words) for s in VERBS.values())
        raise CommandRejected(f"Only these commands are allowed: {allowed}")
    spec = VERBS[verb]
    rest = rest[len(spec.words):]

    deployment: Optional[str] = None
    ns: Optional[str] = None
    value: Optional[int] = None

    i = 0
    while i < len(rest):
        tok = rest[i]
        name, eq, inline = tok.partition("=")

        if name in ("-n", "--namespace"):
            if eq:
                val = inline
            else:
                i += 1
                if i >= len(rest):
                    raise CommandRejected("Missing value for --namespace")
                val = rest[i]
            if ns is not None:
                raise CommandRejected("Namespace given more than once")
            ns = val
        elif spec.flag and name == spec.flag:
            if eq:
                raw = inline
            else:
                i += 1
                if i >= len(rest):
                    raise CommandRejected(f"Missing value for {spec.flag}")
                raw = rest[i]
            if value is not None:
                raise CommandRejected(f"{spec.flag} given more than once")
            m = spec.pattern.fullmatch(raw)
            if not m:
                raise CommandRejected(f"Invalid value for {spec.flag}: {raw!r}")
            value = int(m.group(1))
            if not spec.min_value <= value <= spec.max_value:
                raise CommandRejected(f"{spec.flag} must be between {spec.min_value} and {spec.max_value}")
        elif not tok.startswith("-") and _RESOURCE_RE.fullmatch(tok):
            if deployment is not None:
                raise CommandRejected("Only one deployment can be targeted")
            deployment = _RESOURCE_RE.fullmatch(tok).group(1)
        else:
            raise CommandRejected(f"Argument not allowed: {tok!r}")
        i += 1

    if deployment is None:
        raise CommandRejected("Command must target exactly one deployment, e.g. deployment/paymentservice")
    if not is_valid_service_name(deployment):
        raise CommandRejected(f"Invalid deployment name: {deployment!r}")
    if ns is not None and ns != namespace:
        raise CommandRejected(f"Actions may only run in namespace {namespace!r}")
    if spec.required and value is None:
        raise CommandRejected(f"{spec.flag} is required for this command")

    return RemediationCommand(verb=verb, deployment=deployment, namespace=namespace, value=value)
