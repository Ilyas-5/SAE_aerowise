-- AeroWise v2 — schéma unique PostgreSQL (PostGIS + pgvector + pg_trgm)

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE SCHEMA IF NOT EXISTS raw;   -- données brutes (staging ETL)
CREATE SCHEMA IF NOT EXISTS app;   -- modèle applicatif

-- unaccent immuable pour pouvoir l'indexer
CREATE OR REPLACE FUNCTION app.f_unaccent(text) RETURNS text AS
$$ SELECT public.unaccent('public.unaccent', $1) $$
LANGUAGE sql IMMUTABLE PARALLEL SAFE;

-- ---------------------------------------------------------------- aéroports
CREATE TABLE IF NOT EXISTS app.aeroports (
    id            serial PRIMARY KEY,
    code_oaci     text UNIQUE NOT NULL,
    code_iata     text,
    nom           text NOT NULL,
    municipalite  text,
    pays          text,
    geom          geometry(Point, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_aeroports_geom ON app.aeroports USING gist (geom);

-- ---------------------------------------------------------------- espèces
-- cd_nom : identifiant TAXREF. Les espèces GBIF absentes de TAXREF reçoivent
-- cd_nom = -speciesKey (négatif) pour éviter toute collision.
CREATE TABLE IF NOT EXISTS app.especes (
    cd_nom            bigint PRIMARY KEY,
    nom_scientifique  text NOT NULL,
    nom_vernaculaire  text,
    regne             text,
    classe            text,
    ordre             text,
    famille           text,
    rang              text,
    masse_g           numeric,
    gregarisme        numeric,      -- 0..1 (facteur famille, cf. etl_07)
    habitat_attirance numeric,      -- 0..1 (attirance milieux type plateforme)
    protege           boolean DEFAULT false,
    statut_protection text,
    description       text,
    url_photo         text,
    score_risque      numeric,      -- 0..100
    embedding         vector(384)
);
CREATE INDEX IF NOT EXISTS idx_especes_sci_trgm
    ON app.especes USING gin (app.f_unaccent(lower(nom_scientifique)) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_especes_vern_trgm
    ON app.especes USING gin (app.f_unaccent(lower(coalesce(nom_vernaculaire,''))) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_especes_classe ON app.especes (classe);

-- ---------------------------------------------------------------- occurrences
CREATE TABLE IF NOT EXISTS app.occurrences (
    id            bigserial PRIMARY KEY,
    gbif_id       bigint UNIQUE,
    cd_nom        bigint REFERENCES app.especes(cd_nom),
    geom          geometry(Point, 4326) NOT NULL,
    date_obs      date,
    incertitude_m numeric,
    source        text DEFAULT 'GBIF'
);
CREATE INDEX IF NOT EXISTS idx_occ_geom  ON app.occurrences USING gist (geom);
CREATE INDEX IF NOT EXISTS idx_occ_geog  ON app.occurrences USING gist ((geom::geography));
CREATE INDEX IF NOT EXISTS idx_occ_cdnom ON app.occurrences (cd_nom);
CREATE INDEX IF NOT EXISTS idx_occ_date  ON app.occurrences (date_obs);

-- ------------------------------------------------- matérialisation spatiale
-- Précalcul occurrence × aéroport × distance jusqu'à RADIUS_MAX_KM.
-- Le rayon affiché (slider UI) est un simple filtre sur distance_m.
CREATE TABLE IF NOT EXISTS app.occurrences_aeroport (
    aeroport_id   int    NOT NULL REFERENCES app.aeroports(id) ON DELETE CASCADE,
    occurrence_id bigint NOT NULL REFERENCES app.occurrences(id) ON DELETE CASCADE,
    distance_m    numeric NOT NULL,
    PRIMARY KEY (aeroport_id, occurrence_id)
);
CREATE INDEX IF NOT EXISTS idx_occaero_dist
    ON app.occurrences_aeroport (aeroport_id, distance_m);
