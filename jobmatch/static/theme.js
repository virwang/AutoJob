// Light/dark switch. Follows the system until the person picks one; the choice stays in this browser.
(function () {
  var root = document.documentElement, system = window.matchMedia("(prefers-color-scheme: dark)");
  try {
    var saved = localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") root.dataset.theme = saved;
  } catch (e) {}
  function isDark() { return root.dataset.theme ? root.dataset.theme === "dark" : system.matches; }
  document.addEventListener("DOMContentLoaded", function () {
    var button = document.getElementById("theme");
    if (!button) return;
    function label() {
      button.textContent = isDark() ? "☀ Light" : "☾ Dark";
      button.setAttribute("aria-label", "Switch to " + (isDark() ? "light" : "dark") + " mode");
    }
    button.hidden = false;
    button.addEventListener("click", function () {
      root.dataset.theme = isDark() ? "light" : "dark";
      try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
      label();
    });
    system.addEventListener("change", label);
    label();
  });
})();
