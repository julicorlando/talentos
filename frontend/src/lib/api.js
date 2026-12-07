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
// "hoje", "ontem", "há 5 dias", "há 3 semanas"
export const haQuanto = (iso) => {
  if (!iso) return ''
  const dias = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000)
  if (dias <= 0) return 'hoje'
  if (dias === 1) return 'ontem'
  if (dias < 14) return `há ${dias} dias`
  if (dias < 60) return `há ${Math.floor(dias / 7)} semanas`
  return `em ${new Date(iso).toLocaleDateString('pt-BR')}`
}
// prazo: "YYYY-MM-DD" -> "até 04/01" ; dias restantes
export const prazoInfo = (encerra) => {
  if (!encerra) return null
  const fim = new Date(encerra.slice(0, 10) + 'T23:59:59')
  const dias = Math.ceil((fim.getTime() - Date.now()) / 86400000)
  return { dias, texto: fim.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) }
}
export const dataHoraBR = (iso) => iso ? new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : ''
