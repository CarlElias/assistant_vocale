import base64
import logging
import os

from dotenv import load_dotenv

# Charge le fichier .env AVANT d'importer worker, qui lit sa configuration à l'import.
load_dotenv()

from flask import Flask, jsonify, render_template, request  # noqa: E402
from flask_cors import CORS  # noqa: E402

import worker  # noqa: E402
from worker import ServiceError  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
log = logging.getLogger("assistant")

# Voix proposées dans l'interface : (identifiant Watson, libellé).
# Elles correspondent aux voix embarquées dans models/tts.
VOICES = [
    ("fr-FR_ReneeV3Voice", "Renée — Français (France)"),
    ("fr-FR_NicolasV3Voice", "Nicolas — Français (France)"),
    ("fr-CA_LouiseV3Voice", "Louise — Français (Canada)"),
    ("en-US_MichaelV3Voice", "Michael — Anglais (US)"),
    ("en-US_HenryV3Voice", "Henry — Anglais (US)"),
    ("en-US_LisaV3Voice", "Lisa — Anglais (US)"),
    ("en-US_KevinV3Voice", "Kevin — Anglais (US)"),
    ("en-US_EmilyV3Voice", "Emily — Anglais (US)"),
    ("en-US_AllisonV3Voice", "Allison — Anglais (US)"),
    ("en-US_OliviaV3Voice", "Olivia — Anglais (US)"),
    ("en-GB_KateV3Voice", "Kate — Anglais (UK)"),
    ("en-GB_JamesV3Voice", "James — Anglais (UK)"),
    ("en-GB_CharlotteV3Voice", "Charlotte — Anglais (UK)"),
    ("it-IT_FrancescaV3Voice", "Francesca — Italien"),
]
VOICE_IDS = {voice_id for voice_id, _ in VOICES}

MAX_MESSAGE_LENGTH = 2000

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 Mo max par requête (audio)
# Autorise les appels à l'API depuis une autre origine (ex. un frontend servi ailleurs).
CORS(app, resources={r"/*": {"origins": "*"}})


def error(message, status):
    return jsonify({"error": message}), status


@app.errorhandler(ServiceError)
def handle_service_error(exc):
    return error(str(exc), 502)


@app.errorhandler(413)
def handle_too_large(_exc):
    return error("Enregistrement trop volumineux (10 Mo maximum).", 413)


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html", voices=VOICES, default_voice=worker.TTS_VOICE)


@app.route("/health", methods=["GET"])
def health():
    return jsonify(worker.check_services())


@app.route("/speech-to-text", methods=["POST"])
def speech_to_text_route():
    audio_binary = request.get_data()
    if not audio_binary:
        return error("Aucun audio reçu.", 400)
    # Le navigateur envoie le type réel de l'enregistrement (webm/opus, ogg…) :
    # Watson en a besoin pour décoder l'audio.
    content_type = request.content_type or "audio/webm"
    text = worker.speech_to_text(audio_binary, content_type)
    log.info("Texte reconnu : %r", text)
    return jsonify({"text": text})


@app.route("/process-message", methods=["POST"])
def process_message_route():
    data = request.get_json(silent=True) or {}
    user_message = str(data.get("userMessage", "")).strip()
    voice = data.get("voice") or ""
    history = data.get("history") if isinstance(data.get("history"), list) else []

    if not user_message:
        return error("Le message est vide.", 400)
    if len(user_message) > MAX_MESSAGE_LENGTH:
        return error(f"Le message dépasse {MAX_MESSAGE_LENGTH} caractères.", 400)
    if voice and voice != "default" and voice not in VOICE_IDS:
        return error("Voix inconnue.", 400)

    log.info("Message utilisateur : %r (voix : %s)", user_message, voice or "défaut")
    response_text = worker.openai_process_message(user_message, history)
    # Supprime les lignes vides pour une lecture vocale plus fluide.
    response_text = "\n".join(line for line in response_text.splitlines() if line.strip())

    # La synthèse vocale est facultative : si Watson TTS est indisponible on renvoie
    # quand même le texte, et le navigateur utilise sa propre synthèse vocale.
    response_speech = None
    try:
        audio = worker.text_to_speech(response_text, voice)
        # L'audio est binaire : on l'encode en base64 pour le transporter dans du JSON.
        response_speech = base64.b64encode(audio).decode("utf-8")
    except ServiceError as exc:
        log.warning("Réponse envoyée sans audio : %s", exc)

    return jsonify({"openaiResponseText": response_text, "openaiResponseSpeech": response_speech})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
