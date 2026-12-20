/* AutoBible AI — Backend API Foundation */
(() => {
  "use strict";

  const API = {
    base: "",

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
      const method = String(options.method || "GET").toUpperCase();
      const desktopMode = Boolean(
        window.location && window.location.protocol === "file:"
      );

      const headers = {
        Accept: "application/json",
        ...(options.body !== undefined
          ? { "Content-Type": "application/json" }
          : {}),
        ...(options.headers || {})
      };

      const config = { method, headers };
      if (options.body !== undefined) {
        config.body = JSON.stringify(options.body);
      }

      // The Windows desktop path calls Python directly. It deliberately does not
      // depend on window.fetch, Response, or the global fetch interceptor.
      if (desktopMode) {
        try {
          const nativeBridge = window.AutoBibleNativeBridge;
          if (!nativeBridge || typeof nativeBridge.request !== "function") {
            throw new Error(
              "The PyWebView adapter did not load. Check that frontend/js/api.js completed initialization."
            );
          }

          const result = await nativeBridge.request(this.base + path, config);
          if (!result || typeof result !== "object" || Array.isArray(result)) {
            throw new Error("The Python bridge returned an empty or invalid response.");
          }

          const status = Number(result.status || 200);
          if (status >= 400) {
            throw new Error(
              result.detail || result.message || result.error ||
              `Backend request failed with status ${status}.`
            );
          }

          return result;
        } catch (error) {
          console.error("[AutoBible] Native bridge request failed:", {
            path, method, error
          });
          const detail = error && error.message ? error.message : String(error);
          throw new Error(
            `AutoBible AI native backend request failed (${method} ${path}): ${detail}`
          );
        }
      }

      // Browser/development transport only. Production Windows desktop does not use it.
      let response;
      try {
        if (typeof window.fetch !== "function") {
          throw new Error("This browser does not provide fetch().");
        }
        response = await window.fetch(this.base + path, config);
      } catch (error) {
        console.error("AutoBible API HTTP transport failure:", error);
        throw new Error(
          "AutoBible AI could not communicate with the backend over HTTP: " +
          (error && error.message ? error.message : String(error))
        );
      }

      let result;
      const responseText = await response.text();
      try {
        result = responseText ? JSON.parse(responseText) : {};
      } catch {
        throw new Error("The backend returned an invalid JSON response.");
      }

      if (!response.ok) {
        throw new Error(
          result.detail || result.message || result.error ||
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



/* AUTOBIBLE NATIVE BRIDGE ADAPTER */
(() => {
    "use strict";

    if (window.__AUTOBIBLE_NATIVE_BRIDGE_INSTALLED) {
        return;
    }

    window.__AUTOBIBLE_NATIVE_BRIDGE_INSTALLED = true;

    const originalFetch = typeof window.fetch === "function"
        ? window.fetch.bind(window)
        : null;

    let bridgeWaitPromise = null;

    function getNativeAPI() {
        return window.pywebview &&
               window.pywebview.api &&
               typeof window.pywebview.api.request === "function"
            ? window.pywebview.api
            : null;
    }

    function waitForNativeBridge() {
        const existing = getNativeAPI();

        if (existing) {
            return Promise.resolve(existing);
        }

        if (bridgeWaitPromise) {
            return bridgeWaitPromise;
        }

        bridgeWaitPromise = new Promise((resolve, reject) => {
            let finished = false;

            const timeout = setTimeout(() => {
                if (finished) return;
                finished = true;
                reject(new Error(
                    "AutoBible AI native Python bridge did not become ready."
                ));
            }, 30000);

            function checkBridge() {
                const api = getNativeAPI();

                if (!api || finished) return;

                finished = true;
                clearTimeout(timeout);
                window.removeEventListener(
                    "pywebviewready",
                    checkBridge
                );

                resolve(api);
            }

            window.addEventListener(
                "pywebviewready",
                checkBridge
            );

            const poll = setInterval(() => {
                if (finished) {
                    clearInterval(poll);
                    return;
                }

                if (getNativeAPI()) {
                    clearInterval(poll);
                    checkBridge();
                }
            }, 50);
        });

        return bridgeWaitPromise;
    }

    function isBackendRequest(url) {
        if (!url.pathname.startsWith("/api/")) {
            return false;
        }

        return (
            url.protocol === "file:" ||
            url.origin === window.location.origin ||
            url.hostname === "127.0.0.1" ||
            url.hostname === "localhost"
        );
    }

    function decodeBase64(value) {
        const binary = atob(value);
        const bytes = new Uint8Array(binary.length);

        for (let i = 0; i < binary.length; i++) {
            bytes[i] = binary.charCodeAt(i);
        }

        return bytes;
    }

    function normalizeBackendRoute(rawURL) {
        // API routes must remain application routes. Resolving a leading-slash
        // route against a file:// page turns /api/health into file:///D:/api/health
        // on Windows, which is a page URL, not a backend URL.
        if (typeof rawURL === "string" && rawURL.startsWith("/")) {
            if (!rawURL.startsWith("/api/") || rawURL.startsWith("//")) {
                throw new Error("Refusing non-backend route: " + rawURL);
            }
            return rawURL;
        }

        const url = rawURL instanceof URL
            ? rawURL
            : new URL(String(rawURL), window.location.href);

        if (!isBackendRequest(url)) {
            throw new Error("Refusing to send a non-backend URL through the native bridge: " + url.href);
        }
        return url.pathname + url.search;
    }

    async function nativeRequest(rawURL, init = {}) {
        const api = await waitForNativeBridge();
        const method = String(init.method || "GET").toUpperCase();
        let body = null;

        if (init.body !== undefined && init.body !== null) {
            if (typeof init.body === "string") {
                try { body = JSON.parse(init.body); }
                catch { body = init.body; }
            } else {
                body = init.body;
            }
        }

        const route = normalizeBackendRoute(rawURL);
        const result = await api.request(route, method, body);
        if (!result || typeof result !== "object" || Array.isArray(result)) {
            throw new Error("The Python backend returned an invalid response object.");
        }
        return result;
    }

    async function nativeFetch(url, init = {}) {
        const result = await nativeRequest(url, init);
        const status = Number(result.status || 200);

        if (result._binary) {
            const bytes = decodeBase64(result.data || "");
            if (typeof Response !== "function") {
                throw new Error("This WebView does not support Response for binary backend content.");
            }
            return new Response(bytes, {
                status,
                headers: { "Content-Type": result.content_type || "application/octet-stream" }
            });
        }

        if (typeof Response !== "function") {
            throw new Error("This WebView does not support fetch Response objects. Use AutoBibleAPI for backend requests.");
        }
        return new Response(JSON.stringify(result), {
            status,
            headers: { "Content-Type": "application/json" }
        });
    }

    window.fetch = function(input, init = {}) {
        let rawURL;

        if (typeof input === "string") {
            rawURL = input;
        } else if (input instanceof URL) {
            rawURL = input.href;
        } else if (input instanceof Request) {
            rawURL = input.url;

            if (!init.method) {
                init = {
                    ...init,
                    method: input.method
                };
            }
        } else {
            if (!originalFetch) {
                return Promise.reject(new Error("This WebView has no fetch() implementation."));
            }
            return originalFetch(input, init);
        }

        let url;

        try {
            url = new URL(rawURL, window.location.href);
        } catch {
            if (!originalFetch) {
                return Promise.reject(new Error("This WebView has no fetch() implementation."));
            }
            return originalFetch(input, init);
        }

        if (!isBackendRequest(url)) {
            if (!originalFetch) {
                return Promise.reject(new Error("This WebView has no fetch() implementation."));
            }
            return originalFetch(input, init);
        }

        return nativeFetch(url, init);
    };

    window.AutoBibleNativeBridge = {
        ready: waitForNativeBridge,
        available: getNativeAPI,
        // Explicit transport used by AutoBibleAPI.request in desktop mode.
        request(rawURL, init = {}) {
            try {
                return nativeRequest(rawURL, init);
            } catch (error) {
                return Promise.reject(error);
            }
        }
    };

})();
