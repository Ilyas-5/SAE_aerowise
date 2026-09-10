"""ETL 01 — Aéroports (OurAirports).

Télécharge le CSV mondial OurAirports et insère uniquement les aéroports
listés dans AEROPORTS (.env). Idempotent (upsert sur code OACI).
"""
import csv
import io
import requests
from config import AEROPORTS
from db import get_conn

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"

def main():
    print(f"Téléchargement OurAirports… ({URL})")
    r = requests.get(URL, timeout=120)
    r.raise_for_status()

    wanted = set(AEROPORTS)
    rows = []
    for rec in csv.DictReader(io.StringIO(r.text)):
        if rec["ident"].upper() in wanted:
            rows.append((
                rec["ident"].upper(),
                rec.get("iata_code") or None,
                rec["name"],
                rec.get("municipality") or None,
                rec.get("iso_country") or None,
                float(rec["longitude_deg"]),
                float(rec["latitude_deg"]),
            ))

    trouves = {r[0] for r in rows}
    for code in wanted - trouves:
        print(f"  ATTENTION : {code} introuvable dans OurAirports")

    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO app.aeroports (code_oaci, code_iata, nom, municipalite, pays, geom)
            VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))
            ON CONFLICT (code_oaci) DO UPDATE SET
                code_iata = EXCLUDED.code_iata,
                nom = EXCLUDED.nom,
                municipalite = EXCLUDED.municipalite,
                pays = EXCLUDED.pays,
                geom = EXCLUDED.geom
            """,
            rows,
        )
    print(f"OK — {len(rows)} aéroport(s) inséré(s)/mis à jour : {sorted(trouves)}")

if __name__ == "__main__":
    main()
