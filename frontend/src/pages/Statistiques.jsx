import { useEffect, useMemo, useState } from 'react'
import { api, MOIS, couleurRisque } from '../api.js'

const fr = (n) => Number(n || 0).toLocaleString('fr-FR')
const ANNEE_ACTUELLE = new Date().getFullYear()

// Régression linéaire sur l'évolution annuelle (l'année en cours, incomplète,
// est exclue de l'ajustement mais reste affichée).
function tendance(points) {
  const pts = points.filter((p) => p.annee < ANNEE_ACTUELLE)
  const n = pts.length
  if (n < 4) return null
  const sx = pts.reduce((s, p) => s + p.annee, 0)
  const sy = pts.reduce((s, p) => s + p.n, 0)
  const sxx = pts.reduce((s, p) => s + p.annee * p.annee, 0)
  const sxy = pts.reduce((s, p) => s + p.annee * p.n, 0)
  const den = n * sxx - sx * sx
  if (!den) return null
  const a = (n * sxy - sx * sy) / den
  const b = (sy - a * sx) / n
  const moyenne = sy / n
  const anneeSuiv = Math.max(...points.map((p) => p.annee)) + 1
  return {
    a, b, anneeSuiv,
    prevision: Math.max(0, Math.round(a * anneeSuiv + b)),
    pctAn: moyenne > 0 ? (100 * a) / moyenne : 0,
  }
}

// Diagramme en barres SVG (viewBox fixe, s'étire à 100 % de largeur)
function Barres({ series, hauteur = 210, formatLib = (x) => x, tend = null }) {
  const W = 860, H = hauteur, m = { h: 14, b: 30, g: 46 }
  const max = Math.max(...series.map((s) => s.n), tend ? tend.prevision : 0, 1)
  const zone = { w: W - m.g - 8, h: H - m.h - m.b }
  const bw = zone.w / series.length
  const y = (v) => m.h + zone.h * (1 - v / max)
  const grille = [0.5, 1].map((f) => Math.round(max * f))
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
      {grille.map((v) => (
        <g key={v}>
          <line x1={m.g} x2={W - 8} y1={y(v)} y2={y(v)} stroke="var(--line)" strokeWidth="1" />
          <text x={m.g - 8} y={y(v) + 4} textAnchor="end" fontSize="11"
                fontFamily="var(--font-mono)" fill="var(--muted)">{v >= 10000 ? `${Math.round(v / 1000)}k` : fr(v)}</text>
        </g>
      ))}
      {series.map((s, i) => {
        const enCours = s.annee === ANNEE_ACTUELLE
        return (
          <g key={i}>
            <rect x={m.g + i * bw + bw * 0.14} y={y(s.n)} width={bw * 0.72} height={Math.max(zone.h - (y(s.n) - m.h), 1.5)}
                  rx="3" fill="var(--accent)" opacity={enCours ? 0.4 : 0.85}>
              <title>{`${s.lib} : ${fr(s.n)}${enCours ? ' (année en cours)' : ''}`}</title>
            </rect>
            <text x={m.g + i * bw + bw / 2} y={H - 10} textAnchor="middle" fontSize="11"
                  fontFamily="var(--font-mono)" fill="var(--muted)">{formatLib(s.lib)}</text>
          </g>
        )
      })}
      {tend && (() => {
        const x0 = m.g + bw * 0.5
        const xP = m.g + (series.length + 0.5) * bw
        const y0 = y(Math.max(0, tend.a * series[0].annee + tend.b))
        const yP = y(tend.prevision)
        return (
          <g>
            <line x1={x0} y1={y0} x2={xP} y2={yP} stroke="var(--ink)" strokeWidth="1.6" strokeDasharray="5 4" opacity="0.55" />
            <rect x={m.g + series.length * bw + bw * 0.14} y={yP} width={bw * 0.72}
                  height={Math.max(zone.h - (yP - m.h), 1.5)} rx="3" fill="none"
                  stroke="var(--accent)" strokeWidth="1.6" strokeDasharray="4 3">
              <title>{`Projection ${tend.anneeSuiv} : ~${fr(tend.prevision)}`}</title>
            </rect>
            <text x={m.g + (series.length + 0.5) * bw} y={H - 10} textAnchor="middle" fontSize="11"
                  fontFamily="var(--font-mono)" fill="var(--accent)">{String(tend.anneeSuiv).slice(2)}</text>
          </g>
        )
      })()}
    </svg>
  )
}

export default function Statistiques({ onOuvrirFiche }) {
  const [aeroports, setAeroports] = useState([])
  const [aeroport, setAeroport] = useState('')
  const [classe, setClasse] = useState('')
  const [depuis, setDepuis] = useState('')
  const [s, setS] = useState(null)
  const [erreur, setErreur] = useState(null)
  const [chargement, setChargement] = useState(false)

  useEffect(() => { api.aeroports().then((r) => setAeroports(r.aeroports)).catch(() => {}) }, [])

  useEffect(() => {
    const t = setTimeout(() => {
      setChargement(true)
      api.statsSeries({ aeroport: aeroport || null, classe: classe || null, annee_min: depuis || null })
        .then((r) => { setS(r); setErreur(null) })
        .catch((e) => setErreur(String(e.message || e)))
        .finally(() => setChargement(false))
    }, 250)
    return () => clearTimeout(t)
  }, [aeroport, classe, depuis])

  const annees = useMemo(() => (s?.par_annee || [])
    .filter((a) => a.annee)
    .map((a) => ({ annee: a.annee, n: Number(a.n), lib: String(a.annee).slice(2) })), [s])
  const tend = useMemo(() => tendance(annees), [annees])
  const mois = useMemo(() => Array.from({ length: 12 }, (_, i) => ({
    annee: 0, lib: MOIS[i], n: Number((s?.par_mois || []).find((m) => m.mois === i + 1)?.n || 0),
  })), [s])

  if (erreur) return <div className="page"><div className="vide">Erreur : {erreur}</div></div>

  const t = s?.totaux
  const maxTop = Math.max(...(s?.top_especes || []).map((e) => Number(e.n)), 1)
  const maxAero = Math.max(...(s?.par_aeroport || []).map((a) => Number(a.n)), 1)

  return (
    <div className="page">
      <div className="eyebrow">Analyse de la base</div>
      <h1>Statistiques</h1>
      <p className="sous-titre">Explore les observations avec les filtres — tous les graphiques se recalculent.</p>

      <div className="filtres" style={{ marginBottom: 8 }}>
        <select value={aeroport} onChange={(e) => setAeroport(e.target.value)} aria-label="Aéroport">
          <option value="">Tous les aéroports</option>
          {aeroports.map((a) => <option key={a.code_oaci} value={a.code_oaci}>{a.code_oaci} — {a.nom}</option>)}
        </select>
        <select value={classe} onChange={(e) => setClasse(e.target.value)} aria-label="Classe">
          <option value="">Toutes classes</option>
          <option value="Aves">Oiseaux</option>
          <option value="Mammalia">Mammifères</option>
        </select>
        <select value={depuis} onChange={(e) => setDepuis(e.target.value)} aria-label="Période">
          <option value="">Toutes les années</option>
          {['2000', '2010', '2015', '2020'].map((a) => <option key={a} value={a}>Depuis {a}</option>)}
        </select>
        {chargement && <span className="attente">calcul…</span>}
      </div>

      {t && (
        <div className="tuiles">
          <div className="total"><div className="n">{fr(t.n_obs)}</div><div className="l">Observations</div></div>
          <div className="total"><div className="n">{fr(t.n_especes)}</div><div className="l">Espèces</div></div>
          <div className="total"><div className="n">{fr(t.n_protegees)}</div><div className="l">Protégées</div></div>
          <div className="total"><div className="n">{t.risque_moyen ?? '—'}</div><div className="l">Risque moyen /100</div></div>
        </div>
      )}

      {annees.length > 0 && (
        <>
          <div className="eyebrow" style={{ marginTop: 24 }}>Évolution annuelle &amp; tendance</div>
          {tend && (
            <p className="sous-titre" style={{ marginBottom: 6 }}>
              Tendance {tend.pctAn >= 0 ? '+' : ''}{tend.pctAn.toFixed(1)} % / an ·
              projection {tend.anneeSuiv} : ~{fr(tend.prevision)} observations
              <span style={{ color: 'var(--muted)' }}> — extrapolation linéaire indicative : l'effort
              d'observation varie d'une année à l'autre (biais des données naturalistes).</span>
            </p>
          )}
          <Barres series={annees} tend={tend} />
        </>
      )}

      <div className="eyebrow" style={{ marginTop: 28 }}>Saisonnalité (toutes années confondues)</div>
      <Barres series={mois} hauteur={180} />

      {s?.top_especes?.length > 0 && (
        <>
          <div className="eyebrow" style={{ marginTop: 28 }}>Espèces les plus observées</div>
          {s.top_especes.map((e) => (
            <div className="hbar" key={e.cd_nom} style={{ cursor: 'pointer' }} onClick={() => onOuvrirFiche?.(e.cd_nom)}
                 title="Ouvrir la fiche espèce">
              <span className="lib">{e.nom}</span>
              <div className="piste"><div className="rempli" style={{ width: `${(100 * e.n) / maxTop}%` }} /></div>
              <span className="val" style={{ width: 130 }}>
                {fr(e.n)}
                {e.score_risque != null &&
                  <span style={{ color: couleurRisque(e.score_risque) }}> · r{Math.round(e.score_risque)}</span>}
              </span>
            </div>
          ))}
        </>
      )}

      {!aeroport && s?.par_aeroport?.length > 1 && (
        <>
          <div className="eyebrow" style={{ marginTop: 28 }}>Répartition par aéroport</div>
          {s.par_aeroport.map((a) => (
            <div className="hbar" key={a.code_oaci}>
              <span className="lib">{a.code_oaci} — {a.nom}</span>
              <div className="piste"><div className="rempli" style={{ width: `${(100 * a.n) / maxAero}%` }} /></div>
              <span className="val">{fr(a.n)}</span>
            </div>
          ))}
        </>
      )}
    </div>
  )
}
