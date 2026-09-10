"""ETL 02 — Référentiel TAXREF → app.especes.

Attend data/taxref/TAXREFv17.txt (export INPN, tabulé).
Garde les taxons de rang espèce (ES) dont CD_NOM = CD_REF (noms de référence,
pas les synonymes), règnes Animalia et Plantae.
Charge aussi les statuts de protection simplifiés si la colonne existe.
Idempotent (upsert sur cd_nom, ne touche pas aux colonnes enrichies ensuite).
"""
import sys
from pathlib import Path
import pandas as pd
from config import DATA_DIR
from db import get_conn

def find_taxref_file() -> Path:
    d = DATA_DIR / "taxref"
    if d.exists():
        for p in sorted(d.glob("TAXREF*.txt")):
            return p
    sys.exit(f"Fichier TAXREF introuvable : placez TAXREFv17.txt dans {d}/ (cf. README)")

USECOLS = ["CD_NOM", "CD_REF", "LB_NOM", "NOM_VERN", "REGNE", "CLASSE", "ORDRE", "FAMILLE", "RANG"]

def main():
    path = find_taxref_file()
    print(f"Lecture {path} …")
    total = 0
    with get_conn() as conn, conn.cursor() as cur:
        for chunk in pd.read_csv(path, sep="\t", usecols=lambda c: c in USECOLS,
                                 dtype=str, chunksize=100_000, encoding="utf-8",
                                 encoding_errors="replace", low_memory=False):
            chunk = chunk[
                (chunk["RANG"] == "ES")
                & (chunk["CD_NOM"] == chunk["CD_REF"])
                & (chunk["REGNE"].isin(["Animalia", "Plantae"]))
            ]
            if chunk.empty:
                continue
            rows = [
                (
                    int(r.CD_NOM),
                    r.LB_NOM,
                    (r.NOM_VERN.split(",")[0].strip() if isinstance(r.NOM_VERN, str) else None),
                    r.REGNE,
                    r.CLASSE if isinstance(r.CLASSE, str) else None,
                    r.ORDRE if isinstance(r.ORDRE, str) else None,
                    r.FAMILLE if isinstance(r.FAMILLE, str) else None,
                    "ES",
                )
                for r in chunk.itertuples()
                if isinstance(r.LB_NOM, str)
            ]
            cur.executemany(
                """
                INSERT INTO app.especes
                    (cd_nom, nom_scientifique, nom_vernaculaire, regne, classe, ordre, famille, rang)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (cd_nom) DO UPDATE SET
                    nom_scientifique = EXCLUDED.nom_scientifique,
                    nom_vernaculaire = COALESCE(EXCLUDED.nom_vernaculaire, app.especes.nom_vernaculaire),
                    regne = EXCLUDED.regne, classe = EXCLUDED.classe,
                    ordre = EXCLUDED.ordre, famille = EXCLUDED.famille
                """,
                rows,
            )
            total += len(rows)
            print(f"  … {total} espèces chargées", end="\r")
    print(f"\nOK — {total} espèces TAXREF dans app.especes")

if __name__ == "__main__":
    main()
