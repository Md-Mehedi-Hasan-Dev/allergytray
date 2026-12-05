from apps.common.state_machine import InvalidTransitionError, StateMachine, TransitionContext
from apps.meals.models import MealState


class MealStateMachine(StateMachine):
    entity_type = "meal"
    allowed_transitions = {
        MealState.DRAFT: [MealState.INGREDIENTS_INCOMPLETE, MealState.READY_FOR_VERIFICATION],
        MealState.INGREDIENTS_INCOMPLETE: [MealState.READY_FOR_VERIFICATION, MealState.DRAFT],
        MealState.READY_FOR_VERIFICATION: [MealState.VERIFYING],
        MealState.VERIFYING: [
            MealState.SAFE,
            MealState.WARNING,
            MealState.UNSAFE,
            MealState.REJECTED,
        ],
        MealState.SAFE: [MealState.APPROVED, MealState.READY_FOR_VERIFICATION, MealState.ARCHIVED],
        MealState.WARNING: [
            MealState.APPROVED,
            MealState.REJECTED,
            MealState.READY_FOR_VERIFICATION,
            MealState.ARCHIVED,
        ],
        MealState.UNSAFE: [MealState.REJECTED, MealState.READY_FOR_VERIFICATION, MealState.ARCHIVED],
        MealState.APPROVED: [MealState.ARCHIVED, MealState.READY_FOR_VERIFICATION],
        MealState.REJECTED: [MealState.DRAFT, MealState.READY_FOR_VERIFICATION, MealState.ARCHIVED],
    }
    role_permissions = {
        f"{MealState.WARNING}->{MealState.APPROVED}": ("physician", "dietitian", "admin"),
        f"{MealState.SAFE}->{MealState.APPROVED}": ("physician", "dietitian", "admin"),
    }

    def transition(self, new_state: str, ctx: TransitionContext):
        if self.current_state == MealState.UNSAFE and new_state == MealState.APPROVED:
            raise InvalidTransitionError("UNSAFE meal cannot transition to APPROVED")
        if self.current_state == MealState.WARNING and new_state == MealState.APPROVED:
            if not ctx.reason:
                raise InvalidTransitionError("WARNING meal requires clinical review reason before approval")
        return super().transition(new_state, ctx)
