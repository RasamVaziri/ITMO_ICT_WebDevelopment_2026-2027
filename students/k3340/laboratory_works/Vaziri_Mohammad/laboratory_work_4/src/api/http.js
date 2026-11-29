import axios from 'axios'

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const http = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json'
  }
})

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('press_token')
  if (token) {
    config.headers.Authorization = `Token ${token}`
  }
  return config
})

export function formatApiError(err) {
  const data = err?.response?.data
  if (!data) return err?.message || 'Ошибка соединения с сервером API'
  if (typeof data === 'string') return data
  if (data.detail) return data.detail
  return Object.entries(data)
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`)
    .join(' | ')
}

export default http
