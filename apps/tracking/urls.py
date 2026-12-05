from django.urls import path

from apps.tracking.views import AlertAcknowledgeView, AlertListView, ConsumptionCreateView, PatientDailyTrackingView, PatientWeeklyTrackingView

urlpatterns = [
    path("tracking/consumption/", ConsumptionCreateView.as_view()),
    path("tracking/patients/<uuid:patient_id>/daily/", PatientDailyTrackingView.as_view()),
    path("tracking/patients/<uuid:patient_id>/weekly/", PatientWeeklyTrackingView.as_view()),
    path("alerts/", AlertListView.as_view(), name="alert-list"),
    path("alerts/<uuid:pk>/acknowledge/", AlertAcknowledgeView.as_view(), name="alert-ack"),
]
