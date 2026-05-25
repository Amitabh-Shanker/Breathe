from rest_framework import serializers
from .models import Tenant, DataBatch, NormalizedRecord, AuditLog


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ['id', 'name', 'slug', 'created_at']


class DataBatchSerializer(serializers.ModelSerializer):
    source_type_display = serializers.CharField(source='get_source_type_display', read_only=True)

    class Meta:
        model = DataBatch
        fields = [
            'id', 'tenant', 'source_type', 'source_type_display',
            'uploaded_at', 'uploaded_by', 'raw_file_name',
            'status', 'row_count', 'success_count', 'error_count',
            'parse_errors', 'notes',
        ]
        read_only_fields = [
            'uploaded_at', 'status', 'row_count', 'success_count',
            'error_count', 'parse_errors',
        ]


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id', 'action', 'actor', 'timestamp', 'before_state', 'after_state', 'notes']


class NormalizedRecordSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    scope_display = serializers.CharField(source='get_scope_display', read_only=True)
    audit_logs = AuditLogSerializer(many=True, read_only=True)
    batch_source_type = serializers.CharField(source='batch.source_type', read_only=True)

    class Meta:
        model = NormalizedRecord
        fields = [
            'id', 'tenant', 'batch', 'batch_source_type',
            'source_type', 'source_row_number', 'raw_data',
            'scope', 'scope_display', 'category', 'sub_category', 'description',
            'activity_date', 'period_start', 'period_end', 'location',
            'raw_quantity', 'raw_unit',
            'normalized_quantity', 'normalized_unit',
            'emission_factor', 'emission_factor_source', 'co2e_kg',
            'status', 'status_display', 'flags',
            'approved_by', 'approved_at',
            'is_edited', 'edit_notes',
            'created_at', 'updated_at',
            'audit_logs',
        ]
        read_only_fields = [
            'tenant', 'batch', 'source_type', 'source_row_number', 'raw_data',
            'scope', 'category', 'sub_category',
            'raw_quantity', 'raw_unit',
            'normalized_quantity', 'normalized_unit',
            'emission_factor', 'emission_factor_source',
            'approved_by', 'approved_at',
            'created_at', 'updated_at',
            'audit_logs',
        ]


class NormalizedRecordListSerializer(serializers.ModelSerializer):
    """Lighter serializer for list views — omits raw_data and audit_logs."""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    scope_display = serializers.CharField(source='get_scope_display', read_only=True)

    class Meta:
        model = NormalizedRecord
        fields = [
            'id', 'source_type', 'batch',
            'scope', 'scope_display', 'category', 'sub_category', 'description',
            'activity_date', 'period_start', 'period_end', 'location',
            'raw_quantity', 'raw_unit',
            'normalized_quantity', 'normalized_unit',
            'co2e_kg',
            'status', 'status_display', 'flags',
            'approved_by', 'approved_at',
            'is_edited',
        ]


class BatchUploadSerializer(serializers.Serializer):
    tenant_id = serializers.IntegerField()
    source_type = serializers.ChoiceField(choices=DataBatch.SOURCE_CHOICES)
    uploaded_by = serializers.CharField(max_length=200, default='analyst')
    file = serializers.FileField()


class RecordActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['approve', 'reject', 'flag'])
    actor = serializers.CharField(max_length=200, default='analyst')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class BulkActionSerializer(serializers.Serializer):
    record_ids = serializers.ListField(child=serializers.IntegerField(), min_length=1)
    action = serializers.ChoiceField(choices=['approve', 'reject'])
    actor = serializers.CharField(max_length=200, default='analyst')
    notes = serializers.CharField(required=False, allow_blank=True, default='')
