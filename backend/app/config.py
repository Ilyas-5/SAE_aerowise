import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")

DATABASE_URL       = os.getenv("DATABASE_URL", "postgresql://aerowise:aerowise@localhost:5432/aerowise")
AGENT_DATABASE_URL = os.getenv("AGENT_DATABASE_URL", "postgresql://aerowise_ro:aerowise_ro@localhost:5432/aerowise")
RADIUS_MAX_KM      = float(os.getenv("RADIUS_MAX_KM", "50"))

# Agent IA — toute API « compatible OpenAI » : OpenAI, Mistral, Groq, Ollama…
LLM_API_KEY  = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY") or ""
LLM_MODEL    = os.getenv("LLM_MODEL", "gpt-4o-mini")
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None   # vide = api.openai.com

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
