# Sources

## 1. SAP — Fuel & Procurement

**Real-world format researched:** SAP ALV grid export from transaction MB51 (Material Documents List), movement type 261 (goods issue / consumption).

**What I learned:**
- SAP exports are tab-separated by default from the ALV grid "Spreadsheet" export, but can be pipe or semicolon separated depending on locale settings
- Column headers appear in German (`Buchungsdatum`, `Menge`, `Bewegungsart`) even on English-language systems when the ALV layout was configured by a German user — this is a known SAP quirk
- Dates are always `DD.MM.YYYY` regardless of system locale
- Plant codes (`Werk`) are internal SAP keys (e.g., `1000`, `DE01`) with no inherent meaning — they require a lookup against the plant master data (`T001W` table)
- Units of measure use SAP internal codes: `L` (litre), `KG` (kilogram), `M3` (cubic metre), `GAL` (gallon — but which gallon? SAP uses US gallons)
- Movement type 261 is goods issue to production order. For fuel consumed by vehicles/generators, some companies use 201 (goods issue to cost center). The correct movement type depends on how the client has configured their cost accounting
- Large SAP exports embed subtotal rows and a grand total row that must be skipped — they have `*` in the quantity field or repeat the header text

**Sample data rationale:**
- 20 records covering Q1-Q2 2024
- Four plant codes (DE01, UK01, US01, SG01) representing a multinational client
- Mix of units: L (most), KG (HFO — heavy fuel oil is often measured by weight), GAL (US plant)
- Fuel types: diesel (most common), petrol, HFO, LPG, natural gas
- German column headers to reflect realistic export format
- One US gallon record to exercise unit conversion
- One KG record (HFO) to exercise mass-to-volume conversion

**What would break in a real deployment:**
- Plant codes: our lookup table has 8 entries. A real enterprise client might have 200 plants. Need to ingest the `T001W` plant master table first
- Material codes: we detect fuel type from material description. Real SAP material codes (`DIESEL-001`) are client-specific. Need a client-supplied mapping table
- Movement type 201 records (issue to cost center) would be skipped by our filter — some clients use only 201, not 261
- SAP can export with a grand total row (`*` prefix) that our parser skips, but only if the `Quantity` column contains `*`. Some configs put a description instead

---

## 2. Utility — Electricity

**Real-world format researched:** Portal CSV export from UK energy broker/utility portals (EDF Business, British Gas Business, npower portal) and US utilities (PG&E, ConEd via their online account portals).

**What I learned:**
- UK half-hourly metered sites (HH-MOP, for sites >100kW demand) export 48 interval readings per day — very different data shape from monthly billing summaries. I chose monthly billing summaries because that's what most facilities managers work with
- Billing periods are aligned to meter reading dates, not calendar months. A meter read on the 4th and the 3rd of the following month gives a 30-day period that straddles a month boundary
- Large facilities often have multiple meters (different floors, different distribution boards) — one site can have 10+ meter IDs
- UK large business tariffs (HH-MOP, NHH) include separate line items for distribution charges, climate change levy (CCL), and supply charges — the CSV may have 5-6 rows per billing period, not one. I aggregate to one row per meter per period
- The Green Button standard (ESPI XML) is US-only and inconsistently implemented even there
- kWh is standard but some large-facility exports use MWh; industrial sites occasionally use GJ

**Sample data rationale:**
- 20 records covering Jan–Apr 2024 for 5 meters across 4 countries (UK, Germany, US, Singapore)
- Different tariff codes per country (HH-MOP for UK large business, TOU-GS-3 for US commercial)
- Billing periods that don't start on the 1st of the month (UK meter: 4th to 3rd)
- Different currencies (GBP, EUR, USD, SGD) — stored but not converted
- Country field present → different emission factors applied per region
- Volume varies: UK office (12k kWh/month) vs. US distribution center (200k kWh/month)

**What would break in a real deployment:**
- Half-hourly data from UK HH-MOP meters would produce 1,440 records per meter per month — our model handles it but the review UX would need bulk-approval workflows
- Multi-row billing (supply + distribution + CCL as separate rows) needs aggregation before parsing — we assume one row = one complete billing period
- PDF bills from smaller suppliers who don't offer CSV export would require an entirely different ingestion path

---

## 3. Corporate Travel — Flights, Hotels, Ground Transport

**Real-world format researched:** SAP Concur expense report CSV export (Reports > Export > Standard CSV). Also reviewed Navan (formerly TripActions) expense data export.

**What I learned:**
- Concur's standard CSV export has ~40 columns; I mapped the ~15 relevant to emissions
- Distance is not always present — employees filling in expense reports often don't enter it. Airport codes (departure/arrival) are more reliable
- Class of service column contains free-text entries: "Economy", "Coach", "Y Class", "Business", "J", "Premium Economy" — all need normalisation
- Hotel records in Concur have no distance — only vendor name, city, and number of nights
- Ground transport expense types are inconsistent: "Ground Transportation", "Car Rental", "TAXI", "Rideshare" all mean different emission factors
- Distances for ground transport are sometimes in miles (US employees), sometimes km (European employees)
- Multi-leg trips appear as separate rows in the same report ID
- Concur doesn't always split flights by leg — a London→Singapore→Sydney trip might be one row with total distance, or three rows

**Sample data rationale:**
- 26 records across 10 employees, Q1-Q2 2024
- Mix of short-haul (LHR→CDG) and long-haul (LHR→JFK, LHR→SIN, LHR→NRT) flights
- No distance column on flight records — forces airport code → haversine distance path
- Ground transport with distance in miles (US-based employee, RPT-2024-010) to exercise unit conversion
- Hotels with different night counts
- Business class on one long-haul (Marcus Obi, LHR→SIN) to exercise higher emission factor
- Route LHR→GRU (London→São Paulo) to test southern hemisphere airport coordinates

**What would break in a real deployment:**
- Multi-leg flights recorded as one row: LHR→SIN→SYD distance would be wrong (we'd estimate LHR→SYD direct)
- Airport codes outside our 30-airport lookup produce UNKNOWN_AIRPORT flag — a real deployment needs a full IATA database (~10,000 airports)
- Ground transport records without distance field are rejected — some Concur configs don't export distance at all
- Currency conversion: amounts are in local currency (JPY, AED, HKD) but we don't convert — this is fine for CO₂e but makes the cost analysis meaningless
