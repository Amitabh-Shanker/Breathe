"""
Corporate travel parser.

Format chosen: Concur expense report CSV export.

Why Concur CSV over API pull:
- Concur's API (SAP Concur REST API) requires OAuth and an app registration
  that takes weeks to provision in enterprise. For an ingestion prototype,
  the CSV export (Reports > Download > Excel CSV) is what analysts actually use.
- Navan has a similar export; the columns differ slightly but the logic is the same.
- Most travel platforms settle on a similar column set for expense reports.

Key quirks handled:
- Multiple expense types in one report: AIRFARE, HOTEL, GROUND_TRANSPORT, TRAIN
- Distances sometimes absent — only departure/arrival airport codes given,
  so we estimate via haversine great-circle distance
- Class of service affects emission factor significantly
- Hotel records have no distance — use per-night factor instead
- Currency varies; we store raw amount but don't convert (out of scope for CO2e)
- Scope 3 for all travel (GHG Protocol: Category 6 Business Travel)
"""

import io
import pandas as pd
from datetime import date
from dateutil import parser as dateutil_parser
from decimal import Decimal

from ingestion.normalizer import (
    normalize_distance,
    calc_flight_co2e, calc_ground_co2e, calc_hotel_co2e,
    estimate_flight_distance, FLIGHT_SHORT_HAUL_KM
)

TRAVEL_COLUMN_MAP = {
    'Report ID':          'report_id',
    'Report Name':        'report_name',
    'Employee ID':        'employee_id',
    'Employee Name':      'employee_name',
    'Department':         'department',
    'Expense Type':       'expense_type',
    'Travel Date':        'travel_date',
    'Start Date':         'travel_date',
    'Departure':          'departure',
    'Origin':             'departure',
    'From':               'departure',
    'Arrival':            'arrival',
    'Destination':        'arrival',
    'To':                 'arrival',
    'Distance':           'distance',
    'Distance Unit':      'distance_unit',
    'Class':              'cabin_class',
    'Cabin Class':        'cabin_class',
    'Service Class':      'cabin_class',
    'Carrier':            'carrier',
    'Airline':            'carrier',
    'Hotel Name':         'vendor',
    'Vendor':             'vendor',
    'Nights':             'nights',
    'Number of Nights':   'nights',
    'Amount':             'amount',
    'Total Amount':       'amount',
    'Currency':           'currency',
    'Passengers':         'passengers',
    'Number of Pax':      'passengers',
}

EXPENSE_TYPE_MAP = {
    'AIRFARE':          'flight',
    'AIR':              'flight',
    'FLIGHT':           'flight',
    'AIRLINE':          'flight',
    'HOTEL':            'hotel',
    'ACCOMMODATION':    'hotel',
    'LODGING':          'hotel',
    'GROUND_TRANSPORT': 'ground',
    'GROUND':           'ground',
    'CAR RENTAL':       'ground',
    'RENTAL CAR':       'ground',
    'TAXI':             'taxi',
    'UBER':             'taxi',
    'RIDESHARE':        'taxi',
    'TRAIN':            'train',
    'RAIL':             'train',
    'BUS':              'bus',
}

CABIN_CLASS_MAP = {
    'economy':        'economy',
    'coach':          'economy',
    'y':              'economy',
    'economy plus':   'economy',
    'premium economy':'premium_economy',
    'premium':        'premium_economy',
    'w':              'premium_economy',
    'business':       'business',
    'business class': 'business',
    'j':              'business',
    'c':              'business',
    'first':          'first',
    'first class':    'first',
    'f':              'first',
}

GROUND_TRANSPORT_MAP = {
    'taxi':       'taxi',
    'rideshare':  'taxi',
    'uber':       'taxi',
    'lyft':       'taxi',
    'car rental': 'car',
    'rental car': 'car',
    'car hire':   'car',
    'train':      'train',
    'rail':       'train',
    'bus':        'bus',
    'coach':      'bus',
}


def _parse_date(val):
    if not val or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return dateutil_parser.parse(str(val).strip()).date()
    except Exception:
        return None


def _normalize_cabin(raw):
    if not raw:
        return 'economy'
    return CABIN_CLASS_MAP.get(str(raw).lower().strip(), 'economy')


def _normalize_expense_type(raw):
    if not raw:
        return 'unknown'
    return EXPENSE_TYPE_MAP.get(str(raw).upper().strip(), str(raw).lower().strip())


def _ground_mode(expense_type_raw, vendor):
    """Infer ground transport mode from expense type and vendor name."""
    combined = f"{expense_type_raw} {vendor}".lower()
    for key, mode in GROUND_TRANSPORT_MAP.items():
        if key in combined:
            return mode
    return 'car'


def parse_travel_file(file_obj):
    """
    Parse a Concur-style expense report CSV.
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

    df = pd.read_csv(io.StringIO(text), dtype=str, on_bad_lines='warn')

    rename = {}
    for col in df.columns:
        stripped = col.strip()
        if stripped in TRAVEL_COLUMN_MAP:
            rename[col] = TRAVEL_COLUMN_MAP[stripped]
    df = df.rename(columns=rename)
    df.columns = [c.strip() for c in df.columns]

    records = []
    errors = []

    for idx, row in df.iterrows():
        row_num = idx + 2
        raw = {k: (None if (isinstance(v, float) and pd.isna(v)) else str(v).strip() if v else None)
               for k, v in row.items()}

        expense_raw = raw.get('expense_type') or ''
        category = _normalize_expense_type(expense_raw)

        travel_date = _parse_date(raw.get('travel_date'))
        flags = []
        if not travel_date:
            flags.append('MISSING_DATE')
            travel_date = date.today()

        departure = (raw.get('departure') or '').upper().strip()
        arrival = (raw.get('arrival') or '').upper().strip()
        cabin_raw = raw.get('cabin_class') or 'Economy'
        cabin = _normalize_cabin(cabin_raw)
        vendor = raw.get('vendor') or raw.get('carrier') or ''
        employee = raw.get('employee_name') or raw.get('employee_id') or 'Unknown'
        passengers = int(raw.get('passengers') or 1)

        if category == 'flight':
            distance_raw = raw.get('distance')
            dist_unit = raw.get('distance_unit') or 'km'
            distance_km = None

            if distance_raw:
                try:
                    raw_dist = float(distance_raw.replace(',', ''))
                    norm_dist, _, dist_flags = normalize_distance(raw_dist, dist_unit)
                    distance_km = float(norm_dist)
                    flags.extend(dist_flags)
                except ValueError:
                    pass

            if distance_km is None:
                if departure and arrival:
                    est, est_flag = estimate_flight_distance(departure, arrival)
                    if est:
                        distance_km = float(est)
                        flags.append('ESTIMATED_DISTANCE')
                    else:
                        if est_flag:
                            flags.append(est_flag)
                        errors.append({'row': row_num, 'error': f'Cannot determine distance for {departure}→{arrival}', 'raw': raw})
                        continue
                else:
                    errors.append({'row': row_num, 'error': 'No distance or airport codes', 'raw': raw})
                    continue

            dist_band = 'short' if distance_km < FLIGHT_SHORT_HAUL_KM else 'long'
            co2e_per_pax, factor, factor_source = calc_flight_co2e(
                Decimal(str(distance_km)), cabin, dist_band
            )
            total_co2e = co2e_per_pax * passengers

            description = f"Flight {departure}→{arrival} ({cabin})" if departure and arrival else f"Flight ({cabin})"
            location = f"{departure}→{arrival}" if departure and arrival else ''

            records.append({
                'row_number': row_num,
                'raw_data': raw,
                'flags': flags,
                'scope': 3,
                'category': 'flight',
                'sub_category': cabin,
                'description': description,
                'activity_date': travel_date,
                'period_start': None,
                'period_end': None,
                'location': location,
                'raw_quantity': distance_km,
                'raw_unit': dist_unit,
                'normalized_quantity': distance_km,
                'normalized_unit': 'km',
                'emission_factor': float(factor),
                'emission_factor_source': factor_source,
                'co2e_kg': float(total_co2e),
            })

        elif category == 'hotel':
            nights_raw = raw.get('nights') or '1'
            try:
                nights = int(float(nights_raw))
            except (ValueError, TypeError):
                nights = 1
                flags.append('NIGHTS_ASSUMED')

            co2e, factor, factor_source = calc_hotel_co2e(nights)

            records.append({
                'row_number': row_num,
                'raw_data': raw,
                'flags': flags,
                'scope': 3,
                'category': 'hotel',
                'sub_category': '',
                'description': f"Hotel — {vendor or 'Unknown'} ({nights} night{'s' if nights != 1 else ''})",
                'activity_date': travel_date,
                'period_start': None,
                'period_end': None,
                'location': arrival or departure or '',
                'raw_quantity': nights,
                'raw_unit': 'nights',
                'normalized_quantity': nights,
                'normalized_unit': 'nights',
                'emission_factor': float(factor),
                'emission_factor_source': factor_source,
                'co2e_kg': float(co2e),
            })

        elif category in ('ground', 'taxi', 'train', 'bus'):
            distance_raw = raw.get('distance')
            dist_unit = raw.get('distance_unit') or 'km'

            if not distance_raw:
                errors.append({'row': row_num, 'error': 'Ground transport record missing distance', 'raw': raw})
                continue

            try:
                raw_dist = float(distance_raw.replace(',', ''))
            except ValueError:
                errors.append({'row': row_num, 'error': f'Cannot parse distance: {distance_raw!r}', 'raw': raw})
                continue

            norm_dist, norm_unit, dist_flags = normalize_distance(raw_dist, dist_unit)
            flags.extend(dist_flags)

            transport_mode = _ground_mode(expense_raw, vendor)
            co2e, factor, factor_source = calc_ground_co2e(norm_dist, transport_mode)

            records.append({
                'row_number': row_num,
                'raw_data': raw,
                'flags': flags,
                'scope': 3,
                'category': 'ground_transport',
                'sub_category': transport_mode,
                'description': f"{transport_mode.title()} — {vendor or expense_raw}",
                'activity_date': travel_date,
                'period_start': None,
                'period_end': None,
                'location': f"{departure or ''} → {arrival or ''}".strip(' →'),
                'raw_quantity': raw_dist,
                'raw_unit': dist_unit,
                'normalized_quantity': float(norm_dist),
                'normalized_unit': norm_unit,
                'emission_factor': float(factor),
                'emission_factor_source': factor_source,
                'co2e_kg': float(co2e),
            })

        else:
            errors.append({'row': row_num, 'error': f'Unknown expense type: {expense_raw!r}', 'raw': raw})

    return records, errors
