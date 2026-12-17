import { useState } from 'react'
import Recherche from './pages/Recherche.jsx'
import FicheEspece from './pages/FicheEspece.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Chat from './pages/Chat.jsx'
import Statistiques from './pages/Statistiques.jsx'
import ExperimentationQGIS from './pages/ExperimentationQGIS.jsx'

const VUES = [
  { id: 'recherche', label: 'Recherche' },
  { id: 'carte', label: 'Carte du risque' },
  { id: 'stats', label: 'Statistiques' },
  { id: 'assistant', label: 'Assistant' },
  { id: 'qgis', label: 'Expérimentation QGIS' },
]

export default function App() {
  const [vue, setVue] = useState('carte')
  const [ficheCdNom, setFicheCdNom] = useState(null)

  const ouvrirFiche = (cdNom) => { setFicheCdNom(cdNom); setVue('recherche') }

  return (
    <div className="layout">
      <aside className="rail">
        <div className="brand"><span className="beacon" aria-hidden="true" />AEROWISE</div>
        <div className="brand-sub">RISQUE AVIAIRE · v2</div>
        <nav>
          {VUES.map((v) => (
            <button key={v.id} className={vue === v.id ? 'actif' : ''}
                    onClick={() => { setVue(v.id); if (v.id !== 'recherche') setFicheCdNom(null) }}>
              {v.label}
            </button>
          ))}
        </nav>
        <div className="pied">
          PÉRIMÈTRE OACI 13 KM<br />
          DONNÉES GBIF · TAXREF<br />
          PROJET UNIVERSITAIRE
        </div>
      </aside>
      <main className="contenu">
        {vue === 'recherche' && (ficheCdNom
          ? <FicheEspece cdNom={ficheCdNom} onRetour={() => setFicheCdNom(null)} />
          : <Recherche onSelect={setFicheCdNom} />)}
        {vue === 'carte' && <Dashboard onOuvrirFiche={ouvrirFiche} />}
        {vue === 'stats' && <Statistiques onOuvrirFiche={ouvrirFiche} />}
        {vue === 'assistant' && <Chat />}
        {vue === 'qgis' && <ExperimentationQGIS />}
      </main>
    </div>
  )
}
