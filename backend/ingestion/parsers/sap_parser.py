"""
SAP flat-file parser.

Format chosen: ALV grid CSV export from transaction MB51 (Material Documents List).
This is the most common way SAP shops export fuel consumption data — an analyst
runs MB51 filtered to movement type 261 (goods issue / consumption) and exports
via the "Spreadsheet" button in the ALV toolbar.

Key quirks handled:
- German column headers (Buchungsdatum, Menge, Bewegungsart, etc.) that appear
  even when the SAP system is set to English, depending on the transport config
- Dates in DD.MM.YYYY format (SAP standard)
- Units: L, KG, GAL, M3, T — inconsistent across plants
- Plant codes (Werk) that are internal SAP keys needing a lookup table
- Movement type 261 = goods issue (consumption); we skip goods receipts (101)
"""

import io
import pandas as pd
from datetime import date
import re
from dateutil import parser as dateutil_parser

from ingestion.normalizer import (
    normalize_fuel, calc_fuel_co2e, FUEL_FACTORS
)

# German → normalized field name
SAP_COLUMN_MAP = {
    # German (common even on English-language SAP systems)
    'Belegdatum':             'document_date',
    'Buchungsdatum':          'posting_date',
    'Menge':                  'quantity',
    'ME':                     'unit',
    'Bewegungsart':           'movement_type',
    'Material':               'material_code',
    'Werk':                   'plant',
    'Lagerort':               'storage_location',
    'Text zum Material':      'material_description',
    'Wert in HW':             'amount_lc',
    'Hauswährung':            'currency',
    'Materialbelegnum.':      'document_number',
    'Pos.':                   'item',
    # English (alternative SAP config)
    'Document Date':          'document_date',
    'Posting Date':           'posting_date',
    'Quantity':               'quantity',
    'Unit of Entry':          'unit',
    'Movement Type':          'movement_type',
    'Plant':                  'plant',
    'Storage Location':       'storage_location',
    'Material Description':   'material_description',
    'Amount in LC':           'amount_lc',
    'Material Document':      'document_number',
    'Item':                   'item',
}

# Plant codes that appear in enterprise SAP systems with no obvious meaning
PLANT_LOOKUP = {
    'PLANT-DE01': 'Germany — Munich Plant',
    'PLANT-UK01': 'UK — London Facility',
    'PLANT-US01': 'US — New York Warehouse',
    'PLANT-SG01': 'Singapore — APAC Hub',
    'DE01': 'Germany — Munich Plant',
    'UK01': 'UK — London Facility',
    'US01': 'US — New York Warehouse',
    'SG01': 'Singapore — APAC Hub',
    '1000': 'Germany — Hamburg HQ',
    '1100': 'Germany — Berlin Office',
    '2000': 'UK — Manchester Plant',
    '3000': 'US — Chicago Distribution',
}

# Map material codes / description keywords → fuel type
FUEL_MATERIAL_KEYS = [
    ('DIESEL',        'diesel'),
    ('GASOIL',        'diesel'),
    ('GAS OIL',       'diesel'),
    ('PETROL',        'petrol'),
    ('GASOLINE',      'petrol'),
    ('UNLEADED',      'petrol'),
    ('HFO',           'heavy_fuel_oil'),
    ('HEAVY FUEL',    'heavy_fuel_oil'),
    ('BUNKER',        'heavy_fuel_oil'),
    ('LPG',           'lpg'),
    ('PROPANE',       'lpg'),
    ('NATURAL GAS',   'natural_gas'),
    ('NATGAS',        'natural_gas'),
]

# Movement types we accept — only consumption
CONSUMPTION_MOVEMENT_TYPES = {'261', '201', '551', '601'}


def _parse_sap_date(val):
    if pd.isna(val) or not str(val).strip():
        return None, 'MISSING_DATE'
    s = str(val).strip()
    # SAP standard: DD.MM.YYYY
    m = re.match(r'^(\d{1,2})\.(\d{1,2})\.(\d{4})$', s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), None
        except ValueError:
            pass
    # Fallback: let dateutil try
    try:
        return dateutil_parser.parse(s).date(), None
    except Exception:
        return None, 'MISSING_DATE'


def _detect_fuel_type(material_code, material_desc):
    combined = f"{material_code} {material_desc}".upper()
    for keyword, fuel_type in FUEL_MATERIAL_KEYS:
        if keyword in combined:
            return fuel_type, False
    return 'diesel', True  # assume diesel, will be flagged


def _read_csv_with_sep_detection(file_obj):
    """Try common SAP export separators in order."""
    content = file_obj.read()
    if isinstance(content, bytes):
        # SAP sometimes exports UTF-16 with BOM
        for enc in ('utf-8-sig', 'utf-16', 'latin-1'):
            try:
                text = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = content.decode('latin-1', errors='replace')
    else:
        text = content

    for sep in ['\t', '|', ';', ',']:
        try:
            df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str)
            if df.shape[1] > 2:
                return df
        except Exception:
            continue
    # Last resort: comma
    return pd.read_csv(io.StringIO(text), dtype=str)


def parse_sap_file(file_obj):
    """
    Parse a SAP MB51 flat-file export.
    Returns (records, errors) where:
      - records: list of dicts ready for NormalizedRecord creation
      - errors: list of {'row': int, 'error': str, 'raw': dict}
    """
    df = _read_csv_with_sep_detection(file_obj)

    # Rename columns using lookup (strip whitespace from actual column names)
    rename = {}
    for col in df.columns:
        stripped = col.strip()
        if stripped in SAP_COLUMN_MAP:
            rename[col] = SAP_COLUMN_MAP[stripped]
    df = df.rename(columns=rename)
    df.columns = [c.strip() for c in df.columns]

    records = []
    errors = []

    for idx, row in df.iterrows():
        row_num = idx + 2
        raw = {k: (None if pd.isna(v) else str(v).strip()) for k, v in row.items()}

        # Skip subtotal / header rows SAP sometimes embeds
        qty_str = raw.get('quantity', '')
        if not qty_str or qty_str in ('Menge', 'Quantity', ''):
            continue

        # Skip non-consumption movement types
        mvt = raw.get('movement_type', '261')
        if mvt and mvt not in CONSUMPTION_MOVEMENT_TYPES:
            continue

        # Parse quantity
        try:
            quantity = float(qty_str.replace(',', '.'))
        except ValueError:
            errors.append({'row': row_num, 'error': f'Cannot parse quantity: {qty_str!r}', 'raw': raw})
            continue

        if quantity <= 0:
            errors.append({'row': row_num, 'error': 'Quantity is zero or negative', 'raw': raw})
            continue

        unit = (raw.get('unit') or 'L').strip().upper()

        # Parse date — prefer posting date
        activity_date, date_flag = _parse_sap_date(raw.get('posting_date') or raw.get('document_date'))
        flags = []
        if date_flag:
            flags.append(date_flag)
            activity_date = date.today()

        material_code = raw.get('material_code') or ''
        material_desc = raw.get('material_description') or ''
        plant_code = raw.get('plant') or ''
        plant_name = PLANT_LOOKUP.get(plant_code, plant_code or 'Unknown Plant')

        if plant_code and plant_code not in PLANT_LOOKUP:
            flags.append('UNKNOWN_PLANT')

        fuel_type, assumed = _detect_fuel_type(material_code, material_desc)
        if assumed:
            flags.append('FUEL_TYPE_ASSUMED')

        # Normalize units
        norm_qty, norm_unit, unit_flags = normalize_fuel(quantity, unit, fuel_type)
        flags.extend(unit_flags)

        # Calculate CO2e
        co2e, factor, factor_source = calc_fuel_co2e(norm_qty, fuel_type)

        # Flag outliers (simple heuristic — diesel: typical range 100–50000 L/record)
        if norm_qty > 100000:
            flags.append('HIGH_QUANTITY')
        elif norm_qty < 1:
            flags.append('LOW_QUANTITY')

        records.append({
            'row_number': row_num,
            'raw_data': raw,
            'flags': flags,
            'scope': 1,
            'category': fuel_type,
            'sub_category': '',
            'description': material_desc or material_code or 'SAP fuel consumption record',
            'activity_date': activity_date,
            'period_start': None,
            'period_end': None,
            'location': plant_name,
            'raw_quantity': quantity,
            'raw_unit': unit,
            'normalized_quantity': float(norm_qty),
            'normalized_unit': norm_unit,
            'emission_factor': float(factor),
            'emission_factor_source': factor_source,
            'co2e_kg': float(co2e),
        })

    return records, errors
