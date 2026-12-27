(() => {
  "use strict";

  if (window.__AUTOBIBLE_MEDIA_STUDIO__) return;
  window.__AUTOBIBLE_MEDIA_STUDIO__ = true;

  const $ = id => document.getElementById(id);
  if (new URLSearchParams(location.search).has("autobibleProjector")) return;
  const DB_NAME = "autobible-media-library";
  const STORE = "media";
  let db;
  let items = [];
  let selected = null;
  let previewURL = null;
  let programURL = null;
  let activeTab = "scripture";
  let blackScreen = false;

  const style = document.createElement("style");
  style.textContent = `
    .media-tabs {
      display:grid;grid-template-columns:repeat(4,1fr);
      gap:5px;margin:12px 0;padding:5px;
      border:1px solid var(--border-color,#30384b);
      border-radius:12px;
    }
    .media-tab {
      border:0;border-radius:8px;padding:10px 3px;
      background:transparent;color:inherit;font-size:12px;
      cursor:pointer;
    }
    .media-tab.active {
      background:var(--accent-color,#315efb);color:white;
    }
    #mediaResourcePanel {display:none;min-height:180px}
    #mediaResourcePanel.active {display:block}
    .media-toolbar {
      display:flex;gap:7px;flex-wrap:wrap;margin:10px 0;
    }
    .media-toolbar button,.media-toolbar label {
      border:1px solid var(--border-color,#30384b);
      padding:8px 11px;border-radius:8px;cursor:pointer;
      background:var(--card-background,#151c2d);color:inherit;
      font-size:12px;
    }
    .media-grid {
      display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
      gap:9px;margin-top:12px;
    }
    .media-item {
      min-width:0;border:2px solid transparent;
      border-radius:10px;overflow:hidden;cursor:pointer;
      background:var(--card-background,#151c2d);
    }
    .media-item.selected {border-color:var(--accent-color,#315efb)}
    .media-item.media-dragging,.media-item.media-pointer-dragging {opacity:.55;transform:scale(.98)}
    .media-drop-target {outline:3px dashed var(--accent-color,#527cff)!important;outline-offset:-5px;filter:brightness(1.12)}
    .media-thumb {
      width:100%;aspect-ratio:16/9;object-fit:cover;
      display:block;background:#080d18;
    }
    .media-item-title {
      display:block;padding:7px;font-size:12px;
      overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
    }
    .media-empty {
      padding:22px 10px;text-align:center;opacity:.7;
      font-size:13px;line-height:1.6;
    }
    .media-options {
      display:grid;gap:9px;margin:12px 0;
      font-size:12px;
    }
    .media-options input,.media-options select {
      max-width:100%;width:100%;padding:8px;
      border-radius:7px;border:1px solid var(--border-color,#30384b);
      background:var(--card-background,#151c2d);color:inherit;
    }
    .media-options label {display:grid;gap:5px}
    .media-primary {
      background:var(--accent-color,#315efb)!important;
      color:white!important;border:0!important;
    }
    .media-screen-layer {
      position:absolute;inset:0;z-index:20;
      display:flex;align-items:center;justify-content:center;
      overflow:hidden;opacity:0;transition:opacity .45s ease;
      background:#000;pointer-events:none;
    }
    .media-screen-layer.visible {opacity:1}
    .media-screen-layer img,.media-screen-layer video {
      width:100%;height:100%;object-fit:contain;
    }
    .media-screen-layer.fit img,.media-screen-layer.fit video {object-fit:contain}
    .media-screen-layer.fill img,.media-screen-layer.fill video {object-fit:cover}
    .media-screen-layer.stretch img,.media-screen-layer.stretch video {object-fit:fill}
    .media-screen-layer.original img,.media-screen-layer.original video {
      width:auto;height:auto;max-width:100%;max-height:100%;object-fit:contain;
    }
    .media-black-screen {
      position:absolute;inset:0;background:#000;z-index:50;
    }
    .media-resource-heading {
      font-size:13px;font-weight:600;margin:14px 0 6px;
    }
  `;
  
document.head.appendChild(style);

const mediaCss = document.createElement("link");
mediaCss.rel = "stylesheet";
mediaCss.href = "css/media-studio.css";
document.head.appendChild(mediaCss);

const workspaceFixCss = document.createElement("link");
workspaceFixCss.rel = "stylesheet";
workspaceFixCss.href = "css/easyworship-workspace-fix.css";
document.head.appendChild(workspaceFixCss);


  function openDB() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, 1);
      request.onupgradeneeded = () => {
        const database = request.result;
        if (!database.objectStoreNames.contains(STORE)) {
          database.createObjectStore(STORE, {keyPath:"id"});
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  function transaction(mode = "readonly") {
    return db.transaction(STORE, mode).objectStore(STORE);
  }

  function getAll() {
    return new Promise((resolve, reject) => {
      const request = transaction().getAll();
      request.onsuccess = () => resolve(request.result || []);
      request.onerror = () => reject(request.error);
    });
  }

  function save(item) {
    return new Promise((resolve, reject) => {
      const request = transaction("readwrite").put(item);
      request.onsuccess = resolve;
      request.onerror = () => reject(request.error);
    });
  }

  function remove(id) {
    return new Promise((resolve, reject) => {
      const request = transaction("readwrite").delete(id);
      request.onsuccess = resolve;
      request.onerror = () => reject(request.error);
    });
  }

  function notify(message) {
    const status = $("previewDisplayStatus");
    if (status) status.textContent = message;
  }

  function createLayer(canvas, id) {
    if (!canvas) return null;
    let layer = $(id);
    if (!layer) {
      layer = document.createElement("div");
      layer.id = id;
      layer.className = "media-screen-layer";
      canvas.style.position = "relative";
      canvas.appendChild(layer);
    }
    return layer;
  }

  const previewCanvas = $("previewCanvas");
  const programCanvas = $("presentationCanvas");
  const previewLayer = createLayer(previewCanvas, "mediaPreviewLayer");
  const programLayer = createLayer(programCanvas, "mediaProgramLayer");

  function clearLayer(layer) {
    if (!layer) return;
    const video = layer.querySelector("video");
    const mediaElement = video || layer.querySelector("img");
    if (mediaElement?.__autobibleSyncCleanup) {
      mediaElement.__autobibleSyncCleanup();
    }
    if (video) {
      video.pause();
      video.removeAttribute("src");
      video.load();
    }
    layer.replaceChildren();
    layer.classList.remove("visible");

    if (layer === programLayer) {
      document.dispatchEvent(new CustomEvent("autobible:program-media", {
        detail: { media: null }
      }));
    }

    if (layer === previewLayer) {
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = null;
      if ($("mediaPlaybackControls")) $("mediaPlaybackControls").hidden = true;
    } else if (layer === programLayer) {
      if (programURL) URL.revokeObjectURL(programURL);
      programURL = null;
      if ($("programPlaybackControls")) $("programPlaybackControls").hidden = true;
    }
  }

  function makeMediaElement(item, isProgram, playbackState = null) {
    const element = document.createElement(item.type === "video" ? "video" : "img");
    const url = URL.createObjectURL(item.blob);

    if (isProgram) {
      if (programURL) URL.revokeObjectURL(programURL);
      programURL = url;
    } else {
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = url;
    }

    element.src = url;

    if (item.type === "video") {
      element.muted = playbackState?.muted ?? false;
      element.volume = Number.isFinite(playbackState?.volume) ? playbackState.volume : 1;
      element.playsInline = true;
      element.controls = false;
      element.preload = "auto";
      element.loop = false;

      const savedSettings = item.mediaSettings || {};

      element.addEventListener("loadedmetadata", () => {
        const controls = $(isProgram
          ? "programPlaybackControls"
          : "mediaPlaybackControls");
        const toggle = controls?.querySelector(".media-loop-toggle");

        element.loop = playbackState?.loop ??
          (toggle ? toggle.checked : (savedSettings.loop ?? true));

        if (playbackState &&
            Number.isFinite(playbackState.currentTime)) {
          element.currentTime = Math.min(
            Math.max(0, playbackState.currentTime),
            Math.max(0, element.duration - 0.05)
          );
        }

        if (isProgram && (!playbackState || playbackState.playing)) {
          const startPlayback = () => {
            if (!element.ended) {
              element.play().catch(() => {
                notify("Tap Play in Program controls to start this video.");
              });
            }
          };

          if (element.readyState >= 3) {
            startPlayback();
          } else {
            element.addEventListener("canplay", startPlayback, {once:true});
          }
        }

        element.addEventListener("error", () => {
          console.error("AutoBible video playback error:", element.error);
          notify("This video could not continue playing. Check its format or try again.");
        });
      }, {once:true});
    }

    const fit = $("mediaAspectRatio")?.value || "fit";
    const layer = isProgram ? programLayer : previewLayer;
    layer.className = `media-screen-layer ${fit}`;
    layer.replaceChildren(element);
    requestAnimationFrame(() => layer.classList.add("visible"));

    return element;
  }

  function createPlaybackBar(id, canvas, targetLayer, isProgram) {
    if ($(id) || !canvas) return;

    const controls = document.createElement("div");
    controls.id = id;
    controls.className = "media-playback-controls";
    controls.hidden = true;
    controls.innerHTML = `
      <button type="button" class="media-play-button" aria-label="Play video">▶</button>
      <button type="button" class="media-mute-button" aria-label="Mute video" aria-pressed="false">🔇 Mute</button>
      <label class="media-volume-control">
        <span>Vol</span>
        <input class="media-volume-slider" type="range" min="0" max="100" value="100" aria-label="Video volume">
        <output class="media-volume-value">100%</output>
      </label>
      <span class="media-current-time">00:00</span>
      <input class="media-timeline" type="range" min="0" max="1000" value="0" aria-label="Video position">
      <span class="media-duration">00:00</span>
      <label class="media-loop-control">
        <input class="media-loop-toggle" type="checkbox" checked>
        Loop
      </label>
    `;

    canvas.insertAdjacentElement("afterend", controls);

    const play = controls.querySelector(".media-play-button");
    const mute = controls.querySelector(".media-mute-button");
    const volumeSlider = controls.querySelector(".media-volume-slider");
    const volumeValue = controls.querySelector(".media-volume-value");
    const timeline = controls.querySelector(".media-timeline");
    const loop = controls.querySelector(".media-loop-toggle");

    play.addEventListener("click", () => {
      const video = targetLayer?.querySelector("video");
      if (!video) return;
      if (video.paused) {
        video.play().catch(() => {
          notify("Video playback was blocked. Tap Play again to start it.");
        });
      }
      else video.pause();
    });

    mute.addEventListener("click", () => {
      const video = targetLayer?.querySelector("video");
      if (!video) return;
      video.muted = !video.muted;
    });

    volumeSlider.addEventListener("input", () => {
      const video = targetLayer?.querySelector("video");
      if (!video) return;

      const percent = Number(volumeSlider.value);
      volumeValue.textContent = `${percent}%`;
      video.volume = percent / 100;

      if (video.volume > 0 && video.muted) {
        video.muted = false;
      }
    });

    timeline.addEventListener("input", () => {
      const video = targetLayer?.querySelector("video");
      if (video && Number.isFinite(video.duration)) {
        video.currentTime = video.duration * Number(timeline.value) / 1000;
      }
    });

    loop.addEventListener("change", () => {
      const video = targetLayer?.querySelector("video");
      if (video) video.loop = loop.checked;
      if (!isProgram && $("mediaLoop")) {
        $("mediaLoop").value = loop.checked ? "true" : "false";
      }
    });
  }

  function ensurePlaybackControls() {
    createPlaybackBar("mediaPlaybackControls", previewCanvas, previewLayer, false);
    createPlaybackBar("programPlaybackControls", programCanvas, programLayer, true);
  }

  function connectPlaybackControls(element, item, isProgram = false) {
    const controls = $(isProgram ? "programPlaybackControls" : "mediaPlaybackControls");
    if (!controls) return;

    const isVideo = item.type === "video";
    controls.hidden = !isVideo;
    if (!isVideo) return;

    const play = controls.querySelector(".media-play-button");
    const timeline = controls.querySelector(".media-timeline");
    const current = controls.querySelector(".media-current-time");
    const duration = controls.querySelector(".media-duration");
    const loop = controls.querySelector(".media-loop-toggle");
    const mute = controls.querySelector(".media-mute-button");
    const volumeSlider = controls.querySelector(".media-volume-slider");
    const volumeValue = controls.querySelector(".media-volume-value");

    const updateMuteButton = () => {
      mute.textContent = element.muted ? "🔊 Unmute" : "🔇 Mute";
      mute.setAttribute("aria-label", element.muted ? "Unmute video" : "Mute video");
      mute.setAttribute("title", element.muted ? "Unmute video" : "Mute video");
      mute.setAttribute("aria-pressed", String(element.muted));

      const percent = Math.round(element.volume * 100);
      volumeSlider.value = String(percent);
      volumeValue.textContent = `${percent}%`;
    };

    updateMuteButton();
    element.addEventListener("volumechange", updateMuteButton);

    loop.checked = $("mediaLoop")?.value !== "false";
    play.textContent = "▶";
    timeline.value = "0";
    current.textContent = "00:00";
    duration.textContent = "00:00";

    element.addEventListener("play", () => play.textContent = "Ⅱ");
    element.addEventListener("pause", () => play.textContent = "▶");
    element.addEventListener("ended", () => play.textContent = "▶");

    element.addEventListener("loadedmetadata", () => {
      duration.textContent = formatMediaTime(element.duration);
    });

    element.addEventListener("timeupdate", () => {
      if (!Number.isFinite(element.duration)) return;
      timeline.value = String(Math.round(element.currentTime / element.duration * 1000));
      current.textContent = formatMediaTime(element.currentTime);
    });
  }

  function formatMediaTime(seconds) {
    if (!Number.isFinite(seconds)) return "00:00";
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return String(mins).padStart(2, "0") + ":" +
           String(secs).padStart(2, "0");
  }

  function showPreview(item) {
    if (!item) return;
    selected = item;
    clearLayer(previewLayer);
    const element = makeMediaElement(item, false);
    connectPlaybackControls(element, item, false);

    const title = $("mediaTitle");
    if (title) title.value = item.title;

    notify(`Media Preview: ${item.title}`);
    renderLibrary();
  }

  function sendToProgram() {
    if (!selected) {
      notify("Select media before sending it to Program.");
      return;
    }

    const previewVideo = previewLayer?.querySelector("video");
    const playbackState = selected.type === "video"
      ? {
          currentTime: previewVideo ? previewVideo.currentTime : 0,
          // Sending a video to Program is an explicit play action.
          playing: true,
          loop: previewVideo ? previewVideo.loop : true,
          muted: previewVideo ? previewVideo.muted : false,
          volume: previewVideo ? previewVideo.volume : 1
        }
      : null;

    clearLayer(programLayer);

    const programElement = makeMediaElement(
      selected,
      true,
      playbackState
    );

    connectPlaybackControls(programElement, selected, true);

    // Keep both operator monitors synchronized in both directions.
    if (previewVideo && programElement.tagName === "VIDEO") {
      [previewVideo, programElement].forEach(video => {
        if (video.__autobibleSyncCleanup) video.__autobibleSyncCleanup();
      });

      let syncing = false;
      const pair = [
        [previewVideo, programElement],
        [programElement, previewVideo]
      ];
      const handlers = [];

      pair.forEach(([source, target]) => {
        const sync = event => {
          if (syncing) return;
          syncing = true;
          try {
            if (event.type === "play" && target.paused) {
              target.play().catch(() => {});
            } else if (event.type === "pause" && !target.paused) {
              target.pause();
            } else if (event.type === "seeking" || event.type === "timeupdate") {
              if (Number.isFinite(source.duration) &&
                  Number.isFinite(target.duration) &&
                  Math.abs(target.currentTime - source.currentTime) > 0.3) {
                target.currentTime = Math.min(
                  source.currentTime,
                  Math.max(0, target.duration - 0.05)
                );
              }
            } else if (event.type === "volumechange") {
              target.muted = source.muted;
              target.volume = source.volume;
            }
          } finally {
            requestAnimationFrame(() => { syncing = false; });
          }
        };
        ["play", "pause", "seeking", "timeupdate", "volumechange"].forEach(name => {
          source.addEventListener(name, sync);
          handlers.push([source, name, sync]);
        });
      });

      const cleanup = () => {
        handlers.forEach(([source, name, handler]) =>
          source.removeEventListener(name, handler)
        );
        previewVideo.__autobibleSyncCleanup = null;
        programElement.__autobibleSyncCleanup = null;
      };
      previewVideo.__autobibleSyncCleanup = cleanup;
      programElement.__autobibleSyncCleanup = cleanup;
    }

    // Start playback from the same user gesture that sends the media live.
    if (programElement.tagName === "VIDEO") {
      const publishPlaybackState = () => {
        document.dispatchEvent(new CustomEvent("autobible:program-media-state", {
          detail: {
            currentTime: programElement.currentTime || 0,
            playing: !programElement.paused && !programElement.ended,
            loop: programElement.loop,
            muted: programElement.muted,
            volume: programElement.volume
          }
        }));
      };
      ["play", "pause", "seeking", "timeupdate", "volumechange"].forEach(name =>
        programElement.addEventListener(name, publishPlaybackState)
      );
      programElement.play().catch(() => {
        notify("Program video is ready. Use the Program Play control if playback is blocked.");
      });
    }

    blackScreen = false;
    $("mediaBlackLayer")?.remove();

    const status = $("displayStatus");
    if (status) status.textContent = `Media live: ${selected.title}`;

    document.dispatchEvent(new CustomEvent("autobible:program-media", {
      detail: {
        media: {
          blob: selected.blob,
          type: selected.type,
          title: selected.title,
          currentTime: programElement.tagName === "VIDEO" ? programElement.currentTime : 0,
          playing: programElement.tagName === "VIDEO" && !programElement.paused,
          loop: programElement.tagName === "VIDEO" ? programElement.loop : false,
          muted: programElement.tagName === "VIDEO" ? programElement.muted : true,
          volume: programElement.tagName === "VIDEO" ? programElement.volume : 0
        }
      }
    }));
  }

  function renderLibrary() {
    const grid = $("mediaGrid");
    if (!grid) return;
    grid.querySelectorAll("[data-object-url]").forEach(element => {
      try { URL.revokeObjectURL(element.dataset.objectUrl); } catch (_) {}
    });
    grid.replaceChildren();

    const filtered = items.filter(item =>
      activeTab === "images" ? item.type === "image" :
      activeTab === "videos" ? item.type === "video" : false
    );

    if (!filtered.length) {
      const empty = document.createElement("div");
      empty.className = "media-empty";
      empty.textContent = activeTab === "images"
        ? "No images uploaded yet. Use Add Images to build your library."
        : activeTab === "videos"
          ? "No videos uploaded yet. Use Add Videos to build your library."
          : "Your Songs library is ready. Hymns and songs can be added here later.";
      grid.appendChild(empty);
      return;
    }

    filtered.forEach(item => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "media-item" + (selected?.id === item.id ? " selected" : "");
      card.dataset.mediaId = item.id;

      const thumb = item.type === "image"
        ? document.createElement("img")
        : document.createElement("video");

      thumb.className = "media-thumb";
      thumb.loading = "lazy";
      thumb.src = URL.createObjectURL(item.blob);
      thumb.dataset.objectUrl = thumb.src;
      if (item.type === "video") {
        thumb.muted = true;
        thumb.preload = "metadata";
      }

      const label = document.createElement("span");
      label.className = "media-item-title";
      label.textContent = item.title;

      card.append(thumb, label);
      card.addEventListener("click", () => showPreview(item));
      card.addEventListener("dblclick", event => {
        event.preventDefault();
        selected = item;
        sendToProgram();
      });

      card.addEventListener("contextmenu", event => {
        event.preventDefault();
        selected = item;
        renderLibrary();
        showMediaContextMenu(item, event.clientX, event.clientY);
      });

      let pressTimer = null;
      card.addEventListener("touchstart", event => {
        const touch = event.touches[0];
        pressTimer = setTimeout(() => {
          selected = item;
          renderLibrary();
          showMediaContextMenu(item, touch.clientX, touch.clientY);
          pressTimer = null;
        }, 550);
      }, {passive:true});

      ["touchend","touchmove","touchcancel"].forEach(name => {
        card.addEventListener(name, () => {
          if (pressTimer) clearTimeout(pressTimer);
          pressTimer = null;
        }, {passive:true});
      });

      card.addEventListener("keydown", event => {
        if (event.key === "Enter") {
          event.preventDefault();
          showPreview(item);
        }
      });
      card.draggable = true;
      card.addEventListener("dragstart", event => {
        if (!event.dataTransfer) return;
        // text/plain is retained as a WebView-compatible fallback for custom MIME types.
        event.dataTransfer.setData("application/x-autobible-media", item.id);
        event.dataTransfer.setData("text/plain", item.id);
        event.dataTransfer.effectAllowed = "copyMove";
        card.classList.add("media-dragging");
      });
      card.addEventListener("dragend", () => {
        card.classList.remove("media-dragging");
        document.querySelectorAll(".media-drop-target").forEach(node =>
          node.classList.remove("media-drop-target")
        );
      });
      grid.appendChild(card);
    });
  }

  function closeMediaContextMenu() {
    $("mediaContextMenu")?.remove();
  }

  function showMediaContextMenu(item, x, y) {
    closeMediaContextMenu();

    const menu = document.createElement("div");
    menu.id = "mediaContextMenu";
    menu.className = "media-context-menu";

    const actions = [
      ["Preview", () => showPreview(item)],
      ["Send to Program", () => {
        selected = item;
        sendToProgram();
      }],
      ["Delete media", async () => {
        if (!confirm(`Delete "${item.title}" from your media library?`)) return;
        try {
          await remove(item.id);
          if (selected?.id === item.id) {
            selected = null;
            clearLayer(previewLayer);
            const title = $("mediaTitle");
            if (title) title.value = "";
          }
          items = await getAll();
          renderLibrary();
          notify("Media deleted from library.");
        } catch (error) {
          console.error(error);
          notify("Could not delete this media item.");
        }
      }]
    ];

    actions.forEach(([label, action]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      if (label === "Delete media") button.className = "delete-action";
      button.addEventListener("click", () => {
        closeMediaContextMenu();
        action();
      });
      menu.appendChild(button);
    });

    document.body.appendChild(menu);
    const width = menu.offsetWidth;
    const height = menu.offsetHeight;
    menu.style.left = Math.max(8, Math.min(x, innerWidth - width - 8)) + "px";
    menu.style.top = Math.max(8, Math.min(y, innerHeight - height - 8)) + "px";
  }

  document.addEventListener("pointerdown", event => {
    if (!event.target.closest("#mediaContextMenu")) closeMediaContextMenu();
  });

  document.addEventListener("keydown", async event => {
    if (!["Delete","Backspace"].includes(event.key)) return;
    if (!["images","videos"].includes(activeTab) || !selected) return;

    const target = event.target;
    if (target?.closest("input,textarea,select,[contenteditable='true'],button")) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;

    event.preventDefault();
    event.stopPropagation();

    const item = selected;
    if (!confirm(`Delete "${item.title}" from your media library?`)) return;

    try {
      await remove(item.id);
      selected = null;
      clearLayer(previewLayer);
      items = await getAll();
      renderLibrary();
      notify("Media deleted from library.");
    } catch (error) {
      console.error(error);
      notify("Could not delete this media item.");
    }
  }, true);

  async function handleMediaDrop(event, target) {
    event.preventDefault();
    event.stopPropagation();
    const transfer = event.dataTransfer;
    const files = Array.from(transfer?.files || []);
    const existingId = files.length ? "" : (
      transfer?.getData("application/x-autobible-media") ||
      transfer?.getData("text/plain") || ""
    );
    if (existingId) {
      const existing = items.find(entry => entry.id === existingId);
      if (existing) {
        selected = existing;
        showPreview(existing);
        if (target === "program") sendToProgram();
        return;
      }
    }

    const imported = [];
    for (const file of files) {
      const name = String(file.name || "").toLowerCase();
      const type = file.type.startsWith("video/") || /\.(mp4|webm|mov|m4v|avi|mkv)$/.test(name)
        ? "video"
        : file.type.startsWith("image/") || /\.(png|jpe?g|gif|webp|bmp|svg)$/.test(name)
          ? "image" : "";
      if (!type) continue;
      const item = {
        id: crypto.randomUUID(),
        title: file.name.replace(/\.[^.]+$/, ""),
        type,
        blob: file,
        createdAt: Date.now()
      };
      await save(item);
      imported.push(item);
    }

    if (!imported.length) {
      notify("Drop an image or video file onto the Preview or Program screen.");
      return;
    }

    items = await getAll();
    selected = imported[0];
    renderLibrary();
    showPreview(selected);
    if (target === "program") sendToProgram();
    notify(`${imported.length} file(s) added to the media library.`);
  }

  function buildResourceUI() {
    ensurePlaybackControls();
    const list = $("scriptureList");
    if (!list || $("mediaResourcePanel")) return;

    const tabs = document.createElement("div");
    tabs.className = "media-tabs";
    tabs.id = "mediaResourceTabs";

    const panel = document.createElement("div");
    panel.id = "mediaResourcePanel";

    const grid = document.createElement("div");
    grid.id = "mediaGrid";
    grid.className = "media-grid";

    const toolbar = document.createElement("div");
    toolbar.className = "media-toolbar";
    toolbar.id = "mediaToolbar";

    const upload = document.createElement("input");
    upload.type = "file";
    upload.id = "mediaUploadInput";
    upload.accept = "image/*,video/*";
    upload.multiple = true;
    upload.hidden = true;

    const uploadButton = document.createElement("label");
    uploadButton.htmlFor = "mediaUploadInput";
    uploadButton.textContent = "＋ Add Media";

    const previewButton = document.createElement("button");
    previewButton.textContent = "Preview";
    previewButton.type = "button";
    previewButton.addEventListener("click", () => {
      if (selected) showPreview(selected);
    });

    const programButton = document.createElement("button");
    programButton.textContent = "Send to Program";
    programButton.type = "button";
    programButton.className = "media-primary";
    programButton.addEventListener("click", sendToProgram);

    const optionsButton = document.createElement("button");
    optionsButton.type = "button";
    optionsButton.id = "mediaOptionsButton";
    optionsButton.textContent = "Options";

    toolbar.append(uploadButton, previewButton, programButton, optionsButton);

    optionsButton.addEventListener("click", () => {
      options.hidden = !options.hidden;
      optionsButton.classList.toggle("active", !options.hidden);
    });

    const options = document.createElement("div");
    options.className = "media-options";
    options.id = "mediaOptions";
    options.hidden = true;
    options.innerHTML = `
      <label>Media title
        <input id="mediaTitle" type="text" placeholder="Media title">
      </label>
      <label>Aspect ratio
        <select id="mediaAspectRatio">
          <option value="fit">Fit / Maintain ratio</option>
          <option value="fill">Fill</option>
          <option value="stretch">Stretch</option>
          <option value="original">Original size</option>
        </select>
      </label>
      <label><span>Video looping</span>
        <select id="mediaLoop">
          <option value="true">Loop video</option>
          <option value="false">Play once</option>
        </select>
      </label>
      <label>Video start time (seconds)
      </label>
      <label>Video end time (seconds; 0 = full video)
      </label>
      <button type="button" id="saveMediaProperties">Save media properties</button>
      <button type="button" id="mediaBlackButton">Black screen</button>
      <button type="button" id="mediaClearButton">Clear media from Program</button>
    `;

    panel.append(toolbar, upload, options, grid);

    const biblePanel = $("biblePanel");
    const panelHeading = biblePanel?.querySelector(".panel-heading");
    const referenceNavigator = biblePanel?.querySelector(".reference-navigator");

    // Resource switcher comes first; Scripture heading and
    // navigation remain immediately below it.
    if (biblePanel) biblePanel.prepend(tabs);

    list.after(panel);

    const tabNames = [
      ["songs","Songs"],["scripture","Scripture"],
      ["videos","Videos"],["images","Images"]
    ];

    tabNames.forEach(([key, label]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "media-tab";
      button.textContent = label;
      button.dataset.resourceTab = key;
      button.addEventListener("click", () => switchTab(key));
      tabs.appendChild(button);
    });

    upload.addEventListener("change", async event => {
      const files = Array.from(event.target.files || []);
      let imported = 0;
      for (const file of files) {
        const isImage = file.type.startsWith("image/");
        const isVideo = file.type.startsWith("video/");

        if (!isImage && !isVideo) {
          notify("Unsupported file format: " + file.name);
          continue;
        }

        if (activeTab === "images" && !isImage) {
          notify("Wrong format: the Images library accepts image files only.");
          continue;
        }

        if (activeTab === "videos" && !isVideo) {
          notify("Wrong format: the Videos library accepts video files only.");
          continue;
        }

        const item = {
          id: crypto.randomUUID(),
          title: file.name.replace(/\.[^.]+$/, ""),
          type: file.type.startsWith("video/") ? "video" : "image",
          blob: file,
          createdAt: Date.now()
        };
        await save(item);
        imported++;
      }
      items = await getAll();
      renderLibrary();
      notify(imported
        ? `${imported} media file(s) imported successfully.`
        : "No files imported. Check the selected library and file format.");
      event.target.value = "";
    });

    $("saveMediaProperties").addEventListener("click", async () => {
      if (!selected) return;

      selected.title = $("mediaTitle").value.trim() || selected.title;

      selected.mediaSettings = {
        loop: $("mediaLoop")?.value !== "false"
      };

      await save(selected);
      items = await getAll();
      renderLibrary();
      notify("Media properties saved.");
    });

    $("mediaBlackButton").addEventListener("click", () => {
      blackScreen = !blackScreen;
      let layer = $("mediaBlackLayer");
      if (blackScreen) {
        layer = document.createElement("div");
        layer.id = "mediaBlackLayer";
        layer.className = "media-black-screen";
        programCanvas.appendChild(layer);
      } else {
        layer?.remove();
      }
    });

    $("mediaClearButton").addEventListener("click", () => {
      clearLayer(programLayer);
      $("mediaBlackLayer")?.remove();
      blackScreen = false;
      if ($("displayStatus")) $("displayStatus").textContent = "Media cleared from Program";
    });

    // Capture drag events at document level. PyWebView can retarget native file
    // drops to descendants/overlays, so relying on a listener on the canvas alone
    // is unreliable.
    const findDropCanvas = target => {
      const node = target?.closest?.("#previewCanvas, #presentationCanvas");
      return node || null;
    };

    document.addEventListener("dragenter", event => {
      const canvas = findDropCanvas(event.target);
      if (!canvas) return;
      event.preventDefault();
      canvas.classList.add("media-drop-target");
    }, true);

    document.addEventListener("dragover", event => {
      const canvas = findDropCanvas(event.target);
      if (!canvas) return;
      event.preventDefault();
      if (event.dataTransfer) {
        event.dataTransfer.dropEffect = "copy";
      }
      canvas.classList.add("media-drop-target");
    }, true);

    document.addEventListener("dragleave", event => {
      const canvas = findDropCanvas(event.target);
      if (canvas && !canvas.contains(event.relatedTarget)) {
        canvas.classList.remove("media-drop-target");
      }
    }, true);

    document.addEventListener("drop", async event => {
      const canvas = findDropCanvas(event.target);
      if (!canvas) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      document.querySelectorAll(".media-drop-target").forEach(node =>
        node.classList.remove("media-drop-target")
      );
      const target = canvas.id === "presentationCanvas" ? "program" : "preview";
      try {
        await handleMediaDrop(event, target);
      } catch (error) {
        console.error("[AutoBible] Media drop failed:", error);
        notify("The dropped file could not be imported. Check file access and available storage.");
      }
    }, true);

    // Touch/pen fallback: HTML5 drag-and-drop is not consistently available
    // in embedded WebViews. A deliberate pointer drag from a library card to
    // either screen performs the same preview/program action.
    let pointerDrag = null;
    let suppressMediaClickUntil = 0;
    document.addEventListener("pointerdown", event => {
      const card = event.target.closest?.("#mediaGrid .media-item[data-media-id]");
      if (!card || event.button !== 0) return;
      pointerDrag = {
        id: card.dataset.mediaId,
        pointerId: event.pointerId,
        startX: event.clientX,
        startY: event.clientY,
        dragging: false,
        card
      };
    }, true);

    document.addEventListener("pointermove", event => {
      if (!pointerDrag || event.pointerId !== pointerDrag.pointerId) return;
      const distance = Math.hypot(
        event.clientX - pointerDrag.startX,
        event.clientY - pointerDrag.startY
      );
      if (!pointerDrag.dragging && distance < 10) return;
      pointerDrag.dragging = true;
      pointerDrag.card.classList.add("media-pointer-dragging");
      const under = document.elementFromPoint(event.clientX, event.clientY);
      const canvas = findDropCanvas(under);
      document.querySelectorAll(".media-drop-target").forEach(node =>
        node.classList.toggle("media-drop-target", node === canvas)
      );
      if (event.cancelable) event.preventDefault();
    }, {capture:true, passive:false});

    const finishPointerDrag = event => {
      if (!pointerDrag || event.pointerId !== pointerDrag.pointerId) return;
      const drag = pointerDrag;
      pointerDrag = null;
      drag.card.classList.remove("media-pointer-dragging");
      document.querySelectorAll(".media-drop-target").forEach(node =>
        node.classList.remove("media-drop-target")
      );
      if (!drag.dragging) return;
      suppressMediaClickUntil = Date.now() + 500;
      const under = document.elementFromPoint(event.clientX, event.clientY);
      const canvas = findDropCanvas(under);
      const item = items.find(entry => entry.id === drag.id);
      if (!canvas || !item) return;
      selected = item;
      showPreview(item);
      if (canvas.id === "presentationCanvas") sendToProgram();
    };
    document.addEventListener("pointerup", finishPointerDrag, true);
    document.addEventListener("pointercancel", event => {
      if (pointerDrag?.pointerId === event.pointerId) {
        pointerDrag.card.classList.remove("media-pointer-dragging");
        pointerDrag = null;
        document.querySelectorAll(".media-drop-target").forEach(node =>
          node.classList.remove("media-drop-target")
        );
      }
    }, true);

    document.addEventListener("click", event => {
      if (Date.now() < suppressMediaClickUntil &&
          event.target.closest?.("#mediaGrid .media-item")) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }, true);

    document.addEventListener("keydown", event => {
      if (event.key !== "Enter" || event.repeat) return;
      if (!["images","videos"].includes(activeTab)) return;
      if (event.target.closest("input,select,textarea,button")) return;
      if (selected) {
        event.preventDefault();
        sendToProgram();
      }
    }, true);

    switchTab("scripture");
    ensurePlaybackControls();
  }

  function switchTab(tab) {
    activeTab = tab;
    document.querySelectorAll("[data-resource-tab]").forEach(button => {
      button.classList.toggle("active", button.dataset.resourceTab === tab);
    });

    const list = $("scriptureList");
    const panel = $("mediaResourcePanel");
    const heading = $("scriptureListTitle");
    const translation = $("readerTranslationLabel");

    const isMedia = tab !== "scripture";

    const biblePanel = $("biblePanel");
    const referenceNavigator = biblePanel?.querySelector(".reference-navigator");
    const navigatorFooter = biblePanel?.querySelector(".navigator-footer");
    const panelHeading = biblePanel?.querySelector(".panel-heading");

    if (referenceNavigator) referenceNavigator.hidden = isMedia;
    if (navigatorFooter) navigatorFooter.hidden = isMedia;
    if (panelHeading) panelHeading.hidden = isMedia;

    ["presentManualButton","presentAIButton"].forEach(id => {
      const button = $(id);
      if (button) button.hidden = isMedia;
    });
    list.style.display = isMedia ? "none" : "";
    panel.classList.toggle("active", isMedia);
    if (heading) heading.textContent =
      tab === "songs" ? "Songs & Hymns" :
      tab === "images" ? "Image Library" :
      tab === "videos" ? "Video Library" : "Scripture";
    if (translation) translation.hidden = isMedia;

    $("mediaToolbar").style.display = ["images","videos"].includes(tab) ? "flex" : "none";
    const uploadLabel = $("mediaToolbar")?.querySelector("label");
    if (uploadLabel) {
      uploadLabel.textContent = tab === "images" ? "＋ Add Images" : "＋ Add Videos";
    }
    if ($("mediaPlaybackControls")) {
      $("mediaPlaybackControls").hidden =
        !isMedia || !previewLayer?.querySelector("video");
    }
    if ($("programPlaybackControls")) {
      $("programPlaybackControls").hidden = !programLayer?.querySelector("video");
    }
    $("mediaGrid").style.display = isMedia ? "grid" : "none";
    $("mediaGrid").innerHTML = "";

    if (tab === "songs") {
      const empty = document.createElement("div");
      empty.className = "media-empty";
      empty.textContent = "Songs and hymns will be available here. Your hymn library can be added later.";
      $("mediaGrid").appendChild(empty);
    } else if (tab === "scripture") {
      // Remove media overlay and reveal the existing Scripture preview.
      clearLayer(previewLayer);
      panel.classList.remove("active");
    } else {
      renderLibrary();
    }
  }

  document.addEventListener("autobible:clear-program-media", () => {
    clearLayer(programLayer);
    $("mediaBlackLayer")?.remove();
    blackScreen = false;
  });

  async function init() {
    try {
      db = await openDB();
      try {
        if (navigator.storage?.persist) await navigator.storage.persist();
      } catch (_) {}
      items = await getAll();
      buildResourceUI();


renderLibrary();
      console.info("[AutoBible] Media resource workspace ready.");
    } catch (error) {
      console.error("[AutoBible] Media library could not start:", error);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, {once:true});
  } else {
    init();
  }
})();
