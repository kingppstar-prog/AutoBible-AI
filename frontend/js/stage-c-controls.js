
(() => {
  "use strict";

  const PROJECTOR = new URLSearchParams(location.search).has("autobibleProjector");
  const CHANNEL_NAME = "autobible-program-output-v1";
  let channel = null;
  let projectorWindow = null;
  let observer = null;

  const $ = id => document.getElementById(id);

  function installProjectorStyles() {
    document.body.classList.add("projector-mode");
    document.title = "AutoBible AI — Projector";
    const card = document.querySelector(".program-card");
    if (!card) return;
    card.setAttribute("aria-label", "Congregation Program Output");
  }

  function sendProgram() {
    const canvas = $("presentationCanvas");
    if (!canvas || !channel || PROJECTOR) return;

    channel.postMessage({
      type: "PROGRAM_UPDATE",
      html: canvas.outerHTML,
      timestamp: Date.now()
    });
  }

  function receiveProgram(message) {
    if (!PROJECTOR || !message || message.type !== "PROGRAM_UPDATE") return;
    const current = $("presentationCanvas");
    if (!current || !message.html) return;

    const parsed = new DOMParser().parseFromString(message.html, "text/html");
    const incoming = parsed.getElementById("presentationCanvas");
    if (!incoming) return;

    current.replaceWith(document.importNode(incoming, true));
    document.dispatchEvent(new CustomEvent("autobible:projector-updated"));
  }

  function setupChannel() {
    if (!("BroadcastChannel" in window)) return;
    channel = new BroadcastChannel(CHANNEL_NAME);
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

  function openProjector() {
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
    document.addEventListener("autobible:clear-program-media", () => {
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
