"""Secure execution gateway: the only approved route from a request to Skill.execute()."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from jsonschema import Draft202012Validator

from tirias.skill_system.manager import SkillManager


@dataclass(frozen=True)
class GatewayResult:
    allowed: bool
    message: str
    needs_confirmation: bool = False


class SkillGateway:
    """Deny-by-default checks between a request and a skill action."""

    def __init__(self, manager: SkillManager, granted_permissions,
                 confirm=None, audit_path=None):
        self._manager = manager
        self._granted = frozenset(granted_permissions)
        self._confirm = confirm or (lambda prompt: False)  # no confirmer = deny
        self._audit_path = Path(audit_path) if audit_path else None
        self._private = set()

    def request(self, skill_id, action, arguments, confirmed=False) -> GatewayResult:
        skill = self._manager.get_enabled_skill(skill_id)
        if skill is None:
            return self._deny(skill_id, action, arguments,
                              "skill is not registered and enabled")

        try:
            actions = skill.available_actions()
            getter = getattr(skill, "action_specs", None)
            specs = getter() if callable(getter) else {}
            declared = skill.manifest.permissions
        except Exception:
            return self._deny(skill_id, action, arguments,
                              "skill could not be inspected")

        if not isinstance(action, str) or action not in actions:
            return self._deny(skill_id, action, arguments, "action is not declared")

        spec = specs.get(action)
        if spec is None:
            return self._deny(skill_id, action, arguments, "action has no security spec")

        if spec.permission not in declared:
            return self._deny(skill_id, action, arguments,
                              "permission is not declared by the skill")

        if spec.permission not in self._granted:
            return self._deny(skill_id, action, arguments,
                              "permission is not granted by policy")

        if not isinstance(arguments, dict):
            return self._deny(skill_id, action, arguments, "arguments must be a dictionary")

        problem = next(Draft202012Validator(spec.schema).iter_errors(arguments), None)
        if problem is not None:
            return self._deny(skill_id, action, arguments,
                              f"invalid arguments: {problem.message}")

        if spec.sensitive and not confirmed:
            describe = getattr(skill, "describe_action", None)
            try:
                text = describe(action, arguments) if callable(describe) else f"Run {skill_id}.{action}?"
            except Exception:
                text = f"Run {skill_id}.{action}?"
            if not self._confirm(text):
                self._record("needs_confirmation", skill_id, action, arguments)
                return GatewayResult(False, text, needs_confirmation=True)

        try:
            output = skill.execute(action, arguments)
        except Exception:
            self._record("error", skill_id, action, arguments, "skill raised an error")
            return GatewayResult(False, "Failed: the skill hit an error.")

        self._record("allowed", skill_id, action, arguments)
        return GatewayResult(True, str(output))

    def add_skill(self, skill, grantable=()):
        """Register and enable a skill; grant only the permissions that policy allows."""
        ok, errors = self._manager.register_skill(skill)
        if not ok:
            return False, errors
        skill_id = skill.manifest.skill_id
        if not self._manager.enable_skill(skill_id):
            return False, [f"Could not enable {skill_id}."]
        self._granted = self._granted | (frozenset(skill.manifest.permissions) & frozenset(grantable))
        getter = getattr(skill, "action_specs", None)
        try:
            specs = getter() if callable(getter) else {}
        except Exception:
            specs = {}
        for action_name, spec in specs.items():
            if getattr(spec, "private_args", False):
                self._private.add((skill_id, action_name))
        return True, []

    def _is_private(self, skill_id, action):
        try:
            return (skill_id, action) in self._private
        except TypeError:
            return False

    def _deny(self, skill_id, action, arguments, reason) -> GatewayResult:
        self._record("denied", skill_id, action, arguments, reason)
        return GatewayResult(False, f"Denied: {reason}.")

    def _record(self, outcome, skill_id, action, arguments, reason="") -> None:
        if self._audit_path is None:
            return
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "outcome": outcome,
            "skill": str(skill_id)[:80],
            "action": str(action)[:80],
            "arguments": "<hidden>" if self._is_private(skill_id, action) else repr(arguments)[:200],
            "reason": "<hidden>" if (self._is_private(skill_id, action) and reason.startswith("invalid arguments")) else reason,
        }
        try:
            self._audit_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._audit_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            pass
