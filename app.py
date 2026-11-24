# app.py

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from rag import initialiser_chatbot
import threading

app = FastAPI()
logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Question(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    profil: str = "employe"

chatbots = {}
chatbots_lock = threading.Lock()

def get_chatbot(profil):
    with chatbots_lock:
        if profil not in chatbots:
            chatbots[profil] = initialiser_chatbot(profil)
        return chatbots[profil]

@app.get("/")
def accueil():
    return {"message": "Chatbot RAG opérationnel ✅"}

@app.post("/chat")
def chat(question: Question):
    question_text = question.question.strip()
    if not question_text:
        raise HTTPException(status_code=422, detail="La question ne peut pas etre vide")
    if question.profil not in {"employe", "manager", "admin"}:
        raise HTTPException(status_code=400, detail="Profil utilisateur inconnu")

    try:
        bot = get_chatbot(question.profil)
        if not bot:
            raise HTTPException(status_code=500, detail="Chatbot non disponible")

        # Appeler la chaine RAG
        reponse = bot.invoke(question_text)

        return {
            "reponse": reponse,
            "sources": []
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Erreur lors de la generation de la reponse")
        raise HTTPException(status_code=500, detail="Erreur lors de la generation de la reponse")

@app.get("/profils")
def liste_profils():
    return {"profils": ["employe", "manager", "admin"]}