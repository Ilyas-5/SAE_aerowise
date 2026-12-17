import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { api } from '../api.js'
import './ExperimentationQGIS.css'

const STYLE = 'https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json'

const VIDE = {
  type: 'FeatureCollection',
  features: [],
}

function DiagnosticRow({ title, status, description, label }) {
  const labels = {
    checking: 'Vérification…',
    ok: 'Connectée',
    warning: 'À vérifier',
    error: 'Indisponible',
    pending: 'À configurer',
  }

  return (
    <div className="qgis-diagnostic-row">
      <span className={`qgis-indicator qgis-indicator--${status}`} />
      <div className="qgis-row-text">
        <strong>{title}</strong>
        <p>{description}</p>
      </div>
      <span className={`qgis-status qgis-status--${status}`}>
        {label || labels[status]}
      </span>
    </div>
  )
}

export default function ExperimentationQGIS() {
  const mapContainer = useRef(null)
  const mapRef = useRef(null)

  const [apiStatus, setApiStatus] = useState('checking')
  const [apiMessage, setApiMessage] = useState('Interrogation du backend AeroWise…')
  const [lastCheck, setLastCheck] = useState(null)

  const [mapReady, setMapReady] = useState(false)
  const [aeroports, setAeroports] = useState([])
  const [selectedAirport, setSelectedAirport] = useState(null)
  const [qgisFeatures, setQgisFeatures] = useState([])
  const [qgisLoading, setQgisLoading] = useState(false)
  const [qgisError, setQgisError] = useState('')
  const [lastQgisRefresh, setLastQgisRefresh] = useState(null)
  const [airportLoading, setAirportLoading] = useState(false)
  const [airportError, setAirportError] = useState('')
  const [lastAirportRefresh, setLastAirportRefresh] = useState(null)

  async function verifierBackend() {
    setApiStatus('checking')
    setApiMessage('Interrogation du backend AeroWise…')

    try {
      const result = await api.health()

      if (result?.status === 'ok') {
        setApiStatus('ok')
        setApiMessage('Le backend AeroWise répond correctement.')
      } else {
        setApiStatus('warning')
        setApiMessage('Le backend répond, mais son statut est inattendu.')
      }
    } catch (error) {
      setApiStatus('error')
      setApiMessage(error.message || 'Impossible de joindre le backend.')
    }

    setLastCheck(new Date())
  }

  async function chargerAeroports() {
    setAirportLoading(true)
    setAirportError('')

    try {
      const result = await api.aeroports()
      const liste = Array.isArray(result?.aeroports) ? result.aeroports : []

      setAeroports(liste)
      setLastAirportRefresh(new Date())
      setSelectedAirport(null)

      if (liste.length === 0) {
        setAirportError('Aucun aéroport n’a été renvoyé par l’API.')
      }
    } catch (error) {
      setAirportError(error.message || 'Impossible de récupérer les aéroports.')
    } finally {
      setAirportLoading(false)
    }
  }

  async function chargerQgisFeatures() {
    setQgisLoading(true)
    setQgisError('')

    try {
      const result = await api.qgisFeatures()
      const features = Array.isArray(result?.features) ? result.features : []

      setQgisFeatures(features.map((feature) => ({
        ...feature,
        properties: {
          ...feature.properties,
          nom: String(feature.properties?.nom ?? '').trim(),
        },
      })))

      setLastQgisRefresh(new Date())
    } catch (error) {
      setQgisError(error.message || 'Impossible de récupérer les données QGIS.')
    } finally {
      setQgisLoading(false)
    }
  }

  useEffect(() => {
    verifierBackend()
    chargerAeroports()
    chargerQgisFeatures()
  }, [])

  // Actualisation périodique des modifications enregistrées dans QGIS.
  useEffect(() => {
    const interval = setInterval(chargerQgisFeatures, 10000)
    return () => clearInterval(interval)
  }, [])

  // Création de la carte indépendante du Dashboard.
  useEffect(() => {
    if (!mapContainer.current) return

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: STYLE,
      center: [3.7, 47.5],
      zoom: 5,
    })

    map.addControl(
      new maplibregl.NavigationControl({ showCompass: false }),
      'top-left'
    )

    map.on('load', () => {
      map.addSource('qgis-aeroports', {
        type: 'geojson',
        data: VIDE,
      })

      map.addSource('qgis-experimentation', {
        type: 'geojson',
        data: VIDE,
      })

      map.addLayer({
        id: 'qgis-aeroports-points',
        type: 'circle',
        source: 'qgis-aeroports',
        paint: {
          'circle-radius': 8,
          'circle-color': '#2e6b4e',
          'circle-stroke-color': '#fcfaf3',
          'circle-stroke-width': 2,
        },
      })

      map.addLayer({
        id: 'qgis-aeroports-labels',
        type: 'symbol',
        source: 'qgis-aeroports',
        layout: {
          'text-field': ['get', 'code_oaci'],
          'text-font': ['Open Sans Bold'],
          'text-size': 11,
          'text-offset': [0, 1.5],
          'text-allow-overlap': true,
        },
        paint: {
          'text-color': '#294536',
          'text-halo-color': '#fcfaf3',
          'text-halo-width': 2,
        },
      })

      map.addLayer({
        id: 'qgis-experimentation-points',
        type: 'circle',
        source: 'qgis-experimentation',
        paint: {
          'circle-radius': 9,
          'circle-color': '#d97732',
          'circle-stroke-color': '#fffefa',
          'circle-stroke-width': 2.5,
        },
      })

      map.addLayer({
        id: 'qgis-experimentation-labels',
        type: 'symbol',
        source: 'qgis-experimentation',
        layout: {
          'text-field': ['get', 'nom'],
          'text-font': ['Open Sans Bold'],
          'text-size': 11,
          'text-offset': [0, 1.5],
          'text-allow-overlap': true,
        },
        paint: {
          'text-color': '#9b4d20',
          'text-halo-color': '#fffefa',
          'text-halo-width': 2,
        },
      })

      map.on('click', 'qgis-aeroports-points', (event) => {
        const properties = event.features?.[0]?.properties
        if (properties) {
          setSelectedAirport({
            code_oaci: properties.code_oaci,
            nom: properties.nom,
            municipalite: properties.municipalite,
            pays: properties.pays,
          })
        }
      })

      map.on('mouseenter', 'qgis-aeroports-points', () => {
        map.getCanvas().style.cursor = 'pointer'
      })

      map.on('mouseleave', 'qgis-aeroports-points', () => {
        map.getCanvas().style.cursor = ''
      })

      setMapReady(true)
    })

    mapRef.current = map

    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Transmission des aéroports de l'API vers la carte.
  useEffect(() => {
    if (!mapReady || !mapRef.current) return

    const source = mapRef.current.getSource('qgis-aeroports')
    if (!source) return

    const valides = aeroports.filter((a) =>
      Number.isFinite(Number(a.lon)) &&
      Number.isFinite(Number(a.lat))
    )

    source.setData({
      type: 'FeatureCollection',
      features: valides.map((a) => ({
        type: 'Feature',
        geometry: {
          type: 'Point',
          coordinates: [Number(a.lon), Number(a.lat)],
        },
        properties: {
          code_oaci: a.code_oaci,
          nom: a.nom,
          municipalite: a.municipalite,
          pays: a.pays,
        },
      })),
    })

    if (valides.length === 1) {
      mapRef.current.flyTo({
        center: [Number(valides[0].lon), Number(valides[0].lat)],
        zoom: 8,
      })
    } else if (valides.length > 1) {
      const premier = valides[0]
      const bounds = new maplibregl.LngLatBounds(
        [Number(premier.lon), Number(premier.lat)],
        [Number(premier.lon), Number(premier.lat)]
      )

      valides.slice(1).forEach((a) => {
        bounds.extend([Number(a.lon), Number(a.lat)])
      })

      mapRef.current.fitBounds(bounds, {
        padding: 75,
        maxZoom: 7,
        duration: 800,
      })
    }
  }, [aeroports, mapReady])

  useEffect(() => {
    if (!mapReady || !mapRef.current) return

    const source = mapRef.current.getSource('qgis-experimentation')
    if (!source) return

    source.setData({
      type: 'FeatureCollection',
      features: qgisFeatures,
    })
  }, [qgisFeatures, mapReady])

  return (
    <section className="qgis-page">
      <header className="qgis-header">
        <span className="qgis-eyebrow">LABORATOIRE · DONNÉES SPATIALES</span>
        <h1>Expérimentation QGIS</h1>
        <p>
          Espace indépendant pour tester les connexions géographiques
          et préparer l'intégration de QGIS dans AeroWise.
        </p>
      </header>

      <div className="qgis-grid">
        <section className="qgis-card">
          <div className="qgis-card-heading">
            <div>
              <span className="qgis-section-number">01 / DIAGNOSTIC</span>
              <h2>État des connexions</h2>
            </div>
            <button
              className="qgis-refresh"
              type="button"
              onClick={verifierBackend}
              disabled={apiStatus === 'checking'}
            >
              ↻ Vérifier
            </button>
          </div>

          <div className="qgis-diagnostic-list">
            <DiagnosticRow
              title="API AeroWise"
              status={apiStatus}
              description={apiMessage}
            />
            <DiagnosticRow
              title="PostgreSQL / PostGIS"
              status="ok"
              label="Vérifié · 3.4.3"
              description="PostGIS est activé dans la base aerowise."
            />
            <DiagnosticRow
              title="QGIS Desktop"
              status="ok"
              label="Écriture testée"
              description="Compte dédié aerowise_qgis : écriture vérifiée dans la couche expérimentale."
            />
            <DiagnosticRow
              title="Flux QGIS → AeroWise"
              status={qgisError ? 'error' : qgisLoading ? 'checking' : 'ok'}
              label={qgisError ? 'Erreur' : qgisLoading ? 'Actualisation…' : 'Lecture GeoJSON'}
              description={`${qgisFeatures.length} entité(s) récupérée(s). Actualisation automatique toutes les 10 secondes.`}
            />
          </div>

          <p className="qgis-last-check">
            Dernière vérification API :{' '}
            {lastCheck
              ? lastCheck.toLocaleTimeString('fr-FR')
              : 'En attente'}
          </p>
        </section>

        <section className="qgis-card">
          <div className="qgis-card-heading">
            <div>
              <span className="qgis-section-number">02 / VISUALISATION</span>
              <h2>Carte expérimentale</h2>
            </div>
            <button
              className="qgis-refresh"
              type="button"
              onClick={() => {
                chargerAeroports()
                chargerQgisFeatures()
              }}
              disabled={airportLoading || qgisLoading}
            >
              {airportLoading || qgisLoading ? 'Chargement…' : '↻ Actualiser'}
            </button>
          </div>

          <div className="qgis-map-placeholder">
            <div
              ref={mapContainer}
              className="qgis-map-canvas"
              aria-label="Carte interactive des aéroports AeroWise"
            />
            {!mapReady && (
              <div className="qgis-map-loading">Chargement de la carte…</div>
            )}
          </div>

          <div className="qgis-map-information">
            <strong>
              {aeroports.length} aéroport(s) récupéré(s) depuis AeroWise
            </strong>
            <p>
              {selectedAirport
                ? `${selectedAirport.code_oaci} — ${selectedAirport.nom} · ${selectedAirport.municipalite}`
                : 'Clique sur un aéroport pour afficher ses informations.'}
            </p>
            {airportError && (
              <p className="qgis-error">{airportError}</p>
            )}
            {lastAirportRefresh && (
              <p className="qgis-last-check">
                Données actualisées à {lastAirportRefresh.toLocaleTimeString('fr-FR')}
              </p>
            )}
          </div>

          <div className="qgis-map-information">
            <strong>{qgisFeatures.length} entité(s) expérimentale(s) QGIS affichée(s)</strong>
            <p>
              {qgisError
                ? qgisError
                : lastQgisRefresh
                  ? `Dernière actualisation : ${lastQgisRefresh.toLocaleTimeString('fr-FR')}`
                  : 'En attente des données QGIS…'}
            </p>
          </div>

          <div className="qgis-airport-list">
            {aeroports.map((a) => (
              <button
                type="button"
                key={a.code_oaci}
                className={
                  selectedAirport?.code_oaci === a.code_oaci
                    ? 'qgis-airport-chip qgis-airport-chip--active'
                    : 'qgis-airport-chip'
                }
                onClick={() => {
                  setSelectedAirport(a)
                  mapRef.current?.flyTo({
                    center: [Number(a.lon), Number(a.lat)],
                    zoom: 9,
                  })
                }}
              >
                {a.code_oaci} · {a.nom}
              </button>
            ))}
          </div>
        </section>
      </div>

      <section className="qgis-next-step">
        <span className="qgis-section-number">03 / PROCHAINE ÉTAPE</span>
        <h2>Afficher les observations d'espèces</h2>
        <p>
          Les aéroports sont maintenant récupérés depuis PostgreSQL.
          La prochaine évolution consistera à afficher progressivement
          les occurrences géographiques, sans charger inutilement
          les 733 778 observations dans le navigateur.
        </p>
      </section>
    </section>
  )
}
