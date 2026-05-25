import { useEffect, useState } from 'react'
import { dashboard, tenants } from '../api/client'
import { Link } from 'react-router-dom'

const SCOPE_COLORS = { 1: 'bg-red-100 text-red-700', 2: 'bg-blue-100 text-blue-700', 3: 'bg-purple-100 text-purple-700' }
const SOURCE_LABELS = { SAP: 'SAP Fuel', UTILITY: 'Electricity', TRAVEL: 'Travel' }

function StatCard({ label, value, sub, color = 'text-gray-900' }) {
  return (
    <div className="bg-white rounded-lg border p-5 shadow-sm">
      <p className="text-sm text-gray-500">{label}</p>
      <p className={`text-3xl font-bold mt-1 ${color}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState(null)
  const [tenantList, setTenantList] = useState([])
  const [tenantId, setTenantId] = useState('')
  const [error, setError] = useState(null)

  useEffect(() => {
    tenants.list().then(r => setTenantList(r.data.results || r.data)).catch(() => {})
  }, [])

  useEffect(() => {
    setError(null)
    dashboard.stats(tenantId || null)
      .then(r => setStats(r.data))
      .catch(() => setError('Could not load stats — is the backend running?'))
  }, [tenantId])

  if (error) return <div className="p-8 text-red-600">{error}</div>
  if (!stats) return <div className="p-8 text-gray-400">Loading…</div>

  const tco2e = (stats.total_co2e_kg / 1000).toFixed(2)
  const statusMap = Object.fromEntries(stats.by_status.map(s => [s.status, s.count]))

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-800">Analyst Dashboard</h1>
        <div className="flex items-center gap-3">
          <label className="text-sm text-gray-500">Client:</label>
          <select
            value={tenantId}
            onChange={e => setTenantId(e.target.value)}
            className="border rounded px-3 py-1.5 text-sm"
          >
            <option value="">All clients</option>
            {tenantList.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>
      </div>

      {/* Top-level stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total CO₂e" value={`${tco2e} t`} sub="tonnes CO₂-equivalent" color="text-breathe-green" />
        <StatCard label="Total Records" value={stats.total_records} />
        <StatCard label="Pending Review" value={statusMap.pending || 0} color="text-yellow-600" />
        <StatCard label="Flagged" value={stats.flagged_count} color="text-orange-600" />
      </div>

      {/* By Scope */}
      <section>
        <h2 className="text-lg font-semibold mb-3">Emissions by GHG Scope</h2>
        <div className="grid grid-cols-3 gap-4">
          {stats.by_scope.map(s => (
            <div key={s.scope} className={`rounded-lg p-4 ${SCOPE_COLORS[s.scope]}`}>
              <p className="font-semibold">Scope {s.scope}</p>
              <p className="text-2xl font-bold">{(s.co2e / 1000).toFixed(2)} t</p>
              <p className="text-xs opacity-70">{s.count} records</p>
            </div>
          ))}
        </div>
      </section>

      {/* By Source */}
      <section>
        <h2 className="text-lg font-semibold mb-3">By Data Source</h2>
        <div className="grid grid-cols-3 gap-4">
          {stats.by_source.map(s => (
            <div key={s.source_type} className="bg-white rounded-lg border p-4 shadow-sm">
              <p className="text-sm font-medium text-gray-600">{SOURCE_LABELS[s.source_type] || s.source_type}</p>
              <p className="text-xl font-bold">{(s.co2e / 1000).toFixed(2)} t CO₂e</p>
              <p className="text-xs text-gray-400">{s.count} records</p>
            </div>
          ))}
        </div>
      </section>

      {/* Review status */}
      <section>
        <h2 className="text-lg font-semibold mb-3">Review Status</h2>
        <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-2 font-medium text-gray-600">Status</th>
                <th className="text-right px-4 py-2 font-medium text-gray-600">Records</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {stats.by_status.map(s => (
                <tr key={s.status} className="border-b last:border-0">
                  <td className="px-4 py-2 capitalize">{s.status}</td>
                  <td className="px-4 py-2 text-right font-mono">{s.count}</td>
                  <td className="px-4 py-2 text-right">
                    {(s.status === 'pending' || s.status === 'flagged') && (
                      <Link
                        to={`/review?status=${s.status}`}
                        className="text-breathe-green text-xs hover:underline"
                      >
                        Review →
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Recent batches */}
      <section>
        <h2 className="text-lg font-semibold mb-3">Recent Ingestions</h2>
        <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b">
              <tr>
                {['#', 'Source', 'File', 'Rows', 'Errors', 'Status', 'Uploaded'].map(h => (
                  <th key={h} className="text-left px-4 py-2 font-medium text-gray-600">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {stats.recent_batches.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-400">No data yet — upload a file to get started.</td></tr>
              )}
              {stats.recent_batches.map(b => (
                <tr key={b.id} className="border-b last:border-0 hover:bg-gray-50">
                  <td className="px-4 py-2 text-gray-400">#{b.id}</td>
                  <td className="px-4 py-2 font-medium">{SOURCE_LABELS[b.source_type] || b.source_type}</td>
                  <td className="px-4 py-2 text-gray-500 max-w-xs truncate">{b.raw_file_name}</td>
                  <td className="px-4 py-2 font-mono">{b.success_count}/{b.row_count}</td>
                  <td className="px-4 py-2 font-mono text-red-500">{b.error_count || '—'}</td>
                  <td className="px-4 py-2">
                    <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                      b.status === 'complete' ? 'bg-green-100 text-green-700' :
                      b.status === 'partial'  ? 'bg-yellow-100 text-yellow-700' :
                      b.status === 'failed'   ? 'bg-red-100 text-red-700' :
                      'bg-gray-100 text-gray-600'
                    }`}>{b.status}</span>
                  </td>
                  <td className="px-4 py-2 text-gray-400 text-xs">{new Date(b.uploaded_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
