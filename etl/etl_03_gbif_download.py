"""ETL 03 — Extraction GBIF (API Download, asynchrone).

Soumet UNE demande d'extraction couvrant tous les aéroports (OR de prédicats
geoDistance de RADIUS_MAX_KM), avec filtres qualité :
  - coordonnées présentes, sans issue géospatiale
  - incertitude de coordonnées <= 1000 m  (crucial pour la crédibilité de la carte)
  - statut "present", classes/règnes de GBIF_TAXON_KEYS

Poll le statut puis télécharge le zip (SIMPLE_CSV) dans data/gbif/.
Un compte GBIF gratuit est requis (.env : GBIF_USER / GBIF_PASSWORD / GBIF_EMAIL).
"""
import sys
import time
import zipfile
import requests
from config import DATA_DIR, RADIUS_MAX_KM, GBIF_USER, GBIF_PASSWORD, GBIF_EMAIL, GBIF_TAXON_KEYS
from db import get_conn

API = "https://api.gbif.org/v1"

def build_predicate(aeroports):
    geo = [
        {
            "type": "geoDistance",
            "latitude": f"{lat:.6f}",
            "longitude": f"{lon:.6f}",
            "distance": f"{RADIUS_MAX_KM:g}km",
        }
        for (lat, lon) in aeroports
    ]
    return {
        "type": "and",
        "predicates": [
            {"type": "equals", "key": "HAS_COORDINATE", "value": "true"},
            {"type": "equals", "key": "HAS_GEOSPATIAL_ISSUE", "value": "false"},
            {"type": "equals", "key": "OCCURRENCE_STATUS", "value": "present"},
            {"type": "lessThanOrEquals", "key": "COORDINATE_UNCERTAINTY_IN_METERS", "value": "1000"},
            {"type": "in", "key": "TAXON_KEY", "values": GBIF_TAXON_KEYS},
            {"type": "or", "predicates": geo},
        ],
    }

def main():
    if not (GBIF_USER and GBIF_PASSWORD and GBIF_EMAIL):
        sys.exit("Renseignez GBIF_USER / GBIF_PASSWORD / GBIF_EMAIL dans .env (compte gratuit sur gbif.org)")

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT ST_Y(geom) AS lat, ST_X(geom) AS lon, code_oaci FROM app.aeroports ORDER BY id")
        rows = cur.fetchall()
    if not rows:
        sys.exit("Aucun aéroport en base : lancez d'abord etl_01_aeroports.py")

    print(f"{len(rows)} aéroport(s), rayon {RADIUS_MAX_KM:g} km, taxons {GBIF_TAXON_KEYS}")
    body = {
        "creator": GBIF_USER,
        "notificationAddresses": [GBIF_EMAIL],
        "sendNotification": False,
        "format": "SIMPLE_CSV",
        "predicate": build_predicate([(r["lat"], r["lon"]) for r in rows]),
    }

    r = requests.post(f"{API}/occurrence/download/request", json=body,
                      auth=(GBIF_USER, GBIF_PASSWORD), timeout=60)
    r.raise_for_status()
    key = r.text.strip()
    print(f"Demande soumise : {key} — poll toutes les 30 s (compter 5 à 30 min)…")

    while True:
        time.sleep(30)
        meta = requests.get(f"{API}/occurrence/download/{key}", timeout=60).json()
        status = meta.get("status")
        print(f"  statut : {status}")
        if status == "SUCCEEDED":
            link, total = meta["downloadLink"], meta.get("totalRecords")
            break
        if status in ("FAILED", "KILLED", "CANCELLED"):
            sys.exit(f"Extraction GBIF en échec : {status}")

    out = DATA_DIR / "gbif"
    out.mkdir(exist_ok=True)
    zip_path = out / f"{key}.zip"
    print(f"Téléchargement de {total} enregistrements → {zip_path}")
    with requests.get(link, stream=True, timeout=600) as resp:
        resp.raise_for_status()
        with open(zip_path, "wb") as f:
            for part in resp.iter_content(chunk_size=1 << 20):
                f.write(part)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(out)
    print(f"OK — CSV extrait dans {out}/ (citation DOI : {meta.get('doi')})")

if __name__ == "__main__":
    main()
