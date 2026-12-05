from django.urls import path

from apps.recommendations.views import AlternativeRecommendationView

urlpatterns = [
    path("recommendations/alternatives/", AlternativeRecommendationView.as_view()),
]
