(() => {
  "use strict";

  const $ = id => document.getElementById(id);

  const style = document.createElement("style");
  style.textContent = `
    #mediaPreviewLayer,
    #mediaProgramLayer {
      transition: opacity 450ms ease-in-out;
    }

    #mediaPreviewLayer.media-fading,
    #mediaProgramLayer.media-fading {
      opacity: 0;
    }

    #mediaPreviewLayer video,
    #mediaProgramLayer video {
      max-width: 100%;
      max-height: 100%;
    }

    .media-completion-controls {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin: 12px 0;
      padding: 12px;
      border-radius: 12px;
      background: var(--surface-secondary, rgba(128,128,128,.08));
    }

    .media-completion-controls label {
      display: flex;
      flex-direction: column;
      gap: 5px;
      font-size: 12px;
    }

    .media-completion-controls select,
    .media-completion-controls input {
      max-width: 130px;
      padding: 7px;
    }
  `;
  document.head.append(style);

  function addFadeControl() {
    if ($("mediaFadeDuration")) return;

    const anchor = $("mediaAspectRatio") ||
                  $("mediaLoop");

    if (!anchor || !anchor.parentElement) return;

    const wrapper = document.createElement("label");
    wrapper.className = "media-completion-controls";
    wrapper.innerHTML = `
      <label>
        Fade transition
        <select id="mediaFadeDuration">
          <option value="0">Off</option>
          <option value="250">Quick</option>
          <option value="450" selected>Normal</option>
          <option value="800">Slow</option>
        </select>
      </label>
    `;

    anchor.parentElement.insertAdjacentElement("afterend", wrapper);
  }

  function fadeLayer(layer) {
    if (!layer) return;

    const duration = Number($("mediaFadeDuration")?.value ?? 450);
    layer.style.transitionDuration = `${duration}ms`;

    if (!duration) {
      layer.classList.remove("media-fading");
      return;
    }

    layer.classList.add("media-fading");

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        layer.classList.remove("media-fading");
      });
    });
  }

  function attachLayerObserver(layer) {
    if (!layer || layer.dataset.fadeObserver) return;
    layer.dataset.fadeObserver = "1";

    const observer = new MutationObserver(() => {
      fadeLayer(layer);
      configureVideos(layer);
    });

    observer.observe(layer, {
      childList: true,
      subtree: true
    });
  }

  function configureVideos(root = document) {
    const loopControl = $("mediaLoop");
    const shouldLoop = loopControl
      ? (loopControl.tagName === "SELECT"
          ? loopControl.value !== "false"
          : loopControl.checked)
      : true;

    root.querySelectorAll?.("video").forEach(video => {
      video.muted = true;
      video.loop = shouldLoop;
      video.playsInline = true;
      video.setAttribute("muted", "");
      video.setAttribute("playsinline", "");
    });
  }

  function refresh() {
    addFadeControl();

    attachLayerObserver($("mediaPreviewLayer"));
    attachLayerObserver($("mediaProgramLayer"));

    configureVideos();
  }

  document.addEventListener("change", event => {
    if (event.target.id === "mediaLoop") {
      configureVideos();
    }


    if (event.target.id === "mediaFadeDuration") {
      const duration = Number(event.target.value);
      ["mediaPreviewLayer", "mediaProgramLayer"].forEach(id => {
        const layer = $(id);
        if (layer) layer.style.transitionDuration = `${duration}ms`;
      });
    }
  });

  document.addEventListener("loadedmetadata", event => {
    if (event.target.tagName === "VIDEO") {
      configureVideos(event.target.parentElement || document);
    }
  }, true);

  const pageObserver = new MutationObserver(refresh);
  pageObserver.observe(document.documentElement, {
    childList: true,
    subtree: true
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", refresh);
  } else {
    refresh();
  }
})();
