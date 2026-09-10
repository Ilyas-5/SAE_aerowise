from io import BytesIO
from fastapi import APIRouter, HTTPException, Query, Response
from openpyxl import Workbook
from ..config import RADIUS_MAX_KM
from ..services import queries

router = APIRouter(prefix="/api/aeroports", tags=["spatial"])

@router.get("")
def aeroports():
    return {"aeroports": queries.get_aeroports(), "rayon_max_km": RADIUS_MAX_KM}

def _check(rayon_km: float):
    if rayon_km > RADIUS_MAX_KM:
        raise HTTPException(400, f"Rayon > RADIUS_MAX_KM ({RADIUS_MAX_KM:g} km) : "
                                 "les données ne sont matérialisées que jusqu'à ce rayon.")

@router.get("/{code_oaci}/donnees")
def donnees(code_oaci: str):
    """Occurrences complètes (rayon max) en format compact — le filtrage
    rayon/mois/espèce se fait côté client, cf. Dashboard."""
    return queries.donnees_aeroport(code_oaci)

@router.get("/{code_oaci}/stats")
def stats(code_oaci: str,
          rayon_km: float = Query(13, gt=0),
          mois: int | None = Query(None, ge=1, le=12),
          classe: str | None = None,
          protegees: bool = False,
          limite: int = Query(30, le=200)):
    _check(rayon_km)
    return queries.stats_aeroport(code_oaci, rayon_km, mois, classe, protegees, limite)

@router.get("/{code_oaci}/hexgrid")
def hexgrid(code_oaci: str,
            rayon_km: float = Query(13, gt=0),
            taille_m: float = Query(1000, ge=200, le=5000),
            mois: int | None = Query(None, ge=1, le=12)):
    _check(rayon_km)
    return queries.hexgrid(code_oaci, rayon_km, taille_m, mois)

@router.get("/{code_oaci}/occurrences")
def occurrences(code_oaci: str,
                rayon_km: float = Query(13, gt=0),
                cd_nom: int | None = None,
                mois: int | None = Query(None, ge=1, le=12),
                limit: int = Query(4000, le=10000)):
    _check(rayon_km)
    return queries.occurrences_points(code_oaci, rayon_km, cd_nom, mois, limit)


@router.get("/{code_oaci}/export.xlsx")
def export_xlsx(code_oaci: str,
                rayon_km: float = Query(13, gt=0),
                mois: int | None = Query(None, ge=1, le=12),
                annee_min: int | None = Query(None, ge=1900)):
    """Export Excel (2 feuilles : espèces agrégées + observations brutes)
    respectant les filtres courants du dashboard."""
    _check(rayon_km)
    data = queries.export_data(code_oaci, rayon_km, mois, annee_min)

    wb = Workbook(write_only=True)
    ws1 = wb.create_sheet("Espèces")
    ws1.append(["Nom", "Nom scientifique", "Classe", "Famille", "Score de risque",
                "Protégée", "Statuts", "Observations", "Distance min (m)",
                "Première obs.", "Dernière obs."])
    for e in data["especes"]:
        ws1.append([e["nom"], e["nom_scientifique"], e["classe"], e["famille"],
                    float(e["score_risque"]) if e["score_risque"] is not None else None,
                    "oui" if e["protege"] else "non", e["statut_protection"],
                    e["n_obs"], e["dist_min_m"], e["premiere_obs"], e["derniere_obs"]])

    ws2 = wb.create_sheet("Observations")
    ws2.append(["Date", "Nom", "Nom scientifique", "Classe", "Score de risque",
                "Protégée", "Latitude", "Longitude", "Distance aéroport (m)", "ID GBIF"])
    for o in data["observations"]:
        ws2.append([o["date_obs"], o["nom"], o["nom_scientifique"], o["classe"],
                    float(o["score_risque"]) if o["score_risque"] is not None else None,
                    "oui" if o["protege"] else "non",
                    float(o["lat"]), float(o["lon"]), o["distance_m"], o["gbif_id"]])

    bio = BytesIO()
    wb.save(bio)
    nom = f"aerowise_{code_oaci.upper()}_{rayon_km:g}km"
    if mois: nom += f"_mois{mois}"
    if annee_min: nom += f"_depuis{annee_min}"
    return Response(
        content=bio.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nom}.xlsx"'},
    )
