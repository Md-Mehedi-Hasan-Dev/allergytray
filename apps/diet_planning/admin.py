from django.contrib import admin

from apps.diet_planning.models import DietPlan, DietPlanApproval, DietPlanMeal, DietPlanRevision, DietPlanVersion

admin.site.register(DietPlan)
admin.site.register(DietPlanVersion)
admin.site.register(DietPlanMeal)
admin.site.register(DietPlanApproval)
admin.site.register(DietPlanRevision)
