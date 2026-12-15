// Light/dark switch in the left menu. Without a saved choice the page follows the
// system setting; clicking the switch saves the opposite of what is showing now.
(function () {
  var button = document.getElementById("theme-switch");
  if (!button) return;
  var root = document.documentElement;
  var systemDark = window.matchMedia("(prefers-color-scheme: dark)");

  function current() {
    return root.dataset.theme || (systemDark.matches ? "dark" : "light");
  }

  function render() {
    var next = current() === "dark" ? "light" : "dark";
    button.querySelector(".icon").textContent = next === "dark" ? "☾" : "☀";
    button.querySelector(".label").textContent = next === "dark" ? "Dark mode" : "Light mode";
    button.setAttribute("aria-label", "Switch to " + next + " mode");
  }

  button.addEventListener("click", function () {
    var next = current() === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
    render();
  });
  systemDark.addEventListener("change", render);

  render();
  button.hidden = false;
})();
