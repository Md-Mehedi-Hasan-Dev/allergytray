"""Explicit backend-enforced state machine utilities.

Transitions are never implemented solely in JavaScript.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from django.db import transaction
from django.utils import timezone

from apps.common.models import StateTransitionLog


class InvalidTransitionError(Exception):
    """Raised when a state transition is not permitted."""


class UnauthorizedTransitionError(Exception):
    """Raised when the actor lacks permission for the transition."""


@dataclass(frozen=True)
class TransitionContext:
    actor_id: Any | None
    actor_role: str
    reason: str = ""
    entity_version: int = 1
    metadata: Mapping[str, Any] | None = None
    actor_roles: tuple = ()          # every role the actor holds; any of them may authorise the transition


class StateMachine:
    """Deterministic state machine with explicit allowed transition map."""

    entity_type: str = "entity"
    allowed_transitions: Mapping[str, Iterable[str]] = {}
    role_permissions: Mapping[str, Iterable[str]] | None = None
    # role_permissions maps transition key "FROM->TO" to allowed roles; None = any authenticated

    def __init__(self, instance: Any, state_field: str = "status") -> None:
        self.instance = instance
        self.state_field = state_field

    @property
    def current_state(self) -> str:
        return getattr(self.instance, self.state_field)

    def can_transition(self, new_state: str) -> bool:
        allowed = set(self.allowed_transitions.get(self.current_state, []))
        return new_state in allowed

    def assert_role_allowed(self, new_state: str, ctx: TransitionContext) -> None:
        if self.role_permissions is None:
            return
        if ctx.actor_role == "system":      # automatic safety actions (e.g. suspending a plan that became unsafe)
            return
        key = f"{self.current_state}->{new_state}"
        allowed_roles = set(self.role_permissions.get(key, []))
        roles = set(ctx.actor_roles or ()) | {ctx.actor_role}
        # Empty set means open to any role once transition map permits it. Clinical sign-off lists roles explicitly (no admin bypass).
        if allowed_roles and not (roles & allowed_roles):
            raise UnauthorizedTransitionError(
                f"Role '{ctx.actor_role}' cannot perform {key}"
            )

    @transaction.atomic
    def transition(self, new_state: str, ctx: TransitionContext) -> Any:
        # Lock row for concurrent safety on models that support select_for_update via manager
        original = self.instance
        model = type(self.instance)
        locked = (
            model.objects.select_for_update()
            .filter(pk=self.instance.pk)
            .first()
        )
        if locked is None:
            raise InvalidTransitionError("Entity not found for transition")
        self.instance = locked
        previous = self.current_state
        if not self.can_transition(new_state):
            raise InvalidTransitionError(
                f"Invalid transition {previous} -> {new_state} for {self.entity_type}"
            )
        self.assert_role_allowed(new_state, ctx)
        setattr(self.instance, self.state_field, new_state)
        if hasattr(self.instance, "bump_version"):
            self.instance.bump_version()
        if hasattr(self.instance, "updated_at"):
            self.instance.updated_at = timezone.now()
        self.instance.save()
        StateTransitionLog.objects.create(
            entity_type=self.entity_type,
            entity_id=self.instance.pk,
            previous_state=previous,
            new_state=new_state,
            actor_id=ctx.actor_id,
            actor_role=ctx.actor_role,
            reason=ctx.reason,
            entity_version=getattr(self.instance, "record_version", ctx.entity_version),
            metadata=dict(ctx.metadata or {}),
        )
        for attr in (self.state_field, "record_version", "updated_at"):   # keep the caller's object current
            if hasattr(self.instance, attr):
                setattr(original, attr, getattr(self.instance, attr))
        return self.instance
