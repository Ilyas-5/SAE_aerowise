"""ETL 06 — Descriptions + photos via l'API REST Wikipédia (fr).

Enrichit en priorité les espèces les plus observées (jusqu'à WIKI_LIMIT),
d'abord par nom scientifique, sinon par nom vernaculaire.
"""
import time
import urllib.parse
import requests
from config import WIKI_LIMIT
from db import get_conn

API = "https://fr.wikipedia.org/api/rest_v1/page/summary/"
HEADERS = {"User-Agent": "AeroWise/2.0 (projet universitaire)"}

def fetch_summary(title):
    try:
        r = requests.get(API + urllib.parse.quote(title), headers=HEADERS, timeout=20)
        if r.status_code != 200:
            return None
        j = r.json()
        if j.get("type") == "disambiguation":
            return None
        extract = j.get("extract")
        thumb = (j.get("thumbnail") or {}).get("source")
        if extract:
            return extract, thumb
    except requests.RequestException:
        pass
    return None

def main():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.cd_nom, e.nom_scientifique, e.nom_vernaculaire
            FROM app.especes e
            JOIN app.occurrences o ON o.cd_nom = e.cd_nom
            WHERE e.description IS NULL
            GROUP BY e.cd_nom
            ORDER BY count(*) DESC
            LIMIT %s
            """,
            (WIKI_LIMIT,),
        )
        especes = cur.fetchall()
        print(f"{len(especes)} espèces à enrichir (max WIKI_LIMIT={WIKI_LIMIT})")

        ok = 0
        for i, e in enumerate(especes, 1):
            res = fetch_summary(e["nom_scientifique"])
            if res is None and e["nom_vernaculaire"]:
                res = fetch_summary(e["nom_vernaculaire"])
            if res:
                cur.execute(
                    "UPDATE app.especes SET description = %s, url_photo = COALESCE(%s, url_photo) WHERE cd_nom = %s",
                    (res[0], res[1], e["cd_nom"]),
                )
                ok += 1
            if i % 25 == 0:
                conn.commit()
                print(f"  … {i}/{len(especes)} ({ok} trouvées)", end="\r")
            time.sleep(0.15)  # politesse API
    print(f"\nOK — {ok} descriptions ajoutées")

if __name__ == "__main__":
    main()
