"""
Unit conversion and CO2e calculation.

Emission factors from BEIS 2024 Conversion Factors and IPCC AR6.
All factors are in kg CO2e per unit of normalized quantity.
"""
from decimal import Decimal
import math

# kg CO2e per litre
FUEL_FACTORS = {
    'diesel':          (Decimal('2.68490'), 'BEIS 2024 — Diesel'),
    'petrol':          (Decimal('2.31390'), 'BEIS 2024 — Petrol'),
    'gasoline':        (Decimal('2.31390'), 'BEIS 2024 — Petrol'),
    'heavy_fuel_oil':  (Decimal('3.17890'), 'BEIS 2024 — Heavy Fuel Oil'),
    'lpg':             (Decimal('1.51480'), 'BEIS 2024 — LPG'),
    'natural_gas':     (Decimal('2.04000'), 'BEIS 2024 — Natural Gas (per m3)'),
}

# kg CO2e per kWh
ELECTRICITY_FACTORS = {
    'UK':  (Decimal('0.20705'), 'BEIS 2024 — UK Grid Average'),
    'US':  (Decimal('0.38600'), 'EPA 2024 — US National Average'),
    'EU':  (Decimal('0.27600'), 'EEA 2024 — EU Average'),
    'DE':  (Decimal('0.38100'), 'UBA 2024 — Germany'),
    'SG':  (Decimal('0.41700'), 'EMA 2024 — Singapore'),
}
DEFAULT_ELECTRICITY_REGION = 'UK'

# kg CO2e per passenger-km
FLIGHT_FACTORS = {
    ('economy', 'short'):   (Decimal('0.25512'), 'BEIS 2024 — Economy short-haul (<3700km)'),
    ('economy', 'long'):    (Decimal('0.19540'), 'BEIS 2024 — Economy long-haul (≥3700km)'),
    ('business', 'short'):  (Decimal('0.38268'), 'BEIS 2024 — Business short-haul'),
    ('business', 'long'):   (Decimal('0.42898'), 'BEIS 2024 — Business long-haul'),
    ('first', 'long'):      (Decimal('0.57220'), 'BEIS 2024 — First class long-haul'),
    ('premium_economy', 'long'): (Decimal('0.28594'), 'BEIS 2024 — Premium economy long-haul'),
}
FLIGHT_SHORT_HAUL_KM = 3700

# kg CO2e per km
GROUND_FACTORS = {
    'car':   (Decimal('0.21000'), 'BEIS 2024 — Average car'),
    'taxi':  (Decimal('0.14900'), 'BEIS 2024 — Taxi'),
    'train': (Decimal('0.03549'), 'BEIS 2024 — National rail'),
    'bus':   (Decimal('0.10500'), 'BEIS 2024 — Average bus'),
    'rideshare': (Decimal('0.14900'), 'BEIS 2024 — Taxi (proxy)'),
}

# kg CO2e per night
HOTEL_FACTOR = (Decimal('31.30'), 'GHGP Corporate Value Chain Standard — hotel night average')

# Unit → (normalized_unit, multiplier_to_get_normalized)
VOLUME_CONVERSIONS = {
    'L':   ('L',  Decimal('1')),
    'l':   ('L',  Decimal('1')),
    'GAL': ('L',  Decimal('3.78541')),   # US gallon
    'USGAL': ('L', Decimal('3.78541')),
    'IMPGAL': ('L', Decimal('4.54609')), # Imperial gallon
    'BBL': ('L',  Decimal('158.987')),   # barrel
    'M3':  ('L',  Decimal('1000')),
    'KG':  None,   # needs density lookup — handled per fuel type
    'T':   None,
    'MT':  None,
}

# Fuel densities kg/L (for KG → L conversion)
FUEL_DENSITIES = {
    'diesel':         Decimal('0.850'),
    'petrol':         Decimal('0.740'),
    'gasoline':       Decimal('0.740'),
    'heavy_fuel_oil': Decimal('0.950'),
    'lpg':            Decimal('0.540'),
    'natural_gas':    None,  # gas — use m3 path instead
}

DISTANCE_CONVERSIONS = {
    'km':    ('km', Decimal('1')),
    'KM':    ('km', Decimal('1')),
    'mi':    ('km', Decimal('1.60934')),
    'MI':    ('km', Decimal('1.60934')),
    'miles': ('km', Decimal('1.60934')),
    'MILES': ('km', Decimal('1.60934')),
    'nm':    ('km', Decimal('1.85200')),  # nautical mile
    'NM':    ('km', Decimal('1.85200')),
}

ENERGY_CONVERSIONS = {
    'kwh':   ('kWh', Decimal('1')),
    'KWH':   ('kWh', Decimal('1')),
    'kWh':   ('kWh', Decimal('1')),
    'mwh':   ('kWh', Decimal('1000')),
    'MWH':   ('kWh', Decimal('1000')),
    'MWh':   ('kWh', Decimal('1000')),
    'GJ':    ('kWh', Decimal('277.778')),
    'gj':    ('kWh', Decimal('277.778')),
    'MMBTU': ('kWh', Decimal('293.071')),
    'therm': ('kWh', Decimal('29.3071')),
    'THERM': ('kWh', Decimal('29.3071')),
}

# Major airport coordinates for distance estimation (lat, lon)
AIRPORT_COORDS = {
    'LHR': (51.4775, -0.4614),
    'LGW': (51.1537, -0.1821),
    'MAN': (53.3537, -2.2750),
    'CDG': (49.0097,  2.5479),
    'AMS': (52.3086,  4.7639),
    'FRA': (50.0379,  8.5622),
    'MUC': (48.3538, 11.7861),
    'MAD': (40.4719, -3.5626),
    'FCO': (41.8003, 12.2389),
    'ZRH': (47.4647,  8.5492),
    'JFK': (40.6413, -73.7781),
    'LAX': (33.9425, -118.4081),
    'ORD': (41.9742, -87.9073),
    'DFW': (32.8998, -97.0403),
    'ATL': (33.6407, -84.4277),
    'SFO': (37.6213, -122.3790),
    'BOS': (42.3656, -71.0096),
    'MIA': (25.7959, -80.2870),
    'DXB': (25.2532, 55.3657),
    'SIN': (1.3644, 103.9915),
    'HKG': (22.3080, 113.9185),
    'NRT': (35.7720, 140.3929),
    'SYD': (-33.9399, 151.1753),
    'DEL': (28.5665, 77.1031),
    'BOM': (19.0896, 72.8656),
    'PEK': (40.0799, 116.6031),
    'ICN': (37.4691, 126.4510),
    'YYZ': (43.6772, -79.6306),
    'GRU': (-23.4356, -46.4731),
}


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_flight_distance(origin, destination):
    """Returns (km, flag) where flag is None or 'ESTIMATED_DISTANCE'."""
    o = AIRPORT_COORDS.get(origin.upper())
    d = AIRPORT_COORDS.get(destination.upper())
    if o and d:
        return Decimal(str(round(haversine_km(*o, *d)))), None
    return None, 'UNKNOWN_AIRPORT'


def normalize_fuel(raw_quantity, raw_unit, fuel_type):
    """Returns (normalized_litres, flags)."""
    flags = []
    unit_upper = raw_unit.upper().strip()
    qty = Decimal(str(raw_quantity))

    if unit_upper in ('KG', 'T', 'MT', 'TONNE', 'TONNES'):
        density = FUEL_DENSITIES.get(fuel_type)
        if density is None:
            flags.append('UNIT_CONVERSION_FAILED')
            return qty, raw_unit, flags
        kg = qty * Decimal('1000') if unit_upper in ('T', 'MT', 'TONNE', 'TONNES') else qty
        litres = kg / density
        flags.append('UNIT_CONVERTED')
        return litres, 'L', flags

    conv = VOLUME_CONVERSIONS.get(unit_upper)
    if conv is None:
        flags.append('UNKNOWN_UNIT')
        return qty, raw_unit, flags

    norm_unit, multiplier = conv
    result = qty * multiplier
    if unit_upper != 'L':
        flags.append('UNIT_CONVERTED')
    return result, norm_unit, flags


def normalize_energy(raw_quantity, raw_unit):
    """Returns (normalized_kwh, 'kWh', flags)."""
    flags = []
    unit_stripped = raw_unit.strip()
    qty = Decimal(str(raw_quantity))
    conv = ENERGY_CONVERSIONS.get(unit_stripped) or ENERGY_CONVERSIONS.get(unit_stripped.upper())
    if conv is None:
        flags.append('UNKNOWN_UNIT')
        return qty, raw_unit, flags
    norm_unit, multiplier = conv
    result = qty * multiplier
    if unit_stripped not in ('kWh', 'kwh', 'KWH'):
        flags.append('UNIT_CONVERTED')
    return result, norm_unit, flags


def normalize_distance(raw_quantity, raw_unit):
    """Returns (normalized_km, 'km', flags)."""
    flags = []
    qty = Decimal(str(raw_quantity))
    conv = DISTANCE_CONVERSIONS.get(raw_unit) or DISTANCE_CONVERSIONS.get(raw_unit.upper())
    if conv is None:
        flags.append('UNKNOWN_UNIT')
        return qty, raw_unit, flags
    norm_unit, multiplier = conv
    result = qty * multiplier
    if raw_unit.lower() != 'km':
        flags.append('UNIT_CONVERTED')
    return result, norm_unit, flags


def calc_fuel_co2e(litres, fuel_type):
    factor, source = FUEL_FACTORS.get(fuel_type, (Decimal('2.68490'), 'BEIS 2024 — Diesel (default)'))
    return litres * factor, factor, source


def calc_electricity_co2e(kwh, region='UK'):
    factor, source = ELECTRICITY_FACTORS.get(region, ELECTRICITY_FACTORS[DEFAULT_ELECTRICITY_REGION])
    return kwh * factor, factor, source


def calc_flight_co2e(km, cabin_class, distance_band):
    key = (cabin_class.lower(), distance_band)
    fallback = ('economy', 'long') if distance_band == 'long' else ('economy', 'short')
    factor, source = FLIGHT_FACTORS.get(key) or FLIGHT_FACTORS[fallback]
    return km * factor, factor, source


def calc_ground_co2e(km, transport_mode):
    factor, source = GROUND_FACTORS.get(transport_mode.lower(), GROUND_FACTORS['car'])
    return km * factor, factor, source


def calc_hotel_co2e(nights):
    factor, source = HOTEL_FACTOR
    return Decimal(str(nights)) * factor, factor, source
