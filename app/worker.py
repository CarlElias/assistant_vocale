"""Appels aux services externes : Watson Speech-to-Text, OpenAI et Watson Text-to-Speech.

Toute la configuration passe par des variables d'environnement (voir .env.example) :
aucune clé ni URL de service n'est écrite en dur dans le code.
"""
import logging
import os

import requests
from openai import OpenAI, OpenAIError

log = logging.getLogger(__name__)

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
STT_URL = os.getenv("STT_URL", "http://localhost:1080").rstrip("/")
STT_MODEL = os.getenv("STT_MODEL", "fr-FR_Multimedia")
STT_APIKEY = os.getenv("STT_APIKEY", "")
TTS_URL = os.getenv("TTS_URL", "http://localhost:1081").rstrip("/")
TTS_VOICE = os.getenv("TTS_VOICE", "fr-FR_ReneeV3Voice")
TTS_APIKEY = os.getenv("TTS_APIKEY", "")
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "60"))

SYSTEM_PROMPT = (
    "Tu es un assistant personnel vocal, chaleureux et efficace. "
    "Tu peux répondre aux questions, traduire des phrases, résumer des textes "
    "et donner des recommandations. Tes réponses seront lues à voix haute : "
    "sois clair et concis (quelques phrases), sans tableaux, listes à puces ni "
    "mise en forme Markdown. Réponds dans la langue de l'utilisateur."
)

# Nombre maximal de messages précédents envoyés à OpenAI comme contexte.
MAX_HISTORY = 10


class ServiceError(Exception):
    """Erreur d'un service externe, avec un message lisible par l'utilisateur."""


def _auth(apikey):
    # Les instances IBM Cloud s'authentifient avec ("apikey", <clé>) ;
    # les conteneurs auto-hébergés de watson/ n'ont pas besoin d'authentification.
    return ("apikey", apikey) if apikey else None


def speech_to_text(audio_binary, content_type="audio/webm"):
    """Transcrit un enregistrement audio en texte avec Watson Speech-to-Text."""
    if not audio_binary:
        raise ServiceError("Aucun audio reçu.")
    try:
        response = requests.post(
            f"{STT_URL}/speech-to-text/api/v1/recognize",
            params={"model": STT_MODEL},
            headers={"Content-Type": content_type},
            data=audio_binary,
            auth=_auth(STT_APIKEY),
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        log.error("Watson STT indisponible : %s", exc)
        raise ServiceError("Le service de reconnaissance vocale est indisponible.") from exc

    # Réponse : {"results": [{"alternatives": [{"transcript": "..."}]}, ...]}
    transcripts = [
        result["alternatives"][0]["transcript"].strip()
        for result in payload.get("results", [])
        if result.get("alternatives")
    ]
    return " ".join(t for t in transcripts if t)


def openai_process_message(user_message, history=None):
    """Envoie le message (et l'historique récent) à OpenAI et renvoie la réponse."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ServiceError("La variable OPENAI_API_KEY n'est pas configurée sur le serveur.")

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in (history or [])[-MAX_HISTORY:]:
        if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    try:
        client = OpenAI(api_key=api_key, timeout=REQUEST_TIMEOUT)
        completion = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            max_tokens=600,
        )
    except OpenAIError as exc:
        log.error("Erreur OpenAI : %s", exc)
        raise ServiceError("Le service OpenAI n'a pas pu répondre.") from exc

    return (completion.choices[0].message.content or "").strip()


def text_to_speech(text, voice=""):
    """Convertit un texte en audio WAV avec Watson Text-to-Speech."""
    if not voice or voice == "default":
        voice = TTS_VOICE
    try:
        response = requests.post(
            f"{TTS_URL}/text-to-speech/api/v1/synthesize",
            params={"voice": voice},
            headers={"Accept": "audio/wav", "Content-Type": "application/json"},
            json={"text": text},
            auth=_auth(TTS_APIKEY),
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        log.error("Watson TTS indisponible : %s", exc)
        raise ServiceError("Le service de synthèse vocale est indisponible.") from exc
    return response.content


def check_services():
    """Indique quels services sont joignables / configurés (pour l'interface)."""

    def reachable(url, apikey):
        try:
            return requests.get(url, auth=_auth(apikey), timeout=2).ok
        except requests.RequestException:
            return False

    return {
        "openai": bool(os.getenv("OPENAI_API_KEY")),
        "stt": reachable(f"{STT_URL}/speech-to-text/api/v1/models", STT_APIKEY),
        "tts": reachable(f"{TTS_URL}/text-to-speech/api/v1/voices", TTS_APIKEY),
    }
