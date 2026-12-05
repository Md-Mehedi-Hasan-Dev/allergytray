from django.urls import path

from apps.diet_planning import views as v

urlpatterns = [
    path("diet-plans/", v.DietPlanListCreateView.as_view()),
    path("diet-plans/<uuid:pk>/", v.DietPlanDetailView.as_view()),
    path("diet-plans/<uuid:pk>/generate/", v.DietPlanGenerateView.as_view()),
    path("diet-plans/<uuid:pk>/meals/<uuid:row_id>/replace/", v.DietPlanReplaceMealView.as_view()),
    path("diet-plans/<uuid:pk>/reverify/", v.DietPlanReverifyView.as_view()),
    path("diet-plans/<uuid:pk>/submit/", v.DietPlanSubmitView.as_view()),
    path("diet-plans/<uuid:pk>/approve/", v.DietPlanApproveView.as_view()),
    path("diet-plans/<uuid:pk>/reject/", v.DietPlanRejectView.as_view()),
    path("diet-plans/<uuid:pk>/resume/", v.DietPlanResumeView.as_view()),
    path("diet-plans/<uuid:pk>/suspend/", v.DietPlanSuspendView.as_view()),
]
