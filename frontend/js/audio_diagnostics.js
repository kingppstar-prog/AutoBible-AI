/* AutoBible AI — Audio & AI diagnostics */
(() => {
  "use strict";

  if (new URLSearchParams(location.search).has("autobibleProjector")) return;
  if (window.__AUTO_BIBLE_AUDIO_DIAGNOSTICS__) return;
  window.__AUTO_BIBLE_AUDIO_DIAGNOSTICS__ = true;

  const $ = id => document.getElementById(id);

  const esc = value => String(value ?? "—").replace(/[&<>"']/g, c => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  })[c]);

  async function api(path) {
    return window.AutoBibleAPI.get(path);
  }

  function row(label, value, state = "wait") {
    const cls = state === "good"
      ? "diagnostic-good"
      : state === "bad"
        ? "diagnostic-bad"
        : "diagnostic-wait";

    return `<div class="diagnostic-row">
      <span>${esc(label)}</span>
      <strong class="${cls}">${esc(value)}</strong>
    </div>`;
  }

  function renderDevices(data) {
    const devices = data.devices || [];

    $("diagnosticAudioDevices").innerHTML = devices.length
      ? devices.map(device => row(
          device.name,
          `${device.kind || device.type || "audio"} · ${device.id}`,
          "good"
        )).join("")
      : row(
          "Available devices",
          data.message || "No input devices discovered",
          "bad"
        );
  }

  function renderStatus(data) {
    const capture = data.capture || {};
    const pipeline = data.pipeline || {};
    const active = Boolean(
      data.capture_active ??
      data.monitoring ??
      capture.running
    );

    const gotAudio = Boolean(data.audio_received);

    $("diagnosticCapture").innerHTML = [
      row("Capture", active ? "Active" : "Stopped",
          active ? "good" : "bad"),

      row("Selected source",
          data.source || capture.source || "Not selected"),

      row("Source type",
          data.source_type || capture.source_type || "—"),

      row("Audio signal",
          gotAudio ? "Audio received" :
          active ? "Waiting for audio" : "Not capturing",
          gotAudio ? "good" : "wait"),

      row("Chunks received",
          data.chunks_received ?? capture.chunks_captured ?? 0),

      row("Last audio received",
          data.last_audio_at
            ? new Date(data.last_audio_at * 1000).toLocaleTimeString()
            : "—"),

      row("Capture errors",
          data.last_error || capture.error || "None",
          (data.last_error || capture.error) ? "bad" : "good")
    ].join("");

    const engines = data.engines || pipeline.engines || {};

    const engineNames = [
      "Vosk",
      "Faster-Whisper",
      "Whisper",
      "MiniLM",
      "Bible database"
    ];

    $("diagnosticEngines").innerHTML = engineNames.map(name => {
      const key = name.toLowerCase().replace(/[^a-z]/g, "");
      const item = engines[name] ?? engines[key];

      if (item === undefined) {
        return row(name, "Status not reported", "wait");
      }

      const status = String(item?.status || "").toUpperCase();
      const available = item === true ||
        item?.available === true ||
        item?.ready === true ||
        item?.installed === true ||
        ["ACTIVE", "READY", "READY_TO_LOAD"].includes(status);

      const label = available
        ? (status === "ACTIVE" ? "Active" : status === "READY_TO_LOAD" ? "Installed · ready to load" : "Ready")
        : item?.error || item?.status || "Unavailable";

      return row(
        name,
        label,
        available ? "good" : "bad"
      );
    }).join("");

    $("diagnosticProcessing").innerHTML = [
      row("Latest transcription",
          pipeline.last_transcript || data.last_transcript || "—"),

      row("Scripture recognition",
          pipeline.scripture_recognition || "Waiting for transcription"),

      row("Retrieval",
          pipeline.retrieval_status || "Waiting for Scripture"),

      row("Automatic projection",
          pipeline.projection_status || "Waiting for result")
    ].join("");
  }

  async function refresh() {
    const deviceBox = $("diagnosticAudioDevices");
    if (!deviceBox) return;

    try {
      const [devices, status] = await Promise.all([
        api("/api/audio/devices"),
        api("/api/audio/status")
      ]);

      renderDevices(devices);
      renderStatus(status);

    } catch (error) {
      deviceBox.innerHTML = row(
        "Diagnostics error",
        error.message,
        "bad"
      );
    }
  }

  function settingsVisible() {
    const section = $("settingsSection");
    return section && !section.hidden;
  }

  function start() {
    const button = $("refreshDiagnosticsButton");

    if (button) {
      button.addEventListener("click", refresh);
    }

    refresh();

    window.setInterval(() => {
      if (settingsVisible()) refresh();
    }, 3000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
