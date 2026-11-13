# Toolbox — démo + landing

Portail d'outils internes **déployé chez le client** : chacun y voit les outils auxquels son rôle donne accès.
Ce dépôt est une démo jetable (entreprise fictive **Acme**) qui sert aussi de boilerplate. La spec complète est dans [`SPEC.md`](SPEC.md).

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

## Se connecter

La connexion est simulée : aucun e-mail n'est envoyé. Sur `/app/login`, trois comptes de démo se connectent en un clic.

| Compte | Profil | Pour montrer |
|---|---|---|
| `claire.martin@acme.example` | Superadmin, DSI | Tout voir, gérer les accès |
| `karim.benali@acme.example` | Manager (groupes Direction + Commercial) | Éditeur de rapports, gestionnaire des salles |
| `julie.robert@acme.example` | Employée (groupe Commercial) | Lecture des rapports, réservation de salles |

Dans l'en-tête, **« Voir en tant que »** change de compte sans repasser par le login.
Le menu utilisateur contient **« Réinitialiser la démo »** : l'état repart des fichiers de `data/`.

## Scénario de démo (5 minutes)

1. **Landing** (`/`) → « Voir la démo ».
2. **Julie** (employée) : deux outils, rôle lecteur. Elle génère le rapport d'activité de son site (elle ne voit que les sites de son département), télécharge le PDF, puis réserve une salle en cliquant sur un créneau libre.
3. « Voir en tant que » **Karim** (manager) : dans les rapports il voit tous les sites et le bouton « Modifier le gabarit » ; dans les salles, l'onglet « Gérer les salles » et l'annulation de n'importe quelle réservation.
4. « Voir en tant que » **Claire** (superadmin) : Administration → onglet « Par groupe » → passer *Commercial × Rapports PDF* sur **Éditeur**. Revenir sur Julie : elle est devenue éditrice (« Éditeur, via Commercial » dans l'onglet « Par personne »).
5. Ouvrir un badge **« ⓘ Source : fichier de démo »** : « chez vous, ce serait votre BigQuery / votre Entra ID ».
6. Passer en **anglais** avec le switch FR / EN (ou `?lang=en`). Les PDF suivent la langue.

## Organisation du code

```
app/
├── main.py            # app FastAPI, middlewares, pages d'erreur
├── config.py          # nom du produit, domaine, mode d'attribution…
├── templating.py      # environnement Jinja partagé, render(), icônes
├── i18n/              # t(), résolution de la langue, fr.json / en.json
├── core/
│   ├── auth.py        # connexion simulée (cookie de session signé)
│   ├── permissions.py # tout le calcul des droits + require_tool_role()
│   ├── store.py       # état en mémoire chargé depuis data/, reset
│   └── datasources.py # DataSource + JsonSource, contenu des popups « Source »
├── landing/           # site de présentation → /
├── portal/            # login, portail, administration → /app
├── tools/
│   ├── registry.py    # liste des outils
│   ├── reports/       # générateur de rapports PDF → /app/reports
│   └── rooms/         # réservation de salles → /app/rooms
├── templates/         # base, en-tête, composants (modale, badge source, switch langue)
└── static/            # app.css, app.js, vendor/ (Pico, HTMX, Alpine — aucun CDN)
data/                  # JSON de démo, jamais modifiés par l'app
tests/
```

### Ajouter un outil

1. Créer `app/tools/<id>/` avec `routes.py` (un `router`), `service.py` et `templates/`.
2. Ajouter une ligne dans `app/tools/registry.py` (identifiant, icône, rôles du plus faible au plus fort).
3. Ajouter ses textes dans `fr.json` et `en.json` (`tools.<id>.name`, `.short`, `.desc`, `roles.<id>.<rôle>`).

Le router est monté sous `/app/<id>`, les templates sont disponibles sous le préfixe `<id>/`, la tuile apparaît sur le portail et la colonne dans l'administration. Les routes se protègent avec `Depends(require_tool_role("<id>", "<rôle minimum>"))`.

### Repères

- **Droits** : uniquement dans `app/core/permissions.py`. Droit effectif = rôle le plus fort entre attributions directes et groupes. `TOOLBOX_ASSIGNMENT_MODE` (`groups`, `individual`, `both`) règle ce que l'admin propose ; en mode `groups`, l'onglet « Par personne » reste visible en lecture (accès effectif, statut superadmin) sans attribution directe.
- **Données** : chargées en mémoire au démarrage. Les réservations et l'activité ont des dates **relatives** (semaine courante, derniers mois) pour que la démo ait toujours l'air vivante ; le week-end, la « semaine courante » est la suivante.
- **Textes** : tout passe par `t()`. Un test vérifie que `fr.json` et `en.json` ont les mêmes clés.
- **Couleur d'accent** : variable `--accent` en haut de `app/static/app.css`.
- **PDF** : le même gabarit Jinja (`app/tools/reports/templates/documents/`) sert à l'aperçu dans la page et au PDF.

### Dépendances

Celles de la spec (FastAPI, Jinja2, WeasyPrint, Babel, uv, pytest) plus trois dépendances techniques : `itsdangerous` (cookie de session signé de Starlette), `python-multipart` (formulaires FastAPI) et `httpx` (client de test, en dev seulement). Côté front : Pico CSS 2.1, HTMX 2.0 et Alpine.js 3, figés dans `app/static/vendor/`.
