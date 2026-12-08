// Landing : maquettes qui avancent pas à pas, et lien actif dans la navigation.
//
// Une maquette animée porte data-story, data-steps (dernière étape), data-interval et data-hold (ms).
// À chaque étape :
//   - data-states="a,b,c" : l'élément reçoit data-state = la valeur de l'étape (la dernière valeur sinon) ;
//   - data-step-item="n"  : .is-current à l'étape n, .is-done après ;
//   - data-from="n"       : .is-on à partir de l'étape n ;
//   - data-values="a,b,c" : le texte de l'élément suit l'étape.
// Un clic sur [data-goto="n"] affiche l'étape n et met la boucle en pause quelques secondes.
// Avec prefers-reduced-motion, la maquette montre directement l'état final, sans boucle.

(() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const pick = (list, step) => {
    const values = list.split(",");
    return values[Math.min(step, values.length - 1)];
  };

  function story(root) {
    const last = Number(root.dataset.steps);
    const interval = Number(root.dataset.interval || 2400);
    const hold = Number(root.dataset.hold || 4000);
    let step = reduced ? last : 0;
    let timer = null;
    let visible = false;

    const render = () => {
      root.dataset.step = step;
      root.querySelectorAll("[data-states]").forEach((el) => (el.dataset.state = pick(el.dataset.states, step)));
      root.querySelectorAll("[data-values]").forEach((el) => (el.textContent = pick(el.dataset.values, step)));
      root.querySelectorAll("[data-from]").forEach((el) => el.classList.toggle("is-on", step >= Number(el.dataset.from)));
      root.querySelectorAll("[data-step-item]").forEach((el) => {
        const n = Number(el.dataset.stepItem);
        el.classList.toggle("is-current", n === step);
        el.classList.toggle("is-done", n < step);
        if (el.matches("button")) el.setAttribute("aria-current", n === step ? "step" : "false");
      });
    };

    const stop = () => {
      clearTimeout(timer);
      timer = null;
    };
    const schedule = (delay) => {
      stop();
      if (reduced || !visible || document.hidden || !root.isConnected) return;
      timer = setTimeout(() => {
        step = step >= last ? 0 : step + 1;
        render();
        schedule(step >= last ? hold : interval);
      }, delay);
    };

    root.style.setProperty("--step-ms", `${interval}ms`);
    root.addEventListener("click", (event) => {
      const target = event.target.closest("[data-goto]");
      if (!target) return;
      step = Number(target.dataset.goto);
      render();
      schedule(Math.max(hold, 6000));
    });
    document.addEventListener("visibilitychange", () => (document.hidden ? stop() : schedule(interval)));

    if ("IntersectionObserver" in window) {
      new IntersectionObserver(
        ([entry]) => {
          visible = entry.isIntersecting;
          root.classList.toggle("is-playing", visible && !reduced);
          visible ? schedule(step === 0 ? 900 : interval) : stop();
        },
        { threshold: 0.35 }
      ).observe(root);
    }
    render();
  }

  function scrollSpy() {
    const links = [...document.querySelectorAll(".landing-links a[href^='#']")];
    const sections = links.map((a) => document.querySelector(a.getAttribute("href"))).filter(Boolean);
    if (!sections.length || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          links.forEach((a) => a.classList.toggle("is-active", a.getAttribute("href") === `#${entry.target.id}`));
        }),
      { rootMargin: "-45% 0px -50% 0px" }
    );
    sections.forEach((section) => observer.observe(section));
  }

  const init = () => {
    document.querySelectorAll("[data-story]").forEach(story);
    scrollSpy();
  };
  document.addEventListener("DOMContentLoaded", init);
  // Changement de langue : la page est remplacée par HTMX, on relance les maquettes.
  document.addEventListener("htmx:afterSettle", (event) => event.detail.target === document.body && init());
})();
