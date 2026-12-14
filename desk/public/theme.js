// The colour theme: Auto follows the device's light or dark setting; Light or Dark is kept in this browser.
// A plain script loaded in <head>, so data-theme is on <html> before the first paint and dark never flashes light.
// board.css holds the colours: :root[data-theme=dark], and the device's dark setting when data-theme is not "light".
(() => {
  const KEY = "banks-board-theme", root = document.documentElement;
  const read = () => {
    try { const v = localStorage.getItem(KEY); return v === "light" || v === "dark" ? v : "auto"; } catch { return "auto"; }
  };
  const apply = (v) => { if (v === "auto") delete root.dataset.theme; else root.dataset.theme = v; };
  const tick = (v) => { const r = document.querySelector(`#theme input[value="${v}"]`); if (r) r.checked = true; };
  apply(read());

  // the Auto / Light / Dark switch in the left menu
  document.addEventListener("DOMContentLoaded", () => {
    tick(read());
    document.getElementById("theme")?.addEventListener("change", (e) => {
      const v = e.target.value;
      if (!["auto", "light", "dark"].includes(v)) return;
      apply(v);
      try { localStorage.setItem(KEY, v); } catch { /* private mode: the choice lasts until the page is reloaded */ }
    });
  });
  // picked in another tab
  addEventListener("storage", (e) => { if (e.key === KEY) { const v = read(); apply(v); tick(v); } });
})();
