
/* AutoBible AI — Operator Studio */
(() => {
  "use strict";

  const API = window.AutoBibleAPI;
  const $ = id => document.getElementById(id);

  const DEFAULTS = {
    theme: "light",
    verse_recognition: true,
    event_recognition: true,
    automatic_projection: false,
    show_translation_label: true,
    show_scripture_reference: true,
    presentation_reference_font_size: 32,
    remember_audio_device: true,
    preferred_audio_source: "default",
    presentation_theme: "classic",
    presentation_alignment: "center",
    presentation_text_size: "medium",
    presentation_font_size: 48,
    default_translation: "KJV",
    presentation_background: "midnight",
    background_fit: "cover",
    background_position: "center",
    background_brightness: 100,
    background_overlay: 25,
    presentation_font: "system",
    presentation_weight: "500",
    presentation_text_color: "#ffffff",
    presentation_accent_color: "#c5d3f2"
  };

  function readJSON(key, fallback) {
    try {
      const value = JSON.parse(localStorage.getItem(key));
      return value ?? fallback;
    } catch {
      return fallback;
    }
  }

  function makeId() {
    return window.crypto?.randomUUID?.() || `passage-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
  }

  const state = {
  bibleStructure: [],
    mode: "ai",
    section: "studio",
    translations: [],
    translationCatalog: [],
    books: [],
    selectedBook: "Genesis",
    selectedSuggestion: 0,
    preview: null,
    aiPreview: null,
    audioRunning: false,
    latestEventId: 0,
    shelf: readJSON("autobible-shelf", []),
    flow: readJSON("autobible-flow", []),
    preferences: {
      ...DEFAULTS,
      ...readJSON("autobible-preferences", {})
    },
    previewTimer: null,
    chapterVerses: [],
    audioDevices: [],
    audioRefreshTimer: null,
    browserAudioDevices: [],
    customBackgroundUrl: null,
    customBackgroundName: "",
    backgroundDatabase: null,
    audioTestStream: null,
    audioTestTimer: null,
    audioMeterFrame: null,
    audioContext: null,
    aiMeterTimer: null,
    lastAutoProjectedReference: ""
  };

  const say = (id, value) => {
    const element = $(id);
    if (element) element.textContent = value;
  };

  function status(message) {
    say("systemStatus", message);
  }

  function error(err) {
    console.error("[AutoBible AI]", err);
    status(err.message || "Backend unavailable");
  }

  function safeCall(fn) {
    try {
      return fn();
    } catch (err) {
      console.error(err);
    }
  }

  function versesFrom(data) {
    if (Array.isArray(data)) return data;
    if (Array.isArray(data?.verses)) return data.verses;
    if (Array.isArray(data?.selected_verses)) return data.selected_verses;
    if (Array.isArray(data?.chapter_verses)) return data.chapter_verses;
    if (Array.isArray(data?.data?.verses)) return data.data.verses;
    if (Array.isArray(data?.data?.selected_verses)) return data.data.selected_verses;
    if (Array.isArray(data?.data?.chapter_verses)) return data.data.chapter_verses;
    if (Array.isArray(data?.results)) return data.results;
    return [];
  }

  function refName(verses, fallback = "") {
    if (!verses?.length) return fallback;

    const first = verses[0];
    const last = verses[verses.length - 1];
    const book = first.book_name || first.book || "";

    return first.chapter === last.chapter &&
      first.verse !== last.verse
      ? `${book} ${first.chapter}:${first.verse}-${last.verse}`
      : `${book} ${first.chapter}:${first.verse}`;
  }

  function passageText(verses) {
    return (verses || [])
      .map(verse => verse.text ?? verse.verse_text ?? verse.content ?? "")
      .join("\n");
  }

  function transName(code) {
    return state.translations.find(item =>
      (item.code || item.id || item.abbreviation) === code
    )?.name || code || "";
  }

  function installed(data) {
    const items = Array.isArray(data)
      ? data
      : data.translations || data.installed || data.data || [];

    return items.filter(item =>
      item.installed === true ||
      item.installed === 1 ||
      item.installed === "1" ||
      item.is_installed === true ||
      item.is_installed === 1 ||
      item.is_installed === "1" ||
      item.status === "installed"
    );
  }

  /* Local background storage and presentation styling */

  const BACKGROUNDS = {
    midnight: "radial-gradient(ellipse at 50% 38%, #263b63 0%, #101b31 48%, #070c17 100%)",
    royal: "radial-gradient(ellipse at 18% 15%, #4168d9 0%, #182b69 48%, #080d24 100%)",
    warm: "linear-gradient(135deg, #e9e0d0 0%, #c9b99e 100%)",
    forest: "radial-gradient(ellipse at 50% 20%, #315e4b 0%, #142e27 55%, #081711 100%)",
    sunset: "linear-gradient(135deg, #6f3158 0%, #c16b55 48%, #f0b878 100%)",
    paper: "linear-gradient(135deg, #f2e8cf 0%, #d9c9a8 100%)",
    ocean: "radial-gradient(ellipse at 25% 20%, #237a9c 0%, #12445f 48%, #071b31 100%)",
    burgundy: "radial-gradient(ellipse at 50% 15%, #75334d 0%, #3b1b35 55%, #160f20 100%)",
    slate: "linear-gradient(145deg, #596477 0%, #252d3b 55%, #111722 100%)",
    sunrise: "radial-gradient(ellipse at 50% 0%, #e6b56d 0%, #9a5a52 48%, #24213a 100%)",
    "plain-dark": "#05070d",
    "plain-light": "#f5f5f2"
  };

  function openBackgroundDatabase() {
    if (!window.indexedDB) return Promise.resolve(null);
    return new Promise(resolve => {
      const request = indexedDB.open("autobible-assets", 2);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains("backgrounds")) {
          db.createObjectStore("backgrounds");
        }
        if (!db.objectStoreNames.contains("photoBackgrounds")) {
          db.createObjectStore("photoBackgrounds", { keyPath: "id" });
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(null);
    });
  }

  function backgroundStore(mode, value) {
    return new Promise((resolve, reject) => {
      if (!state.backgroundDatabase) return reject(new Error("Local image storage is unavailable."));
      const transaction = state.backgroundDatabase.transaction("backgrounds", "readwrite");
      const request = transaction.objectStore("backgrounds")[mode](...(mode === "put" ? [value, "custom"] : ["custom"]));
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("Could not access custom background."));
    });
  }

  function fontStack(value) {
    return ({
      system: 'Inter, ui-sans-serif, system-ui, sans-serif',
      serif: 'Georgia, "Times New Roman", serif',
      georgia: 'Georgia, serif',
      verdana: 'Verdana, sans-serif',
      mono: 'ui-monospace, SFMono-Regular, Consolas, monospace'
    })[value] || 'Inter, ui-sans-serif, system-ui, sans-serif';
  }

  function applyPresentationPreferences(target = "preview") {
    const canvases = (
      target === "both"
        ? [$("previewCanvas"), $("presentationCanvas")]
        : [$(target === "audience" ? "presentationCanvas" : "previewCanvas")]
    ).filter(Boolean);
    if (!canvases.length) return;

    const prefs = state.preferences;
    const background = prefs.presentation_background || "midnight";
    const photoId = background.startsWith("photo:")
      ? background.slice(6) : null;
    const photo = photoId
      ? (state.photoBackgrounds || []).find(item => item.id === photoId)
      : null;
    const custom = background === "custom" && state.customBackgroundUrl;
    const photoUrl = photo && (photo.objectUrl || photo.sourceUrl);
    const backgroundValue = photoUrl
      ? `url("${photoUrl}")`
      : custom
        ? `url("${state.customBackgroundUrl}")`
        : (BACKGROUNDS[background] || BACKGROUNDS.midnight);
    const imageSize = prefs.background_fit === "stretch" ? "100% 100%" : (prefs.background_fit || "cover");
    const textColor = prefs.presentation_text_color || "#ffffff";
    const accentColor = prefs.presentation_accent_color || "#c5d3f2";

    canvases.forEach(canvas => {
      canvas.dataset.theme = prefs.presentation_theme || "classic";
      canvas.dataset.backgroundKind = photo
        ? "photo"
        : (["warm", "paper", "plain-light"].includes(background) ? "light" : "gradient");
      canvas.style.setProperty("--presentation-bg", backgroundValue);
      canvas.style.setProperty("--presentation-bg-size", imageSize);
      canvas.style.setProperty("--presentation-bg-position", prefs.background_position || "center");
      canvas.style.setProperty("--presentation-brightness", String(Number(prefs.background_brightness ?? 100) / 100));
      canvas.style.setProperty("--presentation-overlay", String(Number(prefs.background_overlay ?? 25) / 100));
      canvas.style.setProperty("--presentation-text", textColor);
      canvas.style.setProperty("--presentation-accent", accentColor);
      canvas.style.setProperty("--presentation-font", fontStack(prefs.presentation_font));
      canvas.style.setProperty("--presentation-weight", prefs.presentation_weight || "500");
      canvas.style.setProperty(
        "--presentation-scripture-size",
        `${Math.max(24, Math.min(100, Number(prefs.presentation_font_size) || 48))}px`
      );
    });

    if (target === "audience" || target === "both") {
      const audience = $("audienceContent");
      if (audience) audience.style.textAlign = prefs.presentation_alignment || "center";
    }

    const sizes = {
      small: "clamp(12px, 1vw, 17px)",
      medium: "clamp(14px, 1.35vw, 21px)",
      large: "clamp(17px, 1.7vw, 27px)",
      "extra-large": "clamp(20px, 2.1vw, 34px)"
    };
    if (target === "audience" || target === "both") {
      const scripture = $("audienceScripture");
      if (scripture) scripture.style.fontSize = sizes[prefs.presentation_text_size] || sizes.medium;

      const reference = $("audienceReference");
      const translation = $("audienceTranslation");
      if (reference) reference.hidden = !prefs.show_scripture_reference;
      if (translation) translation.hidden = !prefs.show_translation_label;
    }

    document.querySelectorAll(".background-choice").forEach(button => {
      const active = button.dataset.background === background;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });

    const values = {
      backgroundBrightness: ["background_brightness", "%"],
      backgroundOverlay: ["background_overlay", "%"]
    };
    Object.entries(values).forEach(([id, [key, suffix]]) => {
      if ($(id)) $(id).value = prefs[key];
      const output = $(id + "Value");
      if (output) output.value = `${prefs[key]}${suffix}`;
    });
    if ($("backgroundFit")) $("backgroundFit").value = prefs.background_fit;
    if ($("backgroundPosition")) $("backgroundPosition").value = prefs.background_position;
    if ($("presentationFont")) $("presentationFont").value = prefs.presentation_font;
    if ($("presentationWeight")) $("presentationWeight").value = prefs.presentation_weight;
    if ($("presentationTextColor")) $("presentationTextColor").value = prefs.presentation_text_color;
    if ($("presentationAccentColor")) $("presentationAccentColor").value = prefs.presentation_accent_color;
    say("customBackgroundName", state.customBackgroundName || "No custom image selected");
    if ($("removeCustomBackgroundButton")) $("removeCustomBackgroundButton").disabled = !state.customBackgroundUrl;
  }

  async function loadCustomBackground() {
    state.backgroundDatabase = await openBackgroundDatabase();
    if (!state.backgroundDatabase) return;
    try {
      const blob = await backgroundStore("get");
      if (blob) {
        state.customBackgroundUrl = URL.createObjectURL(blob);
        state.customBackgroundName = "Saved custom background";
      }
    } catch (err) {
      console.warn("Custom background could not be restored:", err);
    }
  }

  async function imageToOptimizedBlob(file) {
    const source = URL.createObjectURL(file);
    try {
      const image = new Image();
      image.src = source;
      await image.decode();
      const scale = Math.min(1, 2560 / Math.max(image.naturalWidth, image.naturalHeight));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
      canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
      canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
      return await new Promise(resolve => canvas.toBlob(resolve, "image/webp", 0.86));
    } finally {
      URL.revokeObjectURL(source);
    }
  }

  async function chooseCustomBackground(file) {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      status("Choose a PNG, JPG or WebP image.");
      return;
    }
    try {
      const blob = await imageToOptimizedBlob(file);
      if (!blob) throw new Error("The selected image could not be processed.");
      await backgroundStore("put", blob);
      if (state.customBackgroundUrl) URL.revokeObjectURL(state.customBackgroundUrl);
      state.customBackgroundUrl = URL.createObjectURL(blob);
      state.customBackgroundName = file.name;
      setPreference("presentation_background", "custom");
      applyPresentationPreferences();
      status("Custom presentation background saved on this device.");
    } catch (err) {
      status(err.message || "Could not save custom background.");
    }
  }

  async function removeCustomBackground() {
    try { await backgroundStore("delete"); } catch (err) { console.warn(err); }
    if (state.customBackgroundUrl) URL.revokeObjectURL(state.customBackgroundUrl);
    state.customBackgroundUrl = null;
    state.customBackgroundName = "";
    setPreference("presentation_background", "midnight");
    applyPresentationPreferences();
  }

  function bindPresentationCustomization() {
    document.querySelectorAll(".background-choice").forEach(button => {
      button.addEventListener("click", () => {
        const background = button.dataset.background;
        setPreference("presentation_background", background);
        if (["warm", "paper", "plain-light"].includes(background)) {
          setPreference("presentation_text_color", "#182033");
          setPreference("presentation_accent_color", "#44516b");
          setPreference("background_overlay", 0);
        } else {
          setPreference("presentation_text_color", "#ffffff");
          setPreference("presentation_accent_color", "#c5d3f2");
          setPreference("background_overlay", 25);
        }
        applyPresentationPreferences("both");
      });
    });

    const simpleControls = {
      backgroundFit: "background_fit",
      backgroundPosition: "background_position",
      presentationFont: "presentation_font",
      presentationWeight: "presentation_weight",
      presentationTextColor: "presentation_text_color",
      presentationAccentColor: "presentation_accent_color"
    };
    Object.entries(simpleControls).forEach(([id, key]) => {
      $(id)?.addEventListener("change", event => {
        setPreference(key, event.target.value);
        applyPresentationPreferences();
      });
    });
    ["backgroundBrightness", "backgroundOverlay"].forEach(id => {
      $(id)?.addEventListener("input", event => {
        const key = id === "backgroundBrightness" ? "background_brightness" : "background_overlay";
        setPreference(key, Number(event.target.value));
        applyPresentationPreferences();
      });
    });
    $("customBackgroundInput")?.addEventListener("change", event => {
      chooseCustomBackground(event.target.files?.[0]);
      event.target.value = "";
    });
    $("removeCustomBackgroundButton")?.addEventListener("click", removeCustomBackground);
    bindPhotoBackgroundGallery();
  }


  /* Photographic backgrounds: built-in library and persistent custom uploads */

  const BUILT_IN_PHOTO_BACKGROUNDS = [
    { id: "photo-mountains", sourceUrl: "backgrounds/01-mountain-landscape.jpg", label: "Mountain landscape" },
    { id: "photo-stars", sourceUrl: "backgrounds/02-starry-mountains.jpg", label: "Starry mountains" },
    { id: "photo-ocean", sourceUrl: "backgrounds/03-ocean-waves.jpg", label: "Ocean waves" },
    { id: "photo-forest", sourceUrl: "backgrounds/04-forest.jpg", label: "Forest" },
    { id: "photo-clouds", sourceUrl: "backgrounds/05-dramatic-clouds.jpg", label: "Dramatic clouds" },
    { id: "photo-sunset", sourceUrl: "backgrounds/06-golden-sunrise.jpg", label: "Golden sunrise" },
    { id: "photo-bible", sourceUrl: "backgrounds/07-bible-and-study.jpg", label: "Bible and study" },
    { id: "photo-nature", sourceUrl: "backgrounds/08-nature-landscape.jpg", label: "Nature landscape" },
    { id: "photo-church", sourceUrl: "backgrounds/09-church-interior.jpg", label: "Church interior" },
    { id: "photo-desert", sourceUrl: "backgrounds/10-desert-landscape.jpg", label: "Desert landscape" }
  ];

  state.photoBackgrounds = state.photoBackgrounds || [];

  function photoBackgroundStore(mode, value) {
    return new Promise((resolve, reject) => {
      if (!state.backgroundDatabase) {
        reject(new Error("Local image storage is unavailable."));
        return;
      }
      const tx = state.backgroundDatabase.transaction("photoBackgrounds", "readwrite");
      const store = tx.objectStore("photoBackgrounds");
      const request = mode === "getAll"
        ? store.getAll()
        : mode === "put"
          ? store.put(value)
          : store.delete(value);

      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  
async function resolvePhotoBackgroundUrl(url) {
  if (!url) return "";
  if (location.protocol === "file:" && url.startsWith("/api/backgrounds/image/")) {
    const response = await API.request(url);
    if (response?._binary && response.data) {
      const binary = atob(response.data);
      const bytes = new Uint8Array(binary.length);
      for (let index = 0; index < binary.length; index++) {
        bytes[index] = binary.charCodeAt(index);
      }
      return URL.createObjectURL(new Blob([bytes], {
        type: response.content_type || "image/jpeg"
      }));
    }
    throw new Error(response?.error || "The desktop host could not read the saved background image.");
  }
  return /^https?:/i.test(url) ? url : new URL(url, document.baseURI).href;
}

async function loadBackendPhotoLibrary() {
  try {
    const payload = await API.get("/api/backgrounds");
    const rows = Array.isArray(payload)
      ? payload
      : payload.backgrounds || payload.photos ||
        payload.items || payload.data || [];

    // The backend is authoritative for built-in photographs.
    // Remove local built-ins that represent the same image.
    const backendFiles = new Set(
      rows.map(raw => {
        const url = raw.url || raw.image_url || raw.sourceUrl || raw.path || "";
        return url.split("?")[0].split("/").pop().toLowerCase();
      }).filter(Boolean)
    );

    const existing = new Map(
      (state.photoBackgrounds || [])
        .filter(item => {
          if (item.kind !== "builtin") return true;
          const filename = (item.sourceUrl || "").split("?")[0].split("/").pop().toLowerCase();
          return !backendFiles.has(filename);
        })
        .map(item => [item.id, item])
    );

    for (const raw of rows) {
      const id = raw.id || raw.background_id;
      if (!id) continue;

      const url = raw.url || raw.image_url ||
        raw.sourceUrl || raw.path;

      if (!url) continue;

      const item = {
        ...raw,
        id: String(id),
        label: raw.label || raw.name || "Uploaded background",
        sourceUrl: await resolvePhotoBackgroundUrl(url),
        kind: "backend",
        backendManaged: true
      };

      existing.set(item.id, {
        ...existing.get(item.id),
        ...item
      });
    }

    state.photoBackgrounds = [...existing.values()];
    renderPhotoBackgroundGallery();

    const selected = payload.selected ||
      payload.selected_background ||
      payload.active_background;

    if (selected) {
      const selectedId = typeof selected === "string"
        ? selected
        : selected.id || selected.background_id;

      const item = state.photoBackgrounds.find(
        x => x.id === selectedId
      );

      if (item) {
        state.backendSelectedBackground = item;
      }
    }

    console.info(
      "[AutoBible] Backend photo library loaded:",
      rows.length
    );
    return rows.length;
  } catch (error) {
    console.warn("[AutoBible] Backend photo library unavailable:", error);
    return 0;
  }
}

async function synchronizeBackendPhotoSelection(item) {
  if (!item?.backendManaged) return;

  const result = await API.post("/api/backgrounds/select", {
    background_id: item.id
  });
  if (!result || result.success === false) {
    throw new Error(result.error || "Could not synchronize background.");
  }
}

async function loadPhotoBackgrounds() {
    state.photoBackgrounds = state.photoBackgrounds || [];

    let saved = [];

    // Local storage is optional. Backend backgrounds must load independently.
    if (state.backgroundDatabase) {
      try {
        saved = await photoBackgroundStore("getAll");
      } catch (error) {
        console.warn("Local background storage unavailable:", error);
      }
    }

    const savedMap = new Map(saved.map(item => [item.id, item]));

    state.photoBackgrounds = BUILT_IN_PHOTO_BACKGROUNDS.map(item => {
      const cached = savedMap.get(item.id);
      return {
        ...item,
        kind: "builtin",
        blob: cached?.blob || null,
        objectUrl: cached?.blob ? URL.createObjectURL(cached.blob) : null
      };
    });

    saved.filter(item => item.kind === "custom").forEach(item => {
      state.photoBackgrounds.push({
        ...item,
        objectUrl: item.blob ? URL.createObjectURL(item.blob) : null
      });
    });

    renderPhotoBackgroundGallery();

    // Always attempt to load the backend library.
    await loadBackendPhotoLibrary();

    // Caching is optional and must never block gallery loading.
    cacheBuiltInPhotoBackgrounds().catch(error => {
      console.warn("Background caching skipped:", error);
    });
  }

  async function cacheBuiltInPhotoBackgrounds() {
    if (!navigator.onLine || !state.backgroundDatabase) return;

    for (const item of state.photoBackgrounds.filter(x => x.kind === "builtin" && !x.blob)) {
      try {
        const response = await fetch(item.sourceUrl);
        if (!response.ok) continue;

        const blob = await response.blob();
        await photoBackgroundStore("put", {
          id: item.id,
          kind: "builtin",
          blob
        });

        item.blob = blob;
        if (item.objectUrl) URL.revokeObjectURL(item.objectUrl);
        item.objectUrl = URL.createObjectURL(blob);
        renderPhotoBackgroundGallery();

        if ((state.preferences.presentation_background || "").endsWith(item.id)) {
          applyPresentationPreferences();
        }
      } catch (error) {
        console.warn("A built-in background could not be cached:", item.label);
      }
    }
  }

  function renderPhotoBackgroundGallery() {
    const gallery = $("photoBackgroundGallery");
    if (!gallery) return;

    const selected = state.preferences.presentation_background || "";

    const cards = state.photoBackgrounds.map(item => {
      const imageUrl = item.objectUrl || item.sourceUrl;
      const active = selected === "photo:" + item.id;

      return `
        <div class="photo-background-card">
          <button type="button"
            class="photo-background-choice ${active ? "active" : ""}"
            data-photo-id="${item.id}"
            aria-label="Select ${item.label}"
            aria-pressed="${active}">
            <img src="${imageUrl}" alt="" loading="lazy">
            <span class="photo-background-check">✓</span>
          </button>
          ${item.kind === "custom" ? `
            <button type="button" class="photo-background-remove"
              data-photo-remove="${item.id}" aria-label="Remove uploaded image">×</button>
          ` : ""}
        </div>`;
    }).join("");

    gallery.innerHTML = cards + `
      <label class="photo-upload-tile" for="photoBackgroundUpload">
        <span>+</span>
        <small>Add image</small>
      </label>`;

    gallery.querySelectorAll(".photo-background-choice img").forEach(img => {
      img.addEventListener("error", () => {
        img.closest(".photo-background-choice")?.classList.add("image-unavailable");
      }, { once: true });
    });
  }

  
  async function selectPhotoBackground(id) {
    const item = state.photoBackgrounds.find(x => x.id === id);
    if (!item) return;

    if (!item.objectUrl && item.blob) {
      item.objectUrl = URL.createObjectURL(item.blob);
    }

    if (!item.objectUrl && !item.sourceUrl) {
      status("This background is not available on this device.");
      return;
    }

    setPreference("presentation_background", "photo:" + id);

    // Frontend owns background selection and synchronization.
    // Apply immediately to Preview and Display without waiting
    // for a backend request.
    setPreference("presentation_text_color", "#ffffff");
    setPreference("presentation_accent_color", "#ffffff");
    setPreference("background_overlay", 38);

    renderPhotoBackgroundGallery();
    applyPresentationPreferences("both");
    status("Photographic background selected.");

    // Cache the image in the background. Do not make the user
    // wait for the download before applying the selection.
    if (!item.objectUrl && item.sourceUrl && navigator.onLine) {
      fetch(item.sourceUrl)
        .then(response => {
          if (!response.ok) throw new Error("Image download failed.");
          return response.blob();
        })
        .then(async blob => {
          item.blob = blob;
          await photoBackgroundStore("put", {
            id: item.id,
            kind: "builtin",
            blob
          });
          item.objectUrl = URL.createObjectURL(blob);
        })
        .catch(error => console.warn("Background cache:", error));
    }
  }

async function uploadPhotoBackgrounds(files) {
    const selected = Array.from(files || []).filter(
      file => file.type && file.type.startsWith("image/")
    );

    if (!selected.length) return;

    const urls = selected.map(file => URL.createObjectURL(file));

    const dialog = document.createElement("div");
    dialog.className = "photo-confirm-dialog";
    dialog.style.cssText = `
      position:fixed;inset:0;z-index:99999;
      background:rgba(3,7,18,.88);
      display:flex;align-items:center;justify-content:center;
      padding:20px;backdrop-filter:blur(12px);
    `;

    dialog.innerHTML = `
      <div style="background:#111a30;color:white;width:min(620px,100%);
        max-height:85vh;overflow:auto;border-radius:20px;padding:22px;
        border:1px solid #344568;box-shadow:0 20px 70px #0008">
        <h2 style="margin:0 0 8px">Preview backgrounds</h2>
        <p style="color:#aab8d2;margin:0 0 18px">
          Review your selected images before adding them to your gallery.
        </p>
        <div class="photo-confirm-grid" style="
          display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
          gap:12px;margin-bottom:22px"></div>
        <div style="display:flex;gap:10px;justify-content:flex-end">
          <button type="button" data-photo-cancel
            style="padding:12px 18px;border-radius:10px">
            Cancel
          </button>
          <button type="button" data-photo-confirm
            style="padding:12px 18px;border-radius:10px;
            background:#3569f6;color:white;border:0;font-weight:600">
            Add to gallery
          </button>
        </div>
      </div>
    `;

    const grid = dialog.querySelector(".photo-confirm-grid");

    urls.forEach(url => {
      const img = document.createElement("img");
      img.src = url;
      img.style.cssText =
        "width:100%;height:125px;object-fit:cover;border-radius:12px";
      grid.appendChild(img);
    });

    document.body.appendChild(dialog);

    const cleanup = () => {
      urls.forEach(URL.revokeObjectURL);
      dialog.remove();
    };

    dialog.querySelector("[data-photo-cancel]").onclick = cleanup;

    dialog.querySelector("[data-photo-confirm]").onclick = async event => {
      const button = event.currentTarget;
      button.disabled = true;
      button.textContent = "Saving...";

      for (const file of selected) {
        try {
          const blob = await imageToOptimizedBlob(file);
          if (!blob) throw new Error("Image processing failed.");

          const id = "custom-" + (
            window.crypto?.randomUUID?.() ||
            Date.now() + "-" + Math.random().toString(36).slice(2)
          );

          const record = { id, kind: "custom", blob, label: file.name };
          await photoBackgroundStore("put", record);

          state.photoBackgrounds.push({
            ...record,
            objectUrl: URL.createObjectURL(blob)
          });
        } catch (error) {
          console.warn("Could not save image:", file.name, error);
        }
      }

      renderPhotoBackgroundGallery();
      status("Your images have been saved to this device.");
      cleanup();
    };
  }

  async function removePhotoBackground(id) {
    const item = state.photoBackgrounds.find(x => x.id === id);
    if (!item || item.kind !== "custom") return;

    await photoBackgroundStore("delete", id);

    if (item.objectUrl) URL.revokeObjectURL(item.objectUrl);
    state.photoBackgrounds = state.photoBackgrounds.filter(x => x.id !== id);

    if (state.preferences.presentation_background === "photo:" + id) {
      setPreference("presentation_background", "midnight");
    }

    renderPhotoBackgroundGallery();
    applyPresentationPreferences();
    status("Uploaded background removed.");
  }

  function bindPhotoBackgroundGallery() {
    const gallery = $("photoBackgroundGallery");
    gallery?.addEventListener("click", event => {
      const remove = event.target.closest("[data-photo-remove]");
      if (remove) {
        removePhotoBackground(remove.dataset.photoRemove);
        return;
      }

      const choice = event.target.closest("[data-photo-id]");
      if (choice) selectPhotoBackground(choice.dataset.photoId);
    });

    $("photoBackgroundUpload")?.addEventListener("change", event => {
      uploadPhotoBackgrounds(event.target.files);
      event.target.value = "";
    });
  }


  /* Preferences */

  function applyTheme(theme) {
    const resolved = theme === "system"
      ? (window.matchMedia?.("(prefers-color-scheme: dark)").matches
        ? "dark" : "light")
      : theme;

    document.documentElement.dataset.theme = resolved;
    document.body.dataset.theme = resolved;

    const meta = document.getElementById("themeColor");
    if (meta) {
      meta.content = resolved === "dark" ? "#0d1220" : "#f4f6fa";
    }

    say("activeThemeLabel", theme === "system"
      ? `System (${resolved})`
      : resolved.charAt(0).toUpperCase() + resolved.slice(1));
  }

  function saveLocalPreferences() {
    localStorage.setItem(
      "autobible-preferences",
      JSON.stringify(state.preferences)
    );
  }

  function setScriptureFontSize(value) {
    const size = Math.max(24, Math.min(100, Number(value) || 48));
    setPreference("presentation_font_size", size);
    const output = document.getElementById("presentationFontSizeValue");
    if (output) output.textContent = `${size}px`;
    applyPresentationPreferences("both");
    if (typeof fitAllPresentationText === "function") fitAllPresentationText();
  }

  window.setScriptureFontSize = setScriptureFontSize;


  function setScriptureReferenceFontSize(value) {
    const size = Math.max(16, Math.min(64, Number(value) || 32));
    setPreference("presentation_reference_font_size", size);
    const output = document.getElementById("presentationReferenceFontSizeValue");
    if (output) output.textContent = size + "px";
    applyScriptureReferenceFontSize();
  }
  function applyScriptureReferenceFontSize() {
    const size = Math.max(16, Math.min(64, Number(state.preferences.presentation_reference_font_size) || 32));
    ["previewCanvas", "presentationCanvas"].forEach(id => {
      const canvas = document.getElementById(id);
      if (!canvas) return;
      canvas.style.setProperty("--presentation-reference-size", size + "px");
      canvas.querySelectorAll(".preview-scripture, #audienceScripture").forEach(root => {
        const pattern = /\b(?:Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|Samuel|Kings|Chronicles|Psalms?|Proverbs|Ecclesiastes|Isaiah|Jeremiah|Ezekiel|Daniel|Matthew|Mark|Luke|John|Acts|Romans|Corinthians|Galatians|Ephesians|Philippians|Colossians|Thessalonians|Timothy|Hebrews|James|Peter|Jude|Revelation)\s+\d+\s*:\s*\d+/i;
        const found = [...root.querySelectorAll("*")].filter(el => {
          const t = (el.textContent || "").trim();
          return t.length < 100 && pattern.test(t);
        }).sort((a,b) => a.textContent.length - b.textContent.length);
        if (found.length) found[0].style.setProperty("font-size", size + "px", "important");
      });
    });
  }
  window.setScriptureReferenceFontSize = setScriptureReferenceFontSize;
  document.addEventListener("DOMContentLoaded", () => {
    const slider = document.getElementById("presentationReferenceFontSize");
    const output = document.getElementById("presentationReferenceFontSizeValue");
    const saved = Number(state.preferences.presentation_reference_font_size) || 32;
    if (slider) {
      slider.value = saved;
      slider.addEventListener("input", () => setScriptureReferenceFontSize(slider.value));
    }
    if (output) output.textContent = saved + "px";
    const observer = new MutationObserver(() => applyScriptureReferenceFontSize());
    observer.observe(document.body, {childList:true, subtree:true});
    applyScriptureReferenceFontSize();
  }, {once:true});

  function setPresentationReferenceFontSize(value) {
    const size = Math.max(16, Math.min(64, Number(value) || 32));
    setPreference("presentation_reference_font_size", size);
    const output = document.getElementById("presentationReferenceFontSizeValue");
    if (output) output.textContent = `${size}px`;
    applyPresentationPreferences("both");
  }
  window.setPresentationReferenceFontSize = setPresentationReferenceFontSize;

  function setPreference(key, value) {
    state.preferences[key] = value;
    saveLocalPreferences();
  }

  function restorePreferenceControls() {
    const map = {
      themePreference: "theme",
      verseRecognition: "verse_recognition",
      eventRecognition: "event_recognition",
      automaticProjection: "automatic_projection",
      showTranslationLabel: "show_translation_label",
      showScriptureReference: "show_scripture_reference",
      rememberAudioDevice: "remember_audio_device",
      preferredAudioSource: "preferred_audio_source",
      presentationTheme: "presentation_theme",
      presentationAlignment: "presentation_alignment",
      presentationTextSize: "presentation_text_size",
      presentationFontSize: "presentation_font_size",
      presentationReferenceFontSize: "presentation_reference_font_size",
      defaultTranslation: "default_translation",
      backgroundFit: "background_fit",
      backgroundPosition: "background_position",
      backgroundBrightness: "background_brightness",
      backgroundOverlay: "background_overlay",
      presentationFont: "presentation_font",
      presentationWeight: "presentation_weight",
      presentationTextColor: "presentation_text_color",
      presentationAccentColor: "presentation_accent_color"
    };

    Object.entries(map).forEach(([id, key]) => {
      const element = $(id);
      if (!element) return;

      const value = state.preferences[key];

      if (element.type === "checkbox") {
        element.checked = Boolean(value);
      } else if (value !== undefined && value !== null) {
        element.value = value;
      }
    });

    const fontSizeOutput = document.getElementById("presentationFontSizeValue");
    if (fontSizeOutput) fontSizeOutput.textContent =
      `${Number(state.preferences.presentation_font_size) || 48}px`;
    applyTheme(state.preferences.theme);
  }

  function bindPreferenceControls() {
    const map = {
      themePreference: "theme",
      verseRecognition: "verse_recognition",
      eventRecognition: "event_recognition",
      automaticProjection: "automatic_projection",
      showTranslationLabel: "show_translation_label",
      showScriptureReference: "show_scripture_reference",
      rememberAudioDevice: "remember_audio_device",
      preferredAudioSource: "preferred_audio_source",
      presentationTheme: "presentation_theme",
      presentationAlignment: "presentation_alignment",
      presentationTextSize: "presentation_text_size",
      presentationFontSize: "presentation_font_size",
      presentationReferenceFontSize: "presentation_reference_font_size",
      defaultTranslation: "default_translation",
      backgroundFit: "background_fit",
      backgroundPosition: "background_position",
      backgroundBrightness: "background_brightness",
      backgroundOverlay: "background_overlay",
      presentationFont: "presentation_font",
      presentationWeight: "presentation_weight",
      presentationTextColor: "presentation_text_color",
      presentationAccentColor: "presentation_accent_color"
    };

    Object.entries(map).forEach(([id, key]) => {
      const element = $(id);
      if (!element) return;

      element.addEventListener("change", () => {
        const value = element.type === "checkbox"
          ? element.checked
          : element.value;

        setPreference(key, value);

        if (key === "theme") applyTheme(value);

        if (key === "preferred_audio_source") {
          syncAudioSelection(value);
        }

        if (key === "remember_audio_device" && !value) {
          setPreference("preferred_audio_source", "default");
          syncAudioSelection("default");
        }

        if (key === "default_translation") {
          const selector = $("manualTranslation");
          if (selector && selector.value !== value) {
            const available = [...selector.options]
              .some(option => option.value === value);

            if (available) {
              selector.value = value;
              loadBooks(value, true);
            }
          }
        }

        if ([
          "show_translation_label",
          "show_scripture_reference",
          "presentation_theme",
          "presentation_alignment",
          "presentation_text_size"
        ].includes(key)) {
          applyPresentationPreferences();
        }

        if ([
          "verse_recognition",
          "event_recognition",
          "automatic_projection"
        ].includes(key)) {
          saveBackendSettings();
        }
      });
    });

    const reset = $("resetSettingsButton");
    if (reset) reset.addEventListener("click", resetSettings);
  }


  async function resetSettings() {
    if (!confirm("Restore all application preferences to their defaults?")) {
      return;
    }

    state.preferences = { ...DEFAULTS };
    saveLocalPreferences();
    restorePreferenceControls();
    syncAudioSelection("default");
    applyPresentationPreferences();

    await saveBackendSettings();
    status("Preferences restored.");
  }

  /* Bible translations and navigation */

  async function loadTranslations() {
    try {
      const data = await API.translations();
      const listedTranslations = Array.isArray(data)
        ? data
        : [
            ...(Array.isArray(data.translations) ? data.translations : []),
            ...(Array.isArray(data.data) ? data.data : []),
            ...(Array.isArray(data.available) ? data.available : []),
            ...(Array.isArray(data.catalog) ? data.catalog : [])
          ];
      state.translationCatalog = listedTranslations.filter((item, index, all) =>
        all.findIndex(other => (other.code || other.id || other.abbreviation) ===
          (item.code || item.id || item.abbreviation)) === index
      );
      state.translations = installed(data);

      const selector = $("manualTranslation");
      if (!selector) return;

      selector.replaceChildren();

      if (!state.translations.length) {
        selector.add(new Option("No installed Bible", ""));
        say("translationLibraryStatus", "No installed Bible translations found. Download an available version below.");
        renderTranslationSettings();
        return;
      }

      state.translations.forEach(item => {
        const code = item.code || item.id || item.abbreviation;
        selector.add(new Option(item.name || code, code));
      });

      const preferred =
        state.preferences.default_translation;

      const available = [...selector.options]
        .some(option => option.value === preferred);

      selector.value = available ? preferred : selector.options[0].value;

      state.preferences.default_translation = selector.value;
      saveLocalPreferences();

      await loadBooks(selector.value, true);
      renderTranslationSettings();
    } catch (err) {
      error(err);
    }
  }

  function renderTranslationSettings() {
    const target = $("defaultTranslation");
    if (!target) return;

    target.replaceChildren();

    state.translations.forEach(item => {
      const code = item.code || item.id || item.abbreviation;
      target.add(new Option(item.name || code, code));
    });

    target.value = $("manualTranslation")?.value || "";

    const library = $("translationLibraryList");
    const search = $("translationLibrarySearch");

    if (!library) return;

    const catalog = state.translationCatalog.length
      ? state.translationCatalog
      : state.translations;

    if (search && !search.dataset.bound) {
      search.dataset.bound = "true";
      search.addEventListener("input", () => renderTranslationSettings());
    }

    const query = (search?.value || "").trim().toLowerCase();

    const filtered = catalog.filter(item => {
      const code = item.code || item.id || item.abbreviation || "";
      const searchable = [
        item.name || "",
        code,
        item.language || ""
      ].join(" ").toLowerCase();

      return searchable.includes(query);
    });

    say(
      "translationLibraryStatus",
      `${state.translations.length} installed translation(s) available. ` +
      `${filtered.length} of ${catalog.length} catalogue entries shown.`
    );

    library.replaceChildren();

    if (!catalog.length) {
      library.textContent = "No translation catalogue was returned by the backend.";
      return;
    }

    if (!filtered.length) {
      library.textContent = "No translations match your search.";
      return;
    }

    filtered.forEach(item => {
      const code = item.code || item.id || item.abbreviation || "";
      if (!code) return;

      const isInstalled = state.translations.some(entry =>
        (entry.code || entry.id || entry.abbreviation) === code
      );

      const row = document.createElement("div");
      row.className = "translation-library-row";

      const info = document.createElement("div");
      info.className = "translation-library-info";

      const name = document.createElement("strong");
      const detail = document.createElement("small");

      name.textContent = item.name || code;
      detail.textContent =
        `${code}${item.language ? ` · ${item.language}` : ""}`;

      info.append(name, detail);

      const action = document.createElement("button");
      action.type = "button";
      action.className = isInstalled
        ? "translation-installed"
        : "secondary-button";
      action.textContent = isInstalled ? "Installed" : "Download";
      action.disabled = isInstalled;

      if (!isInstalled) {
        action.addEventListener("click", () =>
          installTranslation(code, action)
        );
      }

      row.append(info, action);
      library.append(row);
    });
  }

  async function installTranslation(code, button) {
    if (!code || !button) return;
    button.disabled = true;
    button.textContent = "Downloading…";
    try {
      const result = await API.installTranslation(code);
      if (result.success === false) throw new Error(result.error || "Translation download failed.");
      status(`${code} installed.`);
      await loadTranslations();
    } catch (err) {
      button.disabled = false;
      button.textContent = "Retry";
      status(`Could not install ${code}: ${err.message}`);
    }
  }

  
  async function loadBibleStructure(translation) {
    const key = String(translation || "KJV").toUpperCase();

    state._bibleStructureCache ||= Object.create(null);
    state._bibleStructureIndex ||= Object.create(null);

    if (state._bibleStructureCache[key]) {
      state.bibleStructure = state._bibleStructureCache[key];
      state.bibleStructureIndex = state._bibleStructureIndex[key];
      return;
    }

    try {
      const result = await API.get(
        `/api/bible/structure?translation=${encodeURIComponent(key)}`
      );

      const rows = result.chapters || [];
      const index = Object.create(null);

      for (const row of rows) {
        const book = String(row.book_name || "").toLowerCase();
        if (!index[book]) index[book] = Object.create(null);
        index[book][Number(row.chapter)] = Number(row.verse_count);
      }

      state._bibleStructureCache[key] = rows;
      state._bibleStructureIndex[key] = index;
      state.bibleStructure = rows;
      state.bibleStructureIndex = index;
    } catch (error) {
      console.error("Could not load Bible structure:", error);
      state.bibleStructure = [];
    }
  }

  function chaptersForSelectedBook() {
    const book = String(state.selectedBook || "").toLowerCase();
    const index = state.bibleStructureIndex?.[book] || {};
    return Object.keys(index).map(Number).sort((a, b) => a - b);
  }

  function versesForSelectedChapter() {
    const book = String(state.selectedBook || "").toLowerCase();
    const chapter = Number($("chapterInput")?.value || 1);
    const count = state.bibleStructureIndex?.[book]?.[chapter] || 0;
    return Array.from({ length: count }, (_, i) => i + 1);
  }

  function closeBibleDropdowns(except) {
    ["bookSuggestions", "chapterSuggestions", "verseSuggestions"].forEach(id => {
      const box = document.getElementById(id);
      if (box && box !== except) box.classList.remove("is-open");
    });
  }

  function showBibleDropdown(input, box, values, onChoose) {
    if (!input || !box) return;
    const query = String(input.value || "").trim().toLowerCase();
    const matches = values.filter(value =>
      String(value).toLowerCase().includes(query)
    );

    box.replaceChildren();

    matches.slice(0, 100).forEach(value => {
      const option = document.createElement("button");
      option.type = "button";
      option.className = "suggestion-option";
      option.textContent = value;
      option.addEventListener("pointerdown", event => {
        event.preventDefault();
        input.value = value;
        onChoose(value);
        box.classList.remove("is-open");
      });
      box.appendChild(option);
    });

    box.classList.toggle("is-open", matches.length > 0);
  }


  /* AUTOBIBLE: Unified Book / Chapter / Verse navigation */
  function setupBibleDropdowns() {
    const book = $("bookInput");
    const chapter = $("chapterInput");
    const verse = $("verseInput");

    if (!book || !chapter || !verse) return;
    if (book.dataset.navigationReady === "unified-v3") return;

    book.dataset.navigationReady = "unified-v3";

    chapter.dataset.navigationReady = "unified-v3";
    verse.dataset.navigationReady = "unified-v3";

    ["bookSuggestions", "chapterSuggestions", "verseSuggestions"].forEach(id => {
      const box = $(id);
      if (box) {
        box.classList.remove("open", "is-open");
        box.replaceChildren();
      }
    });

    // Select immediately on focus. Avoid delayed selection racing
    // against the first Android soft-keyboard Backspace press.
    [book, chapter, verse].forEach(input => {
      input.addEventListener("focus", () => {
        // Android may collapse selection while opening its keyboard.
        // Reapply selection after the keyboard finishes opening.
        setTimeout(() => {
          if (document.activeElement === input) input.select();
        }, 350);
      });
    });

    // Backspace navigates left without deleting text.
    // Supports physical keyboards and Android virtual keyboards.
    [book, chapter, verse].forEach(input => {
      const navigateBackspace = event => {
        const isBackspace =
          event.type === "beforeinput"
            ? event.inputType === "deleteContentBackward"
            : event.key === "Backspace";

        if (!isBackspace) return;

        event.preventDefault();
        event.stopImmediatePropagation();

        const start = input.selectionStart;
        const end = input.selectionEnd;
        const length = input.value.length;

        if (start === null || end === null || length === 0) return;

        if (start === 0 && end === length) {
          input.setSelectionRange(length - 1, length);
        } else if (start > 0) {
          input.setSelectionRange(start - 1, Math.max(start, end));
        }
      };

      input.addEventListener("keydown", navigateBackspace);
      input.addEventListener("beforeinput", navigateBackspace);
    });

    function exactBook(value) {
      return (state.books || []).find(
        name => name.toLowerCase() === String(value || "").trim().toLowerCase()
      );
    }

    function matchingBook(value) {
      const query = String(value || "").trim().toLowerCase();
      if (!query) return null;

      return (state.books || []).find(
        name => name.toLowerCase().startsWith(query)
      ) || null;
    }

    function navigateBook(match, typedLength) {
      if (!match) return;

      const changed = state.selectedBook !== match;

      state.selectedBook = match;
      book.value = match;

      if (changed) {
        chapter.value = "1";
        verse.value = "1";
      }

      try {
        book.setSelectionRange(
          Math.min(typedLength, match.length),
          match.length
        );
      } catch (_) {}

      updatePreview();
    }

    function completeBook() {
      const typed = book.value.trim();
      if (!typed) return;

      const match = matchingBook(typed);
      if (!match) return;

      navigateBook(match, typed.length);
    }

    book.addEventListener("input", event => {
      if (event.isComposing) return;
      completeBook();
    });

    book.addEventListener("compositionend", () => {
      setTimeout(completeBook, 0);
    });

    book.addEventListener("keydown", event => {
      if (event.key !== "Enter") return;
      event.preventDefault();

      const match = exactBook(book.value) || matchingBook(book.value);
      if (match) navigateBook(match, match.length);

      book.blur();
    });

    book.addEventListener("blur", () => {
      const match = exactBook(book.value) || matchingBook(book.value);

      if (match) {
        state.selectedBook = match;
        book.value = match;
        updatePreview();
      } else {
        book.value = state.selectedBook || "Genesis";
      }
    });

    function validChapter(value) {
      const number = Number(value);
      return /^\d+$/.test(String(value)) &&
        chaptersForSelectedBook().includes(number);
    }

    function validVerse(value) {
      const number = Number(value);
      return /^\d+$/.test(String(value)) &&
        versesForSelectedChapter().includes(number);
    }

    chapter.addEventListener("input", () => {
      if (validChapter(chapter.value)) {
        verse.value = "1";
        updatePreview();
      }
    });

    chapter.addEventListener("blur", () => {
      if (!validChapter(chapter.value)) chapter.value = "1";
      updatePreview();
    });

    chapter.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        chapter.blur();
      }
    });

    verse.addEventListener("input", () => {
      if (validVerse(verse.value)) updatePreview();
    });

    verse.addEventListener("blur", () => {
      if (!validVerse(verse.value)) verse.value = "1";
      updatePreview();
    });

    verse.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        verse.blur();
      }
    });
  }

  async function loadBooks(translation, preserveReference = false) {
    state.bibleNavigationReady = false;

    const structureTask = loadBibleStructure(translation);

    const previousBook = state.selectedBook;
    const previousChapter = $("chapterInput")?.value || "1";
    const previousVerse = $("verseInput")?.value || "1";

    state.books = [];

    if (translation) {
      state._bibleBooksCache ||= Object.create(null);
      const cacheKey = String(translation).toUpperCase();

      if (state._bibleBooksCache[cacheKey]) {
        state.books = [...state._bibleBooksCache[cacheKey]];
      } else {
        try {
          const data = await API.books(translation);
          const books = Array.isArray(data)
            ? data
            : data.books || data.data || [];

          state.books = books
            .map(book => typeof book === "string"
              ? book
              : book.name || book.book_name || book.book || "")
            .filter(Boolean);

          state._bibleBooksCache[cacheKey] = [...state.books];
        } catch (err) {
          error(err);
        }
      }
    }

    await structureTask;
    const selected = preserveReference
      ? state.books.find(book =>
          book.toLowerCase() === previousBook.toLowerCase())
      : null;

    const preferred =
      selected ||
      state.books.find(book => book.toLowerCase() === "genesis") ||
      state.books[0] ||
      "Genesis";

    state.selectedBook = preferred;

    $("bookInput").value = preferred;
    $("chapterInput").value = preserveReference ? previousChapter : "1";
    $("verseInput").value = preserveReference ? previousVerse : "1";

    $("bookSuggestions")?.classList.remove("open");

    if (translation) {
      state.bibleNavigationReady =
        state.books.length > 0 &&
        state.bibleStructure.length > 0;
      updatePreview();
    }
  }

  function renderSuggestions() {
    const input = $("bookInput");
    const list = $("bookSuggestions");
    if (!input || !list) return;

    const query = input.value.trim().toLowerCase();
    list.replaceChildren();

    if (!query || !state.books.length) {
      list.classList.remove("open");
      return;
    }

    const matches = state.books.filter(book =>
      book.toLowerCase().startsWith(query)
    );

    matches.slice(0, 12).forEach((book, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = book;
      button.classList.toggle(
        "active",
        index === state.selectedSuggestion
      );

      button.addEventListener("mousedown", event => {
        event.preventDefault();
        chooseBook(book);
      });

      list.append(button);
    });

    list.classList.toggle("open", matches.length > 0);
    state.selectedSuggestion = Math.min(
      state.selectedSuggestion,
      Math.max(0, matches.length - 1)
    );
  }

  function chooseBook(book) {
    state.selectedBook = book;
    $("bookInput").value = book;
    $("chapterInput").value = "1";
    $("verseInput").value = "1";
    $("bookSuggestions")?.classList.remove("open");

    // Invalidate any older pending passage request.
    state._previewRequestId = (state._previewRequestId || 0) + 1;

    updatePreview();
  }

  function getRef() {
    const inputBook = $("bookInput")?.value.trim();
    const exactBook = (state.books || []).find(
      name => name.toLowerCase() === String(inputBook || "").toLowerCase()
    );
    const book = exactBook || state.selectedBook || inputBook;
    const chapter = $("chapterInput")?.value.trim();
    const verse = $("verseInput")?.value.trim();

    if (!book || !chapter) return "";

    if (exactBook) state.selectedBook = exactBook;

    return verse
      ? `${book} ${chapter}:${verse}`
      : `${book} ${chapter}`;
  }


  // Fit every Scripture passage inside the fixed 16:9 worship canvas.
  // The user's selected font size is the maximum/preferred size. The complete
  // passage takes priority: shrink the text until both dimensions fit.
  function fitScriptureToScreen(textElement, canvas, ratio = 0.78) {
    if (!textElement || !canvas) return;

    requestAnimationFrame(() => {
      if (!textElement.isConnected || !canvas.isConnected) return;

      const canvasStyle = getComputedStyle(canvas);
      const configuredSize = parseFloat(
        canvasStyle.getPropertyValue("--presentation-scripture-size")
      );
      const computedSize = parseFloat(getComputedStyle(textElement).fontSize);
      const preferredSize = Math.max(1, configuredSize || computedSize || 48);
      const parent = textElement.parentElement;
      const parentWidth = parent?.clientWidth || canvas.clientWidth;
      const contentWidth = Math.max(1, Math.min(
        parentWidth || canvas.clientWidth,
        canvas.clientWidth * 0.88
      ));
      const availableHeight = Math.max(
        1,
        Math.min(canvas.clientHeight * ratio, canvas.clientHeight * 0.72)
      );

      textElement.dataset.baseFontSize = String(preferredSize);
      textElement.style.setProperty("box-sizing", "border-box", "important");
      textElement.style.setProperty("display", "block", "important");
      textElement.style.setProperty("width", `${contentWidth}px`, "important");
      textElement.style.setProperty("max-width", `${contentWidth}px`, "important");
      textElement.style.setProperty("max-height", "none", "important");
      textElement.style.setProperty("height", "auto", "important");
      textElement.style.setProperty("overflow", "visible", "important");
      textElement.style.setProperty("white-space", "normal", "important");
      textElement.style.setProperty("overflow-wrap", "anywhere", "important");
      textElement.style.setProperty("word-break", "normal", "important");
      textElement.style.setProperty("line-height", "1.08", "important");
      textElement.style.setProperty("margin-left", "auto", "important");
      textElement.style.setProperty("margin-right", "auto", "important");

      const fits = () => (
        textElement.scrollHeight <= availableHeight + 1 &&
        textElement.scrollWidth <= contentWidth + 1
      );

      // Binary search gives a stable, precise font size instead of decrementing
      // one pixel at a time. The floor is deliberately below normal UI sizes so
      // unusually long passages are not clipped just because the user selected
      // a large preferred font size.
      let low = 0.5;
      let high = preferredSize;
      let best = low;
      for (let attempt = 0; attempt < 28; attempt++) {
        const candidate = (low + high) / 2;
        textElement.style.setProperty("font-size", `${candidate}px`, "important");
        if (fits()) {
          best = candidate;
          low = candidate;
        } else {
          high = candidate;
        }
      }

      textElement.style.setProperty("font-size", `${best}px`, "important");
      // Re-check at the final value and use a compact line-height as a final
      // safeguard for browser rounding at fractional font sizes.
      textElement.style.setProperty("line-height", "1", "important");
      if (!fits()) {
        textElement.style.setProperty("font-size", "0.5px", "important");
      }

      textElement.style.setProperty("max-height", `${availableHeight}px`, "important");
      textElement.style.setProperty("overflow", "hidden", "important");
      textElement.dataset.autoFitted = "true";
      textElement.dataset.fittedFontSize = String(
        parseFloat(textElement.style.getPropertyValue("font-size")) || best
      );
    });
  }

  function fitAllPresentationText() {
    const preview = document.getElementById("previewCanvas");
    const previewText = document.querySelector(
      state.mode === "ai" ? "#aiPreview p" : "#manualPreview p"
    );

    const audience = document.getElementById("presentationCanvas");
    const audienceText = document.querySelector(
      "#audienceScripture p"
    ) || document.getElementById("audienceScripture");

    fitScriptureToScreen(previewText, preview, 0.62);
    fitScriptureToScreen(audienceText, audience, 0.62);
  }

  window.addEventListener("resize", fitAllPresentationText);

  if (typeof ResizeObserver !== "undefined") {
    const presentationFitObserver = new ResizeObserver(() => fitAllPresentationText());
    ["previewCanvas", "presentationCanvas"].forEach(id => {
      const canvas = document.getElementById(id);
      if (canvas) presentationFitObserver.observe(canvas);
    });
  }
  if (document.fonts?.ready) {
    document.fonts.ready.then(fitAllPresentationText).catch(() => {});
  }

  function renderVerseList(panelId, passage) {
    const panel = $(panelId);
    if (!panel) return;
    const itemsId = panelId === "manualPreviewList"
      ? "manualPreviewItems" : "programVerseItems";
    const countId = panelId === "manualPreviewList"
      ? "manualPreviewCount" : "programVerseCount";
    const list = $(itemsId);
    if (!list) return;
    const verses = passage?.verses || [];
    const count = $(countId);
    if (count) count.textContent = `${verses.length} ${verses.length === 1 ? "verse" : "verses"}`;
    list.replaceChildren();

    if (!verses.length) {
      const empty = document.createElement("span");
      empty.className = "manual-verse-empty";
      empty.textContent = panelId === "manualPreviewList"
        ? "Select Scripture in the Bible navigator."
        : "Nothing is live yet.";
      list.append(empty);
      return;
    }

    const activeVerse = Number(passage.activeVerseIndex || 0);
    verses.forEach((verse, index) => {
      const row = document.createElement("div");
      row.className = "manual-verse-row" + (index === activeVerse ? " active" : "");
      const reference = document.createElement("strong");
      const book = verse.book_name || verse.book || passage.reference || "Scripture";
      const chapter = verse.chapter || "";
      const number = verse.verse ?? verse.verse_number ?? (index + 1);
      reference.textContent = chapter ? `${book} ${chapter}:${number}` : `${book}`;
      const text = document.createElement("span");
      text.textContent = verse.text ?? verse.verse_text ?? verse.content ?? "";
      row.append(reference, text);
      list.append(row);
    });
  }

  function renderPreview(element, passage) {
    if (!element || !passage) return;
    if (element.id === "manualPreview") renderVerseList("manualPreviewList", passage);

    element.replaceChildren();

    const heading = document.createElement("strong");
    heading.textContent =
      `${passage.reference || refName(passage.verses)} · ${passage.translation || "KJV"}`;

    const content = document.createElement("p");
    content.textContent = passageText(passage.verses);

    element.append(heading, content);

    const canvas = element.closest("#previewCanvas");
    if (canvas) {
      fitScriptureToScreen(content, canvas, 0.62);
    }
  }


  // Complete Bible cache: stored on this device in browser IndexedDB.
  let localBibleVerses = null;
  let localBibleReady = false;
  let localBibleChapterIndex = new Map();
  let bibleCacheDatabase = null;

  function openBibleCacheDatabase() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("autobible-scripture", 1);

      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains("bibles")) {
          db.createObjectStore("bibles", { keyPath: "translation" });
        }
      };

      request.onsuccess = () => {
        bibleCacheDatabase = request.result;
        resolve(bibleCacheDatabase);
      };
      request.onerror = () => reject(request.error);
    });
  }

  async function readCachedBible(translation) {
    const db = await openBibleCacheDatabase();

    return new Promise((resolve, reject) => {
      const tx = db.transaction("bibles", "readonly");
      const request = tx.objectStore("bibles").get(translation);

      request.onsuccess = () => resolve(request.result || null);
      request.onerror = () => reject(request.error);
    });
  }

  async function saveCachedBible(translation, verses) {
    const db = await openBibleCacheDatabase();

    return new Promise((resolve, reject) => {
      const tx = db.transaction("bibles", "readwrite");
      tx.objectStore("bibles").put({
        translation,
        cacheVersion: 2,
        count: verses.length,
        verses,
        savedAt: Date.now()
      });

      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  }


  function buildBibleChapterIndex(verses) {
    const index = new Map();
    for (const row of verses || []) {
      const book = String(row.book_name || "").trim().toLowerCase();
      const chapter = Number(row.chapter);
      if (!book || !Number.isFinite(chapter)) continue;
      const key = `${book}:${chapter}`;
      let rows = index.get(key);
      if (!rows) {
        rows = [];
        index.set(key, rows);
      }
      rows.push(row);
    }
    for (const rows of index.values()) {
      rows.sort((a, b) => Number(a.verse) - Number(b.verse));
    }
    return index;
  }

  function activateLocalBible(verses) {
    localBibleVerses = verses;
    localBibleChapterIndex = buildBibleChapterIndex(verses);
    localBibleReady = localBibleChapterIndex.size > 0;
    return localBibleReady;
  }


  async function preloadBible(translation = "KJV") {
    // Bible content is backend-authoritative.
    // Navigation loads book/chapter metadata from the backend.
    // Individual passages are fetched on demand.
    // Do not use IndexedDB as a Bible readiness shortcut.
    console.info(
      `[AutoBible] ${translation}: using backend Bible data; IndexedDB preload skipped.`
    );
    return true;
  }

  /* AB_FULL_BIBLE_MEMORY_INDEX
     Backend is the sole Bible source.
     The complete translation is fetched once at startup and indexed in RAM.
  */
  async function preloadBibleIntoMemory(translation = "KJV") {
    const code = String(translation).toUpperCase();

    state._fullBibleIndex ||= Object.create(null);

    if (state._fullBibleIndex[code]) {
      return state._fullBibleIndex[code];
    }

    if (state._fullBibleLoadTask) {
      return state._fullBibleLoadTask;
    }

    state._fullBibleLoadTask = (async () => {
      const payload = await API.exportBible(code);
      const rows = Array.isArray(payload?.verses)
        ? payload.verses
        : versesFrom(payload);

      if (!rows.length) {
        throw new Error("The backend returned no Bible verses.");
      }

      const index = Object.create(null);

      for (const row of rows) {
        const book = String(row.book_name || row.book || "").trim();
        const chapter = Number(row.chapter);
        const verse = Number(row.verse);

        if (!book || !chapter || !verse) continue;

        const key = `${book.toLowerCase()}|${chapter}`;

        if (!index[key]) index[key] = [];

        index[key].push({
          ...row,
          verse,
          text: row.text || row.verse_text || row.content || ""
        });
      }

      for (const key of Object.keys(index)) {
        index[key].sort((a, b) => a.verse - b.verse);
      }

      state._fullBibleIndex[code] = index;
      state._fullBibleLoadedTranslation = code;

      console.info(
        `[AutoBible] Loaded ${rows.length} ${code} verses into memory.`
      );

      // Refresh the currently selected chapter immediately.
      if (state.bibleNavigationReady) updatePreview();

      return index;
    })();

    try {
      return await state._fullBibleLoadTask;
    } finally {
      state._fullBibleLoadTask = null;
    }
  }

  function getMemoryChapter(book, chapter, translation) {
    const code = String(translation || "KJV").toUpperCase();
    const index = state._fullBibleIndex?.[code];

    if (!index || !book || !chapter) return null;

    return index[
      `${String(book).trim().toLowerCase()}|${Number(chapter)}`
    ] || null;
  }

  function cachedBiblePreview(reference, translation) {
    // The backend is the authoritative Scripture source.
    // Do not present IndexedDB data as a ready navigation system.
    return null;
  }

  async function updatePreview() {
    clearTimeout(state.previewTimer);

    const requestId = (state._previewRequestId || 0) + 1;
    state._previewRequestId = requestId;

    const translation = $("manualTranslation")?.value || "KJV";
    const reference = getRef();

    if (!translation || !reference) return;

    const inputBook = $("bookInput")?.value.trim();
    const book = (state.books || []).find(
      name => name.toLowerCase() === String(inputBook || "").toLowerCase()
    ) || state.selectedBook || inputBook;

    state.selectedBook = book;

    const chapter = Number($("chapterInput")?.value);
    const verseNumber = Number($("verseInput")?.value || 1);

    /*
     * FAST PATH:
     * Render the chapter from the backend-loaded memory index.
     * Do not wait for /api/preview.
     */
    const chapterVerses = getMemoryChapter(
      book, chapter, translation
    );

    if (chapterVerses?.length) {
      renderScriptureList(chapterVerses);

      const selected = chapterVerses.filter(
        item => Number(item.verse) === verseNumber
      );

      if (selected.length) {
        state.preview = {
          verses: selected,
          translation,
          reference
        };

        renderPreview($("manualPreview"), state.preview);
        say("previewDisplayStatus", reference);
        say("previewStatus", "Passage ready");
      }
    } else {
      say("previewDisplayStatus", `Loading ${reference}...`);
    }

    // The backend still confirms and synchronises the approved Preview.
    state.previewTimer = setTimeout(async () => {
      if (requestId !== state._previewRequestId) return;

      say("previewDisplayStatus", `Loading ${reference} (${translation})...`);

      try {
        state._passagePreviewCache ||= Object.create(null);

        const previewKey =
          `${String(translation).toUpperCase()}|${reference.trim().toLowerCase()}`;

        let data = state._passagePreviewCache[previewKey];

        if (!data) {
          data = await API.preview(reference, translation);

          if (data && data.success !== false) {
            state._passagePreviewCache[previewKey] = data;
          }
        }

        // Ignore an older response if the user has navigated elsewhere.
        if (requestId !== state._previewRequestId) return;

        const selectedVerses = Array.isArray(data.selected_verses)
          ? data.selected_verses
          : versesFrom(data);

        if (data.success === false || !selectedVerses.length) {
          if (!chapterVerses?.length) {
            say("previewDisplayStatus", data.error || "Passage not available.");
          }
          return;
        }

        state.preview = {
          verses: selectedVerses,
          translation,
          reference: data.reference || reference
        };

        renderPreview($("manualPreview"), state.preview);

        say("previewDisplayStatus", state.preview.reference);
        say("previewStatus", "Passage ready");

        // Only use the response as a fallback when memory is unavailable.
        if (!chapterVerses?.length) {
          const returnedChapter = Array.isArray(data.chapter_verses)
            ? data.chapter_verses
            : selectedVerses;

          renderScriptureList(returnedChapter);
        }
      } catch (err) {
        if (requestId !== state._previewRequestId) return;

        console.error("[AutoBible] Preview loading:", err);

        if (!chapterVerses?.length) {
          say("previewDisplayStatus", err.message);
        }
      }
    }, 80);
  }

  function renderScriptureList(verses) {
    const list = $("scriptureList");
    if (!list) return;

    list.replaceChildren();
    state.chapterVerses = verses;

    const currentBook = $("bookInput")?.value.trim() || state.selectedBook;
    state.selectedBook = currentBook;

    say("scriptureListTitle",
      `${currentBook} ${$("chapterInput")?.value || ""}`);

    say("readerTranslationLabel", $("manualTranslation")?.value || "KJV");

    if (!verses.length) {
      list.innerHTML =
        '<div class="empty-state">No verses found in this chapter.</div>';
      return;
    }

    verses.forEach(verse => {
      const row = document.createElement("div");
      row.className = "verse-row";
      if (String(verse.verse) === String($("verseInput")?.value || "1")) row.classList.add("selected");
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.setAttribute("aria-label", `Select verse ${verse.verse}`);

      const number = document.createElement("span");
      number.className = "verse-number";
      number.textContent = verse.verse;

      const text = document.createElement("span");
      text.className = "verse-text";
      text.textContent = verse.text || "";

      const selectVerse = () => {
        $("verseInput").value = verse.verse;

        list.querySelectorAll(".verse-row")
          .forEach(item => item.classList.remove("selected"));

        row.classList.add("selected");

        // Update the operator preview immediately from cached chapter data.
        const translation = $("manualTranslation")?.value || "KJV";
        const reference =
          `${state.selectedBook || $("bookInput").value.trim()} ` +
          `${$("chapterInput").value}:${verse.verse}`;

        state.preview = {
          verses: [verse],
          translation,
          reference
        };

        renderPreview($("manualPreview"), state.preview);
        say("previewDisplayStatus", reference);
        say("previewStatus", "Passage ready");

        // Synchronize backend preview for the approval action.
        updatePreview();
      };

      row.addEventListener("click", selectVerse);
      row.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectVerse();
        }
      });

      list.append(row);
      row.append(number, text);
    });
  }

  /* Presentation */

  function mirrorPreviewToLive(passage) {
    const source = document.getElementById(
      state.mode === "ai" ? "aiPreview" : "manualPreview"
    );
    const target = document.getElementById("audienceScripture");

    if (!target || !passage?.verses?.length) return;

    const liveCopy = source && source.children.length
      ? source.cloneNode(true)
      : document.createElement("div");

    liveCopy.id = "audienceScripture";
    liveCopy.classList.add("preview-scripture");

    // Keep the reference and translation inside the Preview-style card.
    let heading = liveCopy.querySelector("strong");

    if (!heading) {
      heading = document.createElement("strong");
      liveCopy.prepend(heading);
    }

    heading.textContent =
      `${passage.reference || refName(passage.verses)} · ${passage.translation || "KJV"}`;

    if (!liveCopy.querySelector("p")) {
      const paragraph = document.createElement("p");
      paragraph.textContent = passageText(passage.verses);
      liveCopy.appendChild(paragraph);
    }

    // Copy computed visual styling from Preview to the Live clone.
    const previewCanvas = document.getElementById("previewCanvas");
    const liveCanvas = document.getElementById("presentationCanvas");
    const previewContent = document.getElementById("previewContent");
    const liveContent = document.getElementById("audienceContent");

    const copyStyles = (from, to, properties) => {
      if (!from || !to) return;

      const computed = window.getComputedStyle(from);
      properties.forEach(property => {
        to.style.setProperty(
          property,
          computed.getPropertyValue(property)
        );
      });
    };

    const canvasProperties = [
      "background", "background-color", "background-image",
      "border", "border-radius", "outline", "outline-offset",
      "box-shadow", "box-sizing", "padding"
    ];

    const contentProperties = [
      "display", "flex-direction", "justify-content",
      "align-items", "gap", "padding", "box-sizing"
    ];

    copyStyles(previewCanvas, liveCanvas, canvasProperties);
    copyStyles(previewContent, liveContent, contentProperties);

    // Match typography and layout of the cloned Scripture and its children.
    const copyTreeStyles = (sourceNode, targetNode) => {
      if (!sourceNode || !targetNode) return;

      const properties = [
        "display", "flex-direction", "justify-content",
        "align-items", "gap", "width", "max-width",
        "max-height", "margin", "padding", "color",
        "font-family", "font-size", "font-weight",
        "line-height", "letter-spacing", "text-align",
        "text-transform", "white-space", "overflow",
        "overflow-wrap", "box-sizing"
      ];

      copyStyles(sourceNode, targetNode, properties);

      const sourceChildren = sourceNode.children;
      const targetChildren = targetNode.children;

      for (let i = 0; i < Math.min(sourceChildren.length, targetChildren.length); i++) {
        copyTreeStyles(sourceChildren[i], targetChildren[i]);
      }
    };

    copyTreeStyles(source, liveCopy);

    target.replaceWith(liveCopy);

    const brand = document.getElementById("audienceBrand");
    if (brand) brand.hidden = true;

    say("displayStatus", "Presentation is live");
  }

  async function present(passage) {
    localStorage.removeItem("autobible-display-cleared");
    if (!passage?.verses?.length) {
      status("Select a valid passage first.");
      return;
    }

    const reference = passage.reference || refName(passage.verses);
    const translation = passage.translation || "KJV";

    // A Scripture presentation replaces media on both screens; no manual clear is required.
    document.dispatchEvent(new CustomEvent("autobible:clear-program-media"));
    renderVerseList("programVerseList", passage);

    // Show the approved passage immediately, before waiting for the server.
    applyPresentationPreferences("both");
    mirrorPreviewToLive(passage);
    fitAllPresentationText();
    status("Passage presented.");

    // Save the presentation in the background.
    try {
      const data = await API.presentReference(
        reference,
        translation,
        passage.verses
      );

      const audience = data?.audience;

      if (!audience?.verses?.length) {
        throw new Error("The server did not confirm the presentation.");
      }

      say("displayStatus", "Presentation is live");
    } catch (err) {
      console.error("[AutoBible] Live presentation sync failed:", err);
      status("Displayed locally, but server synchronisation failed.");
    }
  }

  async function refreshPresentation() {
    // A deliberate clear remains active until a new presentation is approved.
    if (localStorage.getItem("autobible-display-cleared") === "1") {
      return;
    }

    try {
      const response = await API.presentation();
      const data = response?.state || response?.presentation || response;
      const audience = data?.audience || data?.display ||
        (Array.isArray(data?.verses) ? data : null);

      if (!audience?.verses?.length) {
        renderVerseList("programVerseList", null);
        say("audienceReference", "");
        say("audienceScripture", "");
        say("audienceTranslation", "");
        const brand = $("audienceBrand");
        if (brand) brand.hidden = true;
        say("displayStatus", "Background only");
        applyPresentationPreferences("both");
        fitAllPresentationText();
        return;
      }

      const restoredPassage = {
        verses: audience.verses,
        translation: audience.translation || "KJV",
        reference: refName(audience.verses)
      };

      renderVerseList("programVerseList", restoredPassage);
      mirrorPreviewToLive(restoredPassage);
      applyPresentationPreferences("both");
      fitAllPresentationText();
    } catch (err) {
      console.error("[AutoBible] Presentation refresh failed:", err);
    }
  }

  async function clearDisplay() {
    // Keep the audience blank across automatic refreshes and reloads.
    localStorage.setItem("autobible-display-cleared", "1");

    // Clear the audience foreground without deleting its permanent DOM nodes.
    renderVerseList("programVerseList", null);
    const scripture = $("audienceScripture");
    const reference = $("audienceReference");
    const translation = $("audienceTranslation");
    const brand = $("audienceBrand");

    // Remove all foreground placeholders and branding.
    // Preserve the presentation canvas and its background.
    if (scripture) scripture.textContent = "";
    if (reference) reference.textContent = "";
    if (translation) translation.textContent = "";
    if (brand) brand.hidden = true;

    // Clear image/video Program content while preserving the canvas background.
    document.dispatchEvent(
      new CustomEvent("autobible:clear-program-media")
    );

    if ($("displayStatus")) {
      $("displayStatus").textContent = "Background only";
    }

    status("Display cleared. Background preserved.");

    // Synchronize with the server without delaying the visible clear action.
    Promise.resolve()
      .then(() => API.clearDisplay())
      .catch(err => {
        console.error("[AutoBible] Server clear synchronisation failed:", err);
      });
  }

  function setMode(mode) {
    state.mode = mode;

    $("aiPanel").hidden = mode !== "ai";

    document.querySelectorAll(".mode-button").forEach(button => {
      const active = button.dataset.mode === mode;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });

    $("presentManualButton").hidden = mode !== "manual";
    $("presentAIButton").hidden = mode !== "ai";
    if ($("manualPreviewList")) $("manualPreviewList").hidden = mode !== "manual";
    if ($("programVerseList")) $("programVerseList").hidden = mode !== "manual";

    if (mode === "manual") {
      // Rehydrate both list panels whenever Manual mode is opened.
      renderVerseList("manualPreviewList", state.preview);
      refreshPresentation().catch(err => {
        console.warn("[AutoBible] Manual Program List refresh failed:", err);
      });
    }
  }

  function showSection(section) {
    state.section = section;
    const appLayout = document.querySelector(".app-layout");
    if (appLayout) {
      appLayout.classList.toggle("sidebar-hidden", section !== "studio");
    }


    ["studio", "shelf", "flow", "settings", "explore"].forEach(name => {
      const element = $(name + "Section");
      if (element) element.hidden = name !== section;
    });

    document.querySelectorAll(".nav-item[data-section]")
      .forEach(button => {
        button.classList.toggle(
          "active",
          button.dataset.section === section
        );
      });

    if (section === "shelf") renderShelf();
    if (section === "flow") renderFlow();
  }

  /* Shelf and Flow */

  function saveShelf() {
    localStorage.setItem("autobible-shelf", JSON.stringify(state.shelf));
  }

  function saveFlow() {
    localStorage.setItem("autobible-flow", JSON.stringify(state.flow));
  }

  function activePassage() {
    return state.mode === "ai" ? (state.aiPreview || state.preview) : state.preview;
  }

  function saveCurrent() {
    const passage = activePassage();

    if (!passage?.verses?.length) {
      status("Load a passage into Preview before saving.");
      return;
    }

    const title = prompt(
      "Give this saved passage a name (or leave blank):",
      passage.reference || refName(passage.verses)
    );

    if (title === null) return;

    state.shelf.unshift({
      id: makeId(),
      title: title.trim() || refName(passage.verses),
      reference: passage.reference || refName(passage.verses),
      translation: passage.translation,
      verses: passage.verses
    });

    saveShelf();
    renderShelf();
    status("Passage saved to Scripture Shelf.");
  }

  function renderShelf() {
    const container = $("shelfList");
    if (!container) return;

    container.replaceChildren();

    if (!state.shelf.length) {
      container.textContent = "Your Scripture Shelf is empty.";
      return;
    }

    state.shelf.forEach(passage => {
      const row = document.createElement("div");
      row.className = "saved-item";

      const info = document.createElement("div");
      const title = document.createElement("strong");
      const detail = document.createElement("small");

      title.textContent = passage.title;
      detail.textContent =
        `${passage.reference} · ${passage.translation}`;

      info.append(title, detail);

      const actions = document.createElement("div");
      const open = document.createElement("button");
      const rename = document.createElement("button");
      const remove = document.createElement("button");

      open.textContent = "Open";
      open.onclick = () => {
        state.preview = passage;
        const match = state.books.find(book => passage.reference.startsWith(book + " "));
        if (match) {
          state.selectedBook = match;
          $("bookInput").value = match;
          const refMatch = passage.reference.slice(match.length).match(/(\d+)(?::(\d+))?/);
          if (refMatch) { $("chapterInput").value = refMatch[1]; $("verseInput").value = refMatch[2] || "1"; }
          const selector = $("manualTranslation");
          if ([...selector.options].some(option => option.value === passage.translation)) selector.value = passage.translation;
        }
        showSection("studio");
        setMode("manual");
        renderPreview($("manualPreview"), passage);
        say("previewDisplayStatus", passage.reference);
      };

      rename.textContent = "Rename";
      rename.onclick = () => {
        const title = prompt("Rename saved passage:", passage.title);
        if (title === null || !title.trim()) return;
        passage.title = title.trim();
        saveShelf();
        renderShelf();
      };

      remove.textContent = "Delete";
      remove.onclick = () => {
        if (!confirm("Delete this saved passage?")) return;

        state.shelf = state.shelf.filter(item =>
          item.id !== passage.id
        );

        saveShelf();
        renderShelf();
      };

      actions.append(open, rename, remove);
      row.append(info, actions);
      container.append(row);
    });
  }

  function addFlow(passage = activePassage()) {
    if (!passage?.verses?.length) {
      status("Load a passage into Preview first.");
      return;
    }

    state.flow.push({
      id: makeId(),
      reference: passage.reference || refName(passage.verses),
      translation: passage.translation,
      verses: passage.verses
    });

    saveFlow();
    renderFlow();
    status("Passage added to Scripture Flow.");
  }

  function renderFlow() {
    const container = $("flowList");
    if (!container) return;

    container.replaceChildren();

    if (!state.flow.length) {
      container.textContent = "Your presentation sequence is empty.";
      return;
    }

    state.flow.forEach((passage, index) => {
      const row = document.createElement("div");
      row.className = "flow-item";

      const info = document.createElement("div");
      const title = document.createElement("strong");
      const detail = document.createElement("small");

      title.textContent = `${index + 1}. ${passage.reference}`;
      detail.textContent = passage.translation;

      info.append(title, detail);

      const actions = document.createElement("div");
      const presentButton = document.createElement("button");
      const upButton = document.createElement("button");
      const downButton = document.createElement("button");
      const removeButton = document.createElement("button");

      presentButton.textContent = "Present";
      presentButton.onclick = () => present(passage);

      upButton.textContent = "↑";
      upButton.title = "Move up";
      upButton.disabled = index === 0;
      upButton.onclick = () => {
        [state.flow[index - 1], state.flow[index]] = [state.flow[index], state.flow[index - 1]];
        saveFlow(); renderFlow();
      };
      downButton.textContent = "↓";
      downButton.title = "Move down";
      downButton.disabled = index === state.flow.length - 1;
      downButton.onclick = () => {
        [state.flow[index + 1], state.flow[index]] = [state.flow[index], state.flow[index + 1]];
        saveFlow(); renderFlow();
      };

      removeButton.textContent = "Delete";
      removeButton.onclick = () => {
        state.flow = state.flow.filter(item =>
          item.id !== passage.id
        );
        saveFlow();
        renderFlow();
      };

      actions.append(upButton, downButton, presentButton, removeButton);
      row.append(info, actions);
      container.append(row);
    });
  }

  /* Explore */


  async function explore() {
    const topic = $("topicInput")?.value.trim();
    const translation = $("manualTranslation")?.value || "KJV";
    const container = $("exploreResults");

    if (!topic) {
      status("Enter a reference, topic, phrase or Bible question.");
      return;
    }

    container.replaceChildren();

    const loading = document.createElement("p");
    loading.textContent = "Searching the Bible...";
    container.append(loading);

    const bookNames = [
      "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
      "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel",
      "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles",
      "Ezra", "Nehemiah", "Esther", "Job", "Psalms",
      "Proverbs", "Ecclesiastes", "Song of Solomon", "Isaiah",
      "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea",
      "Joel", "Amos", "Obadiah", "Jonah", "Micah", "Nahum",
      "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
      "Matthew", "Mark", "Luke", "John", "Acts", "Romans",
      "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians",
      "Philippians", "Colossians", "1 Thessalonians",
      "2 Thessalonians", "1 Timothy", "2 Timothy", "Titus",
      "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
      "1 John", "2 John", "3 John", "Jude", "Revelation"
    ];

    function getReference(item) {
      if (typeof item.reference === "string") return item.reference;
      if (typeof item.ref === "string") return item.ref;

      const raw = item.raw_reference || {};

      if (typeof raw === "string") return raw;

      const book =
        item.book_name ||
        item.book ||
        raw.book_name ||
        raw.book ||
        bookNames[Number(item.book_number || raw.book_number) - 1];

      const chapter = item.chapter || raw.chapter;
      const verse = item.verse || raw.verse;

      if (!book || !chapter) return "";

      return book + " " + chapter +
        (Number(verse) > 0 ? ":" + verse : "");
    }

    function createButton(label, handler) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.addEventListener("click", handler);
      return button;
    }

    async function openInStudio(reference) {
      if (!reference) return;

      try {
        const result = await API.preview(reference, translation);
        const verses = versesFrom(result);

        if (result.success === false || !verses.length) {
          status("Could not load this passage.");
          return;
        }

        state.preview = {
          verses,
          translation,
          reference
        };

        showSection("studio");
        setMode("manual");
        renderPreview($("manualPreview"), state.preview);
      } catch (error) {
        status("Could not open passage: " + error.message);
      }
    }

    try {
      const data = await API.suggestContext(topic, translation, 10);

      container.replaceChildren();

      const results = Array.isArray(data.results)
        ? data.results
        : Array.isArray(data.suggestions)
          ? data.suggestions
          : Array.isArray(data.passages)
            ? data.passages
            : [];

      const heading = document.createElement("div");
      heading.className = "explore-search-summary";

      const title = document.createElement("strong");
      title.textContent = results.length
        ? results.length + " scripture results"
        : "No matching scriptures found";

      const description = document.createElement("p");
      description.textContent = data.summary ||
        "Results retrieved from your installed Bible content.";

      heading.append(title, description);
      container.append(heading);

      if (!results.length) {
        const empty = document.createElement("p");
        empty.textContent =
          "Try a Bible reference, different keywords or a more specific question.";
        container.append(empty);
        return;
      }

      results.forEach(item => {
        const reference = getReference(item);
        const card = document.createElement("article");
        card.className = "explore-result-card";

        const ref = document.createElement("h3");
        ref.textContent = reference || "Scripture passage";

        const version = document.createElement("small");
        version.textContent =
          item.display_translation || translation;

        const passage = document.createElement("p");
        passage.className = "explore-result-text";
        passage.textContent =
          item.display_text ||
          item.text ||
          item.verse_text ||
          "Passage text is unavailable in the selected translation.";

        const actions = document.createElement("div");
        actions.className = "explore-result-actions";

        if (reference) {
          actions.append(
            createButton("Open in Studio", () => openInStudio(reference))
          );
        }

        card.append(ref, version, passage, actions);
        container.append(card);
      });

    } catch (err) {
      container.replaceChildren();

      const error = document.createElement("p");
      error.textContent = "Explore search failed: " + err.message;
      container.append(error);
    }
  }

  /* Backend settings */

  async function loadSettings() {
    try {
      const data = await API.settings();

      if (typeof data.verse_recognition === "boolean") {
        state.preferences.verse_recognition = data.verse_recognition;
      }
      if (typeof data.event_recognition === "boolean") {
        state.preferences.event_recognition = data.event_recognition;
      }
      if (typeof data.automatic_projection === "boolean") {
        state.preferences.automatic_projection = data.automatic_projection;
      }

      restorePreferenceControls();
      saveLocalPreferences();
    } catch (err) {
      console.warn("Using local preferences:", err.message);
      restorePreferenceControls();
    }
  }

  async function saveBackendSettings() {
    try {
      await API.saveSettings({
        verse_recognition:
          state.preferences.verse_recognition,
        event_recognition:
          state.preferences.event_recognition,
        automatic_projection:
          state.preferences.automatic_projection
      });

      status("Settings saved.");
    } catch (err) {
      error(err);
    }
  }

  async function loadBrowserAudioDevices() {
    const selector = $("browserAudioSource");
    if (!selector || !navigator.mediaDevices?.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      state.browserAudioDevices = devices.filter(device => device.kind === "audioinput");
      const previous = selector.value;
      selector.replaceChildren(new Option("System default", "default"));
      state.browserAudioDevices.forEach((device, index) => {
        selector.add(new Option(device.label || `Microphone ${index + 1}`, device.deviceId));
      });
      if ([...selector.options].some(option => option.value === previous)) selector.value = previous;
      if (!state.browserAudioDevices.length) say("audioTestStatus", "No browser microphone inputs are currently exposed. Check app permissions or connect a microphone.");
    } catch (err) {
      say("audioTestStatus", `Microphone discovery unavailable: ${err.message}`);
    }
  }

  async function testBrowserMicrophone() {
    if (!navigator.mediaDevices?.getUserMedia) {
      say("audioTestStatus", "Microphone testing requires a supported browser and a secure context (HTTPS or localhost).");
      return;
    }
    try {
      if (state.audioTestTimer) clearTimeout(state.audioTestTimer);
      if (state.audioMeterFrame) cancelAnimationFrame(state.audioMeterFrame);
      if (state.audioTestStream) state.audioTestStream.getTracks().forEach(track => track.stop());
      if (state.audioContext) { await state.audioContext.close().catch(() => {}); state.audioContext = null; }
      const selected = $("browserAudioSource")?.value || "default";
      const audio = selected === "default" ? true : { deviceId: { exact: selected } };
      state.audioTestStream = await navigator.mediaDevices.getUserMedia({ audio, video: false });
      const track = state.audioTestStream.getAudioTracks()[0];
      say("audioTestStatus", `Listening to ${track?.label || "selected microphone"} for 4 seconds…`);
      await loadBrowserAudioDevices();
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      let signalDetected = false;
      const meterAvailable = Boolean(AudioContextClass);
      if (AudioContextClass) {
        state.audioContext = new AudioContextClass();
        const sourceNode = state.audioContext.createMediaStreamSource(state.audioTestStream);
        const analyser = state.audioContext.createAnalyser();
        analyser.fftSize = 512;
        sourceNode.connect(analyser);
        const samples = new Uint8Array(analyser.fftSize);
        const sampleLevel = () => {
          if (!state.audioTestStream) return;
          analyser.getByteTimeDomainData(samples);
          let sum = 0;
          for (const sample of samples) { const value = (sample - 128) / 128; sum += value * value; }
          const rms = Math.sqrt(sum / samples.length);
          const level = Math.min(100, Math.round(rms * 360));
          if (level > 3) signalDetected = true;
          if ($("audioLevelFill")) $("audioLevelFill").style.width = `${level}%`;
          state.audioMeterFrame = requestAnimationFrame(sampleLevel);
        };
        sampleLevel();
      }
      state.audioTestTimer = setTimeout(async () => {
        if (state.audioTestStream) {
          state.audioTestStream.getTracks().forEach(item => item.stop());
          state.audioTestStream = null;
          state.audioTestTimer = null;
          if (state.audioMeterFrame) cancelAnimationFrame(state.audioMeterFrame);
          state.audioMeterFrame = null;
          if (state.audioContext) { await state.audioContext.close().catch(() => {}); state.audioContext = null; }
          if ($("audioLevelFill")) $("audioLevelFill").style.width = "0%";
          say("audioTestStatus", !meterAvailable
            ? "Microphone permission granted. This browser does not expose an audio-level meter."
            : signalDetected
              ? "Microphone test passed — audio signal detected."
              : "Microphone connected, but no clear audio signal was detected. Check the microphone and try again.");
        }
      }, 4500);
    } catch (err) {
      say("audioTestStatus", `Microphone test failed: ${err.message}. Check browser microphone permission.`);
    }
  }

  /* Audio device management */

  function audioOptionLabel(device) {
    return device.name || device.label || device.id || device.source || device.device_id || "Audio input";
  }

  function renderAudioOptions() {
    const selectors = [
      $("audioSource"),
      $("preferredAudioSource")
    ].filter(Boolean);

    selectors.forEach(selector => {
      const current = selector.value;
      selector.replaceChildren();

      selector.add(new Option("System default", "default"));

      state.audioDevices.forEach(device => {
        selector.add(new Option(
          audioOptionLabel(device),
          device.id || device.source || device.device_id || "default"
        ));
      });

      const preferred = state.preferences.remember_audio_device
        ? state.preferences.preferred_audio_source
        : "default";

      const exists = [...selector.options]
        .some(option => option.value === (current || preferred));

      selector.value = exists
        ? (current || preferred)
        : "default";
    });

    syncAudioSelection(
      state.preferences.remember_audio_device
        ? state.preferences.preferred_audio_source
        : "default"
    );
  }

  function syncAudioSelection(value) {
    ["audioSource", "preferredAudioSource"].forEach(id => {
      const selector = $(id);
      if (!selector) return;

      const exists = [...selector.options]
        .some(option => option.value === value);

      selector.value = exists ? value : "default";
    });
  }

  async function loadAudio() {
    try {
      const data = await API.audioDevices();
      let runtime = null;
      try { runtime = await API.audioStatus(); } catch { /* Device discovery remains usable without status. */ }

      state.audioDevices = Array.isArray(data.devices)
        ? data.devices
        : [];

      renderAudioOptions();

      const available = data.available &&
        state.audioDevices.length > 0;

      const start = $("startListeningButton");
      if (start) start.disabled = !available;

      if (available) {
        const running = runtime?.running === true || runtime?.active === true || runtime?.listening === true;
        state.audioRunning = running;
        if (running) startAiAudioMeter();
        else stopAiAudioMeter();
        setAiStatus(running ? "AI Active · Listening" : "AI inactive", running);
        if ($("startListeningButton")) {
          $("startListeningButton").disabled = running;
          $("startListeningButton").textContent = running ? "✳ AI Active" : "✳ Activate AI";
        }
        if ($("stopListeningButton")) $("stopListeningButton").disabled = !running;
        say("audioDeviceStatus",
          `${state.audioDevices.length} audio input(s) available.`);
        say("settingsAudioStatus", "Available");
      } else {
        setAiStatus("Audio input unavailable");
        say("audioDeviceStatus",
          data.message || "No audio inputs available.");
        say("settingsAudioStatus", "Unavailable");
      }

      say("databaseStatus", "Backend connected");
    } catch (err) {
      setAiStatus("Audio system unavailable");
      say("audioDeviceStatus", err.message);
      say("settingsAudioStatus", "Unavailable");
      error(err);
    }
  }

  async function refreshAudio() {
    if (state.audioRunning) return;
    await loadAudio();
  }

  async function refreshAiAudioMeter() {
    if (!state.audioRunning) return;
    try {
      const data = await API.get("/api/audio/meter");
      const level = Math.max(0, Math.min(100, Number(data.signal_level) || 0));
      if ($("aiAudioMeterFill")) $("aiAudioMeterFill").style.width = `${level}%`;
      if ($("aiAudioMeterValue")) $("aiAudioMeterValue").textContent = `${level}%`;
      $("aiAudioMeter")?.classList.toggle("is-speaking", level > 5);
    } catch (_) {}
  }

  function startAiAudioMeter() {
    if (state.aiMeterTimer) clearInterval(state.aiMeterTimer);
    refreshAiAudioMeter();
    state.aiMeterTimer = setInterval(refreshAiAudioMeter, 350);
  }

  function stopAiAudioMeter() {
    if (state.aiMeterTimer) clearInterval(state.aiMeterTimer);
    state.aiMeterTimer = null;
    if ($("aiAudioMeterFill")) $("aiAudioMeterFill").style.width = "0%";
    if ($("aiAudioMeterValue")) $("aiAudioMeterValue").textContent = "0%";
    $("aiAudioMeter")?.classList.remove("is-speaking");
  }

  async function startAudio() {
    const source = $("audioSource")?.value;

    if (!source) {
      status("Choose an audio input first.");
      setAiStatus("Choose an audio input");
      return;
    }

    try {
      await API.startAudio(source);

      state.audioRunning = true;

      if (state.preferences.remember_audio_device) {
        setPreference("preferred_audio_source", source);
      }

      $("startListeningButton").disabled = true;
      $("stopListeningButton").disabled = false;

      setAiStatus("AI Active · Listening", true);
      $("startListeningButton").textContent = "✳ AI Active";

      say("settingsAudioStatus", "Listening");
      startAiAudioMeter();
    } catch (err) {
      setAiStatus(err.message || "Could not activate AI");
      error(err);
    }
  }

  async function stopAudio() {
    try {
      await API.stopAudio();

      state.audioRunning = false;

      $("startListeningButton").disabled =
        !state.audioDevices.length;

      $("stopListeningButton").disabled = true;
      $("startListeningButton").textContent = "✳ Activate AI";

      setAiStatus("AI inactive");
      say("settingsAudioStatus", "Available");
      stopAiAudioMeter();
    } catch (err) {
      error(err);
    }
  }

  function setAiStatus(label, active = false) {
    const element = $("aiStatus");
    if (!element) return;

    element.classList.toggle("is-active", active);
    element.setAttribute("aria-live", "polite");

    const dot = document.createElement("span");
    dot.className = "runtime-dot";

    const text = document.createElement("span");
    text.textContent = label;

    element.replaceChildren(dot, text);
  }

  /* Recognition */

  function detectedReference(item) {
    if (!item) return "";
    const raw = item.raw_reference && typeof item.raw_reference === "object"
      ? item.raw_reference : {};
    if (typeof item.reference === "string" && item.reference.trim()) return item.reference.trim();
    if (typeof item.ref === "string" && item.ref.trim()) return item.ref.trim();

    const bookNumber = Number(item.book_number || raw.book_number || 0);
    const book = item.book_name || item.book || raw.book_name ||
      raw.book || (bookNumber > 0 ? state.books[bookNumber - 1] : "");
    const chapter = item.chapter || raw.chapter;
    const verse = item.verse ?? item.verse_number ?? raw.verse;
    const endVerse = item.end_verse ?? item.verse_end ?? raw.end_verse;
    if (!book || !chapter) return "";
    return `${book} ${chapter}${verse ? `:${verse}${endVerse && endVerse !== verse ? `-${endVerse}` : ""}` : ""}`;
  }

  async function transcript(text) {
    if (!text?.trim()) return;
    say("transcript", text);
    if (!state.preferences.verse_recognition) return;

    try {
      const data = await API.detect(text, $("manualTranslation")?.value);
      const container = $("aiSuggestions");
      if (!container) return;
      container.replaceChildren();

      const suggestions = Array.isArray(data.suggestions)
        ? data.suggestions
        : Array.isArray(data.candidates)
          ? data.candidates
          : Array.isArray(data.results)
            ? data.results
            : [];
      const primary = data.primary_candidate;
      if (primary && !suggestions.some(item =>
        detectedReference(item) && detectedReference(item) === detectedReference(primary)
      )) suggestions.unshift(primary);

      const usable = suggestions
        .map(item => ({ item, reference: detectedReference(item) }))
        .filter(entry => entry.reference)
        .slice(0, 6);

      say("recognitionCount", `${usable.length} detected references`);

      if (!usable.length) {
        container.textContent = "No clear Bible reference detected. Mention a Scripture reference or a Bible passage explicitly to search.";
        return;
      }

      usable.forEach(({item, reference}) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "ai-suggestion";
        button.textContent = reference;
        button.title = `Load ${reference} into Preview`;
        button.addEventListener("click", async () => {
          const translation = item.translation || $("manualTranslation")?.value || "KJV";
          try {
            const result = await API.preview(reference, translation);
            const verses = versesFrom(result);
            if (result.success === false || !verses.length) {
              status(`Could not load ${reference} into Preview.`);
              return;
            }
            state.aiPreview = { verses, translation, reference };
            renderPreview($("aiPreview"), state.aiPreview);
            status(`${reference} loaded into AI Preview.`);
            if (state.preferences.automatic_projection) {
              await present(state.aiPreview);
            }
          } catch (error) {
            status(`Could not load ${reference}: ${error.message}`);
          }
        });
        container.append(button);
      });

      if (state.preferences.automatic_projection && usable.length) {
        const first = usable[0];
        const reference = first.reference;
        if (reference && reference !== state.lastAutoProjectedReference) {
          const translation = first.item.translation || $("manualTranslation")?.value || "KJV";
          const result = await API.preview(reference, translation);
          const verses = versesFrom(result);
          if (result.success !== false && verses.length) {
            state.aiPreview = { verses, translation, reference };
            state.lastAutoProjectedReference = reference;
            renderPreview($("aiPreview"), state.aiPreview);
            if (data.projection?.audience_updated) {
              document.dispatchEvent(new CustomEvent("autobible:clear-program-media"));
              renderVerseList("programVerseList", state.aiPreview);
              mirrorPreviewToLive(state.aiPreview);
              applyPresentationPreferences("both");
              fitAllPresentationText();
            } else {
              status(`${reference} detected. Review it in Preview before presenting.`);
            }
          }
        }
      }
    } catch (err) {
      say("aiSuggestions", err.message);
    }
  }

  async function poll() {
    try {
      const data = await API.events(state.latestEventId);

      state.latestEventId = Math.max(
        state.latestEventId,
        data.latest_event_id || 0
      );

      for (const event of data.events || []) {
        const payload = event.data || {};
        const type = event.type || "";

        if (type.includes("transcript") || type.includes("speech")) {
          await transcript(payload.text || payload.transcript);
        }
      }
    } catch (err) {
      console.debug("Event polling", err.message);
    }
  }

  /* Resizable Bible panel */

  function setupResizer() {
    const panel = $("biblePanel");
    const bar = $("panelResizer");

    if (!panel || !bar) return;

    const root = document.documentElement;
    const key = "autobible-bible-panel-width";
    const min = 250;
    const max = 410;

    const saved = parseInt(localStorage.getItem(key), 10);

    if (Number.isFinite(saved)) {
      root.style.setProperty(
        "--panel-width",
        `${Math.max(min, Math.min(max, saved))}px`
      );
    }

    let startX = 0;
    let startWidth = 0;
    let dragging = false;

    const move = event => {
      if (!dragging) return;

      const width = Math.max(
        min,
        Math.min(max, startWidth + event.clientX - startX)
      );

      root.style.setProperty("--panel-width", width + "px");
    };

    const end = () => {
      if (!dragging) return;

      dragging = false;
      bar.classList.remove("dragging");

      localStorage.setItem(
        key,
        parseInt(getComputedStyle(panel).width, 10)
      );

      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
    };

    bar.addEventListener("pointerdown", event => {
      if (innerWidth <= 760) return;

      dragging = true;
      startX = event.clientX;
      startWidth = panel.getBoundingClientRect().width;

      bar.classList.add("dragging");
      bar.setPointerCapture?.(event.pointerId);

      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", end);
    });

    bar.addEventListener("keydown", event => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;

      event.preventDefault();

      const width = Math.max(
        min,
        Math.min(
          max,
          panel.getBoundingClientRect().width +
            (event.key === "ArrowRight" ? 12 : -12)
        )
      );

      root.style.setProperty("--panel-width", width + "px");
      localStorage.setItem(key, width);
    });
  }

  /* Event bindings */

  function bind() {
    document.querySelectorAll(".mode-button").forEach(button => {
      button.onclick = () => setMode(button.dataset.mode);
    });

    document.querySelectorAll(".nav-item[data-section]")
      .forEach(button => {
        button.onclick = () => showSection(button.dataset.section);
      });

    // Bible navigation listeners are managed exclusively by setupBibleDropdowns().
    $("manualTranslation").onchange = async () => {
      await loadBooks($("manualTranslation").value, true);
    };

    $("presentManualButton").onclick = () => present(activePassage());
    $("presentAIButton").onclick = () => present(activePassage());
    $("savePassageButton").onclick = saveCurrent;
    $("addToFlowButton").onclick = () => addFlow();
    $("clearDisplayButton").onclick = clearDisplay;
    $("clearFlowButton")?.addEventListener("click", () => {
      if (!state.flow.length || !confirm("Clear the entire Scripture Flow sequence?")) return;
      state.flow = []; saveFlow(); renderFlow(); status("Scripture Flow cleared.");
    });
      $("exploreButton").onclick = () => showSection("explore");
    $("exploreSearchButton").onclick = explore;

    $("topicInput").onkeydown = event => {
      if (event.key === "Enter") explore();
    };

    $("startListeningButton").onclick = startAudio;
    $("stopListeningButton").onclick = stopAudio;
    $("refreshAudioButton")?.addEventListener("click", async () => { await loadAudio(); await loadBrowserAudioDevices(); });
    $("testAudioButton")?.addEventListener("click", testBrowserMicrophone);

    bindPreferenceControls();
    bindPresentationCustomization();

    $("preferredAudioSource").addEventListener("change", event => {
      syncAudioSelection(event.target.value);
      setPreference("preferred_audio_source", event.target.value);
    });

    $("audioSource").addEventListener("change", event => {
      syncAudioSelection(event.target.value);

      if (state.preferences.remember_audio_device) {
        setPreference("preferred_audio_source", event.target.value);
      }
    });

    if ($("previousChapterButton")) {
      $("previousChapterButton").onclick = () => stepChapter(-1);
    }

    if ($("nextChapterButton")) {
      $("nextChapterButton").onclick = () => stepChapter(1);
    }

    document.addEventListener("keydown", event => {
      const typing = event.target.matches(
        "input,textarea,select,[contenteditable=true]"
      );

      if ((event.ctrlKey || event.metaKey) &&
          event.key.toLowerCase() === "s" && !typing) {
        event.preventDefault();
        addFlow();
      }

      if (event.key === "Escape") {
        $("explorePanel").hidden = true;
        $("bookSuggestions").classList.remove("open");
      }
    });


    // AutoBible keyboard controls: navigation and presentation.
    document.addEventListener("keydown", event => {
      const target = event.target;
      const book = $("bookInput");
      const chapter = $("chapterInput");
      const verse = $("verseInput");
      const navFields = [book, chapter, verse].filter(Boolean);
      const navIndex = navFields.indexOf(target);

      const scriptureList =
        $("scriptureList") ||
        document.querySelector(".scripture-list");

      const inScriptureList =
        !!scriptureList &&
        (target === scriptureList || scriptureList.contains(target));

      const typing = target.matches(
        "input,textarea,select,[contenteditable=true]"
      );

      // Left/right moves between navigation fields.
      if (navIndex !== -1 &&
          (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
        event.preventDefault();
        const next = navIndex + (event.key === "ArrowRight" ? 1 : -1);
        navFields[next]?.focus();
        return;
      }

      // Up/down moves between Bible verses in the Scripture list.
      if (inScriptureList &&
          (event.key === "ArrowUp" || event.key === "ArrowDown")) {
        event.preventDefault();

        const rows = Array.from(scriptureList.children).filter(
          row => row.nodeType === 1
        );
        if (!rows.length) return;

        let current = target.closest(".scripture-row");
        if (!current || !scriptureList.contains(current)) {
          current = target.closest("#scriptureList > *");
        }

        let index = rows.indexOf(current);
        if (index < 0) index = 0;

        index += event.key === "ArrowDown" ? 1 : -1;
        index = Math.max(0, Math.min(rows.length - 1, index));

        rows[index].focus?.();
        rows[index].click();
        return;
      }

      // Left/right changes chapter while Scripture list is active.
      if (inScriptureList &&
          (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
        event.preventDefault();
        stepChapter(event.key === "ArrowRight" ? 1 : -1);
        return;
      }

      // Enter approves the passage already displayed in Preview.
      // It does not perform a new Bible search or load a passage.
      if (event.key === "Enter" && inScriptureList) {
        event.preventDefault();
        present(state.preview);
        return;
      }

      // Enter on the main workspace also approves the current preview.
      if (event.key === "Enter" &&
          !typing &&
          !target.closest("button,a,[role=button]")) {
        event.preventDefault();
        present(state.preview);
      }
    });

    setupResizer();
  }

  async function stepChapter(delta) {
    const chapter = $("chapterInput");
    const current = parseInt(chapter.value, 10);

    if (!Number.isFinite(current) || current + delta < 1) return;

    chapter.value = current + delta;
    $("verseInput").value = "1";
    updatePreview();
  }

  /* Startup */


  async function init() {
    // The dedicated projector window only mirrors Program output. Do not
    // initialize Bible navigation, audio, settings or background services there.
    if (new URLSearchParams(location.search).has("autobibleProjector")) return;
    setupBibleDropdowns();
    bind();
    restorePreferenceControls();
    setMode("ai");
    showSection("studio");

    $("bookInput").value = "Genesis";
    $("chapterInput").value = "1";
    $("verseInput").value = "1";
    state.selectedBook = "Genesis";
    setAiStatus("AI inactive");
    renderShelf();
    renderFlow();
    applyTheme(state.preferences.theme || "light");
    applyPresentationPreferences();

    window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", () => {
      if (state.preferences.theme === "system") applyTheme("system");
    });

    if (navigator.mediaDevices?.addEventListener) {
      navigator.mediaDevices.addEventListener("devicechange", () => {
        clearTimeout(state.audioRefreshTimer);
        state.audioRefreshTimer = setTimeout(async () => {
          await refreshAudio();
          await loadBrowserAudioDevices();
        }, 500);
      });
    }

    const healthTask = API.health().then(() => {
      status("Backend connected");
      say("databaseStatus", "Backend connected");
    }).catch((err) => {
      console.error("[AutoBible] Backend health check failed:", err);
      status("Backend offline — local features remain available");
      say("databaseStatus", "Backend unavailable");
    });

    const translationTask = loadTranslations().catch(err => {
      console.warn("[AutoBible] Translation list unavailable:", err);
    });

    // Fetch the complete KJV directly from the backend at startup.
    const fullBibleTask = preloadBibleIntoMemory("KJV").catch(err => {
      console.error("[AutoBible] Full Bible preload failed:", err);
      status("Bible navigation available; full Scripture preload failed.");
    });


    // Bible metadata and full Scripture loading run independently of backend health.
    const bibleTask = (async () => {
      const fields = [
        $("bookInput"), $("chapterInput"), $("verseInput")
      ].filter(Boolean);

      fields.forEach(field => {
        field.disabled = true;
        field.setAttribute("aria-busy", "true");
      });

      status("Loading Scripture and navigation…");
      say("databaseStatus", "Loading Scripture…");

      try {
        await loadBooks("KJV");
        const ready =
          Array.isArray(state.books) &&
          state.books.length > 0 &&
          Array.isArray(state.bibleStructure) &&
          state.bibleStructure.length > 0;

        if (!ready) {
          throw new Error("Bible navigation data is not ready.");
        }

        fields.forEach(field => {
          field.disabled = false;
          field.removeAttribute("aria-busy");
        });

        status("Scripture ready. You can now navigate.");
        say("databaseStatus", "Scripture ready");
        console.info("[AutoBible] Backend Bible navigation ready.");
        return true;
      } catch (error) {
        status("Scripture is still loading. Please wait.");
        say("databaseStatus", "Scripture unavailable");
        console.error("[AutoBible] Bible startup failed:", error);
        return false;
      }
    })();

    const resourceTasks = [
      loadSettings(),
      loadCustomBackground(),
      loadPhotoBackgrounds(),
      loadAudio(),
      loadBrowserAudioDevices(),
      refreshPresentation()
    ].map(task => Promise.resolve(task).catch(err => {
      console.warn("[AutoBible] Background resource failed:", err);
    }));

    const refreshTimer = setInterval(() => {
      if (!document.hidden) refreshPresentation().catch(() => {});
    }, 5000);
    const pollTimer = setInterval(() => {
      if (!document.hidden) poll().catch(() => {});
    }, 1500);
    window.__autobibleStartupTimers = [refreshTimer, pollTimer];

    // Navigation and Preview begin only after backend Bible readiness.
    // loadBooks() triggers the initial Preview after successful loading.

    Promise.allSettled([healthTask, translationTask, bibleTask, ...resourceTasks])
      .then(() => {
        applyPresentationPreferences();
        console.info("[AutoBible] Startup tasks settled.");
      });
  }

  window.addEventListener("beforeunload", () => {
    if (state.audioTestTimer) clearTimeout(state.audioTestTimer);
    if (state.audioTestStream) state.audioTestStream.getTracks().forEach(track => track.stop());
    if (state.audioMeterFrame) cancelAnimationFrame(state.audioMeterFrame);
    if (state.audioContext) state.audioContext.close().catch(() => {});
    if (state.aiMeterTimer) clearInterval(state.aiMeterTimer);
  });

  document.addEventListener("DOMContentLoaded", init);
})();


document.addEventListener("DOMContentLoaded", () => {
  if (typeof setupBibleDropdowns === "function") setupBibleDropdowns();
});
