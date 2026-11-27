"""API REST du chatbot (FastAPI).

Lancer :  uvicorn app.main:app --reload --port 8000
Docs interactives : http://localhost:8000/docs
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .engine import MoteurChatbot

RACINE = Path(__file__).resolve().parent.parent

# Origines autorisées à appeler l'API (site de votre camarade). En production,
# remplacez "*" par l'URL exacte du site, ex. ALLOWED_ORIGINS=https://monsite.sn
ORIGINES = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
LIMITE_PAR_MINUTE = int(os.getenv("RATE_LIMIT_PER_MIN", "30"))
# Journalise (sans IP ni identité) les questions restées sans réponse pour enrichir la base.
JOURNAL_SANS_REPONSE = os.getenv("LOG_UNANSWERED", "0") == "1"

moteur = MoteurChatbot()
app = FastAPI(title="Chatbot démarches administratives", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINES,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Le widget est servi par l'API : <script src="https://API/static/chatbot-widget.js">
app.mount("/static", StaticFiles(directory=RACINE / "widget"), name="static")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500, description="Question de l'usager")
    contexte: dict | None = Field(None, description="Valeur 'contexte' renvoyée par la réponse précédente")


class ChatResponse(BaseModel):
    reponse: str
    statut: str
    demarche: str | None = None
    confiance: float
    suggestions: list[str]
    transfert_humain: bool
    avertissement: str | None = None
    contexte: dict


_appels: dict[str, deque] = defaultdict(deque)


def _limiter(ip: str) -> None:
    """Limite simple en mémoire : LIMITE_PAR_MINUTE requêtes / minute / IP."""
    maintenant = time.time()
    file = _appels[ip]
    while file and maintenant - file[0] > 60:
        file.popleft()
    if len(file) >= LIMITE_PAR_MINUTE:
        raise HTTPException(status_code=429, detail="Trop de requêtes, réessayez dans une minute.")
    file.append(maintenant)


@app.get("/health")
def sante() -> dict:
    return {"statut": "ok", "version": moteur.kb["meta"]["version"]}


@app.get("/demarches")
def demarches() -> list[dict]:
    """Liste des démarches connues (utile pour afficher des boutons de départ)."""
    return moteur.catalogue()


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request) -> dict:
    _limiter(request.client.host if request.client else "inconnu")
    resultat = moteur.repondre(req.message, req.contexte)
    if JOURNAL_SANS_REPONSE and resultat["statut"] == "hors_base":
        with open(RACINE / "questions_sans_reponse.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"question": req.message, "ts": int(time.time())}, ensure_ascii=False) + "\n")
    return resultat


@app.get("/assistant", include_in_schema=False)
def assistant() -> FileResponse:
    """Page de chat en plein écran : le bouton « Aide » du site pointe vers cette adresse."""
    return FileResponse(RACINE / "web" / "assistant.html")

from fastapi.responses import RedirectResponse

@app.get("/", include_in_schema=False)
def accueil():
    return RedirectResponse("/assistant")
@app.get("/demo", include_in_schema=False)
def demo() -> FileResponse:
    return FileResponse(RACINE / "demo" / "index.html")
