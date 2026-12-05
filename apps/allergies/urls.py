from django.urls import path

from apps.allergies.views import AllergyDetailView, AllergyVerifyView, PatientAllergyListCreateView

urlpatterns = [
    path("patients/<uuid:patient_id>/allergies/", PatientAllergyListCreateView.as_view(), name="patient-allergies"),
    path("allergies/<uuid:pk>/", AllergyDetailView.as_view(), name="allergy-detail"),
    path("allergies/<uuid:pk>/verify/", AllergyVerifyView.as_view(), name="allergy-verify"),
]
