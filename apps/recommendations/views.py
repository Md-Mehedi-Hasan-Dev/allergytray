from django.shortcuts import get_object_or_404
from rest_framework import views

from apps.accounts.exceptions import success_response
from apps.accounts.permissions import CARE_TEAM, RoleAccess
from apps.meals.models import Meal
from apps.patients.models import Patient
from apps.recommendations.engine import recommend_alternatives


class AlternativeRecommendationView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM + ("kitchen",)

    def post(self, request):
        patient = get_object_or_404(Patient, pk=request.data.get("patient_id"))
        meal = get_object_or_404(Meal, pk=request.data.get("meal_id"))
        limit = max(1, min(10, int(request.data.get("limit", 5))))
        return success_response(recommend_alternatives(patient=patient, source_meal=meal, actor=request.user, limit=limit,
                                                       include_warnings=bool(request.data.get("include_warnings")), same_category=request.data.get("same_category", True) is not False))
