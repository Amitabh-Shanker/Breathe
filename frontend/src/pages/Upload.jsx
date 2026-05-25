import { useEffect, useRef, useState } from 'react'
import { tenants, batches } from '../api/client'

const SOURCES = [
  {
    value: 'SAP',
    label: 'SAP Fuel & Procurement',
    scope: 'Scope 1',
    hint: 'MB51 flat-file export (tab, pipe, or semicolon separated). German or English column headers accepted.',
    accept: '.csv,.txt,.tsv',
  },
  {
    value: 'UTILITY',
    label: 'Utility Electricity',
    scope: 'Scope 2',
    hint: 'Portal CSV export with billing periods and meter readings. kWh, MWh, or GJ accepted.',
    accept: '.csv',
  },
  {
    value: 'TRAVEL',
    label: 'Corporate Travel',
    scope: 'Scope 3',
    hint: 'Concur or Navan expense report CSV. Flights, hotels, and ground transport in one file.',
    accept: '.csv',
  },
]

export default function Upload() {
  const [tenantList, setTenantList] = useState([])
  const [tenantId, setTenantId] = useState('')
  const [sourceType, setSourceType] = useState('SAP')
  const [analyst, setAnalyst] = useState('analyst')
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const fileRef = useRef()

  useEffect(() => {
    tenants.list()
      .then(r => {
        const list = r.data.results || r.data
        setTenantList(list)
        if (list.length > 0) setTenantId(list[0].id)
      })
      .catch(() => {})
  }, [])

  const source = SOURCES.find(s => s.value === sourceType)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!file || !tenantId) return
    setLoading(true)
    setResult(null)
    setError(null)

    const fd = new FormData()
    fd.append('tenant_id', tenantId)
    fd.append('source_type', sourceType)
    fd.append('uploaded_by', analyst)
    fd.append('file', file)

    try {
      const res = await batches.upload(fd)
      setResult(res.data)
      setFile(null)
      if (fileRef.current) fileRef.current.value = ''
    } catch (err) {
      setError(err.response?.data?.error || 'Upload failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-gray-800">Upload Data</h1>

      <form onSubmit={handleSubmit} className="bg-white rounded-lg border shadow-sm p-6 space-y-5">
        {/* Client */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Client</label>
          <select
            value={tenantId}
            onChange={e => setTenantId(e.target.value)}
            className="w-full border rounded px-3 py-2 text-sm"
            required
          >
            <option value="">Select client…</option>
            {tenantList.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>

        {/* Source type */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">Data Source</label>
          <div className="grid grid-cols-3 gap-2">
            {SOURCES.map(s => (
              <button
                key={s.value}
                type="button"
                onClick={() => setSourceType(s.value)}
                className={`rounded border p-3 text-left transition-colors ${
                  sourceType === s.value
                    ? 'border-breathe-green bg-breathe-light'
                    : 'border-gray-200 hover:border-gray-300'
                }`}
              >
                <p className="font-medium text-sm">{s.label}</p>
                <p className="text-xs text-gray-400 mt-0.5">{s.scope}</p>
              </button>
            ))}
          </div>
          <p className="text-xs text-gray-500 mt-2">{source.hint}</p>
        </div>

        {/* Analyst */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Your name</label>
          <input
            type="text"
            value={analyst}
            onChange={e => setAnalyst(e.target.value)}
            placeholder="e.g. sarah.chen"
            className="w-full border rounded px-3 py-2 text-sm"
          />
        </div>

        {/* File */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">File</label>
          <input
            ref={fileRef}
            type="file"
            accept={source.accept}
            onChange={e => setFile(e.target.files[0] || null)}
            className="w-full text-sm"
            required
          />
          <p className="text-xs text-gray-400 mt-1">Max 50 MB. {source.accept} accepted.</p>
        </div>

        <button
          type="submit"
          disabled={loading || !file || !tenantId}
          className="w-full bg-breathe-green text-white rounded py-2.5 font-medium text-sm disabled:opacity-40 hover:bg-green-700 transition-colors"
        >
          {loading ? 'Uploading & parsing…' : 'Upload & Parse'}
        </button>
      </form>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded p-4 text-red-700 text-sm">
          {error}
        </div>
      )}

      {result && (
        <div className="bg-green-50 border border-green-200 rounded p-5 space-y-3">
          <p className="font-semibold text-green-800">Upload complete — Batch #{result.batch_id}</p>
          <div className="grid grid-cols-3 gap-3 text-sm">
            <div className="bg-white rounded p-3 text-center">
              <p className="text-2xl font-bold text-green-700">{result.success_count}</p>
              <p className="text-xs text-gray-500">Parsed OK</p>
            </div>
            <div className="bg-white rounded p-3 text-center">
              <p className={`text-2xl font-bold ${result.error_count ? 'text-red-600' : 'text-gray-400'}`}>{result.error_count}</p>
              <p className="text-xs text-gray-500">Parse errors</p>
            </div>
            <div className="bg-white rounded p-3 text-center">
              <p className="text-sm font-medium capitalize text-gray-700">{result.status}</p>
              <p className="text-xs text-gray-500">Batch status</p>
            </div>
          </div>
          {result.parse_errors?.length > 0 && (
            <div>
              <p className="text-sm font-medium text-red-700 mb-1">First {result.parse_errors.length} parse errors:</p>
              <ul className="text-xs text-red-600 space-y-1">
                {result.parse_errors.map((e, i) => (
                  <li key={i}>Row {e.row}: {e.error}</li>
                ))}
              </ul>
            </div>
          )}
          <a href="/review" className="inline-block text-sm text-breathe-green hover:underline font-medium">
            Go to Review →
          </a>
        </div>
      )}
    </div>
  )
}
