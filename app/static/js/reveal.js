// Apparition au défilement (repli quand animation-timeline n'est pas géré) et barre de navigation compacte.
// Relancé après un remplacement de page par HTMX (changement de langue).

function initReveal() {
  const items = document.querySelectorAll(".reveal:not(.is-visible)");
  const native = CSS.supports && CSS.supports("animation-timeline: view()");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (native || reduced || !("IntersectionObserver" in window)) {
    items.forEach((el) => el.classList.add("is-visible"));
  } else {
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        }),
      { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
    );
    items.forEach((el) => observer.observe(el));
  }

  // Éléments qui ne s'animent qu'une fois visibles.
  const plays = document.querySelectorAll("[data-play]");
  if ("IntersectionObserver" in window) {
    const playObserver = new IntersectionObserver(
      (entries) => entries.forEach((entry) => entry.target.classList.toggle("is-playing", entry.isIntersecting)),
      { threshold: 0.25 }
    );
    plays.forEach((el) => playObserver.observe(el));
  } else {
    plays.forEach((el) => el.classList.add("is-playing"));
  }
  onNavScroll();
}

function onNavScroll() {
  const nav = document.querySelector(".landing-nav");
  if (nav) nav.classList.toggle("is-scrolled", window.scrollY > 12);
}

document.addEventListener("DOMContentLoaded", initReveal);
document.addEventListener("htmx:afterSettle", (event) => event.detail.target === document.body && initReveal());
window.addEventListener("scroll", onNavScroll, { passive: true });
