(function () {
  "use strict";
  const KEY = "pf:theme";
  const root = document.documentElement;
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  function stored() {
    try {
      const v = localStorage.getItem(KEY);
      return v === "light" || v === "dark" ? v : null;
    } catch (_) {
      return null;
    }
  }
  function apply(mode) {
    root.dataset.theme = mode;
    root.style.colorScheme = mode;
    const btn = document.getElementById("theme-toggle");
    if (btn) {
      const dark = mode === "dark";
      btn.textContent = dark ? "Light" : "Dark";
      btn.setAttribute("aria-pressed", dark ? "true" : "false");
      btn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
    }
  }
  function resolve() {
    return stored() || (mq.matches ? "dark" : "light");
  }
  apply(resolve());
  mq.addEventListener("change", () => {
    if (!stored()) apply(mq.matches ? "dark" : "light");
  });
  const btn = document.getElementById("theme-toggle");
  if (btn) {
    btn.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(KEY, next);
      } catch (_) {
        /* private mode */
      }
      apply(next);
    });
  }
})();