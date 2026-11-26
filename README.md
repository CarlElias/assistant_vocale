# Assistant vocal — OpenAI + IBM Watson Speech

Assistant vocal web : on lui parle (ou on lui écrit), il répond à voix haute.

- **Parole → texte** : IBM Watson Speech-to-Text (modèle `fr-FR_Multimedia`)
- **Compréhension et réponse** : modèle GPT d'OpenAI (avec mémoire de la conversation)
- **Texte → parole** : IBM Watson Text-to-Speech (14 voix : français, anglais, italien)
- **Backend** : Python / Flask — **Frontend** : HTML, CSS, JavaScript

## Fonctionnalités

- Conversation au micro ou au clavier, avec suggestions de questions au démarrage
- Enregistrement avec chronomètre, vu-mètre, annulation (bouton ou `Échap`) et arrêt automatique à 60 s
- Réponse lue automatiquement, bouton pour réécouter chaque réponse et chaque enregistrement
- Choix de la voix (mémorisé), thème clair / sombre (mémorisé), bouton « nouvelle conversation »
- Indicateurs d'état des services (OpenAI, reconnaissance vocale, synthèse vocale)
- Si Watson Text-to-Speech est indisponible, la réponse s'affiche quand même et le navigateur la lit avec sa propre voix
- Interface responsive (ordinateur et mobile)

## Fonctionnement

```
Navigateur (micro / clavier)
   │  1. audio enregistré         ┌──────────────────────────┐
   ├────── POST /speech-to-text ─▶│                          │──▶ Watson STT
   │  2. texte reconnu            │   Flask (app/server.py)  │
   │◀─────────────────────────────│      + app/worker.py     │
   │  3. message + historique     │                          │──▶ OpenAI (GPT)
   ├────── POST /process-message ▶│                          │──▶ Watson TTS
   │  4. réponse texte + audio    └──────────────────────────┘
   │◀──── { texte, audio base64 }
```

1. L'utilisateur clique sur le micro, parle, puis reclique : le navigateur envoie l'enregistrement (webm/ogg Opus) à `/speech-to-text`.
2. Flask transmet l'audio à Watson STT avec son type réel et renvoie la transcription.
3. Le texte (transcrit ou tapé) est envoyé à `/process-message` avec la voix choisie et les derniers échanges.
4. Flask demande une réponse à OpenAI, la fait lire par Watson TTS, puis renvoie le texte et l'audio WAV encodé en base64.

## Structure du projet

```
assistant_vocale/
├── app/                      # Application Flask
│   ├── server.py             # Routes HTTP, validation, gestion d'erreurs
│   ├── worker.py             # Appels aux services : Watson STT, OpenAI, Watson TTS
│   ├── templates/
│   │   └── index.html        # Interface de chat
│   └── static/
│       ├── css/style.css     # Styles (thèmes clair et sombre)
│       └── js/script.js      # Micro, appels API, messages, lecture audio
├── watson/                   # Services IBM Watson auto-hébergés (Docker)
│   ├── stt/                  # Speech-to-Text (en-US, fr-FR)
│   └── tts/                  # Text-to-Speech (14 voix)
├── tests/                    # Tests de l'API (services externes simulés)
├── run.py                    # Point d'entrée : python run.py
├── Dockerfile                # Image de l'application
├── docker-compose.yml        # Application + Watson STT + Watson TTS
├── requirements.txt
└── .env.example              # Modèle de configuration
```

## Prérequis

- Python 3.10+
- Une clé API OpenAI
- Pour la voix : Docker et une [clé d'accès IBM Entitled Registry](https://myibm.ibm.com/products-services/containerlibrary) (images Watson auto-hébergées, voir [watson/README.md](watson/README.md)), **ou** une instance Watson Speech sur IBM Cloud

## Configuration

```sh
cp .env.example .env
```

Puis renseignez au minimum `OPENAI_API_KEY`. Variables disponibles :

| Variable | Défaut | Description |
| --- | --- | --- |
| `OPENAI_API_KEY` | — | Clé API OpenAI (obligatoire) |
| `OPENAI_MODEL` | `gpt-4o-mini` | Modèle de chat utilisé |
| `STT_URL` | `http://localhost:1080` | URL du service Watson Speech-to-Text |
| `STT_MODEL` | `fr-FR_Multimedia` | Modèle de reconnaissance (`en-US_Multimedia` pour l'anglais) |
| `STT_APIKEY` | — | Clé API, seulement pour une instance IBM Cloud |
| `TTS_URL` | `http://localhost:1081` | URL du service Watson Text-to-Speech |
| `TTS_VOICE` | `fr-FR_ReneeV3Voice` | Voix par défaut |
| `TTS_APIKEY` | — | Clé API, seulement pour une instance IBM Cloud |
| `PORT` | `8000` | Port de l'application |
| `FLASK_DEBUG` | `0` | `1` pour le mode debug |

Le fichier `.env` est ignoré par git : ne commitez jamais de clé.

## Lancement

### Option 1 — Tout avec Docker Compose

```sh
echo $IBM_ENTITLEMENT_KEY | docker login -u cp --password-stdin cp.icr.io
docker compose up --build
```

Ouvrez <http://localhost:8000>. Le premier build des images Watson peut prendre une dizaine de minutes.

### Option 2 — Application en local

Lancez d'abord les services Watson (ou pointez `STT_URL` / `TTS_URL` vers IBM Cloud) :

```sh
cd watson/stt && docker build . -t stt-standalone
docker run --rm -it --env ACCEPT_LICENSE=true --publish 1080:1080 stt-standalone

cd watson/tts && docker build . -t tts-standalone
docker run --rm -it --env ACCEPT_LICENSE=true --publish 1081:1080 tts-standalone
```

Puis l'application :

```sh
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Ouvrez <http://localhost:8000>. Le micro ne fonctionne que sur `localhost` ou en HTTPS (exigence des navigateurs).

### Option 3 — Application seule avec Docker

```sh
docker build . -t assistant_vocale
docker run --env-file .env -p 8000:8000 assistant_vocale
```

Depuis le conteneur, `localhost` désigne le conteneur lui-même : utilisez par exemple `STT_URL=http://host.docker.internal:1080`.

## API

| Méthode | Route | Corps | Réponse |
| --- | --- | --- | --- |
| `GET` | `/` | — | Page HTML |
| `GET` | `/health` | — | `{ "openai": bool, "stt": bool, "tts": bool }` |
| `POST` | `/speech-to-text` | audio brut, en-tête `Content-Type` (ex. `audio/webm;codecs=opus`) | `{ "text": "..." }` |
| `POST` | `/process-message` | `{ "userMessage": "...", "voice": "fr-FR_ReneeV3Voice", "history": [{ "role": "user", "content": "..." }] }` | `{ "openaiResponseText": "...", "openaiResponseSpeech": "<wav base64>" \| null }` |

En cas d'erreur, la réponse est `{ "error": "message" }` avec le code `400` (requête invalide), `413` (audio trop volumineux) ou `502` (service externe indisponible).

## Tests

```sh
pip install pytest
python -m pytest tests
```

## Voix disponibles

- Français : `fr-FR_ReneeV3Voice`, `fr-FR_NicolasV3Voice`, `fr-CA_LouiseV3Voice`
- Anglais : `en-US_MichaelV3Voice`, `en-US_HenryV3Voice`, `en-US_LisaV3Voice`, `en-US_KevinV3Voice`, `en-US_EmilyV3Voice`, `en-US_AllisonV3Voice`, `en-US_OliviaV3Voice`, `en-GB_KateV3Voice`, `en-GB_JamesV3Voice`, `en-GB_CharlotteV3Voice`
- Italien : `it-IT_FrancescaV3Voice`

## Navigateurs

Chrome, Edge et Firefox enregistrent en Opus (webm/ogg), format accepté par Watson. Safari enregistre en MP4/AAC, que Watson STT ne lit pas : la saisie au clavier reste disponible.
