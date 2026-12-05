from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CARE_TEAM, PHYSICIANS, RoleAccess
from apps.allergies.models import AllergyVerificationStatus, PatientAllergy
from apps.allergies.serializers import PatientAllergySerializer
from apps.audit.services import write_audit
from apps.ingredients.normalization import normalize_ingredient_text
from apps.patients.models import Patient
from apps.patients.services import after_profile_change

# A change to any of these on a verified allergy is a clinical change: it must be re-verified by a physician.
MATERIAL_FIELDS = {"ingredient", "severity", "original_recorded_name", "reaction_description", "is_active"}


class PatientAllergyListCreateView(generics.ListCreateAPIView):
    """Any care-team member may RECORD an allergy; it always starts 'unverified'. Only a physician verifies."""
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM
    serializer_class = PatientAllergySerializer
    pagination_class = None

    def get_queryset(self):
        return PatientAllergy.objects.filter(patient_id=self.kwargs["patient_id"]).select_related("ingredient", "verified_by").order_by("-created_at")

    def create(self, request, *args, **kwargs):
        patient = get_object_or_404(Patient, pk=self.kwargs["patient_id"])
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data.get("original_recorded_name", "")
        allergy = serializer.save(patient=patient, verification_status=AllergyVerificationStatus.UNVERIFIED, normalized_identity=normalize_ingredient_text(name))
        outcome = after_profile_change(patient, request=request, reason="allergy recorded", allergy_related=True)
        write_audit(action="allergy.create", entity_type="patient_allergy", entity_id=allergy.id, request=request, details={"patient_id": str(patient.id)})
        return success_response({**self.get_serializer(allergy).data, "reverification": outcome}, status_code=status.HTTP_201_CREATED)

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)


class AllergyDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM
    queryset = PatientAllergy.objects.select_related("ingredient", "patient")
    serializer_class = PatientAllergySerializer
    http_method_names = ["get", "patch", "head", "options"]

    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data)

    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        allergy = self.get_object()
        was_verified = allergy.verification_status in {"confirmed", "ruled_out"}
        serializer = self.get_serializer(allergy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        material = bool(MATERIAL_FIELDS & set(serializer.validated_data.keys()))
        extra = {}
        if "original_recorded_name" in serializer.validated_data:
            extra["normalized_identity"] = normalize_ingredient_text(serializer.validated_data["original_recorded_name"])
        reset = was_verified and material
        if reset:      # editing a verified record while keeping its verified status would be a clinical-record bypass
            extra.update(verification_status=AllergyVerificationStatus.UNVERIFIED, verified_by=None, verified_at=None)
        allergy = serializer.save(**extra)
        allergy.bump_version()
        allergy.save()
        outcome = after_profile_change(allergy.patient, request=request, reason="allergy edited", allergy_related=True)
        write_audit(action="allergy.update", entity_type="patient_allergy", entity_id=allergy.id, request=request,
                    details={"fields": list(request.data.keys()), "verification_reset": reset})
        return success_response({**self.get_serializer(allergy).data, "reverification": outcome})


class AllergyVerifyView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = PHYSICIANS

    @transaction.atomic
    def post(self, request, pk):
        allergy = get_object_or_404(PatientAllergy.objects.select_for_update(), pk=pk)
        value = request.data.get("verification_status", AllergyVerificationStatus.CONFIRMED)
        if value not in {c.value for c in AllergyVerificationStatus}:
            raise DomainError(f"verification_status must be one of {[c.value for c in AllergyVerificationStatus]}")
        if value == AllergyVerificationStatus.CONFIRMED and not allergy.ingredient_id:
            raise DomainError("Link the allergy to a registered ingredient before confirming it, so meals can be checked against it.")
        old = allergy.verification_status
        allergy.verification_status = value
        allergy.verified_by, allergy.verified_at = request.user, timezone.now()
        allergy.clinical_notes = request.data.get("clinical_notes", allergy.clinical_notes)
        allergy.bump_version()
        allergy.save()
        outcome = after_profile_change(allergy.patient, request=request, reason=f"allergy {old} -> {value}")
        write_audit(action="allergy.verify", entity_type="patient_allergy", entity_id=allergy.id, request=request, details={"from": old, "to": value})
        return success_response({**PatientAllergySerializer(allergy).data, "reverification": outcome})
