"use strict";
// Light/dark mode. Loaded in <head> so the saved theme applies before the page is drawn.
(() => {
  const root = document.documentElement;
  let saved = null;
  try { saved = localStorage.getItem("theme"); } catch (error) { /* storage blocked */ }
  root.dataset.theme = saved || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "staff-button theme-button";
    const label = () => {
      button.textContent = root.dataset.theme === "dark" ? "☀️" : "🌙";
      const next = root.dataset.theme === "dark" ? "Switch to light mode" : "Switch to dark mode";
      button.title = next;
      button.setAttribute("aria-label", next);
    };
    button.addEventListener("click", () => {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem("theme", root.dataset.theme); } catch (error) { /* not remembered */ }
      label();
    });
    label();
    document.querySelector(".topbar-actions").prepend(button);
  });
})();