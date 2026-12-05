"""Shared abstract models."""
from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class VersionedModel(TimeStampedModel):
    """Optimistic version stamp for clinical entities."""

    record_version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True

    def bump_version(self) -> None:
        self.record_version = (self.record_version or 0) + 1


class AuditedTransitionMixin:
    """Marker mixin; transition history stored in StateTransitionLog."""


class StateTransitionLog(UUIDModel, TimeStampedModel):
    """Generic transition history for all clinical state machines."""

    entity_type = models.CharField(max_length=64, db_index=True)
    entity_id = models.UUIDField(db_index=True)
    previous_state = models.CharField(max_length=64)
    new_state = models.CharField(max_length=64)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="state_transitions",
    )
    actor_role = models.CharField(max_length=64, blank=True, default="")
    reason = models.TextField(blank=True, default="")
    entity_version = models.PositiveIntegerField(default=1)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "state_transition_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.entity_type}:{self.entity_id} {self.previous_state}->{self.new_state}"
