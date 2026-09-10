"""ETL 07 — Score de risque aéroportuaire v1.

Formule (oiseaux) :
    score = 100 * (0.5 * masse_norm + 0.3 * gregarisme + 0.2 * habitat_attirance)

- masse_norm  : ln(1 + masse_g) / ln(1 + 12000), borné à 1  (12 kg ≈ cygne/outarde)
                défaut 0.35 si masse inconnue
- gregarisme  : facteur 0..1 par famille (comportement en groupe = multiplicateur
                de risque réel : un vol de 500 étourneaux > une buse isolée)
- habitat     : attirance 0..1 pour les milieux type plateforme aéroportuaire
                (prairies rases, zones humides périphériques, décharges)

Mammifères : score = 100 * 0.7 * ln(1 + masse_g) / ln(1 + 200000)   (sanglier/cervidé)
             défaut 20 si masse inconnue.

Volontairement simple, documenté, remplaçable. Piste d'évaluation pour le
rapport : corréler ce score aux fréquences réelles de la FAA Wildlife Strike DB.
"""
import math
from db import get_conn

GREGARISME = {
    "Sturnidae": 1.0, "Laridae": 0.9, "Apodidae": 0.85, "Hirundinidae": 0.8,
    "Anatidae": 0.8, "Columbidae": 0.75, "Charadriidae": 0.7, "Scolopacidae": 0.7,
    "Passeridae": 0.7, "Fringillidae": 0.6, "Corvidae": 0.6, "Phalacrocoracidae": 0.6,
    "Threskiornithidae": 0.5, "Motacillidae": 0.5, "Alaudidae": 0.5, "Emberizidae": 0.5,
    "Phasianidae": 0.4, "Turdidae": 0.4, "Ardeidae": 0.4, "Rallidae": 0.3,
    "Accipitridae": 0.15, "Falconidae": 0.1, "Picidae": 0.05,
    "Strigidae": 0.05, "Tytonidae": 0.05,
}
GREG_DEFAUT = 0.3

HABITAT = {
    # zones humides / plans d'eau périphériques
    "Laridae": 1.0, "Anatidae": 1.0, "Ardeidae": 0.9, "Charadriidae": 0.9,
    "Scolopacidae": 0.8, "Phalacrocoracidae": 0.8, "Rallidae": 0.7, "Threskiornithidae": 0.7,
    # milieux ouverts / prairies rases (emprise aéroportuaire elle-même)
    "Alaudidae": 0.9, "Motacillidae": 0.8, "Sturnidae": 0.8, "Columbidae": 0.7,
    "Corvidae": 0.7, "Falconidae": 0.6, "Accipitridae": 0.6, "Hirundinidae": 0.6,
    "Apodidae": 0.5, "Passeridae": 0.5, "Phasianidae": 0.5,
}
HABITAT_DEFAUT = 0.2

def masse_norm(masse, plafond):
    if masse is None:
        return None
    return min(1.0, math.log1p(float(masse)) / math.log1p(plafond))

def main():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT cd_nom, classe, famille, masse_g
            FROM app.especes
            WHERE cd_nom IN (SELECT DISTINCT cd_nom FROM app.occurrences)
        """)
        especes = cur.fetchall()
        print(f"{len(especes)} espèces observées à scorer")

        rows = []
        for e in especes:
            classe, famille = e["classe"], e["famille"] or ""
            if classe == "Aves":
                m = masse_norm(e["masse_g"], 12_000)
                m = 0.35 if m is None else m
                greg = GREGARISME.get(famille, GREG_DEFAUT)
                hab = HABITAT.get(famille, HABITAT_DEFAUT)
                score = 100 * (0.5 * m + 0.3 * greg + 0.2 * hab)
            elif classe == "Mammalia":
                m = masse_norm(e["masse_g"], 200_000)
                score = 100 * 0.7 * m if m is not None else 20.0
                greg, hab = None, None
            else:
                score, greg, hab = 0.0, None, None
            rows.append((round(score, 1), greg, hab, e["cd_nom"]))

        cur.executemany(
            "UPDATE app.especes SET score_risque=%s, gregarisme=%s, habitat_attirance=%s WHERE cd_nom=%s",
            rows,
        )
    print("OK — scores calculés")

if __name__ == "__main__":
    main()
