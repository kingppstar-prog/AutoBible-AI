/* AutoBible AI — Backend API Foundation */
(() => {
  "use strict";

  const API = {
    base: "http://127.0.0.1:8000",

    /* =================================
       CONFIGURATION
    ================================= */

    configure(url) {
      if (!url) {
        throw new Error("A backend URL is required.");
      }

      this.base = String(url).trim().replace(/\/+$/, "");

      return this.base;
    },

    getBaseURL() {
      return this.base;
    },

    /* =================================
       CORE REQUEST HANDLER
    ================================= */

    async request(path, options = {}) {
      const method = options.method || "GET";

      const headers = {
        Accept: "application/json",
        ...(options.body !== undefined
          ? { "Content-Type": "application/json" }
          : {}),
        ...(options.headers || {})
      };

      const config = {
        method,
        headers
      };

      if (options.body !== undefined) {
        config.body = JSON.stringify(options.body);
      }

      let response;

      try {
        response = await fetch(
          this.base + path,
          config
        );
      } catch (error) {
        console.error("AutoBible API connection error:", error);

        throw new Error(
          "Cannot reach AutoBible AI backend. " +
          "Make sure the Termux server is running at " +
          this.base
        );
      }

      let result;
      const responseText = await response.text();

      try {
        result = responseText
          ? JSON.parse(responseText)
          : {};
      } catch {
        throw new Error(
          "The backend returned an invalid response."
        );
      }

      if (!response.ok) {
        throw new Error(
          result.detail ||
          result.message ||
          result.error ||
          `Backend error: HTTP ${response.status}`
        );
      }

      return result;
    },

    /* =================================
       BASIC HTTP METHODS
    ================================= */

    get(path) {
      const cacheable = /^\/api\/(books|bible\/structure|chapter)\?/.test(path);

      if (!cacheable) return this.request(path);

      this._bibleGetCache ||= new Map();
      this._bibleGetPending ||= new Map();

      const key = this.base + path;
      const ttl = 24 * 60 * 60 * 1000;
      const now = Date.now();

      const memory = this._bibleGetCache.get(key);
      if (memory && now - memory.time < ttl) {
        return Promise.resolve(memory.data);
      }

      try {
        const saved = localStorage.getItem("autobible-api:" + key);
        if (saved) {
          const entry = JSON.parse(saved);
          if (entry.time && now - entry.time < ttl) {
            this._bibleGetCache.set(key, entry);
            return Promise.resolve(entry.data);
          }
          localStorage.removeItem("autobible-api:" + key);
        }
      } catch (_) {}

      if (this._bibleGetPending.has(key)) {
        return this._bibleGetPending.get(key);
      }

      const task = this.request(path).then(data => {
        const entry = { time: Date.now(), data };
        this._bibleGetCache.set(key, entry);

        try {
          localStorage.setItem("autobible-api:" + key, JSON.stringify(entry));
        } catch (_) {}

        return data;
      }).finally(() => {
        this._bibleGetPending.delete(key);
      });

      this._bibleGetPending.set(key, task);
      return task;
    },

    post(path, data = {}) {
      return this.request(path, {
        method: "POST",
        body: data
      });
    },

    /* =================================
       BACKEND STATUS
    ================================= */

    health() {
      return this.get("/api/health");
    },

    status() {
      return this.get("/api/status");
    },

    /* =================================
       BIBLE TRANSLATIONS
    ================================= */

    translations() {
      return this.get("/api/translations");
    },

    books(translation = "KJV") {
      const params = new URLSearchParams({
        translation
      });

      return this.get(`/api/books?${params}`);
    },

    chapter(
      bookNumber,
      chapter,
      translation = "KJV"
    ) {
      const params = new URLSearchParams({
        book_number: String(bookNumber),
        chapter: String(chapter),
        translation
      });

      return this.get(`/api/chapter?${params}`);
    },

    exportBible(translation = "KJV") {
      const params = new URLSearchParams({
        translation
      });

      return this.get(`/api/bible/export?${params}`);
    },

    /* =================================
       VERSE SELECTION
    ================================= */

    selectVerses(start, end = null) {
      const first = Number(start);

      const last = end === null
        ? null
        : Number(end);

      if (!Number.isInteger(first) || first < 1) {
        return Promise.reject(
          new Error("Invalid starting verse.")
        );
      }

      if (
        last !== null &&
        (!Number.isInteger(last) || last < first)
      ) {
        return Promise.reject(
          new Error("Invalid ending verse.")
        );
      }

      return this.post("/api/chapter/select", {
        start_verse: first,
        end_verse: last
      });
    },

    navigate(direction) {
      if (!["next", "previous"].includes(direction)) {
        return Promise.reject(
          new Error("Invalid navigation direction.")
        );
      }

      return this.post("/api/chapter/navigate", {
        direction
      });
    },

    /* =================================
       SCRIPTURE REFERENCE
    ================================= */

    resolveReference(
      reference,
      translation = "KJV"
    ) {
      return this.post("/api/reference", {
        reference: String(reference).trim(),
        translation
      });
    },

    /* =================================
       PREVIEW
    ================================= */

    preview(
      reference,
      translation = "KJV"
    ) {
      return this.post("/api/preview", {
        reference: String(reference).trim(),
        translation
      });
    },

    clearPreview() {
      return this.post("/api/preview/clear", {});
    },

    /* =================================
       LIVE PRESENTATION
    ================================= */

    present() {
      return this.post("/api/display", {});
    },

    presentReference(
      reference,
      translation = "KJV",
      verses = []
    ) {
      return this.post("/api/present", {
        reference: String(reference).trim(),
        translation,
        verses
      });
    },

    clearAudience() {
      return this.post("/api/audience/clear", {});
    },

    presentation() {
      return this.get("/api/presentation");
    },

    /* =================================
       AI SCRIPTURE DETECTION
    ================================= */

    detect(
      text,
      translation = "KJV",
      limit = 5
    ) {
      return this.post("/api/detect", {
        text: String(text).trim(),
        translation,
        limit
      });
    },

    suggestContext(
      text,
      translation = "KJV",
      limit = 5
    ) {
      return this.post("/api/context/suggest", {
        text: String(text).trim(),
        translation,
        limit
      });
    },

    /* =================================
       AUDIO
    ================================= */

    audioDevices() {
      return this.get("/api/audio/devices");
    },

    audioStatus() {
      return this.get("/api/audio/status");
    },

    startAudio(source = "default") {
      return this.post("/api/audio/start", {
        source
      });
    },

    stopAudio() {
      return this.post("/api/audio/stop", {});
    },

    /* =================================
       EVENTS AND HISTORY
    ================================= */

    events(afterId = 0, limit = 100) {
      const params = new URLSearchParams({
        after_id: String(afterId),
        limit: String(limit)
      });

      return this.get(`/api/events?${params}`);
    },

    history() {
      return this.get("/api/history");
    },

    /* =================================
       APPLICATION SETTINGS
    ================================= */

    getSettings() {
      return this.get("/api/settings");
    },

    updateSettings(settings) {
      return this.post("/api/settings", settings);
    }
  };

  /* =================================
     GLOBAL API ACCESS
  ================================= */

  window.AutoBibleAPI = API;

  console.log(
    "AutoBible API initialized:",
    API.base
  );

})();