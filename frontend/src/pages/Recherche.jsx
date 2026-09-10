import { useEffect, useRef, useState } from 'react'
import { api, couleurRisque } from '../api.js'

export default function Recherche({ onSelect }) {
  const [q, setQ] = useState('')
  const [classe, setClasse] = useState('')
  const [protegees, setProtegees] = useState(false)
  const [observees, setObservees] = useState(true)
  const [tri, setTri] = useState('pertinence')
  const [resultats, setResultats] = useState(null)
  const [erreur, setErreur] = useState(null)
  const timer = useRef(null)

  useEffect(() => {
    clearTimeout(timer.current)
    const texte = q.trim()
    const filtresActifs = classe || protegees
    if (texte.length < 2 && !filtresActifs) { setResultats(null); setErreur(null); return }
    timer.current = setTimeout(async () => {
      try {
        setErreur(null)
        setResultats(await api.rechercher({
          q: texte.length >= 2 ? texte : null,
          classe: classe || null,
          protegees: protegees || null,
          observees: observees || null,
          tri,
          limit: 30,
        }))
      } catch (e) { setErreur(String(e.message || e)) }
    }, 300)
    return () => clearTimeout(timer.current)
  }, [q, classe, protegees, observees, tri])

  return (
    <div className="page">
      <div className="eyebrow">Référentiel espèces</div>
      <h1>Recherche</h1>
      <p className="sous-titre">Nom vernaculaire ou scientifique (tolérant aux fautes) — ou navigue directement avec les filtres.</p>
      <input className="champ" autoFocus placeholder="Ex. : mouette rieuse, Vanellus vanellus, renard…"
             value={q} onChange={(e) => setQ(e.target.value)} aria-label="Rechercher une espèce" />
      <div className="filtres">
        <select value={classe} onChange={(e) => setClasse(e.target.value)} aria-label="Classe">
          <option value="">Toutes classes</option>
          <option value="Aves">Oiseaux</option>
          <option value="Mammalia">Mammifères</option>
        </select>
        <select value={tri} onChange={(e) => setTri(e.target.value)} aria-label="Tri">
          <option value="pertinence">Tri : pertinence</option>
          <option value="risque">Tri : risque décroissant</option>
          <option value="nom">Tri : nom A→Z</option>
        </select>
        <label className="coche">
          <input type="checkbox" checked={protegees} onChange={(e) => setProtegees(e.target.checked)} />
          Espèces protégées
        </label>
        <label className="coche">
          <input type="checkbox" checked={observees} onChange={(e) => setObservees(e.target.checked)} />
          Observées autour des aéroports
        </label>
      </div>

      {erreur && <div className="vide">Erreur : {erreur}</div>}
      {resultats && resultats.length === 0 && <div className="vide">Aucune espèce ne correspond à ces critères.</div>}
      {resultats && resultats.length > 0 && (
        <div className="resultats">
          {resultats.map((e) => (
            <button key={e.cd_nom} className="carte-espece" onClick={() => onSelect(e.cd_nom)}>
              {e.url_photo
                ? <img src={e.url_photo} alt="" />
                : <span className="sans-photo">{(e.classe || '?').slice(0, 4).toUpperCase()}</span>}
              <span className="noms">
                <div className="nom-vern">{e.nom_vernaculaire || e.nom_scientifique}</div>
                <div className="nom-sci">{e.nom_scientifique} · {e.famille || e.classe || e.regne}</div>
              </span>
              {e.protege && <span className="badge-protege">PROTÉGÉE</span>}
              {e.score_risque != null && (
                <span className="badge-risque" style={{ color: couleurRisque(e.score_risque) }}>
                  {Math.round(e.score_risque)}
                </span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
