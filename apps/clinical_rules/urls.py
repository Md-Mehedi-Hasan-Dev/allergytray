from django.urls import path
from rest_framework import generics
from apps.accounts.permissions import CLINICIANS, RoleAccess
from rest_framework.serializers import ModelSerializer

from apps.accounts.exceptions import success_response
from apps.clinical_rules.models import ClinicalRule, MedicalConditionRule


class ClinicalRuleSerializer(ModelSerializer):
    class Meta:
        model = ClinicalRule
        fields = "__all__"


class MedicalConditionRuleSerializer(ModelSerializer):
    class Meta:
        model = MedicalConditionRule
        fields = "__all__"


class ClinicalRuleListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    queryset = ClinicalRule.objects.filter(is_active=True)
    serializer_class = ClinicalRuleSerializer

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)


class MedicalConditionRuleListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    queryset = MedicalConditionRule.objects.filter(is_active=True)
    serializer_class = MedicalConditionRuleSerializer

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)


urlpatterns = [
    path("clinical-rules/", ClinicalRuleListCreateView.as_view()),
    path("medical-condition-rules/", MedicalConditionRuleListCreateView.as_view()),
]
