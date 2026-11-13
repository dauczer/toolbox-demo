# SPEC — Toolbox (démo + landing)

> Version 1 — 2026-11-13. Spec à donner telle quelle à Claude Code.
> But : une démo **crédible et jetable**, qui sert aussi de **boilerplate** pour la vraie Toolbox. On ne sur-architecture pas.

## 1. Contexte produit

**Toolbox** est une webapp **déployée chez le client** (sur son serveur, accessible seulement via son VPN, connexion par e-mail du domaine de l'entreprise). Elle donne accès, selon le rôle de chacun, à des outils internes.

Cette démo sert à :
1. être montrée en entretien de découverte (Alex la pilote en live) ;
2. être testée par Alex lui-même ;
3. servir de base de code réutilisable plus tard.

Cible : **générique** (PME / ETI, tous secteurs). Entreprise fictive : **Acme**, domaine `acme.example`.

**Règle absolue** : rien d'Agicap n'est réutilisé (ni code, ni schéma, ni doc). Tout est écrit de zéro.

## 2. Périmètre

### Dans la démo
| Élément | Statut |
|---|---|
| Landing page de présentation (texte, pas de capture, pas de formulaire) | fonctionnel |
| Connexion simulée + changement de compte en un clic | fonctionnel |
| Portail : tuiles des outils selon les droits | fonctionnel |
| Administration des accès (superadmin) : groupes, rôles par outil, individuel | fonctionnel |
| Outil 1 : **Générateur de rapports PDF** | fonctionnel |
| Outil 2 : **Réservation de salles** | fonctionnel |
| Tuile « Bientôt » : Annuaire | non cliquable (modale « bientôt ») |
| Tuile « Bientôt » : Demandes de congés | non cliquable (modale « bientôt ») |
| Popups « Source des données » sur chaque écran de données | fonctionnel |
| i18n fr / en (switch + `?lang=fr|en`) | fonctionnel |

### Hors scope (ne pas faire)
- Vraie authentification (magic link, SSO, OAuth), envoi d'e-mails.
- Base de données. Tout part de fichiers JSON.
- Direction artistique : style **sobre**, une refonte viendra plus tard.
- CI/CD, déploiement, multi-tenant, monitoring.
- Capture de leads sur la landing.

## 3. Stack

| Choix | Pourquoi |
|---|---|
| **Python 3.12 + FastAPI** | Alex est à l'aise en Python ; le projet de référence qui sera audité est en Python ; FastAPI est simple, typé, et tient la route en prod. |
| **Jinja2 (rendu serveur) + HTMX + Alpine.js** | Pas de build front, pas de Node. HTMX pour les interactions (réserver, changer un rôle), Alpine pour les modales et le switch de langue. |
| **Pico CSS** (fichier unique) | Sobre par défaut, sans DA, sans build. Une petite feuille `app.css` en plus pour les modales et la grille du planning. |
| **WeasyPrint** | HTML + CSS → PDF. On réutilise Jinja pour les gabarits de rapports. |
| **uv** | Gestion des dépendances et du venv, rapide. |
| **Docker + docker compose** | C'est la forme de livraison chez un client (une image, un `docker compose up`). Évite aussi d'installer les dépendances système de WeasyPrint sur le Mac. |
| **pytest** | Tests sur les permissions, l'i18n, la génération PDF. |

**Contrainte on-premise** : aucun appel à un CDN. HTMX, Alpine et Pico sont **copiés dans `app/static/vendor/`** (le serveur d'un client n'a pas forcément Internet).

Lancement attendu :
```bash
docker compose up          # http://localhost:8000
# ou en local
uv sync && uv run uvicorn app.main:app --reload
```
(En local sur macOS, WeasyPrint demande `brew install pango` : le noter dans le README.)

## 4. Structure du dépôt

Un seul dépôt, une seule app FastAPI. La landing est isolée dans son propre module pour pouvoir la sortir plus tard (site public séparé) sans toucher au produit.

```
toolbox-demo/
├── CLAUDE.md
├── SPEC.md
├── README.md
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── main.py               # crée l'app, monte les routers, middlewares
│   ├── config.py             # réglages (nom du produit, domaine, mode d'attribution…)
│   ├── i18n/
│   │   ├── __init__.py       # t(), résolution de la langue
│   │   ├── fr.json
│   │   └── en.json
│   ├── core/
│   │   ├── auth.py           # connexion simulée, utilisateur courant
│   │   ├── permissions.py    # calcul des droits effectifs
│   │   ├── store.py          # état en mémoire chargé depuis data/, reset
│   │   └── datasources.py    # interface DataSource + JsonSource
│   ├── landing/              # site de présentation  → route /
│   │   ├── routes.py
│   │   └── templates/
│   ├── portal/               # connexion, tableau de bord, admin → /app
│   │   ├── routes.py
│   │   └── templates/
│   ├── tools/
│   │   ├── registry.py       # liste des outils (actifs + « bientôt »)
│   │   ├── reports/          # générateur PDF → /app/reports
│   │   │   ├── routes.py
│   │   │   ├── templates/    # écrans + gabarits PDF
│   │   │   └── service.py
│   │   └── rooms/            # réservation de salles → /app/rooms
│   │       ├── routes.py
│   │       ├── templates/
│   │       └── service.py
│   ├── templates/            # base.html, composants communs (modale, badge source, switch langue)
│   └── static/
│       ├── app.css
│       └── vendor/           # htmx, alpine, pico (fichiers figés)
├── data/                     # JSON de démo (voir §7)
└── tests/
```

**Un outil = un dossier** dans `app/tools/` avec son `routes.py`, ses templates, son `service.py`, et une entrée dans `registry.py`. Ajouter un outil ne doit rien demander d'autre. C'est le cœur du boilerplate.

## 5. Authentification (simulée)

- `/app/login` : un champ e-mail + bouton « Recevoir mon lien de connexion ». Si l'e-mail est un compte de démo (et finit par `@acme.example`), on connecte directement. Sinon : message « Seules les adresses @acme.example sont autorisées ».
- Sous le formulaire : **3 comptes de démo cliquables** (connexion en un clic).
- Badge ⓘ à côté du formulaire → modale « En production » : connexion par lien magique ou code envoyé par e-mail, restreinte au domaine de l'entreprise, ou SSO Google Workspace / Microsoft Entra ID ; l'application n'est joignable que depuis le VPN.
- Session : cookie signé (`SessionMiddleware` de Starlette) contenant l'id utilisateur.
- **Sélecteur « Voir en tant que »** dans l'en-tête, visible en permanence pendant la démo : change de compte sans repasser par le login. Indispensable pour montrer les rôles en live.
- Bouton « Réinitialiser la démo » (dans le menu utilisateur) : recharge l'état depuis `data/`.

### Comptes de démo
| Compte | Profil | Pour montrer |
|---|---|---|
| `claire.martin@acme.example` | Superadmin, DSI | Tout voir, gérer les accès |
| `karim.benali@acme.example` | Manager, groupe « Direction » + « Commercial » | Éditeur de rapports, gestionnaire des salles |
| `julie.robert@acme.example` | Employée, groupe « Commercial » | Lecture des rapports, réserve des salles |

Une dizaine d'autres utilisateurs (sans connexion rapide) peuplent l'admin et les plannings.

## 6. Droits d'accès

### Modèle
- **Superadmin** : un drapeau sur l'utilisateur. Voit tout, accède à `/app/admin`, donne et retire tous les droits.
- **Groupes** : un utilisateur appartient à 0..n groupes. Chaque groupe a une **origine** affichée en badge : `Google Workspace`, `Microsoft Entra ID` ou `Local`. En démo, tout est en JSON ; le badge et la modale expliquent qu'en prod les groupes et leurs membres sont synchronisés depuis l'annuaire du client.
- **Rôles par outil** : chaque outil déclare ses rôles, ordonnés du plus faible au plus fort.
  - Rapports : `viewer` (générer les rapports existants) < `editor` (+ créer / modifier un gabarit, voir toutes les entités)
  - Salles : `user` (réserver, annuler ses réservations) < `manager` (+ gérer les salles, annuler n'importe quelle réservation)
- **Attribution** : `(sujet, outil, rôle)` où sujet = un groupe **ou** un utilisateur.
- **Droit effectif** d'un utilisateur sur un outil = le rôle le plus fort parmi ses attributions directes et celles de ses groupes. Pas d'attribution = pas d'accès = la tuile n'apparaît pas.
- **Mode d'attribution** (`config.ASSIGNMENT_MODE`) : `groups`, `individual` ou `both` (défaut démo : `both`). C'est un choix par client ; l'admin masque l'onglet inutile.

Toute la logique tient dans `core/permissions.py` (fonctions pures, testées). Les routes utilisent une dépendance FastAPI `require_tool_role(tool_id, min_role)`.

### Écran d'administration (`/app/admin`, superadmin seulement)
L'ergonomie compte : c'est l'écran qui vend le produit à un DSI.
1. **Onglet « Par groupe »** : tableau groupes × outils. Chaque cellule = un menu déroulant (`—`, puis les rôles de l'outil). Changement immédiat via HTMX, toast de confirmation.
2. **Onglet « Par personne »** : liste filtrable des utilisateurs (recherche par nom / e-mail). Pour chaque personne : ses groupes (badges), ses attributions directes (modifiables), et une colonne **« Accès effectif »** qui indique d'où vient le droit (« editor, via Direction »).
3. Case « Superadmin » sur chaque personne (on ne peut pas se retirer son propre statut).
4. Badge ⓘ « Source des groupes » → modale (voir §8).

## 7. Données (JSON)

Fichiers dans `data/`, chargés au démarrage par `core/store.py` dans un état **en mémoire**. Les modifications (réservations, droits) vivent en mémoire jusqu'au redémarrage ou au bouton « Réinitialiser la démo ». On n'écrit jamais dans les JSON.

```
data/
├── users.json          # id, email, first_name, last_name, job_title, department, is_superadmin
├── groups.json         # id, name, source (google|entra|local), member_ids
├── assignments.json    # subject_type (group|user), subject_id, tool_id, role
├── reports/
│   ├── templates.json  # gabarits disponibles (id, nom fr/en, paramètres)
│   └── activity.json   # données métier fictives : sites, mois, CA, commandes, effectifs…
└── rooms/
    ├── rooms.json      # id, nom, étage, capacité, équipements
    └── bookings.json   # réservations de la semaine en cours (dates relatives, voir ci-dessous)
```

- Les dates des réservations sont **relatives** (« lundi de la semaine courante, 10h ») pour que la démo ait toujours l'air vivante, quel que soit le jour.
- Données réalistes mais clairement fictives. Aucun nom d'entreprise réelle.
- `core/datasources.py` définit une interface minimale (`DataSource.load(name) -> list[dict]`) avec **une seule** implémentation : `JsonSource`. Les sources de prod ne sont **pas** codées, seulement décrites dans les modales.

## 8. Popups « Source des données »

Sur chaque écran qui affiche des données (portail, admin, rapports, salles), un petit badge discret en haut à droite : `ⓘ Source : fichier de démo`. Au clic, une **modale élégante** (Alpine, fond flouté, fermeture par Échap / clic extérieur) :

- **Ce que vous voyez** : d'où viennent ces données dans la démo.
- **En production** : les connecteurs possibles pour cet écran, sous forme de cartes avec une icône simple :
  - Groupes / utilisateurs : Google Workspace, Microsoft Entra ID, LDAP / Active Directory.
  - Données des rapports : PostgreSQL / SQL Server / MySQL, BigQuery / Snowflake, fichiers CSV / Excel déposés (SFTP, SharePoint, Google Drive), API REST de l'outil métier.
  - Salles : Google Calendar / Outlook (ressources de salle), ou base interne.
- **Ce qui ne bouge pas** : « Les données restent chez vous : Toolbox tourne sur votre serveur, derrière votre VPN. »

Le contenu de chaque modale vient d'un dictionnaire par écran, traduit fr / en. Un seul composant Jinja `source_badge(screen_id)` réutilisé partout.

## 9. Outil 1 — Générateur de rapports PDF (`/app/reports`)

Parcours :
1. Liste des gabarits disponibles (2 en démo) :
   - **Rapport d'activité mensuel** : par site et par mois. KPI (CA, commandes, panier moyen, évolution vs mois précédent), un tableau, un graphique en barres **en HTML/CSS** (pas de lib graphique).
   - **Attestation employeur** (RH) : choisir un employé → document d'une page avec en-tête Acme, texte, date, signature fictive.
2. Formulaire de paramètres (site + mois, ou employé). Les choix possibles dépendent du rôle : `viewer` ne voit que les sites de son département ; `editor` voit tout.
3. **Aperçu HTML** dans la page (HTMX), puis bouton « Télécharger le PDF » (WeasyPrint, même gabarit Jinja).
4. `editor` seulement : bouton « Modifier le gabarit » qui ouvre une modale « Bientôt : éditeur de gabarits » (on montre la vision sans la coder).

Le PDF doit être propre : en-tête avec logo texte « Acme », pied de page avec date de génération et « Généré par Toolbox », numéros de page.

## 10. Outil 2 — Réservation de salles (`/app/rooms`)

- **Vue semaine** (lundi → vendredi, 8h → 19h, créneaux de 30 min) : salles en colonnes ou en onglets, réservations en blocs. Navigation semaine précédente / suivante.
- Clic sur un créneau libre → modale : salle, début, durée (30 min à 4 h), objet. Validation → le bloc apparaît (HTMX). Refus si conflit, avec message clair.
- Clic sur une réservation : détail. Bouton « Annuler » si c'est la mienne (`user`) ou si je suis `manager`.
- Filtres : capacité minimale, équipement (écran, visio, tableau blanc).
- `manager` : onglet « Gérer les salles » (ajouter, renommer, désactiver une salle).
- 5 salles de démo, une vingtaine de réservations dans la semaine.

## 11. Portail (`/app`)

- En-tête : nom du produit (`config.PRODUCT_NAME = "Toolbox"`), sélecteur « Voir en tant que », switch FR / EN, menu utilisateur (réinitialiser, se déconnecter).
- Accueil : « Bonjour Julie » + **grille de tuiles** : seulement les outils accessibles, avec le rôle affiché en petit (« Lecteur »). Les deux tuiles « Bientôt » sont toujours visibles, grisées ; clic → modale courte décrivant l'outil.
- Superadmin : une tuile ou un lien « Administration ».
- Accès direct à l'URL d'un outil sans droit → page 403 propre (« Vous n'avez pas accès à cet outil. Contactez votre administrateur. »).

## 12. Landing page (`/`)

Page unique, sobre, **sans capture d'écran ni formulaire**. Sections :
1. Accroche : « Vos outils internes, sur votre serveur, en une seule page. » + sous-titre + bouton « Voir la démo » → `/app/login`.
2. Le problème : outils dispersés, fichiers Excel, demandes à l'IT, données sensibles envoyées dans des SaaS.
3. Comment ça marche : 3 étapes (installé chez vous, connexion avec l'e-mail de l'entreprise, chacun voit ses outils).
4. Les outils : rapports PDF, salles, + « bientôt » annuaire, congés.
5. Sécurité : hébergé chez vous, derrière votre VPN, vos données ne sortent pas, accès par groupe.
6. Pied de page : nom du produit, contact (texte seulement, pas de lien mailto pour l'instant).

Tous les textes passent par l'i18n. Le contenu est provisoire : il doit être facile à réécrire (un bloc de template par section).

## 13. i18n

- Deux langues : `fr` (défaut) et `en`. Dictionnaires plats `app/i18n/fr.json` / `en.json`, clés en notation pointée (`portal.welcome`).
- Fonction `t(key, **kwargs)` exposée comme global Jinja. Une clé manquante affiche la clé et log un warning.
- **Résolution de la langue**, dans cet ordre : paramètre `?lang=fr|en` → cookie `lang` → en-tête `Accept-Language` → `fr`. Quand `?lang=` est présent, on pose le cookie.
- Switch FR / EN dans l'en-tête (landing et portail) : recharge la page courante avec `?lang=` en conservant le chemin et les autres paramètres.
- Les PDF sont générés dans la langue courante. Les dates sont formatées selon la langue (Babel).
- Un test vérifie que `fr.json` et `en.json` ont exactement les mêmes clés.

## 14. Design

- Pico CSS, thème clair, une couleur d'accent neutre (bleu ardoise) définie en variable CSS pour la changer en une ligne.
- Responsive correct (la démo peut être montrée sur une tablette) sans y passer du temps.
- Modales : composant unique dans `templates/components/modal.html`.
- Pas d'images, pas d'illustrations. Icônes : quelques SVG inline simples.

## 15. Tests (minimum)

- `permissions` : droit effectif via groupe, via attribution directe, le plus fort l'emporte, aucun droit, superadmin.
- `i18n` : mêmes clés dans les deux langues, ordre de résolution de la langue.
- `rooms` : refus d'une réservation en conflit, annulation selon le rôle.
- `reports` : le PDF se génère (octets non vides, commence par `%PDF`).
- Routes : un `viewer` reçoit 403 sur une action `editor` ; un non connecté est redirigé vers le login.

## 16. Ordre de réalisation

1. Squelette : FastAPI, Docker, uv, base.html, Pico/HTMX/Alpine vendorisés, i18n + switch. → la page `/` s'affiche en fr et en.
2. `store` + JSON + auth simulée + « Voir en tant que » + portail avec tuiles.
3. `permissions` + tests + écran d'admin.
4. Outil salles.
5. Outil rapports + PDF.
6. Popups « Source des données » partout.
7. Landing.
8. README (lancer, se connecter, scénario de démo de 5 minutes).

À chaque étape : l'app tourne et les tests passent.

## 17. Scénario de démo (à mettre dans le README)

1. Landing → « Voir la démo ».
2. Connexion avec Julie (employée) : 2 outils, rôle lecteur. Génère un rapport de son site, réserve une salle.
3. « Voir en tant que » Karim (manager) : voit tous les sites, gère les salles.
4. « Voir en tant que » Claire (superadmin) : admin → donne l'outil Rapports en `editor` au groupe Commercial → retour sur Julie, ça a changé.
5. Ouvrir une popup « Source des données » : « chez vous, ce serait votre BigQuery / votre Entra ID ».
6. Passer en anglais.
