"""ETL 11 — Emprises aéroportuaires (polygones OSM via Overpass).

Récupère le polygone aeroway=aerodrome de chaque aéroport pour l'afficher
sur la carte (repérage visuel). Ajoute la colonne `emprise` si absente
(idempotent, pas de migration à gérer).
"""
import requests
from db import get_conn

OVERPASS = "https://overpass-api.de/api/interpreter"

def rings_depuis_overpass(lat, lon):
    q = f"""[out:json][timeout:60];
(
  way["aeroway"="aerodrome"](around:5000,{lat},{lon});
  relation["aeroway"="aerodrome"](around:5000,{lat},{lon});
);
out geom;"""
    r = requests.post(OVERPASS, data={"data": q}, timeout=90,
                      headers={"User-Agent": "AeroWise/2.0 (projet universitaire)"})
    r.raise_for_status()
    rings = []

    def ajouter(geometrie):
        pts = [(g["lon"], g["lat"]) for g in geometrie]
        if len(pts) >= 4 and pts[0] == pts[-1]:
            rings.append(pts)

    for el in r.json().get("elements", []):
        if el["type"] == "way" and el.get("geometry"):
            ajouter(el["geometry"])
        elif el["type"] == "relation":
            for m in el.get("members", []):
                if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("geometry"):
                    ajouter(m["geometry"])
    return rings

def main():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("ALTER TABLE app.aeroports ADD COLUMN IF NOT EXISTS emprise geometry(MultiPolygon, 4326)")
        cur.execute("SELECT code_oaci, ST_Y(geom) AS lat, ST_X(geom) AS lon FROM app.aeroports ORDER BY code_oaci")
        for a in cur.fetchall():
            try:
                rings = rings_depuis_overpass(a["lat"], a["lon"])
            except requests.RequestException as exc:
                print(f"  {a['code_oaci']} : Overpass indisponible ({exc}) — ignoré")
                continue
            if not rings:
                print(f"  {a['code_oaci']} : aucun polygone aerodrome trouvé — ignoré")
                continue
            wkts = ["POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))" for ring in rings]
            cur.execute(
                """
                UPDATE app.aeroports
                SET emprise = (
                    SELECT ST_Multi(ST_Buffer(ST_MakeValid(ST_Collect(g.geom)), 0))
                    FROM (SELECT ST_GeomFromText(w, 4326) AS geom FROM unnest(%s::text[]) AS w) g
                )
                WHERE code_oaci = %s
                """,
                (wkts, a["code_oaci"]),
            )
            print(f"  {a['code_oaci']} : emprise enregistrée ({len(rings)} anneau(x))")
    print("OK")

if __name__ == "__main__":
    main()
