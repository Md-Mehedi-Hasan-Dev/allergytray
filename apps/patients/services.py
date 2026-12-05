"""Side effects of changing a patient's clinical profile."""
from __future__ import annotations

from apps.common.state_machine import TransitionContext
from apps.patients.models import Patient


def after_profile_change(patient: Patient, *, request=None, reason: str = "clinical profile changed", allergy_related: bool = False) -> dict:
    """Bump the profile version, move a VERIFIED allergy profile to NEEDS_UPDATE when allergy data changed, and re-verify this
    patient's live diet plans (spec rule 14)."""
    patient.bump_version()
    patient.save(update_fields=["record_version", "updated_at"])
    if allergy_related and patient.allergy_profile_state == "VERIFIED":
        from apps.allergies.state_machines import AllergyProfileStateMachine
        ctx = TransitionContext(actor_id=None, actor_role="system", actor_roles=("system",), reason=reason)
        AllergyProfileStateMachine(patient, state_field="allergy_profile_state").transition("NEEDS_UPDATE", ctx)
    from apps.diet_planning.services import reverify_live_plans
    return reverify_live_plans(patient, request=request, reason=reason)
