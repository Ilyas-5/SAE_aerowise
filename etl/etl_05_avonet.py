"""ETL 05 — Masses corporelles AVONET (optionnel mais recommandé).

Attend data/avonet/AVONET1_BirdLife.csv (feuille AVONET1_BirdLife exportée
en CSV depuis le xlsx supplémentaire de Tobias et al. 2022).
Jointure sur le nom binomial (colonne Species1). Met à jour app.especes.masse_g.
"""
import sys
import pandas as pd
from config import DATA_DIR
from db import get_conn

def main():
    path = DATA_DIR / "avonet" / "AVONET1_BirdLife.csv"
    if not path.exists():
        sys.exit(f"Fichier absent : {path} (étape optionnelle, cf. README — ignorée)")

    df = pd.read_csv(path, usecols=["Species1", "Mass"], dtype={"Species1": str})
    df = df.dropna(subset=["Species1", "Mass"])
    rows = [(float(r.Mass), r.Species1.strip().lower()) for r in df.itertuples()]
    print(f"{len(rows)} espèces AVONET lues")

    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(
            """
            UPDATE app.especes
            SET masse_g = %s
            WHERE lower(nom_scientifique) = %s AND masse_g IS NULL
            """,
            rows,
        )
        cur.execute("SELECT count(*) AS n FROM app.especes WHERE masse_g IS NOT NULL")
        n = cur.fetchone()["n"]
    print(f"OK — {n} espèces avec une masse renseignée")

if __name__ == "__main__":
    main()
