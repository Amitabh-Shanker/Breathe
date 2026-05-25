# Data Model

## Entities

### Tenant
Represents a client company. Every record, batch, and audit log is scoped to a tenant. Isolation is enforced at the queryset level — no query runs without a tenant filter in production. Multi-tenancy is row-level, not schema-level, which is appropriate for a prototype with a small number of clients; schema-level isolation would require dynamic database routing.

### DataBatch
One ingestion event. A single file upload from a single source type.

**Why track batches?** Analysts need to know "where did this row come from?" — not just which system, but which specific upload. If a facilities manager re-exports a corrected utility file, the old batch and new batch both live in the database. The analyst can compare them. Batches are never deleted.

**Fields of note:**
- `raw_file`: the original file is stored (S3 in production, local filesystem in dev). This is the source of truth — if there is ever a dispute about what was ingested, you can re-parse the original.
- `parse_errors`: rows that failed to parse are stored on the batch, not silently dropped. An analyst can see that 3 of 50 rows failed and investigate.
- `status`: `processing → complete | partial | failed`. Partial means some rows parsed, some failed. The batch is not re-run automatically — the analyst decides whether to re-upload a corrected file.

### NormalizedRecord
The canonical unit of review. One record = one activity measurement that will eventually become a line in the GHG inventory.

**Design decisions:**

**Dual quantity storage.** Both `raw_quantity`/`raw_unit` (what came in) and `normalized_quantity`/`normalized_unit` (what we calculated with) are stored. This lets analysts see that 200 GAL became 757.08 L without having to reverse-engineer it. It also allows auditors to verify the conversion.

**Emission factor stored at ingestion time.** `emission_factor` and `emission_factor_source` are written when the record is created. If BEIS publishes updated factors next year, existing approved records do not change — which is correct. A 2024 diesel record should use 2024 factors. If you want to re-calculate with updated factors, you create a new batch from the same file.

**Scope as integer (1, 2, 3).** Not a string, not a tag. Scope is a GHG Protocol category with a defined meaning. An integer enforces that constraint. The mapping is:
- Scope 1: Direct combustion (SAP fuel consumption, movement type 261)
- Scope 2: Purchased electricity (utility data)
- Scope 3: Indirect (corporate travel — GHG Protocol Category 6)

**`flags` as a JSON list of string codes.** Flags are set at parse time and mean "this record has something an analyst should look at." They are not errors — a flagged record may be perfectly valid. Examples: `UNIT_CONVERTED`, `UNKNOWN_PLANT`, `ESTIMATED_DISTANCE`. Flagged records get status `flagged` instead of `pending` so they surface prominently in the review queue.

**`period_start` / `period_end` alongside `activity_date`.** Utility billing periods don't align with calendar months. A "January" electricity bill might run Dec 18 – Jan 21. Storing the full period is essential for accurate temporal analysis. `activity_date` is the canonical single date (period_end for utilities, travel date for flights) used for sorting and filtering.

**`raw_data` as JSON.** The original parsed row is stored verbatim. This makes the record self-contained and auditable — you can always see exactly what the source system sent, even if column names were ambiguous.

### AuditLog
Append-only. Never updated, never deleted.

Every state change on a NormalizedRecord writes an AuditLog entry with `before_state` and `after_state` as JSON snapshots. This answers: who approved what, when, and what the record looked like at that moment. It also records the initial ingestion (`action='ingested'`).

**Why not use Django's built-in history / django-simple-history?** Those track model field changes at the ORM level. We want a human-readable audit trail that captures intent ("approved") not just diffs. We also want to store the actor's name (not just a user FK) since this prototype has no auth.

## Database Indexes

```python
indexes = [
    Index(fields=['tenant', 'status']),   # review queue filter
    Index(fields=['tenant', 'scope']),    # scope breakdown
    Index(fields=['batch']),              # batch detail view
]
```

## Unit Normalization

| Category | Normalized unit | Accepts |
|---|---|---|
| Fuel | Litres (L) | L, GAL, USGAL, IMPGAL, BBL, M3, KG, T |
| Electricity | kWh | kWh, MWh, GJ, MMBTU, therm |
| Flight/ground distance | km | km, mi, miles, nm |
| Hotel stays | nights | (direct) |

Mass-to-volume (KG → L) uses per-fuel density constants (diesel 0.850 kg/L, petrol 0.740 kg/L, HFO 0.950 kg/L).

## Emission Factors

| Category | Factor | Source |
|---|---|---|
| Diesel | 2.6849 kg CO₂e/L | BEIS 2024 |
| Petrol | 2.3139 kg CO₂e/L | BEIS 2024 |
| Heavy Fuel Oil | 3.1789 kg CO₂e/L | BEIS 2024 |
| LPG | 1.5148 kg CO₂e/L | BEIS 2024 |
| Electricity (UK) | 0.20705 kg CO₂e/kWh | BEIS 2024 |
| Electricity (US) | 0.38600 kg CO₂e/kWh | EPA 2024 |
| Flight economy short-haul | 0.25512 kg CO₂e/pkm | BEIS 2024 |
| Flight economy long-haul | 0.19540 kg CO₂e/pkm | BEIS 2024 |
| Flight business long-haul | 0.42898 kg CO₂e/pkm | BEIS 2024 |
| Hotel night | 31.30 kg CO₂e/night | GHGP Travel Guide |
| Ground car | 0.21000 kg CO₂e/km | BEIS 2024 |

Factors are stored per-record at ingestion time (see above).
