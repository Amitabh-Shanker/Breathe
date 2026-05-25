import { useEffect, useState, useCallback, Fragment } from 'react'
import { useSearchParams } from 'react-router-dom'
import { records, tenants } from '../api/client'
import StatusBadge from '../components/StatusBadge'
import FlagBadge from '../components/FlagBadge'

const SOURCE_LABELS = { SAP: 'SAP Fuel', UTILITY: 'Electricity', TRAVEL: 'Travel' }
const SCOPE_LABELS = { 1: 'Scope 1', 2: 'Scope 2', 3: 'Scope 3' }

function fmt(n) { return Number(n).toLocaleString('en-GB', { maximumFractionDigits: 2 }) }

export default function Review() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [tenantList, setTenantList] = useState([])
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(new Set())
  const [actor, setActor] = useState('analyst')
  const [expandedId, setExpandedId] = useState(null)
  const [bulkLoading, setBulkLoading] = useState(false)
  const [page, setPage] = useState(1)
  const [totalCount, setTotalCount] = useState(0)

  const filters = {
    status: searchParams.get('status') || '',
    source_type: searchParams.get('source_type') || '',
    scope: searchParams.get('scope') || '',
    has_flags: searchParams.get('has_flags') || '',
    tenant_id: searchParams.get('tenant_id') || '',
  }

  const PAGE_SIZE = 50

  useEffect(() => {
    tenants.list().then(r => setTenantList(r.data.results || r.data)).catch(() => {})
  }, [])

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    const params = { page }
    Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v })
    records.list(params)
      .then(r => {
        const d = r.data
        setData(Array.isArray(d) ? d : (d.results || []))
        setTotalCount(d.count || (Array.isArray(d) ? d.length : 0))
      })
      .catch(() => setError('Failed to load records'))
      .finally(() => setLoading(false))
  }, [JSON.stringify(filters), page])

  useEffect(() => { load() }, [load])

  function setFilter(key, val) {
    const next = new URLSearchParams(searchParams)
    if (val) next.set(key, val)
    else next.delete(key)
    setSearchParams(next)
    setPage(1)
    setSelected(new Set())
  }

  async function doAction(id, action) {
    await records.review(id, action, actor)
    load()
  }

  async function doBulk(action) {
    if (!selected.size) return
    setBulkLoading(true)
    try {
      await records.bulkReview([...selected], action, actor)
      setSelected(new Set())
      load()
    } finally {
      setBulkLoading(false)
    }
  }

  function toggleSelect(id) {
    setSelected(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  function toggleAll() {
    if (selected.size === data.length) setSelected(new Set())
    else setSelected(new Set(data.map(r => r.id)))
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-bold text-gray-800">Review Records</h1>
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-500">Analyst:</label>
          <input
            value={actor}
            onChange={e => setActor(e.target.value)}
            className="border rounded px-2 py-1 text-sm w-32"
            placeholder="your name"
          />
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-lg border shadow-sm p-4 flex flex-wrap gap-3 items-end">
        <FilterSelect label="Client" value={filters.tenant_id} onChange={v => setFilter('tenant_id', v)}>
          <option value="">All clients</option>
          {tenantList.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </FilterSelect>
        <FilterSelect label="Status" value={filters.status} onChange={v => setFilter('status', v)}>
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="flagged">Flagged</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </FilterSelect>
        <FilterSelect label="Source" value={filters.source_type} onChange={v => setFilter('source_type', v)}>
          <option value="">All sources</option>
          <option value="SAP">SAP Fuel</option>
          <option value="UTILITY">Electricity</option>
          <option value="TRAVEL">Travel</option>
        </FilterSelect>
        <FilterSelect label="Scope" value={filters.scope} onChange={v => setFilter('scope', v)}>
          <option value="">All scopes</option>
          <option value="1">Scope 1</option>
          <option value="2">Scope 2</option>
          <option value="3">Scope 3</option>
        </FilterSelect>
        <label className="flex items-center gap-1.5 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={filters.has_flags === 'true'}
            onChange={e => setFilter('has_flags', e.target.checked ? 'true' : '')}
          />
          Flagged only
        </label>
      </div>

      {/* Bulk actions */}
      {selected.size > 0 && (
        <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3 flex items-center gap-3 text-sm">
          <span className="font-medium">{selected.size} selected</span>
          <button
            onClick={() => doBulk('approve')}
            disabled={bulkLoading}
            className="bg-breathe-green text-white px-3 py-1 rounded text-xs font-medium hover:bg-green-700 disabled:opacity-40"
          >
            Approve all
          </button>
          <button
            onClick={() => doBulk('reject')}
            disabled={bulkLoading}
            className="bg-red-600 text-white px-3 py-1 rounded text-xs font-medium hover:bg-red-700 disabled:opacity-40"
          >
            Reject all
          </button>
          <button onClick={() => setSelected(new Set())} className="text-gray-500 hover:text-gray-700">
            Clear
          </button>
        </div>
      )}

      {error && <div className="text-red-600 text-sm">{error}</div>}

      <div className="bg-white rounded-lg border shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b">
            <tr>
              <th className="px-3 py-3">
                <input type="checkbox" checked={data.length > 0 && selected.size === data.length} onChange={toggleAll} />
              </th>
              {['Source', 'Scope', 'Category', 'Date', 'Location', 'Qty (raw)', 'CO₂e (kg)', 'Flags', 'Status', 'Actions'].map(h => (
                <th key={h} className="text-left px-3 py-3 font-medium text-gray-600 whitespace-nowrap">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={11} className="px-4 py-8 text-center text-gray-400">Loading…</td></tr>
            )}
            {!loading && data.length === 0 && (
              <tr><td colSpan={11} className="px-4 py-8 text-center text-gray-400">No records match these filters.</td></tr>
            )}
            {data.map(rec => (
              <Fragment key={rec.id}>
                <tr
                  className={`border-b last:border-0 hover:bg-gray-50 cursor-pointer ${selected.has(rec.id) ? 'bg-blue-50' : ''}`}
                  onClick={() => setExpandedId(expandedId === rec.id ? null : rec.id)}
                >
                  <td className="px-3 py-2" onClick={e => { e.stopPropagation(); toggleSelect(rec.id) }}>
                    <input type="checkbox" checked={selected.has(rec.id)} onChange={() => {}} />
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap font-medium">{SOURCE_LABELS[rec.source_type] || rec.source_type}</td>
                  <td className="px-3 py-2">
                    <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${
                      rec.scope === 1 ? 'bg-red-100 text-red-700' :
                      rec.scope === 2 ? 'bg-blue-100 text-blue-700' :
                      'bg-purple-100 text-purple-700'
                    }`}>{SCOPE_LABELS[rec.scope]}</span>
                  </td>
                  <td className="px-3 py-2 capitalize">{rec.category.replace(/_/g, ' ')}</td>
                  <td className="px-3 py-2 text-gray-500">{rec.activity_date}</td>
                  <td className="px-3 py-2 max-w-[160px] truncate text-gray-500" title={rec.location}>{rec.location || '—'}</td>
                  <td className="px-3 py-2 font-mono text-right whitespace-nowrap">
                    {fmt(rec.raw_quantity)} {rec.raw_unit}
                  </td>
                  <td className="px-3 py-2 font-mono text-right font-semibold">{fmt(rec.co2e_kg)}</td>
                  <td className="px-3 py-2">
                    {rec.flags?.length > 0
                      ? rec.flags.map(f => <FlagBadge key={f} flag={f} />)
                      : <span className="text-gray-300 text-xs">—</span>
                    }
                  </td>
                  <td className="px-3 py-2"><StatusBadge status={rec.status} /></td>
                  <td className="px-3 py-2 whitespace-nowrap" onClick={e => e.stopPropagation()}>
                    {rec.status !== 'approved' && (
                      <button
                        onClick={() => doAction(rec.id, 'approve')}
                        className="text-xs text-breathe-green hover:underline mr-2"
                      >Approve</button>
                    )}
                    {rec.status !== 'rejected' && (
                      <button
                        onClick={() => doAction(rec.id, 'reject')}
                        className="text-xs text-red-500 hover:underline"
                      >Reject</button>
                    )}
                  </td>
                </tr>
                {expandedId === rec.id && (
                  <tr className="bg-gray-50 border-b">
                    <td colSpan={11} className="px-6 py-4">
                      <RecordDetail rec={rec} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalCount > PAGE_SIZE && (
        <div className="flex items-center gap-2 justify-end text-sm">
          <button disabled={page === 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 border rounded disabled:opacity-40">← Prev</button>
          <span className="text-gray-500">Page {page} · {totalCount} total</span>
          <button disabled={page * PAGE_SIZE >= totalCount} onClick={() => setPage(p => p + 1)} className="px-3 py-1 border rounded disabled:opacity-40">Next →</button>
        </div>
      )}
    </div>
  )
}

function FilterSelect({ label, value, onChange, children }) {
  return (
    <div>
      <label className="block text-xs text-gray-500 mb-1">{label}</label>
      <select value={value} onChange={e => onChange(e.target.value)} className="border rounded px-2 py-1.5 text-sm">
        {children}
      </select>
    </div>
  )
}

function RecordDetail({ rec }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-xs">
      <div>
        <p className="font-semibold text-gray-600 mb-1">Description</p>
        <p>{rec.description}</p>
        {rec.period_start && <p className="text-gray-400 mt-1">Period: {rec.period_start} → {rec.period_end}</p>}
      </div>
      <div>
        <p className="font-semibold text-gray-600 mb-1">Quantity</p>
        <p>Raw: {fmt(rec.raw_quantity)} {rec.raw_unit}</p>
        <p>Normalized: {fmt(rec.normalized_quantity)} {rec.normalized_unit}</p>
        <p className="mt-1">Factor: {rec.emission_factor} kg CO₂e/{rec.normalized_unit}</p>
        <p className="text-gray-400">{rec.emission_factor_source}</p>
      </div>
      <div>
        <p className="font-semibold text-gray-600 mb-1">Review</p>
        {rec.approved_by && <p>Approved by: {rec.approved_by}</p>}
        {rec.approved_at && <p className="text-gray-400">{new Date(rec.approved_at).toLocaleString()}</p>}
        {rec.is_edited && <p className="text-orange-600">Edited — {rec.edit_notes}</p>}
        <p className="text-gray-400 mt-1">Batch #{rec.batch} · Row {rec.source_row_number}</p>
      </div>
    </div>
  )
}
