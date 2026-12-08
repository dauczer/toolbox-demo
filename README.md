# Toolbox — démo + landing

**Toolbox** est une offre pour les PME de 20 à 100 personnes, sans service informatique : un portail d'outils internes qui suppriment des tâches répétitives, branché sur les données de l'entreprise. Chacun y voit les outils auxquels son rôle donne accès.
Ce dépôt est une démo jetable (entreprise fictive **Acme Bâtiment**, PME du BTP de 80 personnes) qui sert aussi de boilerplate. La spec complète est dans [`SPEC.md`](SPEC.md).

## Lancer

```bash
docker compose up          # http://localhost:8000
```

ou en local, avec [uv](https://docs.astral.sh/uv/) :

```bash
uv sync
uv run uvicorn app.main:app --reload
```

> En local sur macOS, WeasyPrint (génération des PDF) a besoin de Pango : `brew install pango`.
> Sous Debian / Ubuntu : `apt install libpango-1.0-0 libpangoft2-1.0-0`.

Tests :

```bash
uv run pytest
```

Variable utile : `TOOLBOX_DEMO_TODAY=2026-12-08` fige la date de la démo (sinon, la date du jour).

## Se connecter

La connexion est simulée : aucun e-mail n'est envoyé. Sur `/app/login`, trois comptes de démo se connectent en un clic.

| Compte | Profil | Pour montrer |
|---|---|---|
| `claire.martin@acme.example` | Dirigeante, superadmin | Tout voir, gérer les accès par groupe |
| `karim.benali@acme.example` | Conducteur de travaux | Gestionnaire de la collecte, éditeur des rapports |
| `julie.robert@acme.example` | Assistante administrative | Valide les documents reçus, lit les rapports |

Dans l'en-tête : **« Retour au site »** ramène à la landing, le menu du compte permet de **changer de compte** sans repasser par le login.

Le bouton **« Guide de la démo »** (en bas à droite) liste les 9 étapes du scénario : chaque « Y aller » ouvre le bon écran avec le bon compte, les étapes se cochent toutes seules. On y trouve aussi **« Avancer de 30 jours »** (horloge de la démo : relances, expirations), **« Revoir la visite guidée »** (bulles qui présentent chaque écran à la première visite) et **« Réinitialiser la démo »** (l'état repart des fichiers de `data/`).

Les e-mails simulés de la collecte sont dans **Collecte → « E-mails envoyés »**.

## Scénario de démo (§17 de la spec)

1. **Landing** (`/`) → « Voir la démo ».
2. **Karim** (gestionnaire de la collecte) : tableau de bord, 2 sous-traitants en rouge. Il ouvre la fiche de « Bati-Sud » : l'attestation URSSAF manque, les relances sont déjà parties.
3. « Ouvrir le portail du tiers » : nouvel onglet, page aux couleurs d'Acme, sans connexion. Déposer l'attestation (un PDF d'exemple est proposé sur la page).
4. Retour : le document est « à valider ». Passer sur le compte de **Julie** (valideuse), qui le valide → Bati-Sud passe au vert.
5. « Avancer de 30 jours » (guide de la démo) : des pastilles passent à l'orange, « E-mails envoyés » montre les relances automatiques.
6. **Rapports** (Karim, éditeur) : « Personnaliser » le rapport d'activité (logo, couleur, police, sections) avec l'aperçu en direct, puis télécharger le PDF. Déposer le fichier Excel d'exemple dans « Synthèse de chantiers ».
7. Passer sur le compte de **Claire** (superadmin) : Administration → donner la collecte en « Gestionnaire » au groupe Administratif → revenir sur Julie : ses droits ont changé.
8. Ouvrir une popup **« Source des données »** : « chez vous, ce serait votre comptabilité, votre stockage, votre compte Google ou Microsoft ».
9. Passer en **anglais** avec le lien de langue de l'en-tête (ou `?lang=en`). Les PDF et les e-mails suivent la langue.

## Organisation du code

```
app/
├── main.py            # app FastAPI, middlewares, pages d'erreur
├── config.py          # nom du produit, entreprise fictive, comptes de démo…
├── templating.py      # environnement Jinja partagé, render(), icônes, filtres
├── i18n/              # t(), résolution de la langue, fr.json / en.json
├── core/
│   ├── auth.py        # connexion simulée (cookie de session signé)
│   ├── permissions.py # tout le calcul des droits + require_tool_role()
│   ├── store.py       # état en mémoire chargé depuis data/, reset
│   ├── clock.py       # horloge de la démo (« Avancer de 30 jours »)
│   ├── outbox.py      # boîte d'envoi simulée
│   └── datasources.py # lecture CSV / Excel, contenu des popups « Source »
├── landing/           # site de présentation → / (une section = un fichier)
├── portal/            # login, portail, administration, guide de la démo → /app
├── public/            # page de dépôt des tiers, sans connexion → /p/<token>
├── tools/
│   ├── registry.py    # liste des outils (actifs et « bientôt »)
│   ├── collect/       # collecte de documents avec relances → /app/collect
│   └── reports/       # rapports PDF personnalisables → /app/reports
├── templates/         # base, en-tête, composants (modale, badge source, pastilles)
└── static/            # css/ (tokens, composants, mouvement), js/, vendor/ (HTMX, Alpine, polices — aucun CDN)
data/                  # JSON et fichiers de démo, jamais modifiés par l'app
tests/
```

### Ajouter un outil

1. Créer `app/tools/<id>/` avec `routes.py` (un `router`), `service.py` et `templates/`.
2. Ajouter une ligne dans `app/tools/registry.py` (identifiant, icône, rôles du plus faible au plus fort).
3. Ajouter ses textes dans `fr.json` et `en.json` (`tools.<id>.name`, `.short`, `.desc`, `roles.<id>.<rôle>`).

Le router est monté sous `/app/<id>`, les templates sont disponibles sous le préfixe `<id>/`, la tuile apparaît sur le portail et la colonne dans l'administration. Les routes se protègent avec `Depends(require_tool_role("<id>", "<rôle minimum>"))`.

### Repères

- **Droits** : uniquement dans `app/core/permissions.py`. Droit effectif = rôle le plus fort entre attributions directes et groupes. `TOOLBOX_ASSIGNMENT_MODE` (`groups`, `individual`, `both`) règle ce que l'admin propose ; en mode `groups`, l'onglet « Par personne » reste visible en lecture (accès effectif, statut superadmin) sans attribution directe.
- **Données** : chargées en mémoire au démarrage. Les dates de dépôt, d'expiration et de relance sont **relatives** à l'horloge de la démo, pour qu'elle ait toujours l'air vivante. L'identité de l'entreprise (logo, couleur, police) est partagée entre le portail du tiers et les rapports (`data/company.json`).
- **Textes** : tout passe par `t()`. Un test vérifie que `fr.json` et `en.json` ont les mêmes clés.
- **Design** : jetons dans `app/static/css/tokens.css` (changer la couleur de marque = changer `--brand-h`), animations dans `motion.css`, coupées avec `prefers-reduced-motion`.
- **PDF** : le même gabarit Jinja (`app/tools/reports/templates/documents/`) sert à l'aperçu dans la page et au PDF.

### Dépendances

Celles de la spec (FastAPI, Jinja2, WeasyPrint, Babel, uv, pytest) plus : `itsdangerous` (cookie de session et liens des tiers signés), `python-multipart` (formulaires et dépôts de fichiers), `openpyxl` (lecture des fichiers Excel des rapports) et `httpx` (client de test, en dev seulement). Côté front : HTMX 2 et Alpine.js 3, plus les polices Inter, Instrument Serif et Space Grotesk, figés dans `app/static/vendor/`.
