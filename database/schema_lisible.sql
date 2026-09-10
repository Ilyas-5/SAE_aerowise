--
-- PostgreSQL database dump
--

-- Dumped from database version 16.15 (Debian 16.15-1.pgdg11+2)
-- Dumped by pg_dump version 16.4 (Debian 16.4-1.pgdg110+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: app; Type: SCHEMA; Schema: -; Owner: aerowise
--

CREATE SCHEMA app;


ALTER SCHEMA app OWNER TO aerowise;

--
-- Name: raw; Type: SCHEMA; Schema: -; Owner: aerowise
--

CREATE SCHEMA raw;


ALTER SCHEMA raw OWNER TO aerowise;

--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


--
-- Name: postgis; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public;


--
-- Name: EXTENSION postgis; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION postgis IS 'PostGIS geometry and geography spatial types and functions';


--
-- Name: unaccent; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public;


--
-- Name: EXTENSION unaccent; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION unaccent IS 'text search dictionary that removes accents';


--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';


--
-- Name: f_unaccent(text); Type: FUNCTION; Schema: app; Owner: aerowise
--

CREATE FUNCTION app.f_unaccent(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $_$ SELECT public.unaccent('public.unaccent', $1) $_$;


ALTER FUNCTION app.f_unaccent(text) OWNER TO aerowise;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: aeroports; Type: TABLE; Schema: app; Owner: aerowise
--

CREATE TABLE app.aeroports (
    id integer NOT NULL,
    code_oaci text NOT NULL,
    code_iata text,
    nom text NOT NULL,
    municipalite text,
    pays text,
    geom public.geometry(Point,4326) NOT NULL,
    emprise public.geometry(MultiPolygon,4326)
);


ALTER TABLE app.aeroports OWNER TO aerowise;

--
-- Name: aeroports_id_seq; Type: SEQUENCE; Schema: app; Owner: aerowise
--

CREATE SEQUENCE app.aeroports_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE app.aeroports_id_seq OWNER TO aerowise;

--
-- Name: aeroports_id_seq; Type: SEQUENCE OWNED BY; Schema: app; Owner: aerowise
--

ALTER SEQUENCE app.aeroports_id_seq OWNED BY app.aeroports.id;


--
-- Name: especes; Type: TABLE; Schema: app; Owner: aerowise
--

CREATE TABLE app.especes (
    cd_nom bigint NOT NULL,
    nom_scientifique text NOT NULL,
    nom_vernaculaire text,
    regne text,
    classe text,
    ordre text,
    famille text,
    rang text,
    masse_g numeric,
    gregarisme numeric,
    habitat_attirance numeric,
    protege boolean DEFAULT false,
    statut_protection text,
    description text,
    url_photo text,
    score_risque numeric,
    embedding public.vector(384)
);


ALTER TABLE app.especes OWNER TO aerowise;

--
-- Name: occurrences; Type: TABLE; Schema: app; Owner: aerowise
--

CREATE TABLE app.occurrences (
    id bigint NOT NULL,
    gbif_id bigint,
    cd_nom bigint,
    geom public.geometry(Point,4326) NOT NULL,
    date_obs date,
    incertitude_m numeric,
    source text DEFAULT 'GBIF'::text
);


ALTER TABLE app.occurrences OWNER TO aerowise;

--
-- Name: occurrences_aeroport; Type: TABLE; Schema: app; Owner: aerowise
--

CREATE TABLE app.occurrences_aeroport (
    aeroport_id integer NOT NULL,
    occurrence_id bigint NOT NULL,
    distance_m numeric NOT NULL
);


ALTER TABLE app.occurrences_aeroport OWNER TO aerowise;

--
-- Name: occurrences_id_seq; Type: SEQUENCE; Schema: app; Owner: aerowise
--

CREATE SEQUENCE app.occurrences_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE app.occurrences_id_seq OWNER TO aerowise;

--
-- Name: occurrences_id_seq; Type: SEQUENCE OWNED BY; Schema: app; Owner: aerowise
--

ALTER SEQUENCE app.occurrences_id_seq OWNED BY app.occurrences.id;


--
-- Name: aeroports id; Type: DEFAULT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.aeroports ALTER COLUMN id SET DEFAULT nextval('app.aeroports_id_seq'::regclass);


--
-- Name: occurrences id; Type: DEFAULT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences ALTER COLUMN id SET DEFAULT nextval('app.occurrences_id_seq'::regclass);


--
-- Name: aeroports aeroports_code_oaci_key; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.aeroports
    ADD CONSTRAINT aeroports_code_oaci_key UNIQUE (code_oaci);


--
-- Name: aeroports aeroports_pkey; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.aeroports
    ADD CONSTRAINT aeroports_pkey PRIMARY KEY (id);


--
-- Name: especes especes_pkey; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.especes
    ADD CONSTRAINT especes_pkey PRIMARY KEY (cd_nom);


--
-- Name: occurrences_aeroport occurrences_aeroport_pkey; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences_aeroport
    ADD CONSTRAINT occurrences_aeroport_pkey PRIMARY KEY (aeroport_id, occurrence_id);


--
-- Name: occurrences occurrences_gbif_id_key; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences
    ADD CONSTRAINT occurrences_gbif_id_key UNIQUE (gbif_id);


--
-- Name: occurrences occurrences_pkey; Type: CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences
    ADD CONSTRAINT occurrences_pkey PRIMARY KEY (id);


--
-- Name: idx_aeroports_geom; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_aeroports_geom ON app.aeroports USING gist (geom);


--
-- Name: idx_especes_classe; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_especes_classe ON app.especes USING btree (classe);


--
-- Name: idx_especes_sci_trgm; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_especes_sci_trgm ON app.especes USING gin (app.f_unaccent(lower(nom_scientifique)) public.gin_trgm_ops);


--
-- Name: idx_especes_vern_trgm; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_especes_vern_trgm ON app.especes USING gin (app.f_unaccent(lower(COALESCE(nom_vernaculaire, ''::text))) public.gin_trgm_ops);


--
-- Name: idx_occ_cdnom; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_occ_cdnom ON app.occurrences USING btree (cd_nom);


--
-- Name: idx_occ_date; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_occ_date ON app.occurrences USING btree (date_obs);


--
-- Name: idx_occ_geog; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_occ_geog ON app.occurrences USING gist (((geom)::public.geography));


--
-- Name: idx_occ_geom; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_occ_geom ON app.occurrences USING gist (geom);


--
-- Name: idx_occaero_dist; Type: INDEX; Schema: app; Owner: aerowise
--

CREATE INDEX idx_occaero_dist ON app.occurrences_aeroport USING btree (aeroport_id, distance_m);


--
-- Name: occurrences_aeroport occurrences_aeroport_aeroport_id_fkey; Type: FK CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences_aeroport
    ADD CONSTRAINT occurrences_aeroport_aeroport_id_fkey FOREIGN KEY (aeroport_id) REFERENCES app.aeroports(id) ON DELETE CASCADE;


--
-- Name: occurrences_aeroport occurrences_aeroport_occurrence_id_fkey; Type: FK CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences_aeroport
    ADD CONSTRAINT occurrences_aeroport_occurrence_id_fkey FOREIGN KEY (occurrence_id) REFERENCES app.occurrences(id) ON DELETE CASCADE;


--
-- Name: occurrences occurrences_cd_nom_fkey; Type: FK CONSTRAINT; Schema: app; Owner: aerowise
--

ALTER TABLE ONLY app.occurrences
    ADD CONSTRAINT occurrences_cd_nom_fkey FOREIGN KEY (cd_nom) REFERENCES app.especes(cd_nom);


--
-- Name: SCHEMA app; Type: ACL; Schema: -; Owner: aerowise
--

GRANT USAGE ON SCHEMA app TO aerowise_ro;


--
-- Name: TABLE aeroports; Type: ACL; Schema: app; Owner: aerowise
--

GRANT SELECT ON TABLE app.aeroports TO aerowise_ro;


--
-- Name: TABLE especes; Type: ACL; Schema: app; Owner: aerowise
--

GRANT SELECT ON TABLE app.especes TO aerowise_ro;


--
-- Name: TABLE occurrences; Type: ACL; Schema: app; Owner: aerowise
--

GRANT SELECT ON TABLE app.occurrences TO aerowise_ro;


--
-- Name: TABLE occurrences_aeroport; Type: ACL; Schema: app; Owner: aerowise
--

GRANT SELECT ON TABLE app.occurrences_aeroport TO aerowise_ro;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: app; Owner: aerowise
--

ALTER DEFAULT PRIVILEGES FOR ROLE aerowise IN SCHEMA app GRANT SELECT ON TABLES TO aerowise_ro;


--
-- PostgreSQL database dump complete
--

