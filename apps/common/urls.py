from django.urls import path

from apps.common import views as v

urlpatterns = [
    path("overview/", v.OverviewView.as_view()),
    path("reports/summary/", v.ReportsView.as_view()),
    path("audit-logs/", v.AuditLogListView.as_view()),
    path("transitions/", v.TransitionListView.as_view()),
    path("meals/<uuid:pk>/decision/", v.MealDecisionView.as_view()),
    path("adverse-reactions/", v.AdverseReactionListView.as_view()),
    path("meals/<uuid:pk>/cross-contact/", v.MealCrossContactView.as_view()),
]
