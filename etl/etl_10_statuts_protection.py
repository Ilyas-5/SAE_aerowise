"""ETL 10 — Statuts de protection (BDC Statuts, INPN).

La BDC Statuts est distribuée sur la même page INPN que TAXREF.
Placer le CSV (BDC_STATUTS_*.csv) dans data/bdc_statuts/.

Marque protege = true pour les types de statuts réglementaires :
  PN (protection nationale), PR (régionale), PD (départementale),
  DO (directive Oiseaux), DH (directive Habitats).
Renseigne statut_protection avec la liste des types trouvés.
Peut être lancé à tout moment après etl_02.
"""
import sys
import pandas as pd
from config import DATA_DIR
from db import get_conn

TYPES_PROTECTION = {"PN", "PR", "PD", "DO", "DH"}

def find_csv():
    d = DATA_DIR / "bdc_statuts"
    files = sorted(d.glob("*.csv")) if d.exists() else []
    if not files:
        sys.exit(f"Aucun CSV dans {d}/ : téléchargez la BDC Statuts sur la page TAXREF de l'INPN")
    return files[-1]

def main():
    path = find_csv()
    # séparateur variable selon les versions : on le détecte sur l'en-tête
    with open(path, encoding="utf-8", errors="replace") as f:
        entete = f.readline()
    sep = ";" if entete.count(";") > entete.count(",") else ","

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT cd_nom FROM app.especes")
        connus = {r["cd_nom"] for r in cur.fetchall()}

        statuts = {}  # cd_nom -> set(types)
        print(f"Lecture {path} (sep '{sep}') …")
        for chunk in pd.read_csv(path, sep=sep, dtype=str, chunksize=200_000,
                                 usecols=lambda c: c.upper() in {"CD_NOM", "CD_TYPE_STATUT"},
                                 encoding="utf-8", encoding_errors="replace", low_memory=False):
            chunk.columns = [c.upper() for c in chunk.columns]
            chunk = chunk.dropna(subset=["CD_NOM", "CD_TYPE_STATUT"])
            chunk = chunk[chunk["CD_TYPE_STATUT"].isin(TYPES_PROTECTION)]
            for r in chunk.itertuples():
                try:
                    cd = int(r.CD_NOM)
                except ValueError:
                    continue
                if cd in connus:
                    statuts.setdefault(cd, set()).add(r.CD_TYPE_STATUT)

        print(f"{len(statuts)} espèces avec au moins un statut de protection")
        cur.executemany(
            "UPDATE app.especes SET protege = true, statut_protection = %s WHERE cd_nom = %s",
            [(", ".join(sorted(t)), cd) for cd, t in statuts.items()],
        )
    print("OK")

if __name__ == "__main__":
    main()
