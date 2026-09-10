"""ETL 08 — Embeddings pgvector (recherche sémantique de l'agent).

Encode « nom (nom sci), taxonomie. description » avec un modèle
sentence-transformers multilingue (384 dims), pour les espèces observées.
"""
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL
from db import get_conn

BATCH = 64

def main():
    print(f"Chargement du modèle {EMBEDDING_MODEL} …")
    model = SentenceTransformer(EMBEDDING_MODEL)

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT cd_nom, nom_scientifique, nom_vernaculaire, classe, ordre, famille, description
            FROM app.especes
            WHERE embedding IS NULL
              AND cd_nom IN (SELECT DISTINCT cd_nom FROM app.occurrences)
        """)
        especes = cur.fetchall()
        print(f"{len(especes)} espèces à encoder")

        for i in range(0, len(especes), BATCH):
            lot = especes[i : i + BATCH]
            textes = [
                f"{e['nom_vernaculaire'] or e['nom_scientifique']} ({e['nom_scientifique']}), "
                f"{e['classe'] or ''} {e['ordre'] or ''} {e['famille'] or ''}. "
                f"{(e['description'] or '')[:1200]}"
                for e in lot
            ]
            vecs = model.encode(textes, normalize_embeddings=True)
            cur.executemany(
                "UPDATE app.especes SET embedding = %s::vector WHERE cd_nom = %s",
                [(str(v.tolist()), e["cd_nom"]) for v, e in zip(vecs, lot)],
            )
            conn.commit()
            print(f"  … {min(i + BATCH, len(especes))}/{len(especes)}", end="\r")
    print("\nOK — embeddings calculés")

if __name__ == "__main__":
    main()
