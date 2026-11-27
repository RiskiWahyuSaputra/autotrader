export async function api(path, method = 'GET', body) {
  const r = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`)
  return data
}

export const fmtPrice = (v) => {
  if (v == null || isNaN(v)) return '—'
  const a = Math.abs(v)
  const d = a >= 1000 ? 2 : a >= 1 ? 4 : a >= 0.01 ? 5 : 8
  return Number(v).toLocaleString('en-US', { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: d })
}
export const fmtUsd = (v, sign = false) => {
  if (v == null || isNaN(v)) return '—'
  const s = sign && v > 0 ? '+' : ''
  return s + Number(v).toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })
}
export const fmtPct = (v, sign = true) => (v == null || isNaN(v) ? '—' : `${sign && v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`)
export const fmtNum = (v, d = 2) => (v == null || isNaN(v) ? '—' : Number(v).toLocaleString('en-US', { maximumFractionDigits: d }))
export const fmtCompact = (v) => (v == null ? '—' : Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 }).format(v))
export const fmtTime = (t) => new Date(t * 1000).toLocaleString('id-ID', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
export const fmtClock = (t) => new Date(t * 1000).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
export const cls = (v) => (v > 0 ? 'up' : v < 0 ? 'down' : '')
export const scoreColor = (s) => (s >= 35 ? 'var(--green)' : s >= 10 ? '#7ee2b8' : s <= -35 ? 'var(--red)' : s <= -10 ? '#f7a1a8' : 'var(--muted)')
