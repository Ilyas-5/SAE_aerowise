# AeroWise

Analyse du risque animalier autour des aéroports — application web croisant des observations naturalistes réelles (GBIF) avec un score de dangerosité par espèce.

> Projet SAE — BUT Informatique, parcours Administration, Gestion et Exploitation des Données.
> Repris et poursuivi par : *[Ton nom]*, *[Coéquipier 1]*, *[Coéquipier 2]*.
> Version initiale : Ridwan MOHAMED, Loïc BOUVIL, Ilyes DAABAK (Août 2026).

## Le projet

Les collisions entre la faune et les aéronefs (« péril animalier ») sont un enjeu de sécurité aérienne. AeroWise propose :

- une carte de chaleur du risque à rayon réglable (5 à 50 km) autour des aéroports,
- une recherche d'espèces avec fiches détaillées,
- un tableau de bord statistique filtrable,
- un export Excel,
- un assistant IA capable d'interroger la base en langage naturel (agent à outils, pas un RAG documentaire).

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        GBIF[GBIF]
        TAXREF[TAXREF]
        AVONET[AVONET]
        OSM[OpenStreetMap]
    end
    Sources --> ETL[Pipeline ETL Python<br/>11 scripts idempotents]
    ETL --> DB[(PostgreSQL 16<br/>PostGIS + pgvector + pg_trgm)]
    DB --> API[API FastAPI]
    API --> Client[Client React<br/>MapLibre + deck.gl]
    API --> Agent[Agent IA<br/>SSE streaming]
```

Une seule base PostgreSQL pour le relationnel, le spatial (PostGIS) et le vectoriel (pgvector) : les jointures directes entre recherche sémantique, SQL et géométrie sont possibles proprement, sans synchroniser plusieurs bases.

## Stack technique

| Brique | Techno |
|---|---|
| Base de données | PostgreSQL 16, PostGIS, pgvector, pg_trgm, unaccent |
| Backend | FastAPI (Python) |
| Frontend | React, MapLibre GL, deck.gl |
| Agent IA | API compatible OpenAI (OpenAI, Mistral, Groq, Ollama) |
| Déploiement | Docker / docker-compose (3 Dockerfile : db, backend, frontend) |

## Installation rapide

Deux modes possibles — voir [`docs/guide-installation.pdf`](docs/guide-installation.pdf) pour le détail complet.

**Mode A — développement** (base en Docker, API et client en local avec rechargement à chaud) :
```bash
docker compose up -d db
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload
cd ../frontend && npm install && npm run dev
```

**Mode B — tout Docker** (une commande, idéal pour une démo) :
```bash
docker compose --profile app up -d --build
```
- Application : http://localhost:8080
- API + doc Swagger : http://localhost:8000/docs

### Restaurer les données sans refaire l'extraction GBIF

Un dump de base est fourni dans `database/aerowise.dump` :
```bash
docker compose up -d db
docker cp database/aerowise.dump aerowise-db:/tmp/
docker exec aerowise-db pg_restore -U aerowise -d aerowise --clean --if-exists --no-owner /tmp/aerowise.dump
```
Sans clé OpenAI dans le `.env`, tout fonctionne sauf l'assistant IA.

## Structure du dépôt

```
aerowise/
├── backend/          # API FastAPI
├── frontend/          # Client React
├── db/                # Dockerfile + scripts d'init (schéma, rôle lecture seule)
├── etl/               # Pipeline d'extraction/enrichissement (11 scripts)
├── database/          # Dump PostgreSQL (aerowise.dump) + schéma lisible
├── docs/               # Rapport technique, guide d'installation
├── docker-compose.yml
├── .env.example
└── README.md
```

## Équipe

| Rôle | Personne |
|---|---|
| — | *[Ton nom]* |
| — | *[Coéquipier 1]* |
| — | *[Coéquipier 2]* |

## Limites connues (assumées par le projet)

- Biais d'échantillonnage des données naturalistes (on observe là où vont les observateurs).
- Score de risque v1 non calibré (validation prévue via la FAA Wildlife Strike Database).
- Pas de dimension verticale (altitude de vol) ni de contexte d'occupation du sol.

## Licence

*À définir par l'équipe.*
