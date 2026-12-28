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


  /* AUTOBIBLE_SONGS_LIBRARY_V2 */
  const SONG_DB_NAME = "autobible-songs";
  const SONG_STORE = "songs";
  let songDB = null;
  let songRecords = [];
  let selectedSongId = null;
  let selectedSongSection = 0;
  let songSearchText = "";

  const songStyle = document.createElement("style");
  songStyle.textContent = `
    #mediaGrid.autobible-songs-grid {
      display:block!important;grid-template-columns:1fr!important;
      width:100%;min-width:0
    }
    .ab-song-workspace {
      display:grid;grid-template-columns:minmax(190px,.75fr) minmax(280px,1.4fr) minmax(220px,.9fr);
      gap:12px;width:100%;align-items:start
    }
    .ab-song-panel {
      min-width:0;border:1px solid var(--border-color,#30384b);
      border-radius:12px;padding:12px;background:var(--card-bg,rgba(100,110,130,.06))
    }
    .ab-song-panel h3{margin:0 0 10px;font-size:15px}
    .ab-song-input,.ab-song-section textarea,.ab-song-select {
      box-sizing:border-box;width:100%;max-width:100%;padding:9px;
      border:1px solid var(--border-color,#596273);border-radius:8px;
      background:var(--input-bg,transparent);color:inherit;font:inherit
    }
    .ab-song-panel label{display:block;font-size:12px;margin:9px 0}
    .ab-song-actions{display:flex;flex-wrap:wrap;gap:7px;margin:9px 0}
    .ab-song-actions button,.ab-song-card,.ab-song-section button {
      border:1px solid var(--border-color,#596273);border-radius:8px;
      padding:8px 10px;background:transparent;color:inherit;cursor:pointer
    }
    .ab-song-actions button.primary,.ab-song-section button.primary {
      background:var(--accent-color,#315efb);border-color:var(--accent-color,#315efb);color:white
    }
    .ab-song-actions button:disabled{opacity:.4;cursor:not-allowed}
    .ab-song-list{display:grid;gap:7px;margin-top:10px;max-height:540px;overflow:auto}
    .ab-song-card{display:block;text-align:left;width:100%}
    .ab-song-card.active{border-color:var(--accent-color,#315efb);background:rgba(49,94,251,.12)}
    .ab-song-card strong,.ab-song-card small{display:block}
    .ab-song-card small{opacity:.7;margin-top:4px}
    .ab-song-section{border:1px solid var(--border-color,#596273);border-radius:9px;padding:9px;margin:10px 0}
    .ab-song-section.active{border-color:var(--accent-color,#315efb)}
    .ab-song-section-head{display:flex;justify-content:space-between;gap:8px;align-items:center;margin-bottom:7px}
    .ab-song-section textarea{min-height:150px;resize:vertical;line-height:1.5}
    .ab-song-section-tools{display:flex;flex-wrap:wrap;gap:5px}
    .ab-song-preview {
      margin-top:12px;border:1px solid var(--border-color,#596273);border-radius:10px;
      padding:16px;min-height:230px;display:flex;flex-direction:column;
      justify-content:center;align-items:center;text-align:center;
      background:#101827;color:white;white-space:pre-wrap;overflow-wrap:anywhere
    }
    .ab-song-preview strong{font-size:12px;opacity:.7;margin-bottom:12px;text-transform:uppercase;letter-spacing:.08em}
    .ab-song-preview div{font-size:clamp(18px,2.4vw,29px);line-height:1.45}
    .ab-song-muted{opacity:.7;font-size:12px}
    .ab-song-slide-nav{display:flex;align-items:center;justify-content:space-between;gap:6px;margin:10px 0}
    .ab-song-slide-nav button{border:1px solid var(--border-color,#596273);border-radius:8px;padding:8px;background:transparent;color:inherit}
    .ab-song-source{font-size:11px;opacity:.65;overflow-wrap:anywhere}
    @media(max-width:900px){.ab-song-workspace{grid-template-columns:minmax(0,1fr) minmax(0,1.5fr)}.ab-song-output{grid-column:1/-1}}
    @media(max-width:620px){.ab-song-workspace{grid-template-columns:1fr}.ab-song-output{grid-column:auto}.ab-song-list{max-height:230px}}
  `;
  document.head.appendChild(songStyle);

  const songEscape = value => String(value ?? "").replace(/[&<>"']/g, char =>
    ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char])
  );

  const songId = () => "song-" + Date.now() + "-" + Math.random().toString(36).slice(2,8);

  function openSongDB() {
    if (songDB) return Promise.resolve(songDB);
    return new Promise((resolve,reject) => {
      const request = indexedDB.open(SONG_DB_NAME,1);
      request.onupgradeneeded = () => {
        const database = request.result;
        if (!database.objectStoreNames.contains(SONG_STORE))
          database.createObjectStore(SONG_STORE,{keyPath:"id"});
      };
      request.onsuccess = () => {songDB=request.result;resolve(songDB);};
      request.onerror = () => reject(request.error);
    });
  }

  async function songTransaction(mode,operation) {
    const database = await openSongDB();
    return new Promise((resolve,reject) => {
      const tx = database.transaction(SONG_STORE,mode);
      let request;
      try {request=operation(tx.objectStore(SONG_STORE));}
      catch(error){reject(error);return;}
      tx.oncomplete=()=>resolve(request?.result);
      tx.onerror=()=>reject(tx.error);
      tx.onabort=()=>reject(tx.error || new Error("Song library transaction aborted."));
    });
  }

  function normalizeSong(song) {
    const sections = Array.isArray(song.sections) ? song.sections : [];
    return {
      id:String(song.id || songId()),
      title:String(song.title || "Untitled song"),
      category:String(song.category || ""),
      language:String(song.language || "English"),
      sourceURL:String(song.sourceURL || ""),
      sections:sections.map(section => ({
        name:String(section.name || "Section"),
        lyrics:String(section.lyrics || "")
      })),
      updatedAt:Number(song.updatedAt || Date.now())
    };
  }

  async function loadSongs() {
    songRecords=(await songTransaction("readonly",store=>store.getAll())) || [];
    if (!songRecords.length) {
      const hymn={
        id:"pd-amazing-grace",title:"Amazing Grace",
        category:"Public-domain hymn",language:"English",
        sections:[
          {name:"Verse 1",lyrics:"Amazing grace! how sweet the sound\nThat saved a wretch like me!\nI once was lost, but now am found;\nWas blind, but now I see."},
          {name:"Verse 2",lyrics:"'Twas grace that taught my heart to fear,\nAnd grace my fears relieved;\nHow precious did that grace appear\nThe hour I first believed!"},
          {name:"Verse 3",lyrics:"Through many dangers, toils and snares,\nI have already come;\n'Tis grace hath brought me safe thus far,\nAnd grace will lead me home."},
          {name:"Verse 4",lyrics:"The Lord has promised good to me,\nHis word my hope secures;\nHe will my shield and portion be,\nAs long as life endures."}
        ],updatedAt:Date.now()
      };
      await songTransaction("readwrite",store=>store.put(hymn));
      songRecords=[hymn];
    }
    if (!songRecords.some(song=>song.id===selectedSongId)) {
      selectedSongId=songRecords[0]?.id || null;
      selectedSongSection=0;
    }
    songRecords=songRecords.map(normalizeSong);
  }

  function currentSong() {
    return songRecords.find(song=>song.id===selectedSongId) || null;
  }

  function collectSongEditor(song) {
    const editor=$("abSongEditor");
    if (!editor || !song || !editor.querySelector("#abSongTitle")) return song;
    const title=editor.querySelector("#abSongTitle").value.trim();
    if (!title) throw new Error("Enter a song title before continuing.");
    song.title=title;
    song.category=editor.querySelector("#abSongCategory").value.trim();
    song.language=editor.querySelector("#abSongLanguage").value.trim() || "English";
    song.sourceURL=editor.querySelector("#abSongSource")?.value.trim() || "";
    song.sections=Array.from(editor.querySelectorAll(".ab-song-section")).map(item=>({
      name:item.querySelector(".ab-song-section-name").value.trim() || "Section",
      lyrics:item.querySelector(".ab-song-section-lyrics").value
    }));
    if (!song.sections.length) throw new Error("A song must contain at least one section.");
    song.updatedAt=Date.now();
    return song;
  }

  async function persistSong(song) {
    const normalized=normalizeSong(song);
    normalized.updatedAt=Date.now();
    await songTransaction("readwrite",store=>store.put(normalized));
    const index=songRecords.findIndex(item=>item.id===normalized.id);
    if(index<0)songRecords.push(normalized);
    else songRecords[index]=normalized;
    return normalized;
  }

  function songSlidePreview(song,section) {
    const preview=$("abSongPreview");
    if(!preview || !song || !section)return;
    preview.innerHTML=`<strong>Preview · ${songEscape(song.title)} · ${songEscape(section.name)}</strong><div>${songEscape(section.lyrics || "This section is empty.")}</div>`;
  }

  function renderSongsWorkspace() {
    const grid=$("mediaGrid");
    if(!grid)return;
    grid.classList.add("autobible-songs-grid");
    grid.style.display="block";
    grid.replaceChildren();

    const workspace=document.createElement("div");
    workspace.className="ab-song-workspace";
    workspace.innerHTML=`
      <section class="ab-song-panel">
        <h3>Song Library</h3>
        <input class="ab-song-input" id="abSongSearch" type="search" placeholder="Search title or lyrics..." value="${songEscape(songSearchText)}">
        <div class="ab-song-actions">
          <button type="button" class="primary" data-song-action="new">＋ New song</button>
          <button type="button" data-song-action="import">Import</button>
          <button type="button" data-song-action="import-file">Import file</button>
        </div>
        <input id="abSongFile" type="file" accept=".txt,.md,.json, text/plain, text/markdown, application/json" hidden>
        <div class="ab-song-actions">
          <button type="button" data-song-action="export-json">Export JSON</button>
          <button type="button" data-song-action="export-text">Export lyrics</button>
          <button type="button" data-song-action="search-web">Search web</button>
        </div>
        <div class="ab-song-muted">Saved on this device for offline use. Import only lyrics you own, have permission to use, or that are public domain.</div>
        <div class="ab-song-list" id="abSongList"></div>
      </section>
      <section class="ab-song-panel">
        <h3>Arrangement Editor</h3>
        <div id="abSongEditor"></div>
      </section>
      <section class="ab-song-panel ab-song-output">
        <h3>Slide Preview</h3>
        <div class="ab-song-slide-nav">
          <button type="button" data-song-action="previous-slide">← Previous</button>
          <span class="ab-song-muted" id="abSongSlideCount">Slide 0 / 0</span>
          <button type="button" data-song-action="next-slide">Next →</button>
        </div>
        <div class="ab-song-preview" id="abSongPreview"><strong>Preview</strong><div>Select a song section.</div></div>
        <div class="ab-song-actions">
          <button type="button" data-song-action="preview">Prepare Preview</button>
          <button type="button" class="primary" data-song-action="program">Send to Program</button>
        </div>
        <div class="ab-song-muted">Preview does not change the live display. Send to Program publishes the selected slide.</div>
      </section>`;
    grid.appendChild(workspace);

    const query=songSearchText.trim().toLowerCase();
    const list=workspace.querySelector("#abSongList");
    const filtered=songRecords.filter(song=>
      `${song.title} ${song.category} ${song.language} ${song.sections.map(s=>s.name+" "+s.lyrics).join(" ")}`.toLowerCase().includes(query)
    );

    if(!filtered.length)list.innerHTML='<div class="media-empty">No matching songs. Create or import a song.</div>';
    filtered.forEach(song=>{
      const button=document.createElement("button");
      button.type="button";
      button.className="ab-song-card"+(song.id===selectedSongId?" active":"");
      button.innerHTML=`<strong>${songEscape(song.title)}</strong><small>${songEscape(song.category || "Song")} · ${songEscape(song.language)} · ${song.sections.length} sections</small>`;
      button.addEventListener("click",()=>{
        selectedSongId=song.id;selectedSongSection=0;renderSongsWorkspace();
      });
      list.appendChild(button);
    });

    const editor=workspace.querySelector("#abSongEditor");
    const song=currentSong();
    if(!song){
      editor.innerHTML='<p class="ab-song-muted">Choose a song or create a new one.</p>';
      return;
    }

    editor.innerHTML=`
      <label>Song title<input class="ab-song-input" id="abSongTitle" value="${songEscape(song.title)}"></label>
      <label>Category<input class="ab-song-input" id="abSongCategory" value="${songEscape(song.category)}" placeholder="Worship, Hymn, Praise..."></label>
      <label>Language<input class="ab-song-input" id="abSongLanguage" value="${songEscape(song.language)}"></label>
      <label>Source URL (optional)<input class="ab-song-input" id="abSongSource" type="url" value="${songEscape(song.sourceURL)}" placeholder="https://..."></label>
      <div class="ab-song-actions">
        <select class="ab-song-select" id="abSongSectionType" aria-label="Section type">
          <option>Verse</option><option>Chorus</option><option>Pre-Chorus</option>
          <option>Bridge</option><option>Ending</option><option>Intro</option><option>Custom</option>
        </select>
        <button type="button" data-song-action="add-section">＋ Add section</button>
      </div>
      <div id="abSongSections"></div>
      <div class="ab-song-actions">
        <button type="button" class="primary" data-song-action="save">Save song</button>
        <button type="button" data-song-action="delete">Delete song</button>
      </div>
      <div class="ab-song-muted">Edit each section independently. Reorder, duplicate, remove, or select any section as a presentation slide.</div>`;

    const sections=editor.querySelector("#abSongSections");
    song.sections.forEach((section,index)=>{
      const item=document.createElement("div");
      item.className="ab-song-section"+(selectedSongSection===index?" active":"");
      item.dataset.sectionIndex=index;
      item.innerHTML=`
        <div class="ab-song-section-head">
          <strong>${songEscape(section.name || "Section")}</strong>
          <div class="ab-song-section-tools">
            <button type="button" data-song-action="up" data-index="${index}" ${index===0?"disabled":""}>↑</button>
            <button type="button" data-song-action="down" data-index="${index}" ${index===song.sections.length-1?"disabled":""}>↓</button>
            <button type="button" data-song-action="duplicate-section" data-index="${index}">Duplicate</button>
            <button type="button" data-song-action="remove-section" data-index="${index}">Remove</button>
          </div>
        </div>
        <input class="ab-song-input ab-song-section-name" aria-label="Section name" value="${songEscape(section.name)}">
        <textarea class="ab-song-section-lyrics" aria-label="${songEscape(section.name)} lyrics" placeholder="Enter lyrics here...">${songEscape(section.lyrics)}</textarea>
        <button type="button" data-song-action="select-section" data-index="${index}">${selectedSongSection===index?"Selected slide":"Select as slide"}</button>`;
      sections.appendChild(item);
    });

    selectedSongSection=Math.max(0,Math.min(selectedSongSection,song.sections.length-1));
    songSlidePreview(song,song.sections[selectedSongSection]);
    const count=workspace.querySelector("#abSongSlideCount");
    if(count)count.textContent=`Slide ${selectedSongSection+1} / ${song.sections.length}`;

    workspace.querySelector("#abSongSearch").addEventListener("input",event=>{
      songSearchText=event.target.value;
      const position=event.target.selectionStart;
      renderSongsWorkspace();
      const input=$("abSongSearch");
      input?.focus();input?.setSelectionRange(position,position);
    });
    workspace.addEventListener("click",handleSongAction);
    workspace.querySelector("#abSongFile").addEventListener("change",handleSongFileImport);
  }

  async function saveSongEditor() {
    const song=currentSong();
    if(!song)return;
    collectSongEditor(song);
    await persistSong(song);
    notify("Song saved to your local library.");
    renderSongsWorkspace();
  }

  function renderSongToProgram(song,section) {
    const canvas=$("presentationCanvas");
    if(!canvas){notify("Program canvas is unavailable.");return;}
    canvas.replaceChildren();
    const slide=document.createElement("div");
    slide.className="autobible-song-program-slide";
    slide.style.cssText="width:100%;height:100%;min-height:100%;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;box-sizing:border-box;padding:5%;background:#000;color:#fff;font-family:inherit;";
    const heading=document.createElement("div");
    heading.textContent=song.title+" · "+section.name;
    heading.style.cssText="font-size:clamp(12px,1.6vw,20px);opacity:.72;margin-bottom:2.5%;";
    const lyrics=document.createElement("div");
    lyrics.textContent=section.lyrics;
    lyrics.style.cssText="white-space:pre-line;font-size:clamp(22px,4vw,48px);font-weight:600;line-height:1.4;max-width:95%;overflow-wrap:anywhere;";
    slide.append(heading,lyrics);
    canvas.appendChild(slide);
    canvas.dataset.autobibleSong=song.id;
    canvas.dataset.autobibleSongSection=section.name;
    const status=$("displayStatus");
    if(status)status.textContent="Live song: "+song.title+" — "+section.name;
  }

  function downloadSongFile(filename,content,type) {
    const blob=new Blob([content],{type});
    const url=URL.createObjectURL(blob);
    const anchor=document.createElement("a");
    anchor.href=url;anchor.download=filename;
    document.body.appendChild(anchor);anchor.click();anchor.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1500);
  }

  function detectSongSections(text) {
    const lines=String(text).replace(/\r/g,"").split("\n");
    const sections=[];
    const heading=/^\s*(verse|chorus|refrain|bridge|pre[- ]?chorus|ending|intro|outro|tag|interlude|coda)\s*\d*\s*:?\s*$/i;
    let current={name:"Verse 1",lyrics:[]};
    let verseNumber=1;
    for(const line of lines){
      const match=line.match(heading);
      if(match){
        if(current.lyrics.join("\n").trim())sections.push({name:current.name,lyrics:current.lyrics.join("\n").trim()});
        let name=match[1].replace(/^refrain$/i,"Chorus").replace(/^pre[- ]?chorus$/i,"Pre-Chorus");
        if(/^verse$/i.test(name)){verseNumber++;name="Verse "+verseNumber;}
        current={name:name.charAt(0).toUpperCase()+name.slice(1),lyrics:[]};
      }else if(/^\s*---+\s*$/.test(line)){
        if(current.lyrics.join("\n").trim())sections.push({name:current.name,lyrics:current.lyrics.join("\n").trim()});
        current={name:"Section "+(sections.length+1),lyrics:[]};
      }else current.lyrics.push(line);
    }
    if(current.lyrics.join("\n").trim())sections.push({name:current.name,lyrics:current.lyrics.join("\n").trim()});
    return sections.length?sections:[{name:"Verse 1",lyrics:String(text).trim()}];
  }

  async function importSongText(text,filename="Imported song",sourceURL="") {
    let parsed;
    const trimmed=String(text).trim();
    if(!trimmed)return;
    if(filename.toLowerCase().endsWith(".json") || trimmed.startsWith("{")){
      try{
        parsed=JSON.parse(trimmed);
        if(Array.isArray(parsed))parsed={songs:parsed};
        if(Array.isArray(parsed.songs)){
          const imported=parsed.songs.map(normalizeSong);
          for(const song of imported)await persistSong({...song,id:songId()});
          await loadSongs();
          selectedSongId=songRecords[songRecords.length-1]?.id || null;
          selectedSongSection=0;renderSongsWorkspace();
          notify(imported.length+" song(s) imported.");
          return;
        }
      }catch(error){if(filename.toLowerCase().endsWith(".json"))throw error;}
      if(parsed && parsed.title && Array.isArray(parsed.sections)){
        const created=normalizeSong({...parsed,id:songId()});
        await persistSong(created);await loadSongs();
        selectedSongId=created.id;selectedSongSection=0;renderSongsWorkspace();
        notify("Song imported. Review the arrangement and save changes.");
        return;
      }
    }
    const title=filename.replace(/\.[^.]+$/,"").replace(/[_-]+/g," ").trim() || "Imported song";
    const created=normalizeSong({
      id:songId(),title,category:"Imported",language:"English",
      sourceURL,sections:detectSongSections(trimmed),updatedAt:Date.now()
    });
    await persistSong(created);await loadSongs();
    selectedSongId=created.id;selectedSongSection=0;
    renderSongsWorkspace();
    notify("Lyrics imported. Review detected sections and correct them if needed.");
  }

  async function handleSongFileImport(event) {
    const file=event.target.files?.[0];
    if(!file)return;
    try{
      if(file.size>10*1024*1024)throw new Error("Please import files smaller than 10 MB.");
      const text=await file.text();
      await importSongText(text,file.name);
    }catch(error){
      console.error("[AutoBible] Song file import failed:",error);
      notify("Could not import this file. Use a UTF-8 TXT, Markdown, or AutoBible JSON file.");
    }finally{event.target.value="";}
  }

  async function handleSongAction(event) {
    const button=event.target.closest("[data-song-action]");
    if(!button)return;
    const action=button.dataset.songAction;
    let song=currentSong();
    try{
      if(action==="new"){
        const created=normalizeSong({id:songId(),title:"New song",category:"",language:"English",sections:[{name:"Verse 1",lyrics:""}]});
        await persistSong(created);selectedSongId=created.id;selectedSongSection=0;
        renderSongsWorkspace();
      }else if(action==="import"){
        const pasted=prompt("Paste lyrics here. Add headings such as Verse 1, Chorus, Bridge, or use --- between sections.");
        if(pasted===null || !pasted.trim())return;
        const title=prompt("Enter the song title:","Imported song");
        if(title===null || !title.trim())return;
        await importSongText(pasted,title.trim());
      }else if(action==="import-file"){
        $("abSongFile")?.click();
      }else if(action==="search-web"){
        const title=song?.title || prompt("What song or hymn would you like to search for?");
        if(title)window.open("https://www.google.com/search?q="+encodeURIComponent(title+" lyrics"),"_blank","noopener");
      }else if(action==="export-json"){
        if(!song){notify("Select a song to export.");return;}
        collectSongEditor(song);
        await persistSong(song);
        downloadSongFile(song.title.replace(/[^a-z0-9-_]+/gi,"_")+".json",JSON.stringify(song,null,2),"application/json");
      }else if(action==="export-text"){
        if(!song){notify("Select a song to export.");return;}
        collectSongEditor(song);
        await persistSong(song);
        const body=song.sections.map(section=>section.name+"\n"+section.lyrics).join("\n\n---\n\n");
        downloadSongFile(song.title.replace(/[^a-z0-9-_]+/gi,"_")+".txt",song.title+"\n\n"+body,"text/plain;charset=utf-8");
      }else if(!song)return;
      else if(action==="save"){
        await saveSongEditor();
      }else if(action==="add-section"){
        collectSongEditor(song);
        const type=$("abSongSectionType")?.value || "Custom";
        const number=type==="Verse" ? song.sections.filter(s=>/^verse/i.test(s.name)).length+1 : 1;
        song.sections.push({name:type==="Verse"?"Verse "+number:type,lyrics:""});
        selectedSongSection=song.sections.length-1;
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="remove-section"){
        collectSongEditor(song);
        const index=Number(button.dataset.index);
        if(song.sections.length<=1){notify("A song must have at least one section.");return;}
        song.sections.splice(index,1);
        selectedSongSection=Math.max(0,Math.min(selectedSongSection,song.sections.length-1));
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="duplicate-section"){
        collectSongEditor(song);
        const index=Number(button.dataset.index);
        const original=song.sections[index];
        if(!original)return;
        song.sections.splice(index+1,0,{name:original.name+" (Repeat)",lyrics:original.lyrics});
        selectedSongSection=index+1;
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="up" || action==="down"){
        collectSongEditor(song);
        const index=Number(button.dataset.index);
        const target=action==="up"?index-1:index+1;
        if(target<0 || target>=song.sections.length)return;
        [song.sections[index],song.sections[target]]=[song.sections[target],song.sections[index]];
        selectedSongSection=target;
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="select-section"){
        collectSongEditor(song);
        selectedSongSection=Number(button.dataset.index);
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="previous-slide" || action==="next-slide"){
        collectSongEditor(song);
        selectedSongSection=Math.max(0,Math.min(song.sections.length-1,
          selectedSongSection+(action==="previous-slide"?-1:1)));
        await persistSong(song);renderSongsWorkspace();
      }else if(action==="preview"){
        collectSongEditor(song);
        await persistSong(song);
        songSlidePreview(song,song.sections[selectedSongSection]);
        notify("Selected song slide prepared in Preview.");
      }else if(action==="program"){
        collectSongEditor(song);
        await persistSong(song);
        const section=song.sections[selectedSongSection];
        if(section){
          songSlidePreview(song,section);
          renderSongToProgram(song,section);
          notify("Song slide sent to Program.");
        }
      }else if(action==="delete"){
        if(!confirm("Delete “"+song.title+"” from your Songs & Hymns library?"))return;
        await songTransaction("readwrite",store=>store.delete(song.id));
        selectedSongId=null;await loadSongs();renderSongsWorkspace();
      }
    }catch(error){
      console.error("[AutoBible] Song library action failed:",error);
      notify(error.message || "Could not complete that song library action.");
    }
  }
  /* END AUTOBIBLE_SONGS_LIBRARY_V2 */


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
    $("mediaGrid").classList.remove("autobible-songs-grid");
    $("mediaGrid").style.display = isMedia ? "grid" : "none";
    $("mediaGrid").innerHTML = "";

    if (tab === "songs") {
      $("mediaGrid").classList.add("autobible-songs-grid");
      renderSongsWorkspace();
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
      await loadSongs();
    } catch (error) {
      console.error("[AutoBible] Songs library could not start:", error);
    }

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
