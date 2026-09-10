# AeroWise — Rendu base de données

## Contenu
- `scripts_creation/01_schema.sql` — création du schéma : extensions (PostGIS, pgvector,
  pg_trgm, unaccent), schémas raw/app, tables, index. Exécuté automatiquement au premier
  démarrage du conteneur (`db/init/` du projet).
- `scripts_creation/02_agent_role.sql` — rôle PostgreSQL `aerowise_ro` en lecture seule
  (timeout 5 s), utilisé par l'outil SQL de l'agent IA.
- `aerowise.dump` — export complet de la base (format custom PostgreSQL, compressé).
- `schema_lisible.sql` — export du schéma seul en SQL brut, pour lecture.

## Générer les exports (côté auteur)
```bash
# dump complet (schéma + données), format custom compressé
docker exec aerowise-db pg_dump -U aerowise -d aerowise -Fc -Z 6 -f /tmp/aerowise.dump
docker cp aerowise-db:/tmp/aerowise.dump ./aerowise.dump

# schéma seul, lisible
docker exec aerowise-db pg_dump -U aerowise -d aerowise --schema-only -f /tmp/schema_lisible.sql
docker cp aerowise-db:/tmp/schema_lisible.sql ./schema_lisible.sql
```

## Restaurer (côté correcteur)
```bash
docker compose up -d db          # crée une base vierge avec schéma + rôle via db/init/
docker cp aerowise.dump aerowise-db:/tmp/
docker exec aerowise-db pg_restore -U aerowise -d aerowise --clean --if-exists --no-owner /tmp/aerowise.dump

# vérification
docker exec aerowise-db psql -U aerowise -d aerowise -c "SELECT count(*) FROM app.occurrences"
```

`--clean --if-exists` remplace les tables vides créées par l'init ; `--no-owner` évite
les erreurs de propriétaire entre machines.

## Modèle (résumé)
- `app.aeroports` : plateformes (point PostGIS + emprise OSM)
- `app.especes` : référentiel TAXREF (~200k espèces), score de risque, statuts, embedding 384d
- `app.occurrences` : observations GBIF (point, date, incertitude, id GBIF unique)
- `app.occurrences_aeroport` : matérialisation observation × aéroport, distance précalculée ≤ 50 km
