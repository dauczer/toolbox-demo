// Petit script maison : toasts, réponses d'erreur HTMX, apparition au défilement.

document.addEventListener("alpine:init", () => {
  Alpine.data("toaster", () => ({
    toasts: [],
    init() {
      const flash = document.body.dataset.flash;
      if (flash) setTimeout(() => this.add(flash), 250);
    },
    add(message) {
      if (!message || typeof message !== "string") return;
      const toast = { id: Date.now() + Math.random(), message, visible: false };
      this.toasts.push(toast);
      const live = this.toasts[this.toasts.length - 1];
      this.$nextTick(() => (live.visible = true));
      setTimeout(() => (live.visible = false), 3600);
      setTimeout(() => (this.toasts = this.toasts.filter((t) => t.id !== toast.id)), 4200);
    },
  }));
});

// Les refus métier (409 conflit, 422 validation) renvoient un fragment à afficher.
document.addEventListener("htmx:beforeSwap", (event) => {
  if ([409, 422].includes(event.detail.xhr.status)) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});

// Apparition douce des blocs .reveal quand ils entrent dans l'écran.
document.addEventListener("DOMContentLoaded", () => {
  const items = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    items.forEach((el) => el.classList.add("is-visible"));
    return;
  }
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.15, rootMargin: "0px 0px -40px 0px" }
  );
  items.forEach((el) => observer.observe(el));

  const nav = document.querySelector(".landing-nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("is-scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }
});
