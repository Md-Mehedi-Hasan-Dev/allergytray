from django.urls import path

from apps.verification.views import VerificationCheckView, VerificationDetailView, VerificationFindingsView, VerificationListView, VerificationRecheckView

urlpatterns = [
    path("verification/", VerificationListView.as_view(), name="verification-list"),
    path("verification/check/", VerificationCheckView.as_view(), name="verification-check"),
    path("verification/<uuid:pk>/", VerificationDetailView.as_view(), name="verification-detail"),
    path("verification/<uuid:pk>/findings/", VerificationFindingsView.as_view(), name="verification-findings"),
    path("verification/<uuid:pk>/recheck/", VerificationRecheckView.as_view(), name="verification-recheck"),
]
