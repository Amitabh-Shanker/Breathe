const FLAG_LABELS = {
  MISSING_DATE:          'Missing date — used today as fallback',
  UNIT_CONVERTED:        'Unit converted to standard',
  UNKNOWN_UNIT:          'Unrecognised unit — check original',
  UNIT_CONVERSION_FAILED:'Unit conversion failed',
  UNKNOWN_PLANT:         'SAP plant code not in lookup table',
  FUEL_TYPE_ASSUMED:     'Fuel type assumed (defaulted to diesel)',
  HIGH_QUANTITY:         'Unusually high quantity — verify',
  LOW_QUANTITY:          'Unusually low quantity — verify',
  ESTIMATED_DISTANCE:    'Flight distance estimated from airport codes',
  UNKNOWN_AIRPORT:       'Airport code not recognised — distance estimated',
  INVALID_DATE_RANGE:    'Billing period start ≥ end',
  NIGHTS_ASSUMED:        'Hotel nights defaulted to 1',
}

export default function FlagBadge({ flag }) {
  const label = FLAG_LABELS[flag] || flag
  return (
    <span
      className="inline-block px-1.5 py-0.5 rounded bg-orange-50 text-orange-700 text-xs border border-orange-200 mr-1 mb-1"
      title={label}
    >
      {flag}
    </span>
  )
}
