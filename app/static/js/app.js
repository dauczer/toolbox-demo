// Petit script maison : toasts, réglages HTMX, ouverture de modale par l'URL, reset de la démo.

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

  // Dépôt d'un fichier (portail du tiers) : glisser-déposer, vérifications avant envoi, progression.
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

  // « Réinitialiser la démo » efface aussi la progression locale (guide, visites).
  document.querySelectorAll("form[data-reset-demo]").forEach((form) =>
    form.addEventListener("submit", () => {
      Object.keys(localStorage)
        .filter((key) => key.startsWith("toolbox."))
        .forEach((key) => localStorage.removeItem(key));
    })
  );
});

// Les refus métier (409 conflit, 422 validation) renvoient un fragment à afficher.
document.addEventListener("htmx:beforeSwap", (event) => {
  if ([409, 422].includes(event.detail.xhr.status)) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});
