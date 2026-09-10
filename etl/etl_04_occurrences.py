"""ETL 04 — CSV GBIF → app.occurrences.

Lit le SIMPLE_CSV extrait par etl_03 (tabulé), rattache chaque occurrence à
app.especes via le nom binomial (colonne `species` ↔ TAXREF.nom_scientifique).
Les espèces GBIF absentes de TAXREF sont créées avec cd_nom = -speciesKey.
Idempotent (ON CONFLICT sur gbif_id).
"""
import sys
import pandas as pd
from config import DATA_DIR
from db import get_conn

USECOLS = ["gbifID", "species", "speciesKey", "taxonKey", "kingdom", "class", "order",
           "family", "decimalLatitude", "decimalLongitude", "eventDate",
           "coordinateUncertaintyInMeters"]

def find_csv():
    d = DATA_DIR / "gbif"
    files = sorted(d.glob("*.csv")) if d.exists() else []
    if not files:
        sys.exit(f"Aucun CSV GBIF dans {d}/ : lancez d'abord etl_03_gbif_download.py")
    return files[-1]

def parse_date(v):
    if not isinstance(v, str) or len(v) < 10:
        return None
    try:
        return pd.Timestamp(v[:10]).date().isoformat()
    except Exception:
        return None

def main():
    path = find_csv()
    print(f"Lecture {path} …")

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT lower(nom_scientifique) AS n, cd_nom FROM app.especes")
        name_to_cd = {r["n"]: r["cd_nom"] for r in cur.fetchall()}

        cur.execute("""
            CREATE UNLOGGED TABLE IF NOT EXISTS raw.gbif_stage (
                gbif_id bigint, cd_nom bigint, lon double precision, lat double precision,
                date_obs date, incertitude_m numeric
            );
            TRUNCATE raw.gbif_stage;
        """)

        total, nouvelles = 0, 0
        for chunk in pd.read_csv(path, sep="\t", usecols=lambda c: c in USECOLS,
                                 dtype=str, chunksize=100_000, quoting=3,
                                 encoding="utf-8", encoding_errors="replace",
                                 on_bad_lines="skip", low_memory=False):
            chunk = chunk.rename(columns={"class": "classe", "order": "ordre"})
            chunk = chunk.dropna(subset=["species", "decimalLatitude", "decimalLongitude", "gbifID"])
            if chunk.empty:
                continue

            # espèces GBIF inconnues de TAXREF → création avec cd_nom négatif
            inconnues = chunk[~chunk["species"].str.lower().isin(name_to_cd)]
            for r in inconnues.drop_duplicates(subset=["species"]).itertuples():
                skey = r.speciesKey or r.taxonKey
                if not isinstance(skey, str) or not skey.replace(".", "").isdigit():
                    continue
                cd = -int(float(skey))
                cur.execute(
                    """
                    INSERT INTO app.especes (cd_nom, nom_scientifique, regne, classe, ordre, famille, rang)
                    VALUES (%s, %s, %s, %s, %s, %s, 'ES')
                    ON CONFLICT (cd_nom) DO NOTHING
                    """,
                    (cd, r.species, getattr(r, "kingdom", None), getattr(r, "classe", None),
                     getattr(r, "ordre", None), getattr(r, "family", None)),
                )
                name_to_cd[r.species.lower()] = cd
                nouvelles += 1

            rows = []
            for r in chunk.itertuples():
                cd = name_to_cd.get(r.species.lower())
                if cd is None:
                    continue
                try:
                    rows.append((
                        int(float(r.gbifID)), cd,
                        float(r.decimalLongitude), float(r.decimalLatitude),
                        parse_date(getattr(r, "eventDate", None)),
                        float(r.coordinateUncertaintyInMeters)
                        if isinstance(r.coordinateUncertaintyInMeters, str) else None,
                    ))
                except (TypeError, ValueError):
                    continue

            with cur.copy("COPY raw.gbif_stage (gbif_id, cd_nom, lon, lat, date_obs, incertitude_m) FROM STDIN") as cp:
                for row in rows:
                    cp.write_row(row)
            total += len(rows)
            print(f"  … {total} occurrences en staging", end="\r")

        print(f"\nInsertion finale (dédoublonnée sur gbif_id)…")
        cur.execute("""
            INSERT INTO app.occurrences (gbif_id, cd_nom, geom, date_obs, incertitude_m, source)
            SELECT DISTINCT ON (gbif_id)
                   gbif_id, cd_nom, ST_SetSRID(ST_MakePoint(lon, lat), 4326),
                   date_obs, incertitude_m, 'GBIF'
            FROM raw.gbif_stage
            ON CONFLICT (gbif_id) DO NOTHING
        """)
        cur.execute("DROP TABLE raw.gbif_stage")
        cur.execute("SELECT count(*) AS n FROM app.occurrences")
        n = cur.fetchone()["n"]
    print(f"OK — {n} occurrences en base ({nouvelles} espèces hors TAXREF créées)")

if __name__ == "__main__":
    main()
