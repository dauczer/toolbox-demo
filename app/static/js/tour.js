// Visite guidée maison : la page s'assombrit, l'élément visé est mis en avant et une bulle explique.
// Les étapes sont déclarées dans les gabarits (data-tour-step="n", data-tour-text="…") : pas de JS à écrire.
// Une visite par écran, lancée seule à la première visite (localStorage toolbox.tour.<écran>),
// relançable depuis le panneau « Guide de la démo » (window.startTour).

(() => {
  const STORE = "toolbox.tour.";
  let ui = null;
  let steps = [];
  let index = 0;

  // Un écran = un gabarit : les pages d'un même gabarit partagent leur visite.
  const screen = () =>
    location.pathname
      .replace(/^\/p\/.*/, "/p")
      .replace(/^(\/app\/collect\/third-parties)\/[^/]+/, "$1")
      .replace(/^\/app\/reports\/[^/]+(\/customize)?$/, (m, c) => `/app/reports/x${c || ""}`);

  const labels = () => JSON.parse(document.body.dataset.tourLabels || "{}");
  const visible = (el) => el.offsetParent !== null || getComputedStyle(el).position === "fixed";
  const collect = () =>
    [...document.querySelectorAll("[data-tour-step]")]
      .filter(visible)
      .sort((a, b) => Number(a.dataset.tourStep) - Number(b.dataset.tourStep));

  function build() {
    const l = labels();
    ui = document.createElement("div");
    ui.className = "tour";
    ui.setAttribute("role", "dialog");
    ui.setAttribute("aria-modal", "true");
    ui.innerHTML = `
      <div class="tour-spot"></div>
      <div class="tour-bubble" tabindex="-1">
        <p class="tour-text"></p>
        <div class="tour-foot">
          <span class="tour-count"></span>
          <button type="button" class="btn btn-sm btn-ghost" data-tour="skip">${l.skip}</button>
          <button type="button" class="btn btn-sm" data-tour="prev">${l.prev}</button>
          <button type="button" class="btn btn-sm btn-primary" data-tour="next">${l.next}</button>
        </div>
      </div>`;
    ui.addEventListener("click", (event) => {
      const action = event.target.closest("[data-tour]")?.dataset.tour;
      if (action === "next") go(index + 1);
      if (action === "prev") go(index - 1);
      if (action === "skip") end();
    });
    document.body.appendChild(ui);
  }

  function place() {
    if (!ui || !steps[index]) return;
    const rect = steps[index].getBoundingClientRect();
    const pad = 8;
    const spot = ui.querySelector(".tour-spot");
    Object.assign(spot.style, {
      top: `${rect.top - pad}px`, left: `${rect.left - pad}px`,
      width: `${rect.width + pad * 2}px`, height: `${rect.height + pad * 2}px`,
    });
    const bubble = ui.querySelector(".tour-bubble");
    const bw = bubble.offsetWidth;
    const bh = bubble.offsetHeight;
    const below = rect.bottom + pad + 12 + bh < innerHeight;
    const top = below ? rect.bottom + pad + 12 : Math.max(12, rect.top - pad - 12 - bh);
    const left = Math.min(Math.max(12, rect.left + rect.width / 2 - bw / 2), innerWidth - bw - 12);
    Object.assign(bubble.style, { top: `${top}px`, left: `${left}px` });
    bubble.dataset.side = below ? "below" : "above";
  }

  function go(next) {
    if (next < 0) return;
    if (next >= steps.length) return end();
    index = next;
    const l = labels();
    const target = steps[index];
    ui.querySelector(".tour-text").textContent = target.dataset.tourText;
    ui.querySelector(".tour-count").textContent = l.count.replace("{n}", index + 1).replace("{total}", steps.length);
    ui.querySelector("[data-tour='prev']").hidden = index === 0;
    ui.querySelector("[data-tour='next']").textContent = index === steps.length - 1 ? l.done : l.next;
    target.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    place();
    setTimeout(place, 350);
    ui.querySelector("[data-tour='next']").focus({ preventScroll: true });
  }

  function onKey(event) {
    if (event.key === "Escape") end();
    if (event.key === "ArrowRight") go(index + 1);
    if (event.key === "ArrowLeft") go(index - 1);
  }

  function start(force = false) {
    steps = collect();
    if (!steps.length || ui) return;
    if (!force && (localStorage.getItem(STORE + screen()) || localStorage.getItem(STORE + "off"))) return;
    build();
    document.addEventListener("keydown", onKey);
    addEventListener("resize", place);
    addEventListener("scroll", place, { passive: true });
    go(0);
  }

  function end() {
    localStorage.setItem(STORE + screen(), "done");
    document.removeEventListener("keydown", onKey);
    removeEventListener("resize", place);
    removeEventListener("scroll", place);
    ui?.remove();
    ui = null;
  }

  window.startTour = start;
  document.addEventListener("DOMContentLoaded", () => setTimeout(() => start(), 700));
})();
