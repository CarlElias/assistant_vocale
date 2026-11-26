"use strict";

// ---------- Éléments de la page ----------
const $ = (sel) => document.querySelector(sel);
const chatWindow = $("#chat-window");
const messageList = $("#message-list");
const welcome = $("#welcome");
const form = $("#composer");
const input = $("#message-input");
const actionBtn = $("#send-button");
const voiceSelect = $("#voice-options");
const recordingBar = $("#recording-bar");
const recTime = $("#rec-time");
const meterBars = [...document.querySelectorAll("#meter i")];
const toastEl = $("#toast");
const botTemplate = $("#bot-message-template");

const MAX_RECORDING_SECONDS = 60;
const MAX_HISTORY = 10;

// ---------- État ----------
const state = {
  busy: false, // une requête est en cours
  recorder: null, // { mediaRecorder, stream, audioCtx, timer, raf, cancelled }
  history: [], // [{ role: "user" | "assistant", content }]
  audio: null, // { el: HTMLAudioElement | null, button }
};

// ---------- Utilitaires ----------
const storage = {
  get(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {
      /* stockage indisponible : on ignore */
    }
  },
};

let toastTimer;
function showToast(message) {
  toastEl.textContent = message;
  toastEl.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toastEl.hidden = true), 5000);
}

function scrollToBottom() {
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function typingDots() {
  const wrap = document.createElement("span");
  wrap.className = "typing";
  wrap.innerHTML = "<span></span><span></span><span></span>";
  return wrap;
}

async function postJSON(url, options) {
  const response = await fetch(url, options);
  let data = {};
  try {
    data = await response.json();
  } catch (e) {
    /* réponse non JSON */
  }
  if (!response.ok) {
    throw new Error(data.error || `Erreur du serveur (${response.status}).`);
  }
  return data;
}

// ---------- Affichage des messages ----------
function hideWelcome() {
  welcome.hidden = true;
}

/** Ajoute un message utilisateur. Si `pending`, affiche des points d'attente. */
function addUserMessage(text, { pending = false } = {}) {
  hideWelcome();
  const line = document.createElement("div");
  line.className = "message user";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  if (pending) bubble.appendChild(typingDots());
  else bubble.textContent = text;
  line.appendChild(bubble);
  messageList.appendChild(line);
  scrollToBottom();
  return line;
}

/** Ajoute une bulle de l'assistant, d'abord avec l'animation « en train d'écrire ». */
function addBotMessage() {
  hideWelcome();
  const line = botTemplate.content.firstElementChild.cloneNode(true);
  line.querySelector(".text").appendChild(typingDots());
  line.querySelector(".replay").hidden = true;
  messageList.appendChild(line);
  scrollToBottom();
  return line;
}

function makeReplayButton(onClick) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "replay";
  btn.title = "Réécouter";
  btn.setAttribute("aria-label", "Réécouter");
  btn.innerHTML =
    '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4V5zM15.5 8.5a5 5 0 0 1 0 7" /></svg>';
  btn.addEventListener("click", onClick);
  return btn;
}

// ---------- Lecture audio ----------
function stopAudio() {
  if (!state.audio) return;
  if (state.audio.el) state.audio.el.pause();
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  state.audio.button?.classList.remove("playing");
  state.audio = null;
}

/** Joue un audio (URL ou data URI) ; à défaut, lit `fallbackText` avec la synthèse du navigateur. */
function playAudio({ src, fallbackText, voice, button }) {
  stopAudio();
  const current = { el: null, button };
  state.audio = current;
  button?.classList.add("playing");
  const done = () => {
    button?.classList.remove("playing");
    if (state.audio === current) state.audio = null;
  };

  if (src) {
    const el = new Audio(src);
    current.el = el;
    el.addEventListener("ended", done);
    el.addEventListener("error", done);
    el.play().catch(done); // lecture bloquée par le navigateur : on n'insiste pas
    return;
  }

  if (fallbackText && "speechSynthesis" in window) {
    const utterance = new SpeechSynthesisUtterance(fallbackText);
    utterance.lang = (voice || "fr-FR").slice(0, 5);
    utterance.onend = done;
    utterance.onerror = done;
    window.speechSynthesis.speak(utterance);
    return;
  }
  done();
}

// ---------- Conversation ----------
async function askAssistant(userText) {
  const line = addBotMessage();
  const textEl = line.querySelector(".text");
  const replay = line.querySelector(".replay");
  const voice = voiceSelect.value;

  try {
    const data = await postJSON("/process-message", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        userMessage: userText,
        voice,
        history: state.history.slice(-MAX_HISTORY),
      }),
    });

    const answer = data.openaiResponseText || "(réponse vide)";
    textEl.textContent = answer;
    state.history.push({ role: "user", content: userText }, { role: "assistant", content: answer });

    const src = data.openaiResponseSpeech ? `data:audio/wav;base64,${data.openaiResponseSpeech}` : null;
    const play = () => playAudio({ src, fallbackText: answer, voice, button: replay });
    replay.hidden = false;
    replay.addEventListener("click", play);
    play();
  } catch (err) {
    line.classList.add("error");
    textEl.textContent = err.message || "Une erreur est survenue.";
  } finally {
    scrollToBottom();
  }
}

async function sendText(text) {
  const clean = text.trim();
  if (!clean || state.busy) return;
  input.value = "";
  updateActionButton();
  setBusy(true);
  addUserMessage(clean);
  await askAssistant(clean);
  setBusy(false);
}

function setBusy(busy) {
  state.busy = busy;
  actionBtn.disabled = busy;
  document.querySelectorAll(".chip").forEach((c) => (c.disabled = busy));
  if (!busy) input.focus();
}

function updateActionButton() {
  actionBtn.classList.remove("send", "recording");
  if (state.recorder) {
    actionBtn.classList.add("recording");
    actionBtn.setAttribute("aria-label", "Arrêter l'enregistrement");
  } else if (input.value.trim()) {
    actionBtn.classList.add("send");
    actionBtn.setAttribute("aria-label", "Envoyer");
  } else {
    actionBtn.setAttribute("aria-label", "Parler");
  }
}

// ---------- Enregistrement vocal ----------
function pickMimeType() {
  // Formats acceptés par Watson Speech-to-Text, par ordre de préférence.
  const candidates = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/webm", "audio/ogg"];
  return candidates.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    showToast("L'enregistrement audio n'est pas pris en charge par ce navigateur.");
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    showToast("Accès au micro refusé. Autorisez le micro dans votre navigateur.");
    return;
  }

  stopAudio();
  const mimeType = pickMimeType();
  const mediaRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
  const chunks = [];
  const rec = { mediaRecorder, stream, cancelled: false };
  state.recorder = rec;

  mediaRecorder.addEventListener("dataavailable", (e) => e.data.size && chunks.push(e.data));
  mediaRecorder.addEventListener("stop", () => {
    const blob = new Blob(chunks, { type: mediaRecorder.mimeType || mimeType || "audio/webm" });
    if (!rec.cancelled) transcribeAndSend(blob);
  });
  mediaRecorder.start();

  // Chronomètre + arrêt automatique.
  const started = Date.now();
  recTime.textContent = "0:00";
  rec.timer = setInterval(() => {
    const s = Math.floor((Date.now() - started) / 1000);
    recTime.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    if (s >= MAX_RECORDING_SECONDS) stopRecording();
  }, 250);

  // Vu-mètre.
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    rec.audioCtx = new AudioCtx();
    const analyser = rec.audioCtx.createAnalyser();
    analyser.fftSize = 64;
    rec.audioCtx.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const draw = () => {
      analyser.getByteFrequencyData(data);
      meterBars.forEach((bar, i) => {
        const v = data[i * 2 + 1] / 255;
        bar.style.height = `${4 + v * 20}px`;
      });
      rec.raf = requestAnimationFrame(draw);
    };
    draw();
  } catch (e) {
    /* vu-mètre facultatif */
  }

  recordingBar.hidden = false;
  input.disabled = true;
  updateActionButton();
}

function stopRecording({ cancel = false } = {}) {
  const rec = state.recorder;
  if (!rec) return;
  rec.cancelled = cancel;
  clearInterval(rec.timer);
  cancelAnimationFrame(rec.raf);
  rec.audioCtx?.close();
  if (rec.mediaRecorder.state !== "inactive") rec.mediaRecorder.stop();
  rec.stream.getTracks().forEach((t) => t.stop());
  state.recorder = null;
  recordingBar.hidden = true;
  input.disabled = false;
  updateActionButton();
}

async function transcribeAndSend(blob) {
  if (blob.size < 1000) {
    showToast("Enregistrement trop court. Maintenez un peu plus longtemps.");
    return;
  }
  setBusy(true);
  const line = addUserMessage("", { pending: true });
  const bubble = line.querySelector(".bubble");

  try {
    const data = await postJSON("/speech-to-text", {
      method: "POST",
      headers: { "Content-Type": blob.type },
      body: blob,
    });
    const text = (data.text || "").trim();
    if (!text) {
      line.remove();
      showToast("Je n'ai rien compris. Parlez plus près du micro et réessayez.");
      return;
    }
    bubble.textContent = text;
    const recordingUrl = URL.createObjectURL(blob);
    line.appendChild(makeReplayButton((e) => playAudio({ src: recordingUrl, button: e.currentTarget })));
    await askAssistant(text);
  } catch (err) {
    line.remove();
    showToast(err.message);
  } finally {
    setBusy(false);
  }
}

// ---------- État des services ----------
async function refreshStatus() {
  try {
    const res = await fetch("/health");
    const status = await res.json();
    document.querySelectorAll("#status .pill").forEach((pill) => {
      const ok = status[pill.dataset.service];
      pill.classList.toggle("ok", ok);
      pill.classList.toggle("ko", !ok);
    });
    const pill = (name) => (status[name] ? "disponible" : "indisponible");
    $("#status").title = `OpenAI : ${status.openai ? "configuré" : "clé manquante"} · Reconnaissance vocale : ${pill(
      "stt"
    )} · Synthèse vocale : ${pill("tts")}${status.tts ? "" : " (la voix du navigateur sera utilisée)"}`;
  } catch (e) {
    /* indicateur facultatif */
  }
}

// ---------- Thème ----------
function currentTheme() {
  return (
    document.documentElement.dataset.theme ||
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")
  );
}

// ---------- Événements ----------
form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (state.recorder) return stopRecording();
  if (input.value.trim()) return sendText(input.value);
  if (!state.busy) startRecording();
});

input.addEventListener("input", updateActionButton);

$("#cancel-recording").addEventListener("click", () => stopRecording({ cancel: true }));

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && state.recorder) stopRecording({ cancel: true });
});

document.querySelectorAll(".chip").forEach((chip) =>
  chip.addEventListener("click", () => sendText(chip.textContent))
);

$("#theme-toggle").addEventListener("click", () => {
  const next = currentTheme() === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  storage.set("theme", next);
});

$("#clear-button").addEventListener("click", () => {
  if (state.busy) return;
  stopRecording({ cancel: true });
  stopAudio();
  state.history = [];
  messageList.innerHTML = "";
  welcome.hidden = false;
  input.focus();
});

const savedVoice = storage.get("voice");
if (savedVoice && [...voiceSelect.options].some((o) => o.value === savedVoice)) {
  voiceSelect.value = savedVoice;
}
voiceSelect.addEventListener("change", () => storage.set("voice", voiceSelect.value));

updateActionButton();
refreshStatus();
input.focus();
