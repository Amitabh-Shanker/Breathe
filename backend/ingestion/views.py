from django.utils import timezone
from django.db.models import Sum, Count, Q
from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser

from .models import Tenant, DataBatch, NormalizedRecord, AuditLog
from .serializers import (
    TenantSerializer, DataBatchSerializer,
    NormalizedRecordSerializer, NormalizedRecordListSerializer,
    BatchUploadSerializer, RecordActionSerializer, BulkActionSerializer,
)
from .parsers.sap_parser import parse_sap_file
from .parsers.utility_parser import parse_utility_file
from .parsers.travel_parser import parse_travel_file


PARSERS = {
    DataBatch.SOURCE_SAP:     parse_sap_file,
    DataBatch.SOURCE_UTILITY: parse_utility_file,
    DataBatch.SOURCE_TRAVEL:  parse_travel_file,
}


class TenantViewSet(viewsets.ModelViewSet):
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer


class DataBatchViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DataBatchSerializer

    def get_queryset(self):
        qs = DataBatch.objects.select_related('tenant')
        tenant_id = self.request.query_params.get('tenant_id')
        if tenant_id:
            qs = qs.filter(tenant_id=tenant_id)
        source_type = self.request.query_params.get('source_type')
        if source_type:
            qs = qs.filter(source_type=source_type)
        return qs

    @action(detail=False, methods=['post'], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        serializer = BatchUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            tenant = Tenant.objects.get(pk=data['tenant_id'])
        except Tenant.DoesNotExist:
            return Response({'error': 'Tenant not found'}, status=status.HTTP_404_NOT_FOUND)

        file_obj = data['file']
        source_type = data['source_type']
        uploaded_by = data['uploaded_by']

        batch = DataBatch.objects.create(
            tenant=tenant,
            source_type=source_type,
            uploaded_by=uploaded_by,
            raw_file_name=file_obj.name,
            raw_file=file_obj,
            status=DataBatch.STATUS_PROCESSING,
        )

        try:
            batch.raw_file.seek(0)
            parser_fn = PARSERS[source_type]
            parsed_records, parse_errors = parser_fn(batch.raw_file)
        except Exception as exc:
            batch.status = DataBatch.STATUS_FAILED
            batch.parse_errors = [{'error': str(exc)}]
            batch.save()
            return Response({'error': f'Parse failed: {exc}'}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        created = []
        for rec in parsed_records:
            flags = rec.get('flags', [])
            review_status = NormalizedRecord.STATUS_FLAGGED if flags else NormalizedRecord.STATUS_PENDING

            obj = NormalizedRecord.objects.create(
                tenant=tenant,
                batch=batch,
                source_type=source_type,
                source_row_number=rec.get('row_number'),
                raw_data=rec['raw_data'],
                scope=rec['scope'],
                category=rec['category'],
                sub_category=rec.get('sub_category', ''),
                description=rec['description'],
                activity_date=rec['activity_date'],
                period_start=rec.get('period_start'),
                period_end=rec.get('period_end'),
                location=rec.get('location', ''),
                raw_quantity=rec['raw_quantity'],
                raw_unit=rec['raw_unit'],
                normalized_quantity=rec['normalized_quantity'],
                normalized_unit=rec['normalized_unit'],
                emission_factor=rec['emission_factor'],
                emission_factor_source=rec.get('emission_factor_source', ''),
                co2e_kg=rec['co2e_kg'],
                status=review_status,
                flags=flags,
            )
            AuditLog.objects.create(
                record=obj,
                action='ingested',
                actor=uploaded_by,
                after_state={'status': review_status, 'flags': flags},
            )
            created.append(obj.id)

        batch.row_count = len(parsed_records) + len(parse_errors)
        batch.success_count = len(parsed_records)
        batch.error_count = len(parse_errors)
        batch.parse_errors = parse_errors
        batch.status = (
            DataBatch.STATUS_COMPLETE if not parse_errors
            else DataBatch.STATUS_PARTIAL if parsed_records
            else DataBatch.STATUS_FAILED
        )
        batch.save()

        return Response({
            'batch_id': batch.id,
            'status': batch.status,
            'success_count': batch.success_count,
            'error_count': batch.error_count,
            'record_ids': created,
            'parse_errors': parse_errors[:10],  # only first 10 in response
        }, status=status.HTTP_201_CREATED)


class NormalizedRecordViewSet(viewsets.ModelViewSet):
    def get_serializer_class(self):
        if self.action == 'list':
            return NormalizedRecordListSerializer
        return NormalizedRecordSerializer

    def get_queryset(self):
        qs = NormalizedRecord.objects.select_related('tenant', 'batch').prefetch_related('audit_logs')
        params = self.request.query_params

        tenant_id = params.get('tenant_id')
        if tenant_id:
            qs = qs.filter(tenant_id=tenant_id)

        batch_id = params.get('batch_id')
        if batch_id:
            qs = qs.filter(batch_id=batch_id)

        source_type = params.get('source_type')
        if source_type:
            qs = qs.filter(source_type=source_type)

        record_status = params.get('status')
        if record_status:
            qs = qs.filter(status=record_status)

        scope = params.get('scope')
        if scope:
            qs = qs.filter(scope=scope)

        has_flags = params.get('has_flags')
        if has_flags == 'true':
            qs = qs.exclude(flags=[])

        return qs

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        record = self.get_object()
        serializer = RecordActionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        action_name = data['action']
        actor = data['actor']
        notes = data['notes']

        before = {'status': record.status}

        if action_name == 'approve':
            record.status = NormalizedRecord.STATUS_APPROVED
            record.approved_by = actor
            record.approved_at = timezone.now()
        elif action_name == 'reject':
            record.status = NormalizedRecord.STATUS_REJECTED
        elif action_name == 'flag':
            record.status = NormalizedRecord.STATUS_FLAGGED
        record.save()

        AuditLog.objects.create(
            record=record,
            action=action_name + 'd',
            actor=actor,
            before_state=before,
            after_state={'status': record.status},
            notes=notes,
        )

        return Response(NormalizedRecordSerializer(record).data)

    @action(detail=False, methods=['post'])
    def bulk_review(self, request):
        serializer = BulkActionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        record_ids = data['record_ids']
        action_name = data['action']
        actor = data['actor']
        notes = data['notes']

        records = NormalizedRecord.objects.filter(id__in=record_ids)
        updated = 0
        for record in records:
            before = {'status': record.status}
            if action_name == 'approve':
                record.status = NormalizedRecord.STATUS_APPROVED
                record.approved_by = actor
                record.approved_at = timezone.now()
            elif action_name == 'reject':
                record.status = NormalizedRecord.STATUS_REJECTED
            record.save()
            AuditLog.objects.create(
                record=record,
                action=action_name + 'd',
                actor=actor,
                before_state=before,
                after_state={'status': record.status},
                notes=notes,
            )
            updated += 1

        return Response({'updated': updated})


@api_view(['GET'])
def dashboard_stats(request):
    """Summary statistics for the analyst dashboard."""
    tenant_id = request.query_params.get('tenant_id')
    qs = NormalizedRecord.objects.all()
    if tenant_id:
        qs = qs.filter(tenant_id=tenant_id)

    totals = qs.aggregate(
        total_co2e=Sum('co2e_kg'),
        total_records=Count('id'),
    )

    by_scope = (
        qs.values('scope')
        .annotate(co2e=Sum('co2e_kg'), count=Count('id'))
        .order_by('scope')
    )

    by_status = (
        qs.values('status')
        .annotate(count=Count('id'))
        .order_by('status')
    )

    by_source = (
        qs.values('source_type')
        .annotate(co2e=Sum('co2e_kg'), count=Count('id'))
        .order_by('source_type')
    )

    flagged_count = qs.filter(status=NormalizedRecord.STATUS_FLAGGED).count()
    pending_count = qs.filter(status=NormalizedRecord.STATUS_PENDING).count()

    recent_batches = DataBatch.objects.order_by('-uploaded_at')[:5]
    if tenant_id:
        recent_batches = recent_batches.filter(tenant_id=tenant_id)

    return Response({
        'total_co2e_kg': totals['total_co2e'] or 0,
        'total_records': totals['total_records'],
        'pending_count': pending_count,
        'flagged_count': flagged_count,
        'by_scope': list(by_scope),
        'by_status': list(by_status),
        'by_source': list(by_source),
        'recent_batches': DataBatchSerializer(recent_batches, many=True).data,
    })
