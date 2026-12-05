from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView, TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.patients.urls")),
    path("api/v1/", include("apps.allergies.urls")),
    path("api/v1/", include("apps.ingredients.urls")),
    path("api/v1/", include("apps.meals.urls")),
    path("api/v1/", include("apps.verification.urls")),
    path("api/v1/", include("apps.nutrition.urls")),
    path("api/v1/", include("apps.diet_planning.urls")),
    path("api/v1/", include("apps.recommendations.urls")),
    path("api/v1/", include("apps.tracking.urls")),
    path("api/v1/", include("apps.therapeutic_diets.urls")),
    path("api/v1/", include("apps.clinical_rules.urls")),
    path("api/v1/", include("apps.meal_operations.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.common.urls")),
    path("health/", include("apps.accounts.health_urls")),
    # Web pages: one shell page; the browser only displays and submits, the server decides.
    path("", RedirectView.as_view(url="/home/", permanent=False)),
    path("login/", TemplateView.as_view(template_name="login.html"), name="login"),
    re_path(r"^(home|patients|check|meals|plans|approvals|kitchen|ward|alerts|knowledge|rules|reports|users)(/.*)?$", TemplateView.as_view(template_name="app.html")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
