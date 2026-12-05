"""Kitchen workflow with safety gates.
  * SAFETY_RECHECK verifies the order's OWN recipe version for this patient (and the plan must still be ACTIVE); UNSAFE/FAILED -> ESCALATED.
  * a WARNING meal needs a recorded clearance from a physician/dietitian (with a reason); nobody else can supply it.
  * a substitution is verified as the substituted recipe BEFORE it is accepted; UNSAFE substitutions are refused.
  * FINAL_VERIFICATION re-runs the check on the meal as actually prepared (recipe version + accepted substitutions)."""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.accounts.exceptions import DomainError
from apps.accounts.permissions import user_has_any_role
from apps.accounts.utils import ctx_for
from apps.ingredients.models import Ingredient
from apps.meal_operations.models import IngredientSubstitutionRecord, MealDeliveryRecord, MealOrder, MealOrderState, MealPreparationRecord
from apps.meal_operations.state_machines import MealOrderStateMachine
from apps.verification.services import run_meal_verification

S = MealOrderState
CLEARERS = ("physician", "dietitian")


def accepted_substitutions(order: MealOrder):
    return {str(r.original_ingredient_id): r.substitute_ingredient
            for r in order.substitutions.filter(reverification_required=False).select_related("substitute_ingredient").order_by("created_at")}


def _move(order, target, user, reason=""):
    MealOrderStateMachine(order).transition(target, ctx_for(user, reason))


def _check(order, user, purpose):
    run = run_meal_verification(patient=order.patient, meal=order.meal, requested_by=user, substitutions=accepted_substitutions(order), purpose=purpose)
    return run, run.request.meal_version_id == order.meal_version_id


@transaction.atomic
def advance_order(order: MealOrder, user, target: str, data) -> MealOrder:
    if target == S.SAFETY_RECHECK:
        row = order.diet_plan_meal
        if row is not None and row.diet_plan_version.diet_plan.status != "ACTIVE":
            raise DomainError("The diet plan for this order is no longer ACTIVE, so the meal cannot be cleared for preparation.", code="plan_not_active", status_code=409)
        _move(order, S.SAFETY_RECHECK, user, "safety recheck")
        run, version_ok = _check(order, user, "order_recheck")
        cls, clear = run.classification, bool(data.get("clinical_clearance"))
        if not version_ok:
            _move(order, S.ESCALATED, user, "recipe changed since this meal was ordered; re-order with the current version")
        elif cls == "SAFE":
            _move(order, S.CLEARED_FOR_PREPARATION, user, f"recheck={cls}")
        elif cls == "WARNING" and clear:
            if not user_has_any_role(user, CLEARERS) or not (data.get("clearance_note") or "").strip():
                raise DomainError("Only a physician or dietitian can clear a WARNING meal, and they must give a reason.", code="clearance_not_permitted", status_code=403)
            order.cleared_by, order.clearance_note = user, data["clearance_note"]
            order.save(update_fields=["cleared_by", "clearance_note", "updated_at"])
            _move(order, S.CLEARED_FOR_PREPARATION, user, f"recheck=WARNING; cleared: {data['clearance_note']}")
        else:
            _move(order, S.ESCALATED, user, f"recheck={cls}: {run.headline}")
        return order
    if target == S.FINAL_VERIFICATION or (target == S.READY_FOR_DELIVERY and order.status == S.PREPARATION_COMPLETED):
        if order.status == S.PREPARATION_COMPLETED:
            _move(order, S.FINAL_VERIFICATION, user, "final verification")
        if order.substitutions.filter(reverification_required=True).exists():
            _move(order, S.ESCALATED, user, "an ingredient substitution was never re-verified")
            return order
        run, version_ok = _check(order, user, "order_final")
        if version_ok and (run.classification == "SAFE" or (run.classification == "WARNING" and order.cleared_by_id)):
            _move(order, S.READY_FOR_DELIVERY, user, f"final={run.classification}")
        else:
            _move(order, S.ESCALATED, user, f"final={run.classification}: {run.headline}" if version_ok else "prepared recipe does not match the verified version")
        return order
    _move(order, target, user, data.get("reason", ""))
    if target == S.PREPARING:
        MealPreparationRecord.objects.create(meal_order=order, prepared_by=user, started_at=timezone.now())
    elif target == S.PREPARATION_COMPLETED:
        rec = order.preparation_records.order_by("-created_at").first()
        if rec:
            rec.completed_at = timezone.now()
            rec.save(update_fields=["completed_at", "updated_at"])
    elif target == S.DELIVERED:
        MealDeliveryRecord.objects.create(meal_order=order, delivered_by=user, delivered_at=timezone.now(), recipient_notes=data.get("notes", ""))
    return order


@transaction.atomic
def propose_substitution(order: MealOrder, user, original: Ingredient, substitute: Ingredient, reason: str) -> dict:
    if order.status in {S.DELIVERED, S.CONSUMED, S.PARTIALLY_CONSUMED, S.REJECTED, S.CANCELLED}:
        raise DomainError("This order can no longer be changed.", status_code=409, code="invalid_state")
    if not order.meal_version.recipe.ingredients.filter(ingredient=original).exists():
        raise DomainError("The original ingredient is not part of this recipe.")
    subs = {**accepted_substitutions(order), str(original.id): substitute}
    run = run_meal_verification(patient=order.patient, meal=order.meal, requested_by=user, substitutions=subs, purpose="substitution")
    cls = run.classification
    accepted = cls == "SAFE" or (cls == "WARNING" and order.cleared_by_id is not None)
    rec = IngredientSubstitutionRecord.objects.create(meal_order=order, original_ingredient=original, substitute_ingredient=substitute, reason=reason,
                                                      reverification_required=not accepted, reverification_run=run, recorded_by=user)
    if not accepted and order.status in {S.ORDERED, S.CLEARED_FOR_PREPARATION, S.PREPARING}:
        _move(order, S.SAFETY_RECHECK, user, "substitution proposed")
        _move(order, S.ESCALATED, user, f"substitution {cls}: {run.headline}")
    return {"substitution_id": str(rec.id), "accepted": accepted, "classification": cls, "headline": run.headline, "verification_run_id": str(run.id),
            "order_status": MealOrder.objects.get(pk=order.pk).status}
