import { useEffect, useState } from 'react'
import { api, couleurRisque } from '../api.js'

const km = (m) => (m / 1000).toFixed(1).replace('.', ',') + ' km'

export default function FicheEspece({ cdNom, onRetour }) {
  const [e, setE] = useState(null)
  const [erreur, setErreur] = useState(null)

  useEffect(() => {
    setE(null)
    api.fiche(cdNom).then(setE).catch((err) => setErreur(String(err.message || err)))
  }, [cdNom])

  if (erreur) return <div className="page"><div className="vide">Erreur : {erreur}</div></div>
  if (!e) return <div className="page"><div className="vide">Chargement…</div></div>

  const attributs = [
    ['Classe', e.classe], ['Ordre', e.ordre], ['Famille', e.famille],
    ['Masse', e.masse_g != null ? `${Number(e.masse_g).toLocaleString('fr-FR')} g` : null],
    ['Grégarisme', e.gregarisme != null ? `${Math.round(e.gregarisme * 100)} %` : null],
    ['Statut', e.protege ? (e.statut_protection || 'Protégée') : 'Non protégée'],
  ].filter(([, v]) => v != null)

  return (
    <div className="page">
      <button className="lien-retour" onClick={onRetour}>← Retour à la recherche</button>
      <div className="fiche-entete">
        {e.url_photo && <img src={e.url_photo} alt={e.nom_vernaculaire || e.nom_scientifique} />}
        <div>
          <div className="eyebrow">CD_NOM {e.cd_nom}</div>
          <h1>{e.nom_vernaculaire || e.nom_scientifique}</h1>
          <p className="sous-titre" style={{ marginBottom: 10 }}><i>{e.nom_scientifique}</i></p>
          {e.score_risque != null && (
            <span className="badge-risque" style={{ color: couleurRisque(e.score_risque), fontSize: 14 }}>
              Risque {Math.round(e.score_risque)} / 100
            </span>
          )}
        </div>
      </div>

      <div className="grille-attributs">
        {attributs.map(([cle, valeur]) => (
          <div className="attribut" key={cle}>
            <div className="cle">{cle}</div>
            <div className="valeur">{valeur}</div>
          </div>
        ))}
      </div>

      {e.description && <p className="description">{e.description}</p>}

      {e.aeroports?.length > 0 && (
        <>
          <div className="eyebrow" style={{ marginTop: 26 }}>Présence autour des aéroports</div>
          <table className="presence">
            <thead>
              <tr><th>Aéroport</th><th>Observations</th><th>Distance min.</th><th>Dernière obs.</th></tr>
            </thead>
            <tbody>
              {e.aeroports.map((a) => (
                <tr key={a.code_oaci}>
                  <td>{a.code_oaci} — {a.nom}</td>
                  <td>{a.n_obs}</td>
                  <td style={{ fontFamily: 'var(--font-mono)' }}>{km(a.dist_min_m)}</td>
                  <td>{a.derniere_obs || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}
