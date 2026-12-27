/* AutoBible AI — Explore AI, MiniLM and translation services */

(() => {
  "use strict";

  if (new URLSearchParams(location.search).has("autobibleProjector")) return;
  const API = window.AutoBibleAPI;
  

  const request = (path, options = {}) =>
    API.request(path, options);

  async function loadServiceStatus() {
    try {
      const result = await request("/api/services/status");
      console.info("AutoBible services:", result);
    } catch (error) {
      console.warn("Service status unavailable:", error.message);
    }
  }

  async function installAIProviderSettings() {
    const base = document.getElementById("aiProviderBaseUrl");
    const model = document.getElementById("aiProviderModel");
    const key = document.getElementById("aiProviderKey");
    const save = document.getElementById("saveAIProviderButton");
    const state = document.getElementById("aiProviderState");
    const message = document.getElementById("aiProviderMessage");
    if (!base || !model || !key || !save || save.dataset.ready) return;
    save.dataset.ready = "true";

    const updateState = configured => {
      state.textContent = configured ? "Connected" : "Not configured";
      state.dataset.configured = String(Boolean(configured));
    };

    try {
      const config = await request("/api/services/configuration");
      base.value = config.base_url || "";
      model.value = config.model || "";
      updateState(config.configured);
      message.textContent = config.configured
        ? "AI provider settings are saved on this device."
        : "Add your provider URL, model and API key to enable AI answers.";
    } catch (error) {
      updateState(false);
      message.textContent = "Could not load AI provider settings: " + error.message;
    }

    save.addEventListener("click", async () => {
      save.disabled = true;
      save.textContent = "Saving…";
      message.textContent = "Saving AI provider connection…";
      try {
        const result = await request("/api/services/configure-ai", {
          method: "POST",
          body: {
            base_url: base.value.trim(),
            model: model.value.trim(),
            api_key: key.value
          }
        });
        key.value = "";
        updateState(result.configured);
        message.textContent = result.configured
          ? "AI connection saved. You can now ask a question."
          : "Settings saved, but the provider is not fully configured.";
        await loadServiceStatus();
      } catch (error) {
        message.textContent = "Could not save AI settings: " + error.message;
      } finally {
        save.disabled = false;
        save.textContent = "Save AI connection";
      }
    });
  }


  function renderExploreInline(parent, text) {
    const pattern = /(\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g;
    let last = 0;

    for (const match of text.matchAll(pattern)) {
      parent.appendChild(
        document.createTextNode(text.slice(last, match.index))
      );

      const token = match[0];
      const strong = token.startsWith("**") || token.startsWith("__");
      const element = document.createElement(strong ? "strong" : "em");

      element.textContent = token.slice(strong ? 2 : 1, strong ? -2 : -1);
      parent.appendChild(element);
      last = match.index + token.length;
    }

    parent.appendChild(document.createTextNode(text.slice(last)));
  }

  function renderExploreAnswer(container, answer) {
    container.replaceChildren();
    container.classList.add("explore-ai-answer");

    const lines = String(answer || "").replace(/\r/g, "").split("\n");

    let paragraph = [];
    let list = null;
    let listType = null;

    function flushParagraph() {
      if (!paragraph.length) return;

      const p = document.createElement("p");
      renderExploreInline(p, paragraph.join(" "));
      container.appendChild(p);
      paragraph = [];
    }

    function closeList() {
      list = null;
      listType = null;
    }

    for (const rawLine of lines) {
      const line = rawLine.trim();

      if (!line) {
        flushParagraph();
        closeList();
        continue;
      }

      const heading = line.match(/^(#{1,3})\s+(.+)$/);
      if (heading) {
        flushParagraph();
        closeList();

        const h = document.createElement(
          heading[1].length === 1 ? "h3" : "h4"
        );
        renderExploreInline(h, heading[2]);
        container.appendChild(h);
        continue;
      }

      const ordered = line.match(/^\d+[.)]\s+(.+)$/);
      const unordered = line.match(/^[-*]\s+(.+)$/);
      const item = ordered || unordered;

      if (item) {
        flushParagraph();

        const type = ordered ? "ol" : "ul";
        if (!list || listType !== type) {
          closeList();
          list = document.createElement(type);
          listType = type;
          container.appendChild(list);
        }

        const li = document.createElement("li");
        renderExploreInline(li, item[1]);
        list.appendChild(li);
        continue;
      }

      closeList();
      paragraph.push(line);
    }

    flushParagraph();
    closeList();
  }

  // askAIStreamInstalled
  function installAskAI() {
    const input = document.getElementById("askAIQuestion");
    const button = document.getElementById("askAIButton");
    const output = document.getElementById("askAIAnswer");

    if (!input || !button || !output || button.dataset.ready) return;

    button.dataset.ready = "true";

    button.addEventListener("click", async () => {
      const question = input.value.trim();

      if (!question) {
        output.textContent = "Please enter a Bible question first.";
        input.focus();
        return;
      }

      const translation =
        document.getElementById("manualTranslation")?.value || "KJV";

      button.disabled = true;
      button.textContent = "Thinking...";
      output.textContent = "Finding a Bible-based answer...";

      try {
        const result = await request("/api/explore/ask", {
          method: "POST",
          body: { question, translation }
        });

        if (!result.success) {
          throw new Error(result.error || "AI request failed.");
        }

        if (!result.answer) {
          throw new Error("The AI returned an empty answer. Please try again.");
        }

        renderExploreAnswer(output, result.answer);

      } catch (error) {
        output.textContent = "Unable to get an answer: " + error.message;
      } finally {
        button.disabled = false;
        button.textContent = "Ask AI";
      }
    });
  }


  function installLibraryControls() {
    const container =
      document.getElementById("translationLibraryList");

    const status =
      document.getElementById("translationLibraryStatus");

    if (!container || container.dataset.servicesReady) return;

    container.dataset.servicesReady = "true";
    container.textContent = "Checking translation repository...";

    request("/api/library/catalogue")
      .then(data => {
        container.replaceChildren();

        if (status) {
          status.textContent = data.connected
            ? "Connected to the central translation repository."
            : "Central repository not connected. Installed translations remain available.";
        }

        const items = data.translations || [];

        if (!items.length) {
          container.textContent = "No catalogue entries available.";
          return;
        }

        items.forEach(item => {
          const row = document.createElement("div");
          row.className = "translation-library-row";

          const label = document.createElement("span");
          label.textContent =
            `${item.name || item.code} (${item.code})`;

          const button = document.createElement("button");
          button.type = "button";

          if (item.installed) {
            button.textContent = "Installed";
            button.disabled = true;
          } else {
            button.textContent = "Install";

            button.disabled = !data.connected ||
              ![
                "public_domain",
                "licensed",
                "verified"
              ].includes(item.license_status);

            button.addEventListener("click", async () => {
              button.disabled = true;
              button.textContent = "Installing...";

              try {
                const result = await request(
                  "/api/library/install",
                  {
                    method: "POST",
                    body: { code: item.code },
                  }
                );

                if (!result.success) {
                  throw new Error(result.error || "Installation failed.");
                }

                button.textContent = "Installed";

                if (status) {
                  status.textContent = result.message;
                }
              } catch (error) {
                button.textContent = "Retry";
                button.disabled = false;

                if (status) {
                  status.textContent = error.message;
                }
              }
            });
          }

          const info = document.createElement("div");
          const title = document.createElement("strong");
          title.textContent = label.textContent;
          info.append(title);

          if (item.description) {
            const description = document.createElement("small");
            description.textContent = item.description;
            info.append(description);
          }

          row.append(info, button);
          container.append(row);
        });
      })
      .catch(error => {
        container.textContent =
          "Translation library unavailable: " + error.message;
      });
  }

  function addModelControls() {
    const settings =
      document.getElementById("translationLibraryStatus");

    if (!settings || document.getElementById("semanticIndexButton")) {
      return;
    }

    const modelButton = document.createElement("button");
    modelButton.id = "minilmInstallButton";
    modelButton.type = "button";
    modelButton.textContent = "Install MiniLM model";

    modelButton.addEventListener("click", async () => {
      modelButton.disabled = true;
      modelButton.textContent = "Starting download...";

      try {
        const result = await request(
          "/api/explore/model/install",
          {
            method: "POST",
            body: {},
          }
        );

        settings.textContent =
          result.message || "MiniLM download started.";
      } catch (error) {
        settings.textContent = error.message;
      } finally {
        modelButton.disabled = false;
        modelButton.textContent = "Install MiniLM model";
      }
    });

    const indexButton = document.createElement("button");
    indexButton.id = "semanticIndexButton";
    indexButton.type = "button";
    indexButton.textContent = "Prepare semantic search";

    indexButton.addEventListener("click", async () => {
      indexButton.disabled = true;
      indexButton.textContent = "Starting indexing...";

      try {
        const result = await request(
          "/api/explore/index/start",
          {
            method: "POST",
            body: {},
          }
        );

        settings.textContent =
          result.message || "Indexing started.";
      } catch (error) {
        settings.textContent = error.message;
      } finally {
        indexButton.disabled = false;
        indexButton.textContent = "Prepare semantic search";
      }
    });

    settings.append(
      document.createElement("br"),
      modelButton,
      document.createElement("br"),
      indexButton
    );
  }

  function initialize() {
    installAskAI();
    installAIProviderSettings();
    installLibraryControls();
    addModelControls();
    loadServiceStatus();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize);
  } else {
    initialize();
  }
})();
