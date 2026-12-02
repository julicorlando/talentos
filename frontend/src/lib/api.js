// Cliente HTTP: cookies httpOnly + cabeçalho anti-CSRF exigido pelo backend
export class ApiError extends Error {
  constructor(msg, status, data) { super(msg); this.status = status; this.data = data }
}

async function req(method, url, body, opts = {}) {
  const headers = { 'X-Requested-With': 'talentos' }
  let payload = body
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const r = await fetch('/api' + url, { method, headers, body: payload, credentials: 'same-origin' })
  if (opts.raw) return r
  let data = null
  try { data = await r.json() } catch { /* sem corpo */ }
  if (!r.ok) {
    if (r.status === 403 && data?.codigo === 'trocar_senha') window.dispatchEvent(new Event('trocar-senha'))
    throw new ApiError(data?.erro || 'Não foi possível concluir. Tente novamente.', r.status, data)
  }
  return data
}

export const api = {
  get: (u) => req('GET', u),
  post: (u, b) => req('POST', u, b || {}),
  put: (u, b) => req('PUT', u, b || {}),
  del: (u) => req('DELETE', u),
  upload: (u, file) => { const f = new FormData(); f.append('arquivo', file); return req('POST', u, f) },
}

export const qs = (obj) => {
  const p = new URLSearchParams()
  Object.entries(obj).forEach(([k, v]) => { if (v !== '' && v != null && v !== false) p.set(k, v === true ? '1' : v) })
  const s = p.toString()
  return s ? '?' + s : ''
}

export const dataBR = (iso) => iso ? new Date(iso).toLocaleDateString('pt-BR') : ''
export const dataHoraBR = (iso) => iso ? new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : ''
