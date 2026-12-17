const BASE = import.meta.env.VITE_API_URL || ''

async function get(path, params = {}) {
  const qs = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== '')
  )
  const res = await fetch(`${BASE}${path}${qs.toString() ? `?${qs}` : ''}`)
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json()
}

export const api = {
  health: () => get('/api/health'),
  qgisFeatures: () => get('/api/qgis/features'),
  aeroports: () => get('/api/aeroports'),
  donnees: (oaci) => get(`/api/aeroports/${oaci}/donnees`),
  rechercher: (params) => get('/api/especes', params),
  fiche: (cdNom) => get(`/api/especes/${cdNom}`),
  stats: (oaci, p) => get(`/api/aeroports/${oaci}/stats`, p),
  statsGlobales: () => get('/api/stats'),
  statsSeries: (p) => get('/api/stats/series', p),
  hexgrid: (oaci, p) => get(`/api/aeroports/${oaci}/hexgrid`, p),
  occurrences: (oaci, p) => get(`/api/aeroports/${oaci}/occurrences`, p),
  chat: (messages) =>
    fetch(`${BASE}/api/agent/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages }),
    }).then(async (r) => {
      if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
      return r.json()
    }),
}

export function exportUrl(oaci, params = {}) {
  const qs = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== '')
  )
  return `/api/aeroports/${oaci}/export.xlsx${qs.toString() ? `?${qs}` : ''}`
}

export const MOIS = ['Jan', 'Fév', 'Mar', 'Avr', 'Mai', 'Juin', 'Juil', 'Août', 'Sep', 'Oct', 'Nov', 'Déc']

export function couleurRisque(s) {
  if (s >= 70) return 'var(--risque-3)'
  if (s >= 50) return 'var(--risque-2)'
  if (s >= 30) return 'var(--risque-1)'
  return 'var(--risque-0)'
}
