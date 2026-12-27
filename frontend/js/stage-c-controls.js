
(() => {
  "use strict";

  const PROJECTOR = new URLSearchParams(location.search).has("autobibleProjector");
  const CHANNEL_NAME = "autobible-program-output-v1";
  let channel = null;
  let projectorWindow = null;
  let observer = null;
  let programMedia = null;
  let projectorMediaUrl = null;
  let projectorMediaSignature = "";
  let projectorMediaState = null;
  let nativeMediaDataUrl = null;
  let nativeMediaBlob = null;
  let nativeMediaSignature = null;
  let nativeProjectorOpen = false;

  const $ = id => document.getElementById(id);

  function installProjectorStyles() {
    document.body.classList.add("projector-mode");
    document.title = "AutoBible AI — Projector";
    const card = document.querySelector(".program-card");
    if (!card) return;
    card.setAttribute("aria-label", "Congregation Program Output");
  }

  function blobToDataUrl(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(reader.error || new Error("Could not read media for projector output."));
      reader.readAsDataURL(blob);
    });
  }

  async function sendProgramNative(payload) {
    const api = window.pywebview?.api;
    if (!nativeProjectorOpen || !api?.update_projector) return;
    let pendingSignature = nativeMediaSignature;

    if (programMedia?.blob) {
      const signature = `${programMedia.title || ""}|${programMedia.type || ""}|${programMedia.blob.size || 0}`;
      if (signature !== nativeMediaSignature || nativeMediaBlob !== programMedia.blob) {
        const dataUrl = await blobToDataUrl(programMedia.blob);
        payload.media = {
          type: programMedia.type,
          title: programMedia.title,
          currentTime: programMedia.currentTime || 0,
          playing: Boolean(programMedia.playing),
          loop: Boolean(programMedia.loop),
          muted: Boolean(programMedia.muted),
          volume: Number(programMedia.volume) || 0,
          dataUrl
        };
        pendingSignature = signature;
        nativeMediaDataUrl = dataUrl;
        nativeMediaBlob = programMedia.blob;
      }
    } else if (nativeMediaSignature !== "none") {
      payload.media = null;
      pendingSignature = "none";
    }

    const result = await api.update_projector(payload);
    if (result?.success) {
      nativeMediaSignature = pendingSignature;
    } else {
      nativeMediaSignature = null;
      console.debug("[AutoBible] Native projector sync:", result?.error || "not ready");
    }
  }

  function sendMediaState(state) {
    const payload = { type: "PROGRAM_MEDIA_STATE", mediaState: state };
    if (channel) {
      try { channel.postMessage(payload); } catch (_) {}
    }
    if (nativeProjectorOpen && location.protocol === "file:" &&
        window.pywebview?.api?.update_projector) {
      window.pywebview.api.update_projector(payload).catch(error =>
        console.debug("[AutoBible] Projector media-state sync:", error)
      );
    }
  }

  function sendProgram() {
    const canvas = $("presentationCanvas");
    if (!canvas || PROJECTOR) return;

    const payload = {
      type: "PROGRAM_UPDATE",
      html: canvas.outerHTML,
      mediaState: programMedia?.type === "video" ? {
        currentTime: programMedia.currentTime || 0,
        playing: Boolean(programMedia.playing),
        loop: Boolean(programMedia.loop),
        muted: Boolean(programMedia.muted),
        volume: Number(programMedia.volume) || 0
      } : null,
      timestamp: Date.now()
    };

    if (channel) {
      try {
        channel.postMessage({ ...payload, media: programMedia });
      } catch (error) {
        console.warn("[AutoBible] BroadcastChannel projector sync failed:", error);
      }
    }
    // file:// WebView windows can have opaque origins, so BroadcastChannel
    // is not dependable there. Keep the native transport as a guaranteed fallback.
    if (nativeProjectorOpen && location.protocol === "file:" &&
        window.pywebview?.api?.update_projector) {
      sendProgramNative(payload).catch(error =>
        console.warn("[AutoBible] Native projector sync failed:", error)
      );
    } else if (!channel) {
      sendProgramNative(payload).catch(error =>
        console.warn("[AutoBible] Native projector sync failed:", error)
      );
    }
  }

  function applyProjectorMedia(media) {
    if (!PROJECTOR) return;
    const canvas = $("presentationCanvas");
    if (!canvas) return;

    canvas.querySelectorAll(".media-screen-layer").forEach(layer => layer.remove());
    if (projectorMediaUrl) {
      URL.revokeObjectURL(projectorMediaUrl);
      projectorMediaUrl = null;
    }
    projectorMediaSignature = "";
    projectorMediaState = media || null;
    if (!media?.blob && !media?.dataUrl) return;

    let mediaBlob = media.blob || null;
    if (!mediaBlob && media.dataUrl) {
      const comma = media.dataUrl.indexOf(",");
      const header = media.dataUrl.slice(0, comma);
      const binary = atob(media.dataUrl.slice(comma + 1));
      const bytes = new Uint8Array(binary.length);
      for (let index = 0; index < binary.length; index++) {
        bytes[index] = binary.charCodeAt(index);
      }
      const mime = header.match(/^data:([^;]+)/)?.[1] || "application/octet-stream";
      mediaBlob = new Blob([bytes], {type: mime});
    }

    const layer = document.createElement("div");
    layer.className = "media-screen-layer visible projector-media-layer";
    layer.style.cssText = "position:absolute;inset:0;z-index:30;display:flex;align-items:center;justify-content:center;background:#000;overflow:hidden;pointer-events:none;";
    const element = media.type === "video"
      ? document.createElement("video")
      : document.createElement("img");
    projectorMediaUrl = URL.createObjectURL(mediaBlob);
    projectorMediaSignature = `${media.title || ""}|${media.type || ""}|${mediaBlob.size || 0}`;
    element.src = projectorMediaUrl;
    element.style.cssText = "width:100%;height:100%;object-fit:contain;";
    if (media.type === "video") {
      element.muted = true;
      element.loop = Boolean(media.loop);
      element.playsInline = true;
      element.addEventListener("loadedmetadata", () => {
        if (Number.isFinite(media.currentTime)) {
          try { element.currentTime = Math.max(0, media.currentTime); } catch (_) {}
        }
        if (media.playing) element.play().catch(() => {});
      }, {once:true});
    }
    layer.appendChild(element);
    canvas.appendChild(layer);
  }

  function syncProjectorMediaState(state) {
    if (!PROJECTOR || !state) return;
    const video = $("presentationCanvas")?.querySelector(".projector-media-layer video");
    if (!video) return;
    if (Number.isFinite(state.currentTime) &&
        Math.abs(video.currentTime - state.currentTime) > 0.45) {
      try { video.currentTime = Math.max(0, state.currentTime); } catch (_) {}
    }
    video.loop = Boolean(state.loop);
    video.muted = Boolean(state.muted);
    if (Number.isFinite(state.volume)) video.volume = Math.max(0, Math.min(1, state.volume));
    if (state.playing && video.paused) video.play().catch(() => {});
    if (!state.playing && !video.paused) video.pause();
  }

  function receiveProgram(message) {
    if (!PROJECTOR || !message) return;
    if (message.type === "PROGRAM_MEDIA_STATE") {
      syncProjectorMediaState(message.mediaState);
      return;
    }
    if (message.type !== "PROGRAM_UPDATE") return;
    const current = $("presentationCanvas");
    if (!current || !message.html) return;

    const parsed = new DOMParser().parseFromString(message.html, "text/html");
    const incoming = parsed.getElementById("presentationCanvas");
    if (!incoming) return;

    current.replaceWith(document.importNode(incoming, true));
    if (Object.prototype.hasOwnProperty.call(message, "media")) {
      applyProjectorMedia(message.media);
    } else {
      applyProjectorMedia(projectorMediaState);
    }
    syncProjectorMediaState(message.mediaState);
    document.dispatchEvent(new CustomEvent("autobible:projector-updated"));
  }

  window.AutoBibleReceiveProjectorUpdate = payload => {
    receiveProgram(payload);
  };

  function setupChannel() {
    if (!("BroadcastChannel" in window)) return;
    try {
      channel = new BroadcastChannel(CHANNEL_NAME);
    } catch (error) {
      console.warn("[AutoBible] BroadcastChannel is unavailable for this app origin:", error);
      channel = null;
      return;
    }
    channel.onmessage = event => {
      if (event.data?.type === "REQUEST_PROGRAM") {
        sendProgram();
      } else {
        receiveProgram(event.data);
      }
    };
    if (PROJECTOR) {
      channel.postMessage({type: "REQUEST_PROGRAM"});
    }
  }

  function setupProgramObserver() {
    if (PROJECTOR) return;
    const canvas = $("presentationCanvas");
    if (!canvas || !("MutationObserver" in window)) return;

    let timer;
    observer = new MutationObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(sendProgram, 80);
    });

    observer.observe(canvas, {
      subtree: true,
      childList: true,
      attributes: true,
      characterData: true
    });

    // Catch changes to the canvas itself, including background and layout.
    observer.observe(canvas.parentElement || canvas, {
      attributes: true,
      attributeFilter: ["style", "class"]
    });

    sendProgram();
  }

  async function openProjector() {
    // PyWebView does not reliably implement window.open; ask its native host
    // to create a real second top-level window when available.
    if (window.pywebview?.api?.open_projector) {
      try {
        const result = await window.pywebview.api.open_projector();
        if (result?.success) {
          nativeProjectorOpen = true;
          if (!result.reused) {
            nativeMediaSignature = null;
            nativeMediaBlob = null;
            nativeMediaDataUrl = null;
          }
          [100, 350, 800, 1600, 2600].forEach(delay =>
            setTimeout(sendProgram, delay)
          );
          return;
        }
        console.warn("[AutoBible] Native projector window could not open:", result?.error);
      } catch (error) {
        console.warn("[AutoBible] Native projector request failed:", error);
      }
    }

    const url = new URL(location.href);
    url.searchParams.set("autobibleProjector", "1");

    if (projectorWindow && !projectorWindow.closed) {
      projectorWindow.focus();
      return;
    }

    projectorWindow = window.open(
      url.toString(),
      "AutoBibleAIProjector",
      "popup=yes,width=1280,height=720,resizable=yes"
    );

    if (!projectorWindow) {
      alert("The projector window was blocked. Allow pop-ups for AutoBible AI and try again.");
    }
  }

  function enterFullscreen() {
    if (document.fullscreenElement) {
      document.exitFullscreen?.().catch(() => {});
      return;
    }
    document.documentElement.requestFullscreen?.().catch(() => {});
  }

  function addProjectorButton() {
    if (PROJECTOR || $("openProjectorButton")) return;
    const heading = document.querySelector("#studioSection .program-card .workspace-heading");
    if (!heading) return;

    const button = document.createElement("button");
    button.id = "openProjectorButton";
    button.type = "button";
    button.className = "secondary-button stage-c-projector-button";
    button.textContent = "Open Projector";
    button.title = "Open the clean 16:9 congregation output window (F5)";
    button.addEventListener("click", openProjector);
    heading.appendChild(button);
  }

  function isTyping(target) {
    return !!target?.closest?.(
      'input, textarea, select, [contenteditable="true"], [role="textbox"]'
    );
  }

  function clickButtonByText(pattern) {
    const buttons = [...document.querySelectorAll(
      'button:not([disabled]), [role="button"]:not([aria-disabled="true"])'
    )];
    const button = buttons.find(el => {
      if (el.closest(".stage-c-key-help")) return false;
      return pattern.test((el.innerText || el.getAttribute("aria-label") || "").trim());
    });
    if (button) {
      button.click();
      return true;
    }
    return false;
  }

  function focusSearch() {
    const candidates = [
      "bibleSearch", "scriptureSearch", "referenceInput",
      "bookInput", "topicInput"
    ];
    for (const id of candidates) {
      const el = $(id);
      if (el && !el.hidden) {
        el.focus();
        return;
      }
    }
    const el = document.querySelector(
      'input[placeholder*="Search" i], input[aria-label*="Search" i]'
    );
    el?.focus();
  }

  function showHelp() {
    let panel = $("stageCKeyHelp");
    if (panel) {
      panel.remove();
      return;
    }

    panel = document.createElement("div");
    panel.id = "stageCKeyHelp";
    panel.className = "stage-c-key-help";
    panel.innerHTML = `
      <div class="stage-c-key-help-card">
        <button type="button" class="stage-c-help-close" aria-label="Close">×</button>
        <h2>AutoBible AI Keyboard Shortcuts</h2>
        <div class="stage-c-key-grid">
          <span>F5</span><span>Open projector window</span>
          <span>F11</span><span>Toggle full screen</span>
          <span>Enter</span><span>Approve / present focused Preview</span>
          <span>Escape</span><span>Close dialog or suggestions</span>
          <span>Ctrl + F</span><span>Focus Scripture search</span>
          <span>Ctrl + P</span><span>Open presentation settings</span>
          <span>Ctrl + Z</span><span>Undo (when supported)</span>
          <span>Ctrl + Shift + Z</span><span>Redo (when supported)</span>
          <span>Space</span><span>Advance Flow when not typing</span>
          <span>← / →</span><span>Navigate focused lists / chapters</span>
          <span>↑ / ↓</span><span>Navigate focused Scripture lists</span>
          <span>Delete</span><span>Delete selected media (existing confirmation)</span>
          <span>F1</span><span>Show / hide this shortcut guide</span>
        </div>
        <p>Shortcuts are disabled while typing in text fields.</p>
      </div>`;
    document.body.appendChild(panel);
    panel.querySelector(".stage-c-help-close").onclick = () => panel.remove();
  }

  function handleKeys(event) {
    const typing = isTyping(event.target);
    const key = event.key.toLowerCase();
    const mod = event.ctrlKey || event.metaKey;

    if (event.key === "F1") {
      event.preventDefault();
      showHelp();
      return;
    }

    if (PROJECTOR) {
      if (event.key === "F11") {
        event.preventDefault();
        enterFullscreen();
      }
      return;
    }

    if (event.key === "F5") {
      event.preventDefault();
      openProjector();
      return;
    }

    if (event.key === "F11" && !typing) {
      // F11 is reserved for the projector when its window has focus.
      return;
    }

    if (typing) return;

    if (mod && key === "f") {
      event.preventDefault();
      focusSearch();
      return;
    }

    if (mod && key === "p") {
      event.preventDefault();
      clickButtonByText(/presentation settings|display settings|settings/i);
      return;
    }

    if (mod && key === "z") {
      event.preventDefault();
      if (event.shiftKey) {
        document.execCommand("redo");
      } else {
        document.execCommand("undo");
      }
      return;
    }

    if (event.key === "Escape") {
      // Existing Escape handlers remain responsible for closing app panels.
      return;
    }

    if (event.key === "Enter") {
      const active = document.activeElement;
      if (active?.closest?.(".preview-screen")) {
        event.preventDefault();
        clickButtonByText(/approve\s*&?\s*present|present to live/i);
      }
      return;
    }

    if (event.code === "Space" && !event.repeat) {
      const active = document.activeElement;
      if (active?.closest?.(".flow-list, #flowList, .scripture-flow")) {
        event.preventDefault();
        clickButtonByText(/next|advance|play next/i);
      }
      return;
    }

    // F2 toggles AI / Manual through the existing visible mode controls.
    if (event.key === "F2") {
      event.preventDefault();
      const ai = $("aiModeButton") || $("aiModeTab");
      const manual = $("manualModeButton") || $("manualModeTab");
      if (stateModeIsAI()) manual?.click();
      else ai?.click();
      return;
    }

    // F3 sends focus to the media studio; F4 to backgrounds.
    if (event.key === "F3") {
      event.preventDefault();
      clickButtonByText(/media studio|media library|media/i);
      return;
    }
    if (event.key === "F4") {
      event.preventDefault();
      clickButtonByText(/backgrounds|background/i);
    }
  }

  function stateModeIsAI() {
    return document.querySelector("#aiPanel:not([hidden])") !== null;
  }

  function start() {
    setupChannel();

    if (PROJECTOR) {
      installProjectorStyles();
      // Native PyWebView output is authoritative for packaged Windows builds;
      // signal readiness only after the receiver and canvas are available.
      const signalNativeReady = async () => {
        const api = window.pywebview?.api;
        if (api?.projector_ready_signal) {
          try { await api.projector_ready_signal(); } catch (error) {
            console.warn("[AutoBible] Projector ready handshake failed:", error);
          }
        }
        channel?.postMessage({type: "REQUEST_PROGRAM"});
      };
      if (window.pywebview?.api) signalNativeReady();
      else window.addEventListener("pywebviewready", signalNativeReady, {once: true});
      setTimeout(() => channel?.postMessage({type: "REQUEST_PROGRAM"}), 400);
    } else {
      const installButton = () => {
        addProjectorButton();
        if (!$("openProjectorButton")) {
          const heading = document.querySelector("#studioSection .program-card .workspace-heading");
          if (heading) {
            const button = document.createElement("button");
            button.id = "openProjectorButton";
            button.type = "button";
            button.className = "secondary-button stage-c-projector-button";
            button.textContent = "Open Projector";
            button.title = "Open the congregation projector window";
            button.addEventListener("click", openProjector);
            heading.appendChild(button);
          }
        }
      };
      installButton();
      setTimeout(installButton, 300);
      setTimeout(installButton, 1000);
      setupProgramObserver();
    }

    document.addEventListener("keydown", handleKeys, true);

    // Keep the projector synchronized after explicit presentation actions.
    document.addEventListener("autobible:program-media-state", event => {
      if (!programMedia || programMedia.type !== "video") return;
      Object.assign(programMedia, event.detail || {});
      sendMediaState(event.detail || {});
    });
    document.addEventListener("autobible:program-media", event => {
      programMedia = event.detail?.media || null;
      nativeMediaSignature = null;
      nativeMediaBlob = null;
      nativeMediaDataUrl = null;
      setTimeout(sendProgram, 50);
    });
    document.addEventListener("autobible:clear-program-media", () => {
      programMedia = null;
      nativeMediaSignature = null;
      nativeMediaBlob = null;
      nativeMediaDataUrl = null;
      setTimeout(sendProgram, 50);
    });
    document.addEventListener("autobible:projector-sync", sendProgram);

    if (!PROJECTOR) {
      window.addEventListener("focus", sendProgram);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, {once: true});
  } else {
    start();
  }
})();
