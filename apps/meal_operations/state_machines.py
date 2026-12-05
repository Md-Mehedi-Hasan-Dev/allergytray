from apps.common.state_machine import StateMachine
from apps.meal_operations.models import MealOrderState


class MealOrderStateMachine(StateMachine):
    entity_type = "meal_order"
    allowed_transitions = {
        MealOrderState.ORDERED: [MealOrderState.SAFETY_RECHECK, MealOrderState.CANCELLED],
        MealOrderState.SAFETY_RECHECK: [
            MealOrderState.CLEARED_FOR_PREPARATION,
            MealOrderState.ESCALATED,
            MealOrderState.CANCELLED,
        ],
        MealOrderState.CLEARED_FOR_PREPARATION: [MealOrderState.PREPARING, MealOrderState.SAFETY_RECHECK, MealOrderState.CANCELLED],
        MealOrderState.PREPARING: [
            MealOrderState.PREPARATION_COMPLETED,
            MealOrderState.SAFETY_RECHECK,  # substitution
            MealOrderState.CANCELLED,
        ],
        MealOrderState.PREPARATION_COMPLETED: [MealOrderState.FINAL_VERIFICATION],
        MealOrderState.FINAL_VERIFICATION: [
            MealOrderState.READY_FOR_DELIVERY,
            MealOrderState.ESCALATED,
        ],
        MealOrderState.READY_FOR_DELIVERY: [MealOrderState.DELIVERED, MealOrderState.CANCELLED],
        MealOrderState.ESCALATED: [MealOrderState.SAFETY_RECHECK, MealOrderState.CANCELLED],
        MealOrderState.DELIVERED: [
            MealOrderState.CONSUMED,
            MealOrderState.PARTIALLY_CONSUMED,
            MealOrderState.REJECTED,
        ],
    }
