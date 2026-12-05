from apps.common.state_machine import StateMachine
from apps.diet_planning.models import DietPlanState


class DietPlanStateMachine(StateMachine):
    entity_type = "diet_plan"
    allowed_transitions = {
        DietPlanState.DRAFT: [DietPlanState.GENERATING],
        DietPlanState.GENERATING: [DietPlanState.GENERATED, DietPlanState.DRAFT],
        DietPlanState.GENERATED: [DietPlanState.DIETITIAN_REVIEW, DietPlanState.DRAFT],
        DietPlanState.DIETITIAN_REVIEW: [DietPlanState.SUBMITTED_FOR_DOCTOR, DietPlanState.DRAFT],
        DietPlanState.SUBMITTED_FOR_DOCTOR: [DietPlanState.DOCTOR_REVIEW, DietPlanState.DIETITIAN_REVIEW],
        DietPlanState.DOCTOR_REVIEW: [
            DietPlanState.APPROVED,
            DietPlanState.REJECTED,
            DietPlanState.MODIFICATION_REQUIRED,
        ],
        DietPlanState.MODIFICATION_REQUIRED: [DietPlanState.DIETITIAN_REVIEW, DietPlanState.DRAFT],
        DietPlanState.REJECTED: [DietPlanState.DIETITIAN_REVIEW, DietPlanState.DRAFT],
        DietPlanState.APPROVED: [DietPlanState.ACTIVE],
        DietPlanState.ACTIVE: [DietPlanState.SUSPENDED, DietPlanState.EXPIRED, DietPlanState.REVOKED],
        DietPlanState.SUSPENDED: [DietPlanState.ACTIVE, DietPlanState.REVOKED],
    }
    # Clinical sign-off is physician-only (an administrator account cannot approve a diet).
    role_permissions = {
        f"{DietPlanState.GENERATED}->{DietPlanState.DIETITIAN_REVIEW}": ("dietitian", "physician"),
        f"{DietPlanState.DIETITIAN_REVIEW}->{DietPlanState.SUBMITTED_FOR_DOCTOR}": ("dietitian", "physician"),
        f"{DietPlanState.SUBMITTED_FOR_DOCTOR}->{DietPlanState.DOCTOR_REVIEW}": ("physician",),
        f"{DietPlanState.DOCTOR_REVIEW}->{DietPlanState.APPROVED}": ("physician",),
        f"{DietPlanState.DOCTOR_REVIEW}->{DietPlanState.REJECTED}": ("physician",),
        f"{DietPlanState.DOCTOR_REVIEW}->{DietPlanState.MODIFICATION_REQUIRED}": ("physician",),
        f"{DietPlanState.APPROVED}->{DietPlanState.ACTIVE}": ("physician",),
        f"{DietPlanState.ACTIVE}->{DietPlanState.SUSPENDED}": ("physician",),
        f"{DietPlanState.SUSPENDED}->{DietPlanState.ACTIVE}": ("physician",),
        f"{DietPlanState.ACTIVE}->{DietPlanState.REVOKED}": ("physician",),
    }
