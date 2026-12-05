import pytest
from django.contrib.auth import get_user_model

from apps.common.state_machine import InvalidTransitionError, TransitionContext
from apps.meals.models import Meal, MealState
from apps.meals.state_machines import MealStateMachine

User = get_user_model()


@pytest.mark.django_db
def test_unsafe_meal_cannot_be_approved():
    user = User.objects.create_user(email="doc@test.com", password="pass12345", username="doc")
    meal = Meal.objects.create(name="Unsafe Soup", category="lunch", status=MealState.UNSAFE)
    sm = MealStateMachine(meal)
    with pytest.raises(InvalidTransitionError):
        sm.transition(
            MealState.APPROVED,
            TransitionContext(actor_id=user.id, actor_role="physician", reason="attempt"),
        )


@pytest.mark.django_db
def test_warning_requires_reason_for_approval():
    user = User.objects.create_user(email="diet@test.com", password="pass12345", username="diet")
    meal = Meal.objects.create(name="Warn Meal", category="lunch", status=MealState.WARNING)
    sm = MealStateMachine(meal)
    with pytest.raises(InvalidTransitionError):
        sm.transition(
            MealState.APPROVED,
            TransitionContext(actor_id=user.id, actor_role="dietitian", reason=""),
        )
