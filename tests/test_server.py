"""Tests de l'API Flask, avec les services externes simulés."""
import base64
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402
import worker  # noqa: E402
from worker import ServiceError  # noqa: E402


@pytest.fixture
def client():
    server.app.config["TESTING"] = True
    return server.app.test_client()


def test_index_lists_voices(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "fr-FR_ReneeV3Voice" in html
    assert "/static/script.js" in html


def test_speech_to_text_forwards_content_type(client, monkeypatch):
    seen = {}

    def fake_stt(audio, content_type):
        seen.update(audio=audio, content_type=content_type)
        return "bonjour"

    monkeypatch.setattr(worker, "speech_to_text", fake_stt)
    res = client.post("/speech-to-text", data=b"abc", content_type="audio/webm;codecs=opus")
    assert res.status_code == 200
    assert res.get_json() == {"text": "bonjour"}
    assert seen == {"audio": b"abc", "content_type": "audio/webm;codecs=opus"}


def test_speech_to_text_requires_audio(client):
    res = client.post("/speech-to-text", data=b"")
    assert res.status_code == 400


def test_process_message_returns_text_and_audio(client, monkeypatch):
    calls = {}

    def fake_openai(message, history):
        calls["openai"] = (message, history)
        return "Salut !\n\nComment ça va ?"

    def fake_tts(text, voice):
        calls["tts"] = (text, voice)
        return b"RIFF"

    monkeypatch.setattr(worker, "openai_process_message", fake_openai)
    monkeypatch.setattr(worker, "text_to_speech", fake_tts)

    history = [{"role": "user", "content": "avant"}]
    res = client.post(
        "/process-message",
        json={"userMessage": "Bonjour", "voice": "fr-FR_NicolasV3Voice", "history": history},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["openaiResponseText"] == "Salut !\nComment ça va ?"
    assert base64.b64decode(data["openaiResponseSpeech"]) == b"RIFF"
    assert calls["openai"] == ("Bonjour", history)
    assert calls["tts"] == ("Salut !\nComment ça va ?", "fr-FR_NicolasV3Voice")


def test_process_message_without_tts_still_answers(client, monkeypatch):
    monkeypatch.setattr(worker, "openai_process_message", lambda m, h: "Réponse")

    def broken_tts(text, voice):
        raise ServiceError("TTS indisponible")

    monkeypatch.setattr(worker, "text_to_speech", broken_tts)
    res = client.post("/process-message", json={"userMessage": "Bonjour", "voice": ""})
    assert res.status_code == 200
    assert res.get_json() == {"openaiResponseText": "Réponse", "openaiResponseSpeech": None}


def test_process_message_openai_error(client, monkeypatch):
    def broken_openai(message, history):
        raise ServiceError("Le service OpenAI n'a pas pu répondre.")

    monkeypatch.setattr(worker, "openai_process_message", broken_openai)
    res = client.post("/process-message", json={"userMessage": "Bonjour"})
    assert res.status_code == 502
    assert "OpenAI" in res.get_json()["error"]


@pytest.mark.parametrize(
    "payload",
    [{}, {"userMessage": "   "}, {"userMessage": "x" * 2001}, {"userMessage": "ok", "voice": "inconnue"}],
)
def test_process_message_validation(client, payload):
    res = client.post("/process-message", json=payload)
    assert res.status_code == 400


def test_worker_stt_parses_all_results(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [
                    {"alternatives": [{"transcript": "bonjour "}]},
                    {"alternatives": [{"transcript": "tout le monde "}]},
                ]
            }

    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse()

    monkeypatch.setattr(worker.requests, "post", fake_post)
    assert worker.speech_to_text(b"audio", "audio/ogg;codecs=opus") == "bonjour tout le monde"
    assert captured["headers"]["Content-Type"] == "audio/ogg;codecs=opus"
    assert captured["params"]["model"] == worker.STT_MODEL


def test_worker_openai_requires_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ServiceError):
        worker.openai_process_message("Bonjour")


def test_no_hardcoded_openai_key():
    with open(worker.__file__, encoding="utf-8") as f:
        assert "sk-" not in f.read()
