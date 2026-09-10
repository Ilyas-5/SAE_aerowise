"""Configuration partagée des scripts ETL (lue depuis ../.env)."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATABASE_URL   = os.getenv("DATABASE_URL", "postgresql://aerowise:aerowise@localhost:5432/aerowise")
AEROPORTS      = [c.strip().upper() for c in os.getenv("AEROPORTS", "LFPG,LFPO,LFLL").split(",") if c.strip()]
RADIUS_MAX_KM  = float(os.getenv("RADIUS_MAX_KM", "50"))

GBIF_USER      = os.getenv("GBIF_USER", "")
GBIF_PASSWORD  = os.getenv("GBIF_PASSWORD", "")
GBIF_EMAIL     = os.getenv("GBIF_EMAIL", "")
GBIF_TAXON_KEYS = [k.strip() for k in os.getenv("GBIF_TAXON_KEYS", "212,359").split(",") if k.strip()]

WIKI_LIMIT      = int(os.getenv("WIKI_LIMIT", "400"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
