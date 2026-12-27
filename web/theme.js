// Тему ставим до отрисовки страницы, чтобы она не мигала
(function () {
  let saved = null;
  try { saved = localStorage.getItem("trace-theme"); } catch (error) { /* память браузера закрыта */ }
  const dark = saved ? saved === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
