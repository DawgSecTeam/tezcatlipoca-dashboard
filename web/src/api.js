const TOKEN_KEY = 'tez-token'

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY) || '' } catch { return '' }
}
export const setToken = (t) => {
  try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY) } catch {}
}

export const TOKEN_CHANGED_EVENT = 'tez-token-changed'
export const onTokenChanged = (fn) => {
  window.addEventListener(TOKEN_CHANGED_EVENT, fn)
  return () => window.removeEventListener(TOKEN_CHANGED_EVENT, fn)
}

async function request(method, path, body, { background = false } = {}) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      Authorization: `Bearer ${getToken()}`,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && !background) {
      window.dispatchEvent(new CustomEvent('tez-unauthorized'))
    }
    const d = data?.detail
    const msg = Array.isArray(d) ? d.map((e) => `${(e.loc || []).join('.')}: ${e.msg}`).join('\n') : d
    const error = new Error(msg ? String(msg) : `${res.status} ${res.statusText}`)
    error.status = res.status
    throw error
  }
  return data
}

const enc = encodeURIComponent

export const api = {
  comps: () => request('GET', '/comps'),
  createComp: (body) => request('POST', '/comps', body),
  comp: (id) => request('GET', `/comps/${enc(id)}`),
  putCompfile: (id, items) => request('PUT', `/comps/${enc(id)}/compfile`, { items }),

  addBox: (id, box) => request('POST', `/comps/${enc(id)}/boxes`, box),
  updateBox: (id, name, box) => request('PUT', `/comps/${enc(id)}/boxes/${enc(name)}`, box),
  deleteBox: (id, name) => request('DELETE', `/comps/${enc(id)}/boxes/${enc(name)}`),
  putPins: (id, name, kind, pins) =>
    request('PUT', `/comps/${enc(id)}/boxes/${enc(name)}/${kind}`, pins),

  inject: (id, slug) => request('GET', `/comps/${enc(id)}/injects/${enc(slug)}`),
  putInject: (id, slug, meta, body) =>
    request('PUT', `/comps/${enc(id)}/injects/${enc(slug)}`, { meta, body }),
  deleteInject: (id, slug) => request('DELETE', `/comps/${enc(id)}/injects/${enc(slug)}`),
  packet: (id) => request('GET', `/comps/${enc(id)}/packet`),
  putPacket: (id, body) => request('PUT', `/comps/${enc(id)}/packet`, { body }),

  catalog: (params) => request('GET', `/catalog?${new URLSearchParams(params)}`),
  catalogEntry: (name) => request('GET', `/catalog/${enc(name)}`),
  templates: () => request('GET', '/templates'),
  nodes: () => request('GET', '/nodes'),
  putNodes: (body) => request('PUT', '/nodes', body),

  ranges: () => request('GET', '/ranges', undefined, { background: true }),
  rangeBoard: () => request('GET', '/ranges/board', undefined, { background: true }),
  range: (id) => request('GET', `/ranges/${enc(id)}`),
  retireRange: (rangeKey, by = 'dashboard operator') => request('POST', '/ranges/retire', { range: rangeKey, by }),
  studentPortal: (id) => request('GET', `/ranges/${enc(id)}/student-portal`, undefined, { background: true }),
  setStudentPortal: (id, published) => request('PUT', `/ranges/${enc(id)}/student-portal`, { published }),
  rangeDiagnosis: (id) => request('GET', `/ranges/${enc(id)}/diagnosis`),
  competition: (rangeKey) => request('GET', `/competition?range=${enc(rangeKey)}`),

  submitRun: (body) => request('POST', '/runs', body),
  runs: (state) => request('GET', `/runs${state && state !== 'all' ? `?state=${enc(state)}` : ''}`),
  run: (id) => request('GET', `/runs/${enc(id)}`),
  runDiagnosis: (id) => request('GET', `/runs/${enc(id)}/diagnosis`),
  cancelRun: (id) => request('POST', `/runs/${enc(id)}/cancel`),
  pauseRun: (id) => request('POST', `/runs/${enc(id)}/pause`),
  resumeRun: (id) => request('POST', `/runs/${enc(id)}/resume`),
  runLog: (id, since = 0) => request('GET', `/runs/${enc(id)}/log?since=${since || 0}`),
  runEvents: (id, since = 0) => request('GET', `/runs/${enc(id)}/events?since=${since || 0}`),
  runArtifacts: (id) => request('GET', `/runs/${enc(id)}/artifacts`),
  runInventory: (id) => request('GET', `/runs/${enc(id)}/inventory`),
  requests: () => request('GET', '/requests', undefined, { background: true }),
  approveRequest: (id) => request('POST', `/requests/${id}/approve`),
  denyRequest: (id) => request('POST', `/requests/${id}/deny`),
  runArtifactFile: async (id, path) => {
    const res = await fetch(`/api/runs/${enc(id)}/artifacts/file?path=${enc(path)}`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    })
    if (!res.ok) {
      if (res.status === 401) window.dispatchEvent(new CustomEvent('tez-unauthorized'))
      const d = await res.json().catch(() => null)
      throw new Error(d?.detail ? String(d.detail) : `${res.status} ${res.statusText}`)
    }
    return res.blob()
  },
}

export async function streamRunEvents(id, onEvent, { since = 0, signal, onKeepalive } = {}) {
  const res = await fetch(`/api/runs/${enc(id)}/events/stream?since=${since}`, {
    headers: { Accept: 'text/event-stream', Authorization: `Bearer ${getToken()}` },
    signal,
  })
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new CustomEvent('tez-unauthorized'))
    throw new Error(`${res.status} ${res.statusText}`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const frame = buf.slice(0, i)
      buf = buf.slice(i + 2)
      const lines = frame.split('\n')
      if (lines.length && lines.every((l) => !l || l.startsWith(':'))) { onKeepalive?.(); continue }
      const data = lines.filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trim()).join('\n')
      if (data) {
        try { onEvent(JSON.parse(data)) } catch {}
      }
    }
  }
}

export const platformOf = (template) => (/win/i.test(template || '') ? 'windows' : 'linux')

export const kindOf = (box) =>
  box?.in_path ? 'firewall' : platformOf(box?.template)

export const asPin = (p) => (typeof p === 'string' ? { name: p } : p)
