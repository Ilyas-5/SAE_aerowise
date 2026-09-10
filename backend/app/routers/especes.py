from fastapi import APIRouter, HTTPException, Query
from ..services import queries

router = APIRouter(prefix="/api/especes", tags=["especes"])

@router.get("")
def rechercher(q: str | None = Query(None),
               classe: str | None = None,
               protegees: bool = False,
               observees: bool = False,
               tri: str = Query("pertinence", pattern="^(pertinence|risque|nom)$"),
               limit: int = Query(20, le=100)):
    q = (q or "").strip()
    if len(q) < 2:
        q = None
    if q is None and not (classe or protegees or observees):
        return []
    return queries.search_especes(q, limit, classe, protegees, observees, tri)

@router.get("/{cd_nom}")
def fiche(cd_nom: int):
    espece = queries.get_espece(cd_nom)
    if espece is None:
        raise HTTPException(404, "Espèce inconnue")
    return espece
