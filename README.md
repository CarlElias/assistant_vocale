# Assistant vocal — OpenAI + IBM Watson Speech

Assistant vocal web : on lui parle (ou on lui écrit), il répond à voix haute.

- **Parole → texte** : IBM Watson Speech-to-Text (modèle `fr-FR_Multimedia`)
- **Compréhension et réponse** : modèle GPT d'OpenAI
- **Texte → parole** : IBM Watson Text-to-Speech (14 voix : français, anglais, italien)
- **Backend** : Python / Flask — **Frontend** : HTML, CSS, JavaScript

## Fonctionnement

```
Navigateur (micro / clavier)
   │  1. audio enregistré         ┌──────────────────────────┐
   ├────── POST /speech-to-text ─▶│                          │──▶ Watson STT
   │  2. texte reconnu            │      Flask (server.py)   │
   │◀─────────────────────────────│      + worker.py         │
   │  3. message utilisateur      │                          │──▶ OpenAI (GPT)
   ├────── POST /process-message ▶│                          │──▶ Watson TTS
   │  4. réponse texte + audio    └──────────────────────────┘
   │◀──── { texte, audio base64 }
```

1. L'utilisateur clique sur le micro, parle, puis reclique : le navigateur envoie l'enregistrement à `/speech-to-text`.
2. Flask transmet l'audio à Watson STT et renvoie la transcription.
3. Le texte (transcrit ou tapé) est envoyé à `/process-message` avec la voix choisie.
4. Flask demande une réponse à OpenAI, la fait lire par Watson TTS, puis renvoie le texte et l'audio (encodé en base64) que le navigateur affiche et joue.

## Structure du projet

| Chemin | Rôle |
| --- | --- |
| `server.py` | Application Flask : page d'accueil et routes API |
| `worker.py` | Appels aux services : Watson STT, OpenAI, Watson TTS |
| `templates/index.html` | Interface de chat |
| `static/script.js` | Enregistrement micro, appels API, affichage des messages, lecture audio |
| `static/style.css` | Styles de l'interface (thème clair / sombre) |
| `models/stt/` | Image Docker IBM Watson Speech-to-Text auto-hébergée (en-US, fr-FR) |
| `models/tts/` | Image Docker IBM Watson Text-to-Speech auto-hébergée (14 voix) |
| `Dockerfile` | Image de l'application Flask |
| `requirements.txt` | Dépendances Python |

## Prérequis

- Python 3.10+
- Une clé API OpenAI
- Docker, et une [clé d'accès IBM Entitled Registry](https://myibm.ibm.com/products-services/containerlibrary) pour construire les images Watson STT/TTS (voir [models/README.md](models/README.md))

## Lancer les services Watson (Docker)

```sh
echo $IBM_ENTITLEMENT_KEY | docker login -u cp --password-stdin cp.icr.io

cd models/stt && docker build . -t stt-standalone
docker run --rm -it --env ACCEPT_LICENSE=true --publish 1080:1080 stt-standalone

cd models/tts && docker build . -t tts-standalone
docker run --rm -it --env ACCEPT_LICENSE=true --publish 1081:1080 tts-standalone
```

Le premier build peut prendre une dizaine de minutes.

## Lancer l'application

```sh
pip install -r requirements.txt
python server.py
```

Ou avec Docker :

```sh
docker build . -t assistant_vocale
docker run -p 8000:8000 assistant_vocale
```

## API

| Méthode | Route | Corps | Réponse |
| --- | --- | --- | --- |
| `GET` | `/` | — | Page HTML |
| `POST` | `/speech-to-text` | audio brut | `{ "text": "..." }` |
| `POST` | `/process-message` | `{ "userMessage": "...", "voice": "fr-FR_ReneeV3Voice" }` | `{ "openaiResponseText": "...", "openaiResponseSpeech": "<wav base64>" }` |

## Voix disponibles

Français : `fr-FR_ReneeV3Voice`, `fr-FR_NicolasV3Voice`, `fr-CA_LouiseV3Voice`
Anglais : `en-US_MichaelV3Voice`, `en-US_HenryV3Voice`, `en-US_LisaV3Voice`, `en-US_KevinV3Voice`, `en-US_EmilyV3Voice`, `en-US_AllisonV3Voice`, `en-US_OliviaV3Voice`, `en-GB_KateV3Voice`, `en-GB_JamesV3Voice`, `en-GB_CharlotteV3Voice`
Italien : `it-IT_FrancescaV3Voice`
