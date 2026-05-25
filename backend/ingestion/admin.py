from django.contrib import admin
from .models import Tenant, DataBatch, NormalizedRecord, AuditLog


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'created_at']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(DataBatch)
class DataBatchAdmin(admin.ModelAdmin):
    list_display = ['id', 'tenant', 'source_type', 'status', 'row_count', 'success_count', 'error_count', 'uploaded_at']
    list_filter = ['source_type', 'status', 'tenant']
    readonly_fields = ['uploaded_at']


@admin.register(NormalizedRecord)
class NormalizedRecordAdmin(admin.ModelAdmin):
    list_display = ['id', 'tenant', 'source_type', 'scope', 'category', 'activity_date', 'co2e_kg', 'status']
    list_filter = ['source_type', 'scope', 'status', 'tenant']
    readonly_fields = ['created_at', 'updated_at', 'raw_data']
    search_fields = ['description', 'category', 'location']


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['id', 'record', 'action', 'actor', 'timestamp']
    list_filter = ['action']
    readonly_fields = ['timestamp', 'before_state', 'after_state']
