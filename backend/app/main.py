from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from .routers import especes, spatial, agent, stats, qgis

app = FastAPI(title="AeroWise API", version="2.0")

app.add_middleware(GZipMiddleware, minimum_size=2048)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(especes.router)
app.include_router(spatial.router)
app.include_router(agent.router)
app.include_router(stats.router)
app.include_router(qgis.router)

@app.get("/api/health")
def health():
    return {"status": "ok"}
