# Tradeoffs — Three things deliberately not built

## 1. Asynchronous ingestion (no Celery / task queue)

**What I didn't build:** File parsing runs synchronously in the upload request. There's no Celery worker, no Redis, no task status polling.

**Why not:** A task queue adds two infrastructure dependencies (broker + worker) and significant complexity (task retries, failure handling, progress websockets or polling). For the prototype scale (CSV files up to a few thousand rows), synchronous parsing completes in under 2 seconds. The 4-day constraint made this the right call.

**What breaks in production:** Any file over ~5,000 rows will approach the HTTP request timeout on Render (30 seconds for free tier). A SAP export covering a full year across multiple plants could easily be 50,000+ rows. The fix is straightforward — move parsing into a Celery task and return a `202 Accepted` with a task ID, then poll for completion — but it doubles the infrastructure complexity.

## 2. Authentication and tenant isolation enforcement

**What I didn't build:** There is no login, no session, no JWT. Analyst name is a free-text field on upload. The tenant filter in the review UI is a dropdown, not enforced by the server.

**Why not:** Implementing auth properly (Django sessions + login views, or JWT with refresh tokens) would have consumed a full day and produced boilerplate that doesn't demonstrate judgment about ESG data. The data model is already multi-tenant-aware — every record has a `tenant` FK. Adding auth later is additive, not a refactor.

**What breaks in production:** Anyone with the URL can see any client's data. This is obviously unacceptable. The production fix is: bind each authenticated user to a tenant in the session, filter every queryset by `request.user.tenant`, and add `IsAuthenticated` to DRF permissions.

## 3. Emission factor management UI and versioning

**What I didn't build:** There is no UI or API for managing emission factors. Factors are hardcoded constants in `normalizer.py`. There's no mechanism for updating factors and re-calculating historical records.

**Why not:** Building a factor management system (an `EmissionFactor` model with year, region, category, value, and source; a UI for uploading new factor tables; a re-calculation job) would have been a meaningful chunk of work and distracted from the ingestion and review logic, which is the core of the assignment.

**What breaks in production:** BEIS publishes updated factors every June. When 2025 factors are released, there's no way to update them without a code deploy. More importantly, if a client disputes a CO₂e figure, there's no audit trail showing which factor version was used at what point in time. The correct design is a `EmissionFactor` table with effective dates, and the `NormalizedRecord.emission_factor` field (which already stores the factor value) would also store a FK to the factor record. The `emission_factor_source` string field is a placeholder for this.
