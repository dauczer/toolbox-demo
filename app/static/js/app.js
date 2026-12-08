// Petit script maison : toasts, réglages HTMX, ouverture de modale par l'URL, reset de la démo.

// Prévient le formulaire parent qu'une valeur a changé hors d'un champ natif (aperçu en direct).
window.formChanged = (el) =>
  requestAnimationFrame(() => el.closest("form")?.dispatchEvent(new Event("change", { bubbles: true })));

document.addEventListener("alpine:init", () => {
  Alpine.data("toaster", () => ({
    toasts: [],
    init() {
      const flash = document.body.dataset.flash;
      if (flash) setTimeout(() => this.add(flash), 300);
    },
    add(payload) {
      const message = typeof payload === "string" ? payload : payload && payload.message;
      if (!message) return;
      const toast = { id: Date.now() + Math.random(), message, visible: false };
      this.toasts.push(toast);
      const live = this.toasts[this.toasts.length - 1];
      this.$nextTick(() => (live.visible = true));
      setTimeout(() => (live.visible = false), 4200);
      setTimeout(() => (this.toasts = this.toasts.filter((t) => t.id !== toast.id)), 4800);
    },
  }));

  // Compteur qui défile jusqu'à sa valeur (respecte prefers-reduced-motion).
  Alpine.data("countUp", (target) => ({
    value: 0,
    init() {
      const end = Number(target) || 0;
      if (matchMedia("(prefers-reduced-motion: reduce)").matches || end === 0) {
        this.value = end;
        return;
      }
      const start = performance.now();
      const duration = 900 + Math.min(end, 40) * 15;
      const step = (now) => {
        const p = Math.min(1, (now - start) / duration);
        this.value = Math.round(end * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    },
  }));

  // Personnalisation des rapports : logo lu dans le navigateur (data URL vérifiée par le serveur).
  Alpine.data("logoField", (initial = "", maxKb = 500, errFormat = "", errSize = "") => ({
    logo: initial,
    error: "",
    read(event) {
      const file = event.target.files[0];
      event.target.value = "";
      if (!file) return;
      this.error = "";
      if (!["image/png", "image/jpeg"].includes(file.type)) return (this.error = errFormat);
      if (file.size > maxKb * 1024) return (this.error = errSize);
      const reader = new FileReader();
      reader.onload = () => {
        this.logo = reader.result;
        formChanged(this.$el);
      };
      reader.readAsDataURL(file);
    },
    clear() {
      this.logo = "";
      formChanged(this.$el);
    },
  }));

  // Sections d'un document : affichées ou non, et dans quel ordre (flèches haut / bas).
  Alpine.data("sectionList", (items = []) => ({
    items,
    move(index, delta) {
      const [item] = this.items.splice(index, 1);
      this.items.splice(index + delta, 0, item);
      formChanged(this.$el);
    },
  }));

  // Dépôt d'un fichier (portail du tiers) : glisser-déposer, vérifications avant envoi, progression.
  // Panneau « Guide de la démo » : étapes cochées par l'état de la démo (serveur), par la visite d'une page
  // ou par un événement, et gardées dans localStorage.
  Alpine.data("guide", (steps, userId, path) => ({
    open: localStorage.getItem("toolbox.guide.open") === "1",
    steps,
    marks: JSON.parse(localStorage.getItem("toolbox.guide") || "{}"),
    hasTour: !!document.querySelector("[data-tour-step]"),
    init() {
      steps.forEach((s) => {
        if (s.mode === "visit" && s.path === path && (!s.user || s.user === userId)) this.mark(s.id);
      });
      window.addEventListener("open-modal", (e) => {
        if (String(e.detail?.value ?? e.detail).startsWith("source-")) this.mark("source");
      });
      this.$watch("open", (value) => localStorage.setItem("toolbox.guide.open", value ? "1" : "0"));
    },
    step(id) { return this.steps.find((s) => s.id === id); },
    isDone(id) { return this.step(id).done || !!this.marks[id]; },
    mark(id) { this.marks[id] = true; this.save(); },
    toggle(id) {
      if (this.step(id).done) return;
      this.marks[id] = !this.marks[id];
      this.save();
    },
    save() { localStorage.setItem("toolbox.guide", JSON.stringify(this.marks)); },
    get count() { return this.steps.filter((s) => this.isDone(s.id)).length; },
    get current() { return this.steps.find((s) => !this.isDone(s.id))?.id; },
  }));

  Alpine.data("upload", ({ open = false, maxMb = 5, formats = [], units = {}, errFormat = "", errSize = "" } = {}) => ({
    open,
    file: null,
    over: false,
    sending: false,
    progress: 0,
    clientError: "",
    get size() {
      if (!this.file) return "";
      const kb = this.file.size / 1024;
      return kb >= 1024 ? `${(kb / 1024).toLocaleString(document.documentElement.lang, { maximumFractionDigits: 1 })} ${units.mb}` : `${Math.max(1, Math.round(kb))} ${units.kb}`;
    },
    pick(event) {
      this.set(event.target.files[0]);
    },
    drop(event) {
      this.over = false;
      const file = event.dataTransfer.files[0];
      if (!file) return;
      const transfer = new DataTransfer();
      transfer.items.add(file);
      this.$refs.input.files = transfer.files;
      this.set(file);
    },
    set(file) {
      this.file = file || null;
      this.clientError = "";
      if (file) this.check();
    },
    check() {
      const ext = (this.file.name.split(".").pop() || "").toLowerCase().replace("jpeg", "jpg");
      if (!formats.includes(ext)) this.clientError = errFormat;
      else if (this.file.size > maxMb * 1024 * 1024) this.clientError = errSize;
      return !this.clientError;
    },
    reset() {
      this.file = null;
      this.clientError = "";
      if (this.$refs.input) this.$refs.input.value = "";
    },
  }));
});

document.addEventListener("DOMContentLoaded", () => {
  if (window.htmx) {
    htmx.config.globalViewTransitions = true;
    htmx.config.defaultSwapStyle = "innerHTML";
  }

  // Lien « #open=nom » : ouvre la modale correspondante au chargement.
  const match = location.hash.match(/^#open=([\w-]+)/);
  if (match) {
    setTimeout(() => window.dispatchEvent(new CustomEvent("open-modal", { detail: { value: match[1] } })), 350);
    history.replaceState(null, "", location.pathname + location.search);
  }

});

// « Réinitialiser la démo » efface aussi la progression locale (guide, visites guidées).
document.addEventListener("submit", (event) => {
  if (!event.target.matches("form[data-reset-demo]")) return;
  Object.keys(localStorage)
    .filter((key) => key.startsWith("toolbox."))
    .forEach((key) => localStorage.removeItem(key));
});

// Les refus métier (409 conflit, 422 validation) renvoient un fragment à afficher.
document.addEventListener("htmx:beforeSwap", (event) => {
  if ([409, 422].includes(event.detail.xhr.status)) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});

// Changement de langue sans rechargement (hx-boost) : la langue du document suit.
document.addEventListener("htmx:beforeRequest", (event) => {
  const link = event.detail.elt.closest && event.detail.elt.closest(".lang-switch");
  if (link) document.documentElement.lang = link.dataset.lang;
});
