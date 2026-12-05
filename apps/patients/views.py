from django.shortcuts import get_object_or_404
from rest_framework import generics, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CARE_TEAM, CLINICIANS, PHYSICIANS, RoleAccess
from apps.audit.services import write_audit
from apps.patients.models import (
    AllergyDocumentationStatus, Patient, PatientDietaryRestriction, PatientMedicalCondition, PatientNutritionTarget, PatientPreference,
)
from apps.patients.serializers import (
    PatientDietaryProfileSerializer, PatientDietaryRestrictionSerializer, PatientMedicalConditionSerializer, PatientNutritionTargetSerializer,
    PatientPreferenceSerializer, PatientSerializer,
)
from apps.patients.services import after_profile_change


class PatientListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM
    serializer_class = PatientSerializer
    search_fields = ("hospital_registration_number", "first_name", "last_name", "ward", "bed_number")
    filterset_fields = ("admission_status", "department", "ward", "allergy_documentation_status", "allergy_profile_state")

    def get_queryset(self):
        return Patient.objects.filter(is_active=True).select_related("department", "physician", "assigned_dietitian").order_by("last_name", "first_name")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient = serializer.save()      # allergy status starts 'unknown', profile DRAFT: never assumed safe
        write_audit(action="patient.create", entity_type="patient", entity_id=patient.id, request=request)
        return success_response(PatientSerializer(patient).data, status_code=status.HTTP_201_CREATED)


class PatientDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM
    queryset = Patient.objects.select_related("department", "physician", "assigned_dietitian")
    serializer_class = PatientSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data)

    def patch(self, request, *args, **kwargs):
        response = super().partial_update(request, *args, **kwargs)
        patient = self.get_object()
        outcome = after_profile_change(patient, request=request, reason="patient record updated")
        write_audit(action="patient.update", entity_type="patient", entity_id=kwargs.get("pk"), request=request, details={"fields": list(request.data.keys())})
        return success_response(response.data, message=outcome.get("message", "ok"))


class PatientDietaryProfileView(generics.RetrieveAPIView):
    queryset = Patient.objects.all()
    serializer_class = PatientDietaryProfileSerializer

    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data)


class AllergyStatusView(views.APIView):
    """Only a physician or dietitian may document the allergy status ('no known allergy' enables SAFE)."""
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS

    def post(self, request, pk):
        patient = get_object_or_404(Patient, pk=pk)
        value = request.data.get("status")
        if value not in {c.value for c in AllergyDocumentationStatus}:
            raise DomainError(f"status must be one of {[c.value for c in AllergyDocumentationStatus]}")
        old = patient.allergy_documentation_status
        patient.allergy_documentation_status = value
        patient.save(update_fields=["allergy_documentation_status", "updated_at"])
        outcome = after_profile_change(patient, request=request, reason=f"allergy status {old} -> {value}", allergy_related=True)
        write_audit(action="patient.allergy_status", entity_type="patient", entity_id=patient.id, request=request,
                    details={"from": old, "to": value, "reason": request.data.get("reason", "")})
        return success_response({"allergy_documentation_status": value, **outcome})


def _child_views(model, serializer, *, name, write_roles=CLINICIANS, user_field=None, on_create=None):
    class ListCreate(generics.ListCreateAPIView):
        permission_classes = [RoleAccess]
        serializer_class = serializer
        pagination_class = None

        def get_queryset(self):
            return model.objects.filter(patient_id=self.kwargs["patient_id"], is_active=True).order_by("created_at")

        def list(self, request, *a, **k):
            return success_response(self.get_serializer(self.get_queryset(), many=True).data)

        def create(self, request, *a, **k):
            patient = get_object_or_404(Patient, pk=self.kwargs["patient_id"])
            ser = self.get_serializer(data=request.data)
            ser.is_valid(raise_exception=True)
            extra = {"patient": patient}
            if user_field:
                extra[user_field] = request.user
            obj = ser.save(**extra)
            if on_create:
                on_create(obj, request)
            outcome = after_profile_change(patient, request=request, reason=f"{name} added")
            write_audit(action=f"patient.{name}.create", entity_type=f"patient_{name}", entity_id=obj.id, request=request)
            return success_response({**self.get_serializer(obj).data, "reverification": outcome}, status_code=201)

    ListCreate.write_roles = write_roles

    class Detail(generics.RetrieveUpdateDestroyAPIView):
        permission_classes = [RoleAccess]
        serializer_class = serializer
        queryset = model.objects.all()
        http_method_names = ["get", "patch", "delete", "head", "options"]

        def retrieve(self, request, *a, **k):
            return success_response(self.get_serializer(self.get_object()).data)

        def patch(self, request, *a, **k):
            obj = self.get_object()
            ser = self.get_serializer(obj, data=request.data, partial=True)
            ser.is_valid(raise_exception=True)
            obj = ser.save()
            outcome = after_profile_change(obj.patient, request=request, reason=f"{name} changed")
            write_audit(action=f"patient.{name}.update", entity_type=f"patient_{name}", entity_id=obj.id, request=request)
            return success_response({**self.get_serializer(obj).data, "reverification": outcome})

        def delete(self, request, *a, **k):          # soft delete: clinical history is never destroyed
            obj = self.get_object()
            obj.is_active = False
            obj.save(update_fields=["is_active", "updated_at"])
            outcome = after_profile_change(obj.patient, request=request, reason=f"{name} removed")
            write_audit(action=f"patient.{name}.deactivate", entity_type=f"patient_{name}", entity_id=obj.id, request=request)
            return success_response({"reverification": outcome})

    Detail.write_roles = write_roles
    return ListCreate, Detail


def _approve_if_physician(obj, request):
    if request.user.has_role("physician"):
        obj.approved_by = request.user
        obj.save(update_fields=["approved_by", "updated_at"])


ConditionList, ConditionDetail = _child_views(PatientMedicalCondition, PatientMedicalConditionSerializer, name="condition", user_field="recorded_by")
RestrictionList, RestrictionDetail = _child_views(PatientDietaryRestriction, PatientDietaryRestrictionSerializer, name="restriction",
                                                  write_roles=("physician", "dietitian", "admin"), user_field="prescribed_by")
TargetList, TargetDetail = _child_views(PatientNutritionTarget, PatientNutritionTargetSerializer, name="target", on_create=_approve_if_physician)
PreferenceList, PreferenceDetail = _child_views(PatientPreference, PatientPreferenceSerializer, name="preference", write_roles=CARE_TEAM)


class TargetApproveView(views.APIView):
    """A clinician-approved target is authoritative; unapproved targets are advisory only in verification."""
    permission_classes = [RoleAccess]
    write_roles = PHYSICIANS

    def post(self, request, pk):
        target = get_object_or_404(PatientNutritionTarget, pk=pk)
        target.approved_by = request.user
        target.save(update_fields=["approved_by", "updated_at"])
        after_profile_change(target.patient, request=request, reason="nutrition target approved")
        write_audit(action="patient.target.approve", entity_type="patient_target", entity_id=target.id, request=request)
        return success_response(PatientNutritionTargetSerializer(target).data)
