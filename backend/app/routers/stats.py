from fastapi import APIRouter
from ..services import queries

router = APIRouter(prefix="/api/stats", tags=["stats"])

@router.get("")
def globales():
    """Tableau de bord global : totaux, répartitions par classe / année / mois,
    top espèces, comparaison entre aéroports."""
    return queries.stats_globales()

@router.get("/series")
def series(aeroport: str | None = None,
           classe: str | None = None,
           annee_min: int | None = None):
    """Séries filtrables (aéroport, classe, année min) pour le dashboard."""
    return queries.stats_series(aeroport, classe, annee_min)
