"""Allergy-profile lifecycle (report Fig. 27 / Table 22).
    DRAFT -> SUBMITTED -> UNDER_REVIEW -> VERIFIED | REJECTED (-> DRAFT);   VERIFIED -> NEEDS_UPDATE (any clinically relevant change) -> SUBMITTED
Only a VERIFIED profile can clear a meal. Verification is physician-only and, when configured, the reviewer must differ from the submitter."""
from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CARE_TEAM, RoleAccess
from apps.accounts.utils import ctx_for
from apps.allergies.state_machines import AllergyProfileStateMachine
from apps.audit.services import write_audit
from apps.patients.models import Patient
from apps.patients.services import after_profile_change

ACTIONS = {"submit": "SUBMITTED", "start_review": "UNDER_REVIEW", "verify": "VERIFIED", "reject": "REJECTED", "revise": "DRAFT", "needs_update": "NEEDS_UPDATE"}


class AllergyProfileActionView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM

    @transaction.atomic
    def post(self, request, pk):
        patient = get_object_or_404(Patient, pk=pk)
        action = request.data.get("action")
        if action not in ACTIONS:
            raise DomainError(f"action must be one of {sorted(ACTIONS)}")
        reason = (request.data.get("reason") or "").strip()
        if action == "reject" and not reason:
            raise DomainError("A reason is required to reject an allergy profile.")
        if action == "verify":
            if patient.allergy_documentation_status not in {"known_allergies", "no_known_allergy"}:
                raise DomainError("Document the allergy status (known allergies, or no known allergy) before verifying the profile.", code="status_undocumented")
            active = patient.allergies.filter(is_active=True, verification_status__in=["confirmed", "suspected", "unverified"]).count()
            if patient.allergy_documentation_status == "known_allergies" and not active:
                raise DomainError("The status says 'known allergies' but no active allergy is recorded.", code="status_inconsistent")
            if patient.allergy_documentation_status == "no_known_allergy" and active:
                raise DomainError("The status says 'no known allergy' but active allergies are recorded.", code="status_inconsistent")
            if getattr(settings, "ALLERGY_VERIFIER_MUST_DIFFER", False) and patient.allergy_profile_submitted_by_id == request.user.id:
                raise DomainError("The reviewer must be a different person from the submitter.", code="separation_of_duties", status_code=403)
        AllergyProfileStateMachine(patient, state_field="allergy_profile_state").transition(ACTIONS[action], ctx_for(request.user, reason or action))
        if action == "submit":
            patient.allergy_profile_submitted_by = request.user
            patient.save(update_fields=["allergy_profile_submitted_by", "updated_at"])
        outcome = after_profile_change(patient, request=request, reason=f"allergy profile {action}")
        write_audit(action=f"allergy_profile.{action}", entity_type="patient", entity_id=patient.id, request=request, details={"reason": reason})
        return success_response({"allergy_profile_state": patient.allergy_profile_state, **outcome})
