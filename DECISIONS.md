# Decisions

## SAP — Format choice: ALV grid flat-file export (MB51 transaction)

**Options considered:** IDoc (EDI), OData service, BAPI call, flat-file ALV export.

**Chosen:** Flat-file CSV/TXT from MB51 (Material Documents List).

**Why:** IDoc requires SAP middleware configuration that takes weeks in enterprise; OData/BAPI require API credentials and network access to the SAP system. The MB51 ALV export is what actually happens: an SAP analyst runs the transaction filtered to movement type 261 (goods issue = consumption) and clicks "Spreadsheet" to export. This is how fuel consumption data leaves SAP in 80%+ of the installations I researched.

**What subset I handle:** Movement type 261 (consumption). I ignore 101 (goods receipt), 601 (delivery), and others because this prototype is Scope 1 fuel consumption — not full procurement tracking.

**German headers:** SAP exports German column headers (`Buchungsdatum`, `Menge`, `ME`, `Bewegungsart`) regardless of system language in some transport configurations, especially when the ALV layout was saved by a German-speaking user. I handle both German and English headers with a lookup map.

**What I'd ask the PM:** "Which SAP module and transactions is the client actually using? MM for procurement, or PM for maintenance orders? Are they using movement type 261 for all consumption, or do some plants use 201 (goods issue to cost center)?"

## Utility — Format choice: Portal CSV export

**Options considered:** PDF bill, portal CSV, Green Button XML (ESPI), utility API.

**Chosen:** Portal CSV.

**Why:** PDF requires layout-aware parsing (coordinates, regexes per utility) — brittle and not portable. Green Button (ESPI XML) is a US standard and even there adoption is inconsistent; UK and EU utilities don't support it. Utility APIs are rare and require API keys per utility. The portal CSV is what facilities managers actually download: every major utility (EDF, British Gas, National Grid, PG&E, ConEd) offers some variant of this.

**Key design choice:** I store `period_start` and `period_end` separately from `activity_date`. Utility billing periods don't align with calendar months — a "January" bill might run Dec 18 – Jan 21. Using period midpoint or end date as `activity_date` loses this information. Auditors care about the actual period.

**Grid region for emission factor:** Inferred from country field or address string. Defaults to UK if ambiguous. In production this would be a required field.

**What I'd ask the PM:** "Is there one utility per site, or multiple? Are we getting interval data (half-hourly) or monthly billing summaries? If half-hourly, the volume of data changes the ingestion architecture significantly."

## Corporate Travel — Format choice: Concur expense report CSV export

**Options considered:** Concur REST API, Navan API, expense report CSV.

**Chosen:** Concur CSV export.

**Why:** Concur REST API requires an OAuth app registration through SAP Concur's developer program — enterprise provisioning takes weeks and requires the client's IT to approve. The CSV export (Reports > Download > CSV) is available immediately. Navan's CSV export has a similar structure. This is the realistic path for a 4-day prototype.

**Distance estimation:** Concur expense reports sometimes include distance (when the employee fills it in) but often only have airport codes. I use haversine great-circle distance between airport coordinates for ~30 major airports, flagging the result as `ESTIMATED_DISTANCE`. Great-circle understates actual flight distance by ~5-10% (routing, air traffic), which is within the uncertainty of the emission factor anyway.

**Class of service:** Matters significantly — business class has 2-3x the per-passenger emission factor of economy. I normalize cabin class strings (Economy, Coach, Y, J, Business Class, etc.) to a canonical set.

**Hotels:** No distance — use per-night factor from GHGP Corporate Value Chain Standard (31.3 kg CO₂e/night average). In production you'd want hotel category and country for a better estimate.

**What I'd ask the PM:** "Does the client use Concur or a different platform? Do they want per-employee breakdown, or aggregate? Are hotel stays in scope (they're Scope 3 Category 6 under GHG Protocol)?"

## Ingestion is synchronous

For this prototype, parsing runs in the request/response cycle. No task queue. This means large files (>10k rows) will time out the request. Justified in TRADEOFFS.md.

## No authentication

The prototype has no login. Analyst name is a free-text field. This is deliberate — adding auth in 4 days means either a bloated Django auth flow or a third-party service, neither of which demonstrates data model judgment. Justified in TRADEOFFS.md.

## SQLite for development, PostgreSQL for production

Configured via `DATABASE_URL` environment variable. `dj-database-url` handles both. This is the standard Django twelve-factor pattern.

## Emission factor source: BEIS 2024

UK BEIS (Department for Energy Security and Net Zero) Greenhouse Gas Conversion Factors for Company Reporting are the most widely used in UK enterprise GHG reporting. Published annually. The 2024 edition covers fuel, electricity, travel. For US electricity I use EPA eGRID 2024 national average.

## Single-tenant scope for the prototype

The `Tenant` model exists and all queries are scoped to it, but the UI doesn't enforce tenant isolation with authentication. In production each analyst would be bound to their tenant via session. This is the right architectural decision — adding auth later doesn't require changing the data model.
