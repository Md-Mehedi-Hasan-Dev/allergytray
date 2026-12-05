from django.contrib import admin

from apps.audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "entity_type", "entity_id", "actor", "success")
    list_filter = ("action", "entity_type", "success")
    search_fields = ("entity_id", "request_path")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
