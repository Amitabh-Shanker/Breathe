from django.db import models
from django.utils import timezone


class Tenant(models.Model):
    """
    A client company whose data we're ingesting.
    Every record is scoped to a tenant — isolation is enforced at the queryset level.
    """
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class DataBatch(models.Model):
    """
    One ingestion event: a single file upload from a single source.

    Tracks provenance — who uploaded what, when, and what happened to it.
    A batch can partially succeed (some rows parse, some fail).
    """
    SOURCE_SAP = 'SAP'
    SOURCE_UTILITY = 'UTILITY'
    SOURCE_TRAVEL = 'TRAVEL'
    SOURCE_CHOICES = [
        (SOURCE_SAP, 'SAP Fuel & Procurement'),
        (SOURCE_UTILITY, 'Utility Electricity'),
        (SOURCE_TRAVEL, 'Corporate Travel'),
    ]

    STATUS_PROCESSING = 'processing'
    STATUS_PARTIAL = 'partial'
    STATUS_COMPLETE = 'complete'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_PARTIAL, 'Partial — some rows failed'),
        (STATUS_COMPLETE, 'Complete'),
        (STATUS_FAILED, 'Failed'),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='batches')
    source_type = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.CharField(max_length=200, default='analyst')
    raw_file_name = models.CharField(max_length=500)
    raw_file = models.FileField(upload_to='uploads/%Y/%m/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PROCESSING)
    row_count = models.IntegerField(default=0)
    success_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    parse_errors = models.JSONField(default=list)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.source_type} batch #{self.pk} ({self.uploaded_at.date()})"


class NormalizedRecord(models.Model):
    """
    One normalized activity record — the canonical unit of review.

    Design decisions:
    - raw_data preserves the original parsed row exactly as it came in (immutable).
    - Both raw and normalized quantities are stored so analysts can see what was converted.
    - emission_factor and emission_factor_source are stored per-record, not looked up at
      report time, so old records don't silently change if factors are updated.
    - flags is a list of string codes set during parsing. Flagged rows go to the analyst
      rather than being rejected outright — false positives are common.
    - scope is an integer (1, 2, 3) matching GHG Protocol categorization.
    - period_start / period_end capture the billing period for utility data, which doesn't
      align with calendar months. activity_date is the canonical single date for sorting.
    """
    SCOPE_CHOICES = [(1, 'Scope 1'), (2, 'Scope 2'), (3, 'Scope 3')]

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_FLAGGED = 'flagged'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending Review'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_FLAGGED, 'Flagged for Review'),
    ]

    # Provenance — answers "where did this row come from?"
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='records')
    batch = models.ForeignKey(DataBatch, on_delete=models.CASCADE, related_name='records')
    source_type = models.CharField(max_length=20)
    source_row_number = models.IntegerField(null=True, blank=True)
    raw_data = models.JSONField()

    # GHG classification
    scope = models.IntegerField(choices=SCOPE_CHOICES)
    category = models.CharField(max_length=100)       # e.g. 'diesel', 'electricity', 'flight'
    sub_category = models.CharField(max_length=100, blank=True)  # e.g. 'economy', 'business', 'hotel'
    description = models.TextField()

    # Temporal
    activity_date = models.DateField()
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=300, blank=True)

    # Quantity as parsed from source (preserved verbatim)
    raw_quantity = models.DecimalField(max_digits=15, decimal_places=4)
    raw_unit = models.CharField(max_length=50)

    # Quantity converted to the standard unit for this category
    # Fuel → litres; Electricity → kWh; Distance → km
    normalized_quantity = models.DecimalField(max_digits=15, decimal_places=4)
    normalized_unit = models.CharField(max_length=50)

    # Emissions calculation
    # Factor stored at ingestion time — if BEIS updates factors next year,
    # approved historical records stay stable.
    emission_factor = models.DecimalField(max_digits=15, decimal_places=6)
    emission_factor_source = models.CharField(max_length=300, blank=True)
    co2e_kg = models.DecimalField(max_digits=15, decimal_places=4)

    # Review workflow
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    flags = models.JSONField(default=list)
    approved_by = models.CharField(max_length=200, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    # Edit tracking — analysts can correct values before approving
    is_edited = models.BooleanField(default=False)
    edit_notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-activity_date', '-created_at']
        indexes = [
            models.Index(fields=['tenant', 'status']),
            models.Index(fields=['tenant', 'scope']),
            models.Index(fields=['batch']),
        ]

    def __str__(self):
        return f"{self.source_type}/{self.category} — {self.activity_date} — {self.co2e_kg} kg CO2e"


class AuditLog(models.Model):
    """
    Append-only record of every state change on a NormalizedRecord.

    Never deleted. before_state and after_state capture the full record dict
    at the time of action so the log is self-contained even if the record
    is later edited again.
    """
    record = models.ForeignKey(NormalizedRecord, on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=100)  # 'approved', 'rejected', 'flagged', 'edited', 'ingested'
    actor = models.CharField(max_length=200)
    timestamp = models.DateTimeField(default=timezone.now)
    before_state = models.JSONField(null=True, blank=True)
    after_state = models.JSONField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.action} on record #{self.record_id} by {self.actor} at {self.timestamp}"
