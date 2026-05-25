import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
  headers: { 'Content-Type': 'application/json' },
})

export const tenants = {
  list: () => api.get('/tenants/'),
  create: (data) => api.post('/tenants/', data),
}

export const batches = {
  list: (params) => api.get('/batches/', { params }),
  get: (id) => api.get(`/batches/${id}/`),
  upload: (formData) =>
    api.post('/batches/upload/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }),
}

export const records = {
  list: (params) => api.get('/records/', { params }),
  get: (id) => api.get(`/records/${id}/`),
  review: (id, action, actor, notes = '') =>
    api.post(`/records/${id}/review/`, { action, actor, notes }),
  bulkReview: (record_ids, action, actor, notes = '') =>
    api.post('/records/bulk_review/', { record_ids, action, actor, notes }),
}

export const dashboard = {
  stats: (tenant_id) => api.get('/dashboard/', { params: tenant_id ? { tenant_id } : {} }),
}

export default api
