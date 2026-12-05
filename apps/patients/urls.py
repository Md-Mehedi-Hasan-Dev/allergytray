from django.urls import path

from apps.allergies.profile import AllergyProfileActionView
from apps.patients import views as v

urlpatterns = [
    path("patients/", v.PatientListCreateView.as_view(), name="patient-list"),
    path("patients/<uuid:pk>/", v.PatientDetailView.as_view(), name="patient-detail"),
    path("patients/<uuid:pk>/dietary-profile/", v.PatientDietaryProfileView.as_view(), name="patient-dietary-profile"),
    path("patients/<uuid:pk>/allergy-profile/", AllergyProfileActionView.as_view(), name="patient-allergy-profile"),
    path("patients/<uuid:pk>/allergy-status/", v.AllergyStatusView.as_view(), name="patient-allergy-status"),
    path("patients/<uuid:patient_id>/conditions/", v.ConditionList.as_view()),
    path("patient-conditions/<uuid:pk>/", v.ConditionDetail.as_view()),
    path("patients/<uuid:patient_id>/restrictions/", v.RestrictionList.as_view()),
    path("patient-restrictions/<uuid:pk>/", v.RestrictionDetail.as_view()),
    path("patients/<uuid:patient_id>/targets/", v.TargetList.as_view()),
    path("patient-targets/<uuid:pk>/", v.TargetDetail.as_view()),
    path("patient-targets/<uuid:pk>/approve/", v.TargetApproveView.as_view()),
    path("patients/<uuid:patient_id>/preferences/", v.PreferenceList.as_view()),
    path("patient-preferences/<uuid:pk>/", v.PreferenceDetail.as_view()),
]
