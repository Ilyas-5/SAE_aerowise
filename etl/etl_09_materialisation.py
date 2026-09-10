"""ETL 09 — Matérialisation occurrence × aéroport × distance.

Précalcule, pour chaque aéroport, toutes les occurrences à moins de
RADIUS_MAX_KM avec leur distance exacte (géographie, en mètres).
Le rayon affiché dans l'UI est ensuite un simple filtre sur distance_m :
aucun calcul spatial au moment des requêtes.
"""
from config import RADIUS_MAX_KM
from db import get_conn

def main():
    rayon_m = RADIUS_MAX_KM * 1000
    with get_conn() as conn, conn.cursor() as cur:
        print(f"Matérialisation (rayon max {RADIUS_MAX_KM:g} km)… peut prendre quelques minutes.")
        cur.execute(
            """
            INSERT INTO app.occurrences_aeroport (aeroport_id, occurrence_id, distance_m)
            SELECT a.id, o.id,
                   ST_Distance(a.geom::geography, o.geom::geography)
            FROM app.aeroports a
            JOIN app.occurrences o
              ON ST_DWithin(a.geom::geography, o.geom::geography, %s)
            ON CONFLICT (aeroport_id, occurrence_id) DO NOTHING
            """,
            (rayon_m,),
        )
        cur.execute("""
            SELECT ap.code_oaci, count(*) AS n
            FROM app.occurrences_aeroport oa
            JOIN app.aeroports ap ON ap.id = oa.aeroport_id
            GROUP BY ap.code_oaci ORDER BY ap.code_oaci
        """)
        for r in cur.fetchall():
            print(f"  {r['code_oaci']} : {r['n']} occurrences")
    print("OK")

if __name__ == "__main__":
    main()
