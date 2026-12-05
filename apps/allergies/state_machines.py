from apps.allergies.models import AllergyProfileState
from apps.common.state_machine import StateMachine


class AllergyProfileStateMachine(StateMachine):
    entity_type = "allergy_profile"
    allowed_transitions = {
        AllergyProfileState.DRAFT: [AllergyProfileState.SUBMITTED],
        AllergyProfileState.SUBMITTED: [AllergyProfileState.UNDER_REVIEW],
        AllergyProfileState.UNDER_REVIEW: [
            AllergyProfileState.VERIFIED,
            AllergyProfileState.REJECTED,
        ],
        AllergyProfileState.REJECTED: [AllergyProfileState.DRAFT],
        AllergyProfileState.VERIFIED: [
            AllergyProfileState.NEEDS_UPDATE,
            AllergyProfileState.SUPERSEDED,
        ],
        AllergyProfileState.NEEDS_UPDATE: [AllergyProfileState.SUBMITTED],
    }
    role_permissions = {
        f"{AllergyProfileState.SUBMITTED}->{AllergyProfileState.UNDER_REVIEW}": ("physician",),
        f"{AllergyProfileState.UNDER_REVIEW}->{AllergyProfileState.VERIFIED}": ("physician",),
        f"{AllergyProfileState.UNDER_REVIEW}->{AllergyProfileState.REJECTED}": ("physician",),
    }
