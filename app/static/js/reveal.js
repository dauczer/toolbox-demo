// Apparition au défilement (repli quand animation-timeline n'est pas géré) et barre de navigation compacte.

document.addEventListener("DOMContentLoaded", () => {
  const items = document.querySelectorAll(".reveal");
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

  // Éléments qui ne s'animent qu'une fois visibles (maquettes de la landing).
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

  const nav = document.querySelector(".landing-nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("is-scrolled", window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }
});
