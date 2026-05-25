"""
Utility electricity parser.

Format chosen: Portal CSV export.

Why portal CSV over PDF or Green Button XML:
- PDF requires OCR and layout parsing — brittle and not worth it for a prototype.
- Green Button (ESPI XML) is real but only US utilities support it; UK/EU don't.
- Portal CSV is what facilities teams actually download — every major utility
  (National Grid, EDF, British Gas, PG&E, ConEd) offers this in some form.

Key quirks handled:
- Billing periods don't align with calendar months (a "January" bill may run
  Dec 18 – Jan 20).
- Multiple meters per facility (different floors, buildings, sub-meters).
- Units vary: kWh is standard but MWh and GJ appear in large-facility exports.
- Tariff codes (TOU-GS-3, E20, etc.) are preserved but not interpreted.
- Grid region affects emission factor; inferred from meter address country code.
"""

import io
import pandas as pd
from datetime import date
from dateutil import parser as dateutil_parser
from decimal import Decimal

from ingestion.normalizer import (
    normalize_energy, calc_electricity_co2e, DEFAULT_ELECTRICITY_REGION
)

UTILITY_COLUMN_MAP = {
    # Standard portal CSV headers (vary by utility, mapped to internal names)
    'Meter ID':              'meter_id',
    'Meter Number':          'meter_id',
    'Account Number':        'meter_id',
    'Service Address':       'address',
    'Site Address':          'address',
    'Facility':              'address',
    'Billing Period Start':  'period_start',
    'Period Start':          'period_start',
    'Start Date':            'period_start',
    'Billing Period End':    'period_end',
    'Period End':            'period_end',
    'End Date':              'period_end',
    'kWh Consumed':          'quantity',
    'Energy Consumed':       'quantity',
    'Usage':                 'quantity',
    'Consumption':           'quantity',
    'Net Usage':             'quantity',
    'Unit':                  'unit',
    'Units':                 'unit',
    'UOM':                   'unit',
    'Peak Demand kW':        'peak_demand_kw',
    'Demand (kW)':           'peak_demand_kw',
    'Tariff':                'tariff',
    'Rate Code':             'tariff',
    'Tariff Code':           'tariff',
    'Amount USD':            'amount',
    'Amount GBP':            'amount',
    'Total Amount':          'amount',
    'Bill Amount':           'amount',
    'Currency':              'currency',
    'Country':               'country',
    'Region':                'region',
}

# Country → grid region key for emission factor lookup
COUNTRY_TO_REGION = {
    'GB': 'UK', 'UK': 'UK',
    'US': 'US', 'USA': 'US',
    'DE': 'DE', 'Germany': 'DE',
    'SG': 'SG', 'Singapore': 'SG',
    'EU': 'EU',
}


def _parse_date(val):
    if not val or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return dateutil_parser.parse(str(val).strip()).date()
    except Exception:
        return None


def _infer_region(address, country):
    """Infer grid region from country field or address string."""
    c = str(country or '').strip().upper()
    if c in COUNTRY_TO_REGION:
        return COUNTRY_TO_REGION[c]
    addr_upper = str(address or '').upper()
    for key in ('UK', 'UNITED KINGDOM', 'ENGLAND', 'BRITAIN', 'GB'):
        if key in addr_upper:
            return 'UK'
    for key in ('US', 'USA', 'UNITED STATES'):
        if key in addr_upper:
            return 'US'
    if 'GERMANY' in addr_upper or 'DEUTSCHLAND' in addr_upper:
        return 'DE'
    if 'SINGAPORE' in addr_upper:
        return 'SG'
    return DEFAULT_ELECTRICITY_REGION


def parse_utility_file(file_obj):
    """
    Parse a utility portal CSV export.
    Returns (records, errors).
    """
    content = file_obj.read()
    if isinstance(content, bytes):
        for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
            try:
                text = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = content.decode('latin-1', errors='replace')
    else:
        text = content

    df = pd.read_csv(io.StringIO(text), dtype=str)

    rename = {}
    for col in df.columns:
        stripped = col.strip()
        if stripped in UTILITY_COLUMN_MAP:
            rename[col] = UTILITY_COLUMN_MAP[stripped]
    df = df.rename(columns=rename)
    df.columns = [c.strip() for c in df.columns]

    records = []
    errors = []

    for idx, row in df.iterrows():
        row_num = idx + 2
        raw = {k: (None if (isinstance(v, float) and pd.isna(v)) else str(v).strip() if v is not None else None)
               for k, v in row.items()}

        qty_str = raw.get('quantity', '')
        if not qty_str:
            errors.append({'row': row_num, 'error': 'Missing quantity', 'raw': raw})
            continue

        try:
            quantity = float(qty_str.replace(',', ''))
        except ValueError:
            errors.append({'row': row_num, 'error': f'Cannot parse quantity: {qty_str!r}', 'raw': raw})
            continue

        if quantity <= 0:
            errors.append({'row': row_num, 'error': 'Zero or negative consumption', 'raw': raw})
            continue

        unit = raw.get('unit') or 'kWh'

        period_start = _parse_date(raw.get('period_start'))
        period_end = _parse_date(raw.get('period_end'))

        flags = []

        if not period_start and not period_end:
            flags.append('MISSING_DATE')
            activity_date = date.today()
        else:
            # Use period_end as activity_date (the date when the bill is issued)
            activity_date = period_end or period_start

        if period_start and period_end and period_start >= period_end:
            flags.append('INVALID_DATE_RANGE')

        meter_id = raw.get('meter_id') or 'UNKNOWN'
        address = raw.get('address') or ''
        country = raw.get('country') or raw.get('region') or ''
        region = _infer_region(address, country)
        tariff = raw.get('tariff') or ''

        # Normalize to kWh
        norm_qty, norm_unit, unit_flags = normalize_energy(quantity, unit)
        flags.extend(unit_flags)

        co2e, factor, factor_source = calc_electricity_co2e(norm_qty, region)

        # Flag unusually high or low readings
        if norm_qty > 5_000_000:   # > 5 GWh per billing period
            flags.append('HIGH_QUANTITY')
        elif norm_qty < 10:
            flags.append('LOW_QUANTITY')

        location_str = f"{meter_id} — {address}".strip(' —') if address else meter_id

        records.append({
            'row_number': row_num,
            'raw_data': raw,
            'flags': flags,
            'scope': 2,
            'category': 'electricity',
            'sub_category': region,
            'description': f"Electricity — Meter {meter_id}" + (f" ({tariff})" if tariff else ''),
            'activity_date': activity_date,
            'period_start': period_start,
            'period_end': period_end,
            'location': location_str,
            'raw_quantity': quantity,
            'raw_unit': unit,
            'normalized_quantity': float(norm_qty),
            'normalized_unit': norm_unit,
            'emission_factor': float(factor),
            'emission_factor_source': factor_source,
            'co2e_kg': float(co2e),
        })

    return records, errors
