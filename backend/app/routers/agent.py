"""Agent IA à outils (tool calling, API compatible OpenAI).

Fonctionne avec tout fournisseur exposant l'API OpenAI : OpenAI, Mistral,
Groq, Ollama… — voir LLM_BASE_URL / LLM_MODEL dans .env.

Choix d'architecture : les questions structurées ("top 10 espèces dangereuses
autour de LFPG") passent par du SQL réel via les mêmes fonctions que l'API
REST ; l'outil executer_sql (rôle read-only) couvre les questions hors cadre ;
la recherche sémantique (pgvector) ne sert qu'aux questions qualitatives.
L'agent est une interface en langage naturel vers la base, pas un RAG qui
paraphrase des documents.
"""
import json
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from openai import OpenAI
import psycopg
from psycopg.rows import dict_row
from ..config import LLM_API_KEY, LLM_MODEL, LLM_BASE_URL, EMBEDDING_MODEL, RADIUS_MAX_KM, AGENT_DATABASE_URL
from ..services import queries

router = APIRouter(prefix="/api/agent", tags=["agent"])

SCHEMA_SQL = """Schéma PostgreSQL (schéma `app`, PostGIS activé) :
- app.aeroports(id, code_oaci, code_iata, nom, municipalite, pays, geom Point4326)
- app.especes(cd_nom PK, nom_scientifique, nom_vernaculaire, regne, classe, ordre, famille,
  rang, masse_g, gregarisme 0-1, habitat_attirance 0-1, protege bool, statut_protection,
  description, url_photo, score_risque 0-100)
- app.occurrences(id, gbif_id, cd_nom FK, geom Point4326, date_obs, incertitude_m, source)
- app.occurrences_aeroport(aeroport_id FK, occurrence_id FK, distance_m)  -- précalcul <= rayon max
Astuces : jointure type occurrences_aeroport -> occurrences -> especes ;
EXTRACT(MONTH FROM date_obs) pour la saisonnalité ; distance_m est en mètres."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "rechercher_espece",
            "description": "Recherche d'espèces par nom (vernaculaire ou scientifique), tolérante aux fautes.",
            "parameters": {
                "type": "object",
                "properties": {"q": {"type": "string", "description": "Nom ou fragment de nom"}},
                "required": ["q"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fiche_espece",
            "description": "Fiche complète d'une espèce (taxonomie, masse, score de risque, protection, "
                           "description) + où elle a été observée autour de quels aéroports.",
            "parameters": {
                "type": "object",
                "properties": {"cd_nom": {"type": "integer", "description": "Identifiant cd_nom de l'espèce"}},
                "required": ["cd_nom"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "especes_autour",
            "description": "Espèces observées autour d'un aéroport, triées par score de risque décroissant, "
                           "avec nombre d'observations et distance minimale. Filtres : rayon (km), mois (1-12), "
                           "classe (ex: Aves, Mammalia), uniquement les espèces protégées.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code_oaci": {"type": "string", "description": "Code OACI de l'aéroport, ex: LFPG"},
                    "rayon_km": {"type": "number", "description": f"Rayon en km (défaut 13, max {RADIUS_MAX_KM:g})"},
                    "mois": {"type": "integer", "description": "Mois 1-12 (optionnel)"},
                    "classe": {"type": "string", "description": "Classe taxonomique (optionnel)"},
                    "uniquement_protegees": {"type": "boolean"},
                    "limite": {"type": "integer", "description": "Nombre max d'espèces (défaut 15)"},
                },
                "required": ["code_oaci"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "executer_sql",
            "description": "Exécute une requête SQL en LECTURE SEULE (rôle dédié, timeout 5 s, max 200 lignes). "
                           "À utiliser quand les autres outils ne couvrent pas la question (agrégats par mois, "
                           "croisements, classements personnalisés…). Toujours mettre un LIMIT. "
                           "Le schéma est décrit dans le message système.",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "Requête SELECT (ou WITH) unique"}},
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recherche_semantique",
            "description": "Recherche sémantique dans les descriptions d'espèces (questions qualitatives : "
                           "habitat, comportement, régime alimentaire…). À n'utiliser que si les autres "
                           "outils ne suffisent pas.",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string"}},
                "required": ["question"],
            },
        },
    },
]

def _sql_lecture_seule(sql: str, max_lignes: int = 200):
    """Exécute une requête via le rôle read-only aerowise_ro (timeout 5 s)."""
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        return {"erreur": "une seule requête à la fois"}
    if not s.lower().startswith(("select", "with")):
        return {"erreur": "SELECT/WITH uniquement"}
    with psycopg.connect(AGENT_DATABASE_URL, row_factory=dict_row) as conn, conn.cursor() as cur:
        cur.execute(s)
        lignes = cur.fetchmany(max_lignes)
        return {"lignes": lignes, "n": len(lignes), "tronque": len(lignes) == max_lignes}

_embedder = None
def _embed(text: str):
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer  # import paresseux
        _embedder = SentenceTransformer(EMBEDDING_MODEL)
    return _embedder.encode([text], normalize_embeddings=True)[0].tolist()

def run_tool(name: str, args: dict):
    try:
        if name == "rechercher_espece":
            return queries.search_especes(args["q"], limit=8)
        if name == "fiche_espece":
            return queries.get_espece(int(args["cd_nom"])) or {"erreur": "espèce inconnue"}
        if name == "especes_autour":
            rayon = min(float(args.get("rayon_km") or 13), RADIUS_MAX_KM)
            return queries.stats_aeroport(
                args["code_oaci"], rayon,
                mois=args.get("mois"), classe=args.get("classe"),
                uniquement_protegees=bool(args.get("uniquement_protegees")),
                limite=int(args.get("limite") or 15),
            )
        if name == "executer_sql":
            return _sql_lecture_seule(args["sql"])
        if name == "recherche_semantique":
            try:
                vec = _embed(args["question"])
            except ImportError:
                return {"erreur": "sentence-transformers non installé côté backend "
                                  "(pip install sentence-transformers)"}
            return queries.semantic_search(vec, limit=8)
        return {"erreur": f"outil inconnu : {name}"}
    except Exception as exc:  # l'agent doit voir l'erreur, pas planter la requête
        return {"erreur": str(exc)}

def system_prompt():
    aeros = ", ".join(f"{a['code_oaci']} ({a['nom']})" for a in queries.get_aeroports())
    return (
        "Tu es l'assistant d'AeroWise, un outil d'analyse du risque aviaire autour des aéroports. "
        f"Aéroports disponibles en base : {aeros}. "
        f"Les observations sont matérialisées jusqu'à {RADIUS_MAX_KM:g} km ; le périmètre de "
        "référence OACI est 13 km. Utilise les outils pour répondre à partir des données réelles, "
        "ne réponds jamais de mémoire sur le contenu de la base. Réponds en français, de façon "
        "concise, en citant les chiffres (score de risque /100, nombre d'observations, distances). "
        "Rappelle si pertinent que l'absence d'observation n'implique pas l'absence de l'espèce "
        "(biais d'échantillonnage des données naturalistes). Pour les questions qui sortent des "
        "outils dédiés, écris toi-même la requête avec executer_sql (lecture seule).\n\n" + SCHEMA_SQL
    )

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: list[ChatMessage]

def _serialize(obj):
    return json.loads(json.dumps(obj, default=str, ensure_ascii=False))

def _extra_content_tool_call(tool_call):
    """Récupère les champs fournisseur ajoutés par l'endpoint OpenAI-compatible.

    Gemini place notamment sa thought_signature dans :
    extra_content.google.thought_signature
    """
    extra = getattr(tool_call, "extra_content", None)

    # Les champs non standard peuvent aussi être rangés dans model_extra
    # par les modèles Pydantic utilisés par le SDK OpenAI.
    if extra is None:
        model_extra = getattr(tool_call, "model_extra", None)
        if isinstance(model_extra, dict):
            extra = model_extra.get("extra_content")

    # Dernier filet de sécurité : sérialiser l'objet du SDK.
    if extra is None and hasattr(tool_call, "model_dump"):
        try:
            dumped = tool_call.model_dump()
            if isinstance(dumped, dict):
                extra = dumped.get("extra_content")
        except Exception:
            pass

    return extra if isinstance(extra, dict) else {}


def _thought_signature(tool_call):
    """Extrait la thought_signature Gemini d'un fragment de tool call."""
    extra = _extra_content_tool_call(tool_call)
    google = extra.get("google")
    if isinstance(google, dict):
        sig = google.get("thought_signature")
        if sig:
            return sig
    return None


def _accumuler_tool_calls(deltas, acc):
    """Reconstitue les tool_calls à partir des fragments du flux.

    Gemini peut omettre ``index`` dans les chunks streamés et ajoute une
    ``thought_signature`` qu'il faut impérativement renvoyer au tour suivant.
    """
    for position, d in enumerate(deltas):
        i = getattr(d, "index", None)
        call_id = getattr(d, "id", None)

        # Gemini peut ne pas renseigner index.
        if i is None:
            # Un ID existant est le meilleur moyen de retrouver le bon appel.
            if call_id:
                i = next(
                    (j for j, t in enumerate(acc) if t["id"] == call_id),
                    None,
                )

            # Pour plusieurs appels complets reçus dans le même chunk,
            # la position dans la liste permet de les distinguer.
            if i is None:
                if len(deltas) > 1:
                    i = position
                elif acc:
                    i = len(acc) - 1
                else:
                    i = 0

        while len(acc) <= i:
            acc.append({
                "id": "",
                "name": "",
                "arguments": "",
                "thought_signature": None,
            })

        if call_id:
            acc[i]["id"] = call_id

        function = getattr(d, "function", None)
        if function and getattr(function, "name", None):
            acc[i]["name"] = function.name

        if function and getattr(function, "arguments", None):
            acc[i]["arguments"] += function.arguments

        sig = _thought_signature(d)
        if sig:
            acc[i]["thought_signature"] = sig


def _tool_call_message(t):
    """Construit un tool_call à renvoyer au modèle.

    Pour Gemini 3.x, la thought_signature doit être rejouée exactement
    dans extra_content.google.thought_signature.
    """
    tc = {
        "id": t["id"],
        "type": "function",
        "function": {
            "name": t["name"],
            "arguments": t["arguments"],
        },
    }

    sig = t.get("thought_signature")

    # Normalement Gemini renvoie toujours une signature avec un function call.
    # Si un intermédiaire/SDK l'a perdue, Google autorise ce marqueur de
    # compatibilité pour un bloc de function call reconstruit manuellement.
    is_gemini = (
        "gemini" in str(LLM_MODEL).lower()
        or "generativelanguage.googleapis.com" in str(LLM_BASE_URL).lower()
    )
    if is_gemini:
        tc["extra_content"] = {
            "google": {
                "thought_signature": sig or "skip_thought_signature_validator"
            }
        }

    return tc


def executer_conversation(messages):
    """Générateur d'événements :
    {'type':'delta','text'} (texte au fil de l'eau),
    {'type':'etape','tool','input'} (appel d'outil),
    {'type':'fin'}.
    """
    client = OpenAI(api_key=LLM_API_KEY or None, base_url=LLM_BASE_URL)

    for _ in range(6):  # garde-fou : 6 tours d'outils max
        try:
            stream = client.chat.completions.create(
                model=LLM_MODEL,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.2,
                stream=True,
            )
        except Exception as exc:
            yield {
                "type": "delta",
                "text": (
                    f"⚠️ L'agent n'a pas pu appeler le modèle "
                    f"({type(exc).__name__}) : {exc}\n"
                    f"Vérifie OPENAI_API_KEY et LLM_MODEL dans le fichier .env "
                    f"(modèle actuel : {LLM_MODEL}), puis redémarre le backend."
                ),
            }
            yield {"type": "fin"}
            return

        contenu, acc_tc, fin = "", [], None

        try:
            for chunk in stream:
                if not chunk.choices:
                    continue

                choix = chunk.choices[0]
                delta = choix.delta

                if delta and delta.content:
                    contenu += delta.content
                    yield {"type": "delta", "text": delta.content}

                if delta and delta.tool_calls:
                    _accumuler_tool_calls(delta.tool_calls, acc_tc)

                if choix.finish_reason:
                    fin = choix.finish_reason

        except Exception as exc:
            yield {
                "type": "delta",
                "text": f"\n⚠️ Flux interrompu ({type(exc).__name__}) : {exc}",
            }
            yield {"type": "fin"}
            return

        # Aucun appel d'outil : la réponse texte est terminée.
        if not acc_tc:
            if not contenu:
                yield {
                    "type": "delta",
                    "text": (
                        "⚠️ Le modèle n'a renvoyé ni texte ni appel d'outil "
                        f"(finish_reason={fin!r})."
                    ),
                }

            yield {"type": "fin"}
            return

        # Gemini / certains endpoints OpenAI-compatibles peuvent omettre
        # finish_reason='tool_calls'. La présence réelle de tool_calls suffit.
        for i, t in enumerate(acc_tc):
            if not t["id"]:
                t["id"] = f"call_{i}"

        messages.append({
            "role": "assistant",
            "content": contenu or None,
            "tool_calls": [
                _tool_call_message(t)
                for t in acc_tc
            ],
        })

        # Exécute chaque outil puis ajoute son résultat à l'historique.
        for t in acc_tc:
            try:
                args = json.loads(t["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}

            yield {
                "type": "etape",
                "tool": t["name"],
                "input": args,
            }

            out = run_tool(t["name"], args)

            messages.append({
                "role": "tool",
                "tool_call_id": t["id"],
                "content": json.dumps(
                    _serialize(out),
                    ensure_ascii=False,
                )[:12000],
            })

        # La boucle recommence : le modèle reçoit maintenant
        # les résultats des outils et peut produire sa réponse finale.

    yield {
        "type": "delta",
        "text": "Je n'ai pas réussi à conclure en un nombre raisonnable d'étapes.",
    }
    yield {"type": "fin"}


def _historique(req: ChatRequest):
    if not req.messages:
        raise HTTPException(400, "Historique vide")
    return [{"role": "system", "content": system_prompt()}] + \
           [{"role": m.role, "content": m.content} for m in req.messages]

@router.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """Réponse en streaming SSE : la réponse apparaît au fil de l'eau côté UI."""
    messages = _historique(req)

    def sse():
        for evt in executer_conversation(messages):
            yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@router.post("/chat")
def chat(req: ChatRequest):
    """Version non-streamée (débogage, outils tiers) : même moteur, réponse en un bloc."""
    messages = _historique(req)
    reply, steps = "", []
    for evt in executer_conversation(messages):
        if evt["type"] == "delta":
            reply += evt["text"]
        elif evt["type"] == "etape":
            steps.append({"tool": evt["tool"], "input": evt["input"]})
    return {"reply": reply, "steps": steps}
