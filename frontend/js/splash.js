/* AutoBible AI — Fast Splash Controller */
(() => {
  "use strict";

  const splash = document.getElementById("abSplash");
  if (!splash) return;

  let finished = false;

  const finishSplash = () => {
    if (finished) return;
    finished = true;

    splash.classList.add("ab-splash-exit");

    window.setTimeout(() => {
      splash.remove();
    }, 500);
  };

  const begin = () => {
    window.setTimeout(finishSplash, 900);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", begin, { once: true });
  } else {
    begin();
  }

  // Never let the splash permanently block the application.
  window.setTimeout(finishSplash, 3000);
})();
