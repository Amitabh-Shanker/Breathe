const STYLES = {
  pending:  'bg-yellow-100 text-yellow-800',
  approved: 'bg-green-100 text-green-800',
  rejected: 'bg-red-100 text-red-800',
  flagged:  'bg-orange-100 text-orange-800',
}

const LABELS = {
  pending:  'Pending',
  approved: 'Approved',
  rejected: 'Rejected',
  flagged:  'Flagged',
}

export default function StatusBadge({ status }) {
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${STYLES[status] || 'bg-gray-100 text-gray-700'}`}>
      {LABELS[status] || status}
    </span>
  )
}
