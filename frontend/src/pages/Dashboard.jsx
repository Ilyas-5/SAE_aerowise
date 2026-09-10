import { useEffect, useMemo, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { MapboxOverlay } from '@deck.gl/mapbox'
import { HeatmapLayer } from '@deck.gl/aggregation-layers'
import { ScatterplotLayer } from '@deck.gl/layers'
import { api, MOIS, couleurRisque, exportUrl } from '../api.js'

// Toutes les occurrences du rayon max sont chargées UNE fois par aéroport ;
// filtres et rendu (heatmap pondérée par le risque) sont côté client.
// Clic sur la carte = détail des observations de la zone cliquée.

function cercle(lon, lat, rayonKm, n = 96) {
  const R = 6371, d = rayonKm / R
  const lat1 = (lat * Math.PI) / 180, lon1 = (lon * Math.PI) / 180
  const coords = []
  for (let i = 0; i <= n; i++) {
    const brg = (2 * Math.PI * i) / n
    const lat2 = Math.asin(Math.sin(lat1) * Math.cos(d) + Math.cos(lat1) * Math.sin(d) * Math.cos(brg))
    const lon2 = lon1 + Math.atan2(
      Math.sin(brg) * Math.sin(d) * Math.cos(lat1),
      Math.cos(d) - Math.sin(lat1) * Math.sin(lat2)
    )
    coords.push([(lon2 * 180) / Math.PI, (lat2 * 180) / Math.PI])
  }
  return coords
}

const distM = (lon1, lat1, lon2, lat2) => {
  const x = (lon2 - lon1) * Math.cos(((lat1 + lat2) / 2) * Math.PI / 180)
  const y = lat2 - lat1
  return Math.sqrt(x * x + y * y) * 111_320
}

// Fond Voyager : la version VECTORIELLE (GL) de Carto reste libre d'accès,
// contrairement aux tuiles raster qui exigent désormais une clé API.
const STYLE = 'https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json'

const VIDE = { type: 'FeatureCollection', features: [] }
const HEAT_COULEURS = [
  [103, 157, 112, 0], [103, 157, 112, 120], [192, 145, 46, 165],
  [194, 98, 46, 205], [168, 53, 47, 235], [122, 32, 28, 255],
]
const ANNEES = ['2000', '2010', '2015', '2020', '2023']
const couleurPointRisque = (r) =>
  r >= 70 ? [168, 53, 47, 235] : r >= 50 ? [194, 98, 46, 235] :
  r >= 30 ? [192, 145, 46, 235] : [103, 157, 112, 235]

export default function Dashboard({ onOuvrirFiche }) {
  const conteneur = useRef(null)
  const carte = useRef(null)
  const overlay = useRef(null)
  const donneesRef = useRef(null)
  const idxRef = useRef([])
  const [prete, setPrete] = useState(false)

  const [aeroports, setAeroports] = useState([])
  const [rayonMax, setRayonMax] = useState(50)
  const [oaci, setOaci] = useState(null)
  const [rayon, setRayon] = useState(13)
  const [mois, setMois] = useState('')
  const [anneeMin, setAnneeMin] = useState('')
  const [especeSel, setEspeceSel] = useState(null)
  const [zone, setZone] = useState(null)
  const [donnees, setDonnees] = useState(null)
  const [chargement, setChargement] = useState(false)
  const [vueCarte, setVueCarte] = useState({ zoom: 9, bornes: null })

  const aeroport = aeroports.find((a) => a.code_oaci === oaci)
  donneesRef.current = donnees

  // ------------------------------------------------------------------ carte
  useEffect(() => {
    const m = new maplibregl.Map({ container: conteneur.current, style: STYLE, center: [2.55, 49.0], zoom: 9 })
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left')

    const ov = new MapboxOverlay({
      layers: [],
      getTooltip: ({ object }) => {
        if (!object || !object.nom) return null
        return {
          html: `<b>${object.nom}</b><br/>risque ${Math.round(object.r)} · à ${(object.d / 1000).toFixed(1)} km de l'aéroport`,
          style: { background: '#fcfaf3', color: '#20261f', border: '1px solid #e1d9c6', borderRadius: '8px', fontSize: '12px' },
        }
      },
    })
    m.addControl(ov)
    overlay.current = ov

    m.on('load', () => {
      m.addSource('anneaux', { type: 'geojson', data: VIDE })
      m.addSource('zone', { type: 'geojson', data: VIDE })
      m.addSource('emprises', { type: 'geojson', data: VIDE })
      m.addLayer({
        id: 'emprise-fond', type: 'fill', source: 'emprises',
        paint: { 'fill-color': '#2e6b4e', 'fill-opacity': 0.07 },
      })
      m.addLayer({
        id: 'emprise-trait', type: 'line', source: 'emprises',
        paint: { 'line-color': '#2e6b4e', 'line-width': 1.6, 'line-opacity': 0.65 },
      })
      m.addLayer({
        id: 'anneau-oaci', type: 'line', source: 'anneaux',
        filter: ['==', ['get', 'type'], 'oaci'],
        paint: { 'line-color': '#8b8f7c', 'line-width': 1.3, 'line-dasharray': [3, 3] },
      })
      m.addLayer({
        id: 'anneau-courant', type: 'line', source: 'anneaux',
        filter: ['==', ['get', 'type'], 'courant'],
        paint: { 'line-color': '#2e6b4e', 'line-width': 2 },
      })
      m.addLayer({
        id: 'zone-cercle', type: 'line', source: 'zone',
        paint: { 'line-color': '#20261f', 'line-width': 1.6, 'line-dasharray': [2, 2] },
      })
      setPrete(true)
    })

    // clic → détail des observations autour du point cliqué (~45 px)
    m.on('click', (ev) => {
      const dn = donneesRef.current
      if (!dn) return
      const { lng, lat } = ev.lngLat
      const mParPixel = (156543.03392 * Math.cos((lat * Math.PI) / 180)) / 2 ** m.getZoom()
      const rayonCapture = Math.max(45 * mParPixel, 120)

      const parEspece = new Map()
      let nObs = 0
      for (const i of idxRef.current) {
        if (distM(lng, lat, dn.lon[i], dn.lat[i]) > rayonCapture) continue
        nObs += 1
        const cd = dn.cd[i]
        let e = parEspece.get(cd)
        if (!e) { e = { cd, n: 0 }; parEspece.set(cd, e) }
        e.n += 1
      }
      if (!nObs) { setZone(null); m.getSource('zone').setData(VIDE); return }

      const liste = [...parEspece.values()]
        .map((v) => ({ ...v, ...(dn.especes[v.cd] || { nom: '?', r: 0, p: false }) }))
        .sort((a, b) => (b.r - a.r) || (b.n - a.n))
      setZone({ nObs, nEsp: liste.length, especes: liste.slice(0, 12), rayonM: Math.round(rayonCapture) })
      m.getSource('zone').setData({
        type: 'FeatureCollection',
        features: [{ type: 'Feature', properties: {},
                     geometry: { type: 'LineString', coordinates: cercle(lng, lat, rayonCapture / 1000) } }],
      })
    })

    m.on('moveend', () => {
      const b = m.getBounds()
      setVueCarte({ zoom: m.getZoom(),
                    bornes: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()] })
    })

    carte.current = m
    return () => m.remove()
  }, [])

  // -------------------------------------------------------------- aéroports
  useEffect(() => {
    api.aeroports().then(({ aeroports: liste, rayon_max_km }) => {
      setAeroports(liste)
      setRayonMax(rayon_max_km)
      if (liste.length) setOaci(liste[0].code_oaci)
    }).catch(() => setAeroports([]))
  }, [])

  // chargement unique des occurrences (rayon max) de l'aéroport sélectionné
  useEffect(() => {
    if (!oaci) return
    let annule = false
    setChargement(true)
    setDonnees(null)
    setZone(null)
    setEspeceSel(null)
    api.donnees(oaci)
      .then((d) => { if (!annule) setDonnees(d) })
      .catch(console.error)
      .finally(() => { if (!annule) setChargement(false) })
    return () => { annule = true }
  }, [oaci])

  // emprises aéroportuaires (une fois les aéroports chargés)
  useEffect(() => {
    if (!prete || !aeroports.length) return
    carte.current.getSource('emprises').setData({
      type: 'FeatureCollection',
      features: aeroports
        .filter((a) => a.emprise)
        .map((a) => ({ type: 'Feature', properties: { oaci: a.code_oaci },
                       geometry: JSON.parse(a.emprise) })),
    })
  }, [prete, aeroports])

  // recentrage + anneaux
  useEffect(() => {
    if (!prete || !aeroport) return
    const m = carte.current
    m.flyTo({ center: [aeroport.lon, aeroport.lat], zoom: rayon > 30 ? 8.4 : rayon > 16 ? 9 : 9.8 })
    m.getSource('anneaux').setData({
      type: 'FeatureCollection',
      features: [
        { type: 'Feature', properties: { type: 'oaci' },
          geometry: { type: 'LineString', coordinates: cercle(aeroport.lon, aeroport.lat, 13) } },
        { type: 'Feature', properties: { type: 'courant' },
          geometry: { type: 'LineString', coordinates: cercle(aeroport.lon, aeroport.lat, rayon) } },
      ],
    })
  }, [prete, aeroport, rayon])

  // ------------------------------------------ filtrage instantané (mémoïsé)
  const idxBase = useMemo(() => {
    if (!donnees) return []
    const res = [], rm = rayon * 1000, mo = mois ? Number(mois) : 0, an = anneeMin ? Number(anneeMin) : 0
    for (let i = 0; i < donnees.d.length; i++) {
      if (donnees.d[i] > rm) continue
      if (mo && donnees.m[i] !== mo) continue
      if (an && donnees.a[i] < an) continue
      res.push(i)
    }
    return res
  }, [donnees, rayon, mois, anneeMin])
  idxRef.current = idxBase

  const stats = useMemo(() => {
    if (!donnees) return null
    const parEspece = new Map()
    for (const i of idxBase) {
      const cd = donnees.cd[i]
      let e = parEspece.get(cd)
      if (!e) { e = { cd, n: 0, dmin: Infinity }; parEspece.set(cd, e) }
      e.n += 1
      if (donnees.d[i] < e.dmin) e.dmin = donnees.d[i]
    }
    const liste = [...parEspece.values()].map((v) => ({ ...v, ...(donnees.especes[v.cd] || { nom: '?', r: 0, p: false }) }))
    liste.sort((a, b) => (b.r - a.r) || (b.n - a.n))
    return {
      nOcc: idxBase.length,
      nEsp: liste.length,
      nProt: liste.filter((e) => e.p).length,
      nRisque: liste.filter((e) => e.r >= 60).length,
      especes: liste.slice(0, 40),
    }
  }, [donnees, idxBase])

  const ZOOM_POINTS = 11.4

  // à fort zoom : les observations visibles dans la vue, en points individuels
  const pointsVue = useMemo(() => {
    if (!donnees || especeSel != null || vueCarte.zoom < ZOOM_POINTS || !vueCarte.bornes) return null
    const [o, su, e, n] = vueCarte.bornes
    const mx = (e - o) * 0.2, my = (n - su) * 0.2
    const res = []
    for (const i of idxBase) {
      const x = donnees.lon[i], y = donnees.lat[i]
      if (x < o - mx || x > e + mx || y < su - my || y > n + my) continue
      const meta = donnees.especes[donnees.cd[i]]
      res.push({ position: [x, y], nom: meta?.nom || '?', r: meta?.r || 0, d: donnees.d[i] })
      if (res.length >= 20000) break
    }
    return res
  }, [donnees, idxBase, especeSel, vueCarte])

  // points de l'espèce isolée (objets simples → rendu et tooltip fiables)
  const pointsEspece = useMemo(() => {
    if (!donnees || especeSel == null) return null
    const meta = donnees.especes[especeSel] || { nom: '?', r: 0 }
    const res = []
    for (const i of idxBase) {
      if (donnees.cd[i] !== especeSel) continue
      res.push({ position: [donnees.lon[i], donnees.lat[i]], nom: meta.nom, r: meta.r, d: donnees.d[i] })
    }
    return res
  }, [donnees, idxBase, especeSel])

  // ------------------------------------------------------- couches deck.gl
  useEffect(() => {
    if (!overlay.current || !donnees) { overlay.current?.setProps({ layers: [] }); return }
    const { lon, lat, cd, especes } = donnees
    const couches = []
    if (pointsEspece) {
      couches.push(new ScatterplotLayer({
        id: 'espece',
        data: pointsEspece,
        getPosition: (p) => p.position,
        getFillColor: [46, 107, 78, 225],
        getLineColor: [252, 250, 243, 255],
        lineWidthMinPixels: 1.2,
        stroked: true,
        radiusMinPixels: 3.5,
        radiusMaxPixels: 8,
        pickable: true,
      }))
    } else if (pointsVue) {
      couches.push(new ScatterplotLayer({
        id: 'obs',
        data: pointsVue,
        getPosition: (p) => p.position,
        getFillColor: (p) => couleurPointRisque(p.r),
        getLineColor: [252, 250, 243, 255],
        lineWidthMinPixels: 1,
        stroked: true,
        radiusMinPixels: 3,
        radiusMaxPixels: 7,
        pickable: true,
      }))
    } else {
      // le rayon en pixels suit le zoom : sans cela, la chaleur « disparaît »
      // en zoomant (points trop écartés pour dépasser le seuil de rendu)
      const rp = Math.min(58, 26 + Math.max(0, (vueCarte.zoom - 8)) * 9)
      couches.push(new HeatmapLayer({
        id: 'heat',
        data: idxBase,
        getPosition: (i) => [lon[i], lat[i]],
        getWeight: (i) => Math.max(especes[cd[i]]?.r || 0, 5),
        radiusPixels: rp,
        intensity: 1.2,
        threshold: 0.02,
        colorRange: HEAT_COULEURS,
      }))
    }
    overlay.current.setProps({ layers: couches })
  }, [donnees, idxBase, pointsEspece, pointsVue, vueCarte.zoom])

  const choisirEspece = (cdNom) => setEspeceSel(especeSel === cdNom ? null : Number(cdNom))
  const fermerZone = () => { setZone(null); carte.current?.getSource('zone')?.setData(VIDE) }

  const especeIsolee = especeSel != null && donnees ? donnees.especes[especeSel] : null

  return (
    <div className="dash">
      <div className="barre-outils">
        <div>
          <label htmlFor="sel-aero">Aéroport</label>
          <select id="sel-aero" value={oaci || ''} onChange={(e) => setOaci(e.target.value)}>
            {aeroports.map((a) => (
              <option key={a.code_oaci} value={a.code_oaci}>{a.code_oaci} — {a.nom}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="sel-rayon">Rayon<span className="valeur-rayon">{rayon} km{rayon === 13 ? ' · OACI' : ''}</span></label>
          <input id="sel-rayon" type="range" min="5" max={rayonMax} step="1"
                 value={rayon} onChange={(e) => setRayon(Number(e.target.value))} style={{ width: 170 }} />
        </div>
        <div>
          <label htmlFor="sel-mois">Saison (toutes années)</label>
          <select id="sel-mois" value={mois} onChange={(e) => setMois(e.target.value)}>
            <option value="">Année entière</option>
            {MOIS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="sel-annee">Période</label>
          <select id="sel-annee" value={anneeMin} onChange={(e) => setAnneeMin(e.target.value)}>
            <option value="">Toutes les années</option>
            {ANNEES.map((a) => <option key={a} value={a}>Depuis {a}</option>)}
          </select>
        </div>
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 14 }}>
          {chargement
            ? <span className="attente">chargement des observations…</span>
            : donnees && <span className="attente">{donnees.d.length.toLocaleString('fr-FR')} obs chargées</span>}
          {oaci && (
            <a className="btn-export"
               href={exportUrl(oaci, { rayon_km: rayon, mois: mois || null, annee_min: anneeMin || null })}>
              Exporter .xlsx
            </a>
          )}
        </div>
      </div>

      <div className="dash-corps">
        <div className="carte" ref={conteneur}>
          <div className="legende">
            {!especeIsolee && vueCarte.zoom >= ZOOM_POINTS ? (
              <>
                <b>Observations individuelles</b> — chaque point est une observation,
                colorée par le risque de l'espèce (survol = détail).
                Zoom arrière pour revenir à la vue chaleur.
              </>
            ) : especeIsolee ? (
              <>
                <b style={{ color: 'var(--ink)' }}>{especeIsolee.nom}</b> — chaque point est une
                observation. Re-cliquer sur l'espèce dans le panneau pour revenir à la vue globale.
              </>
            ) : (
              <>
                <b style={{ color: 'var(--ink)' }}>Concentration du risque</b>
                <div className="barre" />
                <div className="bornes"><span>faible</span><span>élevée</span></div>
                intensité = nombre d'observations × dangerosité des espèces ·
                cliquer sur la carte pour le détail d'une zone
              </>
            )}
          </div>
        </div>

        <aside className="panneau">
          {stats && (
            <div className="totaux">
              <div className="total"><div className="n">{stats.nOcc.toLocaleString('fr-FR')}</div><div className="l">Observations</div></div>
              <div className="total"><div className="n">{stats.nEsp}</div><div className="l">Espèces</div></div>
              <div className="total"><div className="n">{stats.nRisque}</div><div className="l">Risque ≥ 60</div></div>
              <div className="total"><div className="n">{stats.nProt}</div><div className="l">Protégées</div></div>
            </div>
          )}

          {zone && (
            <div className="zone-bloc">
              <div className="zone-entete">
                <span className="titre">Zone sélectionnée</span>
                <button className="fermer" onClick={fermerZone} aria-label="Fermer">✕</button>
              </div>
              <div className="zone-sous">{zone.nObs.toLocaleString('fr-FR')} obs · {zone.nEsp} espèces · rayon ≈ {zone.rayonM} m</div>
              {zone.especes.map((e) => (
                <div key={e.cd} style={{ display: 'flex', alignItems: 'center' }}>
                  <button className="ligne-espece" onClick={() => choisirEspece(e.cd)}
                          title="Isoler cette espèce sur la carte">
                    <span className="badge-risque" style={{ color: couleurRisque(e.r) }}>{Math.round(e.r)}</span>
                    <span className="infos">
                      <div className="n1">{e.nom}{e.p ? ' ✦' : ''}</div>
                      <div className="n2">{e.n} obs dans la zone</div>
                    </span>
                  </button>
                  <button className="fiche-btn" onClick={() => onOuvrirFiche(Number(e.cd))} title="Ouvrir la fiche">ℹ</button>
                </div>
              ))}
            </div>
          )}

          <div className="eyebrow">Espèces par risque décroissant</div>
          {stats?.especes.map((e) => (
            <div key={e.cd} style={{ display: 'flex', alignItems: 'center' }}>
              <button className={`ligne-espece ${especeSel === Number(e.cd) ? 'actif' : ''}`}
                      onClick={() => choisirEspece(e.cd)}
                      title="Isoler cette espèce sur la carte">
                <span className="badge-risque" style={{ color: couleurRisque(e.r) }}>{Math.round(e.r)}</span>
                <span className="infos">
                  <div className="n1">{e.nom}{e.p ? ' ✦' : ''}</div>
                  <div className="n2">{e.n} obs · min {(e.dmin / 1000).toFixed(1)} km</div>
                </span>
              </button>
              <button className="fiche-btn" onClick={() => onOuvrirFiche(Number(e.cd))} title="Ouvrir la fiche">ℹ</button>
            </div>
          ))}
          <p className="note-donnees">
            Filtres calculés côté client : slider et sélecteurs sont instantanés.
            Données naturalistes opportunistes (GBIF) : l'absence d'observation
            n'implique pas l'absence de l'espèce. ✦ espèce protégée.
          </p>
        </aside>
      </div>
    </div>
  )
}
