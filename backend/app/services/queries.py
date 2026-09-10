"""Requêtes SQL partagées entre les routers REST et les outils de l'agent."""
import json
from ..db import get_conn

# --------------------------------------------------------------- recherche
TRIS = {
    "pertinence": "sim DESC, e.score_risque DESC NULLS LAST",
    "risque":     "e.score_risque DESC NULLS LAST, sim DESC",
    "nom":        "coalesce(e.nom_vernaculaire, e.nom_scientifique) ASC",
}

def search_especes(q=None, limit=20, classe=None, protegees=False, observees=False, tri="pertinence"):
    params = {"q": q, "limit": limit, "classe": classe}
    sim = ("GREATEST(similarity(app.f_unaccent(lower(e.nom_scientifique)), app.f_unaccent(lower(%(q)s))),"
           " similarity(app.f_unaccent(lower(coalesce(e.nom_vernaculaire,''))), app.f_unaccent(lower(%(q)s))))"
           if q else "0")
    conds = []
    if q:
        conds.append(
            "(s.sim > 0.2"
            " OR position(app.f_unaccent(lower(%(q)s)) IN app.f_unaccent(lower(coalesce(e.nom_vernaculaire,'')))) > 0"
            " OR position(app.f_unaccent(lower(%(q)s)) IN app.f_unaccent(lower(e.nom_scientifique))) > 0)"
        )
    if classe:
        conds.append("e.classe = %(classe)s")
    if protegees:
        conds.append("e.protege")
    if observees:
        conds.append("EXISTS (SELECT 1 FROM app.occurrences o WHERE o.cd_nom = e.cd_nom)")
    where = " AND ".join(conds) if conds else "TRUE"
    tri_sql = TRIS.get(tri, TRIS["pertinence"]).replace("sim", "s.sim")
    if not q and tri == "pertinence":
        tri_sql = "e.score_risque DESC NULLS LAST"

    sql = f"""
        SELECT e.cd_nom, e.nom_scientifique, e.nom_vernaculaire, e.regne, e.classe,
               e.famille, e.score_risque, e.protege, e.url_photo, s.sim
        FROM app.especes e,
        LATERAL (SELECT {sim} AS sim) s
        WHERE {where}
        ORDER BY {tri_sql}
        LIMIT %(limit)s
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()

def get_espece(cd_nom: int):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM app.especes WHERE cd_nom = %s", (cd_nom,))
        espece = cur.fetchone()
        if not espece:
            return None
        espece.pop("embedding", None)
        cur.execute(
            """
            SELECT ap.code_oaci, ap.nom,
                   count(*) AS n_obs,
                   round(min(oa.distance_m))::int AS dist_min_m,
                   min(o.date_obs) AS premiere_obs,
                   max(o.date_obs) AS derniere_obs
            FROM app.occurrences o
            JOIN app.occurrences_aeroport oa ON oa.occurrence_id = o.id
            JOIN app.aeroports ap ON ap.id = oa.aeroport_id
            WHERE o.cd_nom = %s
            GROUP BY ap.code_oaci, ap.nom
            ORDER BY n_obs DESC
            """,
            (cd_nom,),
        )
        espece["aeroports"] = cur.fetchall()
        return espece

# --------------------------------------------------------------- aéroports
def get_aeroports():
    with get_conn() as conn, conn.cursor() as cur:
        try:
            cur.execute("""
                SELECT id, code_oaci, code_iata, nom, municipalite, pays,
                       ST_X(geom) AS lon, ST_Y(geom) AS lat,
                       ST_AsGeoJSON(emprise) AS emprise
                FROM app.aeroports ORDER BY code_oaci
            """)
        except Exception:  # colonne emprise absente (etl_11 pas encore lancé)
            conn.rollback()
            cur.execute("""
                SELECT id, code_oaci, code_iata, nom, municipalite, pays,
                       ST_X(geom) AS lon, ST_Y(geom) AS lat, NULL AS emprise
                FROM app.aeroports ORDER BY code_oaci
            """)
        return cur.fetchall()

MOIS_FILTRE = "(%(mois)s::int IS NULL OR EXTRACT(MONTH FROM o.date_obs) = %(mois)s::int)"
ANNEE_FILTRE = "(%(annee_min)s::int IS NULL OR EXTRACT(YEAR FROM o.date_obs) >= %(annee_min)s::int)"

def stats_aeroport(code_oaci: str, rayon_km: float, mois=None, classe=None,
                   uniquement_protegees=False, limite: int = 30):
    params = {"oaci": code_oaci.upper(), "rayon_m": rayon_km * 1000,
              "mois": mois, "classe": classe, "limite": limite}
    base = f"""
        FROM app.occurrences_aeroport oa
        JOIN app.aeroports ap ON ap.id = oa.aeroport_id AND ap.code_oaci = %(oaci)s
        JOIN app.occurrences o ON o.id = oa.occurrence_id
        JOIN app.especes e ON e.cd_nom = o.cd_nom
        WHERE oa.distance_m <= %(rayon_m)s
          AND {MOIS_FILTRE}
          AND (%(classe)s::text IS NULL OR e.classe = %(classe)s)
          {"AND e.protege" if uniquement_protegees else ""}
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT count(*) AS n_occurrences,
                   count(DISTINCT e.cd_nom) AS n_especes,
                   count(DISTINCT e.cd_nom) FILTER (WHERE e.protege) AS n_especes_protegees,
                   count(DISTINCT e.cd_nom) FILTER (WHERE e.score_risque >= 60) AS n_especes_risque_eleve
            {base}
        """, params)
        totaux = cur.fetchone()
        cur.execute(f"""
            SELECT e.cd_nom, e.nom_scientifique, e.nom_vernaculaire, e.classe, e.famille,
                   e.score_risque, e.protege, e.url_photo,
                   count(*) AS n_obs,
                   round(min(oa.distance_m))::int AS dist_min_m,
                   min(o.date_obs) AS premiere_obs,
                   max(o.date_obs) AS derniere_obs
            {base}
            GROUP BY e.cd_nom
            ORDER BY e.score_risque DESC NULLS LAST, n_obs DESC
            LIMIT %(limite)s
        """, params)
        especes = cur.fetchall()
    return {"totaux": totaux, "especes": especes}

# ------------------------------------------------- données brutes (client)
def donnees_aeroport(code_oaci: str, limit: int = 500_000):
    """Toutes les occurrences matérialisées d'un aéroport, en colonnes
    parallèles compactes (lon/lat/distance/mois/année/cd_nom) + un
    dictionnaire espèces. Le filtrage et le rendu (heatmap) se font
    ensuite CÔTÉ CLIENT : les curseurs sont instantanés."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT round(ST_X(o.geom)::numeric, 5)::float8 AS lon,
                   round(ST_Y(o.geom)::numeric, 5)::float8 AS lat,
                   oa.distance_m::int AS d,
                   COALESCE(EXTRACT(MONTH FROM o.date_obs), 0)::int AS m,
                   COALESCE(EXTRACT(YEAR  FROM o.date_obs), 0)::int AS a,
                   o.cd_nom AS cd
            FROM app.occurrences_aeroport oa
            JOIN app.aeroports ap ON ap.id = oa.aeroport_id AND ap.code_oaci = %s
            JOIN app.occurrences o ON o.id = oa.occurrence_id
            LIMIT %s
            """,
            (code_oaci.upper(), limit),
        )
        lon, lat, d, m, a, cd = [], [], [], [], [], []
        for r in cur.fetchall():
            lon.append(r["lon"]); lat.append(r["lat"]); d.append(r["d"])
            m.append(r["m"]); a.append(r["a"]); cd.append(r["cd"])

        cur.execute(
            """
            SELECT DISTINCT e.cd_nom, e.nom_scientifique,
                   COALESCE(e.nom_vernaculaire, e.nom_scientifique) AS nom,
                   e.classe, COALESCE(e.score_risque, 0) AS r, e.protege AS p
            FROM app.occurrences_aeroport oa
            JOIN app.aeroports ap ON ap.id = oa.aeroport_id AND ap.code_oaci = %s
            JOIN app.occurrences o ON o.id = oa.occurrence_id
            JOIN app.especes e ON e.cd_nom = o.cd_nom
            """,
            (code_oaci.upper(),),
        )
        especes = {
            str(r["cd_nom"]): {"nom": r["nom"], "sci": r["nom_scientifique"],
                               "classe": r["classe"], "r": float(r["r"]), "p": bool(r["p"])}
            for r in cur.fetchall()
        }
    return {"lon": lon, "lat": lat, "d": d, "m": m, "a": a, "cd": cd, "especes": especes}

# ------------------------------------------------------------------ export
def export_data(code_oaci: str, rayon_km: float, mois=None, annee_min=None, max_obs=50_000):
    params = {"oaci": code_oaci.upper(), "rayon_m": rayon_km * 1000,
              "mois": mois, "annee_min": annee_min, "max_obs": max_obs}
    base = f"""
        FROM app.occurrences_aeroport oa
        JOIN app.aeroports ap ON ap.id = oa.aeroport_id AND ap.code_oaci = %(oaci)s
        JOIN app.occurrences o ON o.id = oa.occurrence_id
        JOIN app.especes e ON e.cd_nom = o.cd_nom
        WHERE oa.distance_m <= %(rayon_m)s AND {MOIS_FILTRE} AND {ANNEE_FILTRE}
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT COALESCE(e.nom_vernaculaire, e.nom_scientifique) AS nom,
                   e.nom_scientifique, e.classe, e.famille,
                   e.score_risque, e.protege, e.statut_protection,
                   count(*) AS n_obs,
                   round(min(oa.distance_m))::int AS dist_min_m,
                   min(o.date_obs) AS premiere_obs,
                   max(o.date_obs) AS derniere_obs
            {base}
            GROUP BY e.cd_nom
            ORDER BY e.score_risque DESC NULLS LAST, n_obs DESC
        """, params)
        especes = cur.fetchall()
        cur.execute(f"""
            SELECT o.date_obs,
                   COALESCE(e.nom_vernaculaire, e.nom_scientifique) AS nom,
                   e.nom_scientifique, e.classe,
                   e.score_risque, e.protege,
                   round(ST_Y(o.geom)::numeric, 5) AS lat,
                   round(ST_X(o.geom)::numeric, 5) AS lon,
                   round(oa.distance_m)::int AS distance_m,
                   o.gbif_id
            {base}
            ORDER BY o.date_obs DESC NULLS LAST
            LIMIT %(max_obs)s
        """, params)
        observations = cur.fetchall()
    return {"especes": especes, "observations": observations}

# ----------------------------------------------------------- stats globales
def stats_globales():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT (SELECT count(*) FROM app.especes) AS n_especes_referentiel,
                   (SELECT count(DISTINCT cd_nom) FROM app.occurrences) AS n_especes_observees,
                   (SELECT count(*) FROM app.occurrences) AS n_occurrences,
                   (SELECT count(*) FROM app.aeroports) AS n_aeroports,
                   (SELECT count(*) FROM app.especes WHERE protege) AS n_especes_protegees,
                   (SELECT min(EXTRACT(YEAR FROM date_obs))::int FROM app.occurrences WHERE date_obs IS NOT NULL) AS annee_min,
                   (SELECT max(EXTRACT(YEAR FROM date_obs))::int FROM app.occurrences WHERE date_obs IS NOT NULL) AS annee_max
        """)
        totaux = cur.fetchone()
        cur.execute("""
            SELECT COALESCE(e.classe, 'Inconnue') AS classe,
                   count(*) AS n_obs, count(DISTINCT e.cd_nom) AS n_especes
            FROM app.occurrences o JOIN app.especes e ON e.cd_nom = o.cd_nom
            GROUP BY 1 ORDER BY n_obs DESC LIMIT 8
        """)
        par_classe = cur.fetchall()
        cur.execute("""
            SELECT EXTRACT(YEAR FROM date_obs)::int AS annee, count(*) AS n
            FROM app.occurrences WHERE date_obs >= (CURRENT_DATE - INTERVAL '20 years')
            GROUP BY 1 ORDER BY 1
        """)
        par_annee = cur.fetchall()
        cur.execute("""
            SELECT EXTRACT(MONTH FROM date_obs)::int AS mois, count(*) AS n
            FROM app.occurrences WHERE date_obs IS NOT NULL
            GROUP BY 1 ORDER BY 1
        """)
        par_mois = cur.fetchall()
        cur.execute("""
            SELECT COALESCE(e.nom_vernaculaire, e.nom_scientifique) AS nom,
                   e.cd_nom, e.score_risque, count(*) AS n
            FROM app.occurrences o JOIN app.especes e ON e.cd_nom = o.cd_nom
            GROUP BY e.cd_nom ORDER BY n DESC LIMIT 10
        """)
        top_especes = cur.fetchall()
        cur.execute("""
            SELECT ap.code_oaci, ap.nom, count(*) AS n_obs,
                   count(DISTINCT o.cd_nom) AS n_especes
            FROM app.occurrences_aeroport oa
            JOIN app.aeroports ap ON ap.id = oa.aeroport_id
            JOIN app.occurrences o ON o.id = oa.occurrence_id
            GROUP BY ap.code_oaci, ap.nom ORDER BY n_obs DESC
        """)
        par_aeroport = cur.fetchall()
    return {"totaux": totaux, "par_classe": par_classe, "par_annee": par_annee,
            "par_mois": par_mois, "top_especes": top_especes, "par_aeroport": par_aeroport}

def stats_series(aeroport=None, classe=None, annee_min=None):
    """Séries filtrables pour le dashboard statistiques :
    totaux, évolution annuelle, saisonnalité, top espèces, répartition aéroports."""
    params = {"oaci": aeroport, "classe": classe, "annee_min": annee_min}
    join_aero = (
        "JOIN app.occurrences_aeroport oa ON oa.occurrence_id = o.id "
        "JOIN app.aeroports ap ON ap.id = oa.aeroport_id AND ap.code_oaci = %(oaci)s "
        if aeroport else ""
    )
    filtres = f"""
        WHERE (%(classe)s::text IS NULL OR e.classe = %(classe)s)
          AND (%(annee_min)s::int IS NULL OR EXTRACT(YEAR FROM o.date_obs) >= %(annee_min)s::int)
    """
    base = f"""
        FROM app.occurrences o
        JOIN app.especes e ON e.cd_nom = o.cd_nom
        {join_aero}
        {filtres}
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(f"""
            SELECT count(*) AS n_obs,
                   count(DISTINCT e.cd_nom) AS n_especes,
                   count(DISTINCT e.cd_nom) FILTER (WHERE e.protege) AS n_protegees,
                   round(avg(e.score_risque), 1) AS risque_moyen
            {base}
        """, params)
        totaux = cur.fetchone()
        cur.execute(f"""
            SELECT EXTRACT(YEAR FROM o.date_obs)::int AS annee, count(*) AS n
            {base} AND o.date_obs >= (CURRENT_DATE - INTERVAL '20 years')
            GROUP BY 1 ORDER BY 1
        """, params)
        par_annee = cur.fetchall()
        cur.execute(f"""
            SELECT EXTRACT(MONTH FROM o.date_obs)::int AS mois, count(*) AS n
            {base} AND o.date_obs IS NOT NULL
            GROUP BY 1 ORDER BY 1
        """, params)
        par_mois = cur.fetchall()
        cur.execute(f"""
            SELECT e.cd_nom, COALESCE(e.nom_vernaculaire, e.nom_scientifique) AS nom,
                   e.score_risque, e.protege, count(*) AS n
            {base}
            GROUP BY e.cd_nom ORDER BY n DESC LIMIT 12
        """, params)
        top_especes = cur.fetchall()
        cur.execute(f"""
            SELECT ap2.code_oaci, ap2.nom, count(*) AS n
            FROM app.occurrences o
            JOIN app.especes e ON e.cd_nom = o.cd_nom
            JOIN app.occurrences_aeroport oa2 ON oa2.occurrence_id = o.id
            JOIN app.aeroports ap2 ON ap2.id = oa2.aeroport_id
            {filtres}
            GROUP BY ap2.code_oaci, ap2.nom ORDER BY n DESC
        """, params)
        par_aeroport = cur.fetchall()
    return {"totaux": totaux, "par_annee": par_annee, "par_mois": par_mois,
            "top_especes": top_especes, "par_aeroport": par_aeroport}

# --------------------------------------------------------------- sémantique
def semantic_search(vec: list, limit: int = 8):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT cd_nom, nom_scientifique, nom_vernaculaire, classe, famille,
                   score_risque, protege,
                   1 - (embedding <=> %s::vector) AS similarite
            FROM app.especes
            WHERE embedding IS NOT NULL
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (str(vec), str(vec), limit),
        )
        return cur.fetchall()
