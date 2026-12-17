import json

import psycopg
from fastapi import APIRouter, HTTPException, Query
from psycopg.rows import dict_row

from ..config import AGENT_DATABASE_URL

router = APIRouter(prefix="/api/qgis", tags=["qgis"])


@router.get("/features")
def qgis_features(limit: int = Query(5000, ge=1, le=5000)):
    """Retourne les points expérimentaux QGIS au format GeoJSON."""

    sql = """
        SELECT
            id,
            nom,
            categorie,
            description,
            ST_AsGeoJSON(geom) AS geometry,
            created_at
        FROM app.qgis_experimentation
        WHERE geom IS NOT NULL
          AND ST_X(geom) BETWEEN -180 AND 180
          AND ST_Y(geom) BETWEEN -90 AND 90
        ORDER BY id DESC
        LIMIT %s
    """

    try:
        with psycopg.connect(
            AGENT_DATABASE_URL,
            row_factory=dict_row
        ) as conn, conn.cursor() as cur:
            cur.execute(sql, (limit,))
            rows = cur.fetchall()
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Impossible de lire la couche expérimentale QGIS."
        ) from exc

    features = []

    for row in rows:
        raw_geometry = row["geometry"]
        if not raw_geometry:
            continue

        geometry = (
            json.loads(raw_geometry)
            if isinstance(raw_geometry, str)
            else raw_geometry
        )

        created_at = row["created_at"]

        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": {
                "id": row["id"],
                "nom": row["nom"],
                "categorie": row["categorie"],
                "description": row["description"],
                "created_at": created_at.isoformat() if created_at else None,
            },
        })

    return {
        "type": "FeatureCollection",
        "features": features,
    }
