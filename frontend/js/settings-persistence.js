
(() => {
  "use strict";

  const STORAGE_KEY = "autobible-all-settings-v1";

  function findSettingsRoot() {
    const candidates = [
      "#settingsPage", "#settingsPanel", "#settingsView",
      "#settingsContent", "#settings", '[data-page="settings"]',
      ".settings-page", ".settings-panel"
    ];

    for (const selector of candidates) {
      const el = document.querySelector(selector);
      if (el) return el;
    }

    const heading = [...document.querySelectorAll("h1,h2,h3,h4")]
      .find(el => el.textContent.trim().toLowerCase() === "settings");

    return heading?.closest("section,article,.page,.view,.panel") || null;
  }

  function getFields(root) {
    return [...root.querySelectorAll("input,select,textarea")]
      .filter(el => {
        const type = (el.type || "").toLowerCase();
        return !["button", "submit", "reset", "file", "password"].includes(type)
          && (el.id || el.name || el.dataset.setting);
      });
  }

  function collect(root) {
    const settings = {};

    getFields(root).forEach(el => {
      const key = el.dataset.setting || el.id || el.name;
      if (!key) return;

      if (el.type === "radio") {
        if (el.checked) settings[key] = el.value;
      } else if (el.type === "checkbox") {
        settings[key] = el.checked;
      } else {
        settings[key] = el.value;
      }
    });

    return settings;
  }

  function restore(root, settings) {
    if (!settings || typeof settings !== "object") return;

    getFields(root).forEach(el => {
      const key = el.dataset.setting || el.id || el.name;
      if (!key || !(key in settings)) return;

      if (el.type === "radio") {
        el.checked = el.value === String(settings[key]);
      } else if (el.type === "checkbox") {
        el.checked = Boolean(settings[key]);
      } else {
        el.value = settings[key];
      }

      el.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  async function load(root) {
    let settings = {};

    try {
      const local = localStorage.getItem(STORAGE_KEY);
      if (local) settings = JSON.parse(local);
    } catch (_) {}

    try {
      const response = await fetch("/api/settings/all", { cache: "no-store" });
      const result = await response.json();

      if (result.success && result.settings) {
        settings = { ...settings, ...result.settings };
      }
    } catch (error) {
      console.warn("Using locally saved settings:", error);
    }

    restore(root, settings);
  }

  function createSaveButton(root) {
    if (document.getElementById("saveAllSettingsButton")) return;

    const button = document.createElement("button");
    button.id = "saveAllSettingsButton";
    button.type = "button";
    button.textContent = "Save Settings";
    button.style.cssText = [
      "display:block",
      "width:100%",
      "max-width:260px",
      "margin:24px auto",
      "padding:14px 22px",
      "border:0",
      "border-radius:12px",
      "background:linear-gradient(135deg,#174be8,#5679ff)",
      "color:white",
      "font-size:15px",
      "font-weight:700",
      "cursor:pointer",
      "box-shadow:0 5px 18px rgba(23,75,232,.22)"
    ].join(";");

    button.addEventListener("click", async () => {
      const settings = collect(root);
      button.disabled = true;
      button.textContent = "Saving...";

      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));

        const response = await fetch("/api/settings/all", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ settings })
        });

        const result = await response.json();
        if (!response.ok || !result.success) {
          throw new Error(result.error || "Could not save settings.");
        }

        button.textContent = "✓ Settings Saved";
      } catch (error) {
        console.error(error);
        button.textContent = "Saved on this device";
      }

      setTimeout(() => {
        button.textContent = "Save Settings";
        button.disabled = false;
      }, 2200);
    });

    root.appendChild(button);
  }

  async function init() {
    const root = findSettingsRoot();

    if (!root) {
      console.warn("Settings panel not found; save button was not inserted.");
      return;
    }

    createSaveButton(root);
    await load(root);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
