# SPEC — Toolbox (démo + landing)

> Version 2 — 2026-12-08. Remplace la v1 du 2026-11-13 (rapports + salles, style sobre).
> Changements : Toolbox devient une **offre pour PME** ; les outils de la démo sont **Rapports PDF personnalisables** et **Collecte de documents avec relances** (les salles sont retirées) ; la démo et la landing passent d'un style sobre à un rendu **très soigné**, avec visite guidée.
> But inchangé : une démo **crédible et jetable**, qui sert aussi de **boilerplate** pour la vraie Toolbox. On ne sur-architecture pas.

## 1. Contexte produit

**Toolbox** est une offre pour les **PME (20 à 100 personnes, sans DSI)** : un portail d'outils internes qui **suppriment des tâches répétitives**, branché sur les données de l'entreprise. Chacun y voit, selon son rôle, les outils auxquels il a droit.

L'offre a trois étages :
1. un **socle** en abonnement : hébergement, comptes, droits, maintenance ;
2. des **outils réutilisables** d'un client à l'autre, qu'on paramètre au lieu de les redévelopper (collecte de documents, rapports PDF, suivi des échéances…) ;
3. du **sur-mesure** en prestation, à côté.

Livraison (vraie version, pas la démo) : hébergé par Toolbox, une instance par client sur un serveur européen (mode A), ou installé chez le client avec la même image Docker (mode B). Connexion avec le compte Google ou Microsoft de l'entreprise, ou par lien envoyé par e-mail. VPN possible mais optionnel.

Cette démo sert à :
1. être montrée en entretien de découverte (Alex la pilote en live) **ou laissée en libre accès** à un prospect, qui doit la comprendre seul grâce à la visite guidée ;
2. être testée par Alex lui-même ;
3. servir de base de code réutilisable plus tard.

Entreprise fictive : **Acme Bâtiment**, PME du BTP de 80 personnes, 3 agences (Lyon, Grenoble, Annecy), domaine `acme.example`. Elle travaille avec une quarantaine de sous-traitants, ce qui rend la collecte de documents parlante.

**Règle absolue** : rien d'Agicap n'est réutilisé (ni code, ni schéma, ni doc). Tout est écrit de zéro.

## 2. Périmètre

### Dans la démo
| Élément | Statut |
|---|---|
| Landing page qui explique tout le projet (voir §12) | fonctionnel |
| Visite guidée + panneau « Guide de la démo » (voir §13) | fonctionnel |
| Connexion simulée + changement de compte en un clic | fonctionnel (existe) |
| Portail : tuiles des outils selon les droits | fonctionnel (existe, à restyler) |
| Administration des accès (superadmin) | fonctionnel (existe, à restyler) |
| Outil 1 : **Rapports PDF**, gabarits personnalisables par formulaire, données JSON ou fichier déposé | fonctionnel |
| Outil 2 : **Collecte de documents** auprès de tiers, avec relances | fonctionnel |
| Portail externe du tiers : lien personnel, dépôt de fichiers sans compte | fonctionnel |
| Boîte d'envoi simulée (les e-mails qui seraient partis) | fonctionnel |
| Horloge de démo « Avancer de 30 jours » pour déclencher les relances | fonctionnel |
| Tuiles « Bientôt » : Suivi des échéances, Consolidation de fichiers Excel, Annuaire | non cliquables (modale « bientôt ») |
| Popups « Source des données » sur chaque écran de données | fonctionnel (existe, contenus à revoir) |
| i18n fr / en (switch + `?lang=fr|en`) | fonctionnel (existe) |

### Retiré par rapport à la v1
- L'outil **Réservation de salles** (code, données, tests, textes i18n) et la tuile « Demandes de congés ». Raison : des outils spécialisés font déjà très bien ce travail, ils ne vendent pas l'offre.

### Hors scope (ne pas faire)
- Vraie authentification (OIDC, lien magique), **envoi réel d'e-mails** : tout passe par la boîte d'envoi simulée.
- **Aucun appel à une IA.** La vérification automatique des documents est seulement décrite (« En production ») dans une modale.
- Base de données : tout part de fichiers JSON, l'état modifié vit en mémoire.
- Éditeur de gabarits HTML : la personnalisation se fait par formulaire, les gabarits sur mesure sont une prestation.
- CI/CD, déploiement, multi-instance, monitoring, capture de leads sur la landing.

## 3. Stack

| Choix | Pourquoi |
|---|---|
| **Python 3.12 + FastAPI** | Inchangé. |
| **Jinja2 (rendu serveur) + HTMX + Alpine.js** | Inchangé. Pas de build front, pas de Node. |
| **CSS maison** (remplace Pico) | Pico donne un rendu « formulaire par défaut » qui ne peut pas être « vraiment beau » sans le combattre. On écrit un petit design system en CSS natif moderne (variables, nesting, `:has()`, container queries), découpé en fichiers sans build. Pico est retiré de `vendor/`. |
| **WeasyPrint** | Inchangé : HTML + CSS → PDF, mêmes gabarits Jinja. |
| **openpyxl** (nouvelle dépendance) | Lire un fichier Excel déposé pour alimenter un rapport. Python pur, licence MIT. C'est le cas d'usage qu'Alex a rencontré : des rapports faits à partir d'exports Excel. Le CSV passe par le module `csv` standard. |
| **Polices auto-hébergées** | Inter (texte) et une police de titres à caractère (ex. Instrument Serif ou Fraunces), licence OFL, fichiers `woff2` dans `app/static/vendor/fonts/`. |
| **uv, Docker + docker compose, pytest** | Inchangé. |

Les liens personnels des tiers sont signés avec **itsdangerous**, déjà présent (dépendance de la session Starlette).

**Animations sans librairie** : transitions et `@keyframes` CSS, **View Transitions API** pour les changements de page et les remplacements HTMX (`htmx.config.globalViewTransitions = true`), animations liées au défilement via `animation-timeline: view()` avec repli `IntersectionObserver` pour les navigateurs qui ne le gèrent pas. Pas de GSAP, pas de Lottie. Si une animation demande vraiment une librairie, la proposer avant de l'ajouter.

**Contrainte inchangée** : aucun appel à un CDN, tout est dans `app/static/vendor/`.

Lancement attendu :
```bash
docker compose up          # http://localhost:8000
# ou en local
uv sync && uv run uvicorn app.main:app --reload
```

## 4. Structure du dépôt

Seuls les changements par rapport à la v1 sont commentés.

```
app/
├── main.py
├── config.py                 # + DEMO_TODAY (date de référence de l'horloge de démo)
├── i18n/
├── core/
│   ├── auth.py
│   ├── permissions.py
│   ├── store.py              # + décalage de l'horloge de démo, reset
│   ├── clock.py              # NOUVEAU : today() = date réelle + décalage de démo
│   ├── outbox.py             # NOUVEAU : boîte d'envoi simulée (send() ajoute un e-mail en mémoire)
│   └── datasources.py        # + CsvSource / ExcelSource pour les fichiers déposés
├── landing/                  # → /   (refondue, voir §12)
├── portal/                   # → /app (restylé) + /app/outbox
├── public/                   # NOUVEAU : pages sans connexion → /p/<token> (portail du tiers)
├── tools/
│   ├── registry.py
│   ├── reports/              # → /app/reports (étendu, voir §9)
│   └── collect/              # NOUVEAU → /app/collect (voir §10)
│       ├── routes.py
│       ├── service.py        # statuts, règles de relance, validation
│       └── templates/
├── templates/
│   ├── components/           # modal, source_badge, lang_switch + toast, status_pill, empty_state, tour
│   └── ...
└── static/
    ├── css/                  # tokens.css, base.css, components.css, landing.css, app.css, motion.css
    ├── js/                   # app.js, tour.js, reveal.js (petits scripts, pas de framework)
    └── vendor/               # htmx, alpine, fonts/
```

`tools/rooms/` et `data/rooms/` sont supprimés.

**Un outil = un dossier** dans `app/tools/` + une entrée dans `registry.py`. Le portail externe du tiers vit dans `app/public/` parce qu'il est hors connexion, mais sa logique reste dans `tools/collect/service.py`.

## 5. Authentification (simulée)

Inchangée sur le fond (login par e-mail du domaine, 3 comptes en un clic, « Voir en tant que », « Réinitialiser la démo »). Deux mises à jour :

- La modale « En production » décrit la vraie version : boutons « Se connecter avec Google » et « Se connecter avec Microsoft », réservés au domaine de l'entreprise ; lien de connexion par e-mail en secours ; VPN ou restriction d'adresses IP en option.
- L'écran de login est restylé (voir §14) et rappelle en une phrase qu'il s'agit d'une démo.

### Comptes de démo
| Compte | Profil | Pour montrer |
|---|---|---|
| `claire.martin@acme.example` | Superadmin, dirigeante | Tout voir, gérer les accès |
| `karim.benali@acme.example` | Conducteur de travaux, groupes « Direction » + « Travaux » | Rapports `editor`, Collecte `manager` |
| `julie.robert@acme.example` | Assistante administrative, groupe « Administratif » | Rapports `viewer`, Collecte `reviewer` |

Une dizaine d'autres utilisateurs peuplent l'admin. Groupes de démo : Direction, Travaux, Administratif, Finance, Agence Grenoble, Agence Annecy.

## 6. Droits d'accès

Modèle inchangé (superadmin, groupes avec origine, rôles par outil, attribution groupe ou personne, droit effectif = rôle le plus fort, `ASSIGNMENT_MODE`). Toute la logique reste dans `core/permissions.py`.

Rôles des outils :
- **Rapports** : `viewer` (générer les rapports, sur les agences de son département) < `editor` (+ personnaliser les gabarits, déposer un fichier de données, voir toutes les agences).
- **Collecte** : `viewer` (voir le tableau de bord et les documents) < `reviewer` (+ valider ou refuser un document, relancer à la main) < `manager` (+ gérer les tiers, les types de documents, les exigences et les règles de relance).

L'écran d'administration ne change pas de fonctionnement ; il est restylé. Les attributions de démo sont réécrites pour les deux outils.

## 7. Données (JSON)

Toujours chargées au démarrage dans un état **en mémoire**, jamais réécrites. Les fichiers déposés (Excel des rapports, documents des tiers) restent en mémoire, limités à 5 Mo, et disparaissent au redémarrage ou au reset.

```
data/
├── users.json
├── groups.json
├── assignments.json
├── reports/
│   ├── templates.json      # gabarits + paramètres de personnalisation par défaut (§9)
│   ├── activity.json       # activité fictive par agence et par mois (CA, chantiers, heures…)
│   └── samples/
│       └── suivi-chantiers.xlsx   # fichier d'exemple à télécharger puis déposer
└── collect/
    ├── document_types.json # id, nom fr/en, durée de validité en mois (null = permanent), formats acceptés
    ├── profiles.json       # types de tiers (sous-traitant gros œuvre, électricien, intérim…) → documents exigés
    ├── third_parties.json  # id, raison sociale, SIRET fictif, contact (nom, e-mail), profil
    ├── submissions.json    # dépôts existants : tiers, type, date de dépôt, date d'expiration, statut
    └── reminders.json      # règles de relance (voir §10)
```

- Les dates sont **relatives** à la date du jour (« déposé il y a 5 mois, expire dans 12 jours ») pour que la démo ait toujours l'air vivante.
- Le jeu de démo de la collecte : une douzaine de tiers, répartis pour que le tableau de bord soit parlant (environ 60 % à jour, 25 % avec un document qui expire bientôt, 15 % avec un document manquant ou expiré), et 2 ou 3 documents « à valider ».
- Données réalistes mais clairement fictives. Aucun nom d'entreprise réelle, SIRET au format valide mais inventés.

## 8. Popups « Source des données »

Composant et principe inchangés. Contenus par écran :
- **Groupes / utilisateurs** : Google Workspace, Microsoft Entra ID.
- **Rapports** : base de données de l'outil métier (PostgreSQL, SQL Server, MySQL), fichiers Excel ou CSV sur SharePoint / Google Drive / dossier partagé, API REST d'un logiciel (ERP, logiciel de devis, paie).
- **Collecte** : fichiers stockés sur le serveur de l'instance (ou le stockage du client en mode B), e-mails envoyés depuis l'adresse de l'entreprise, liste des tiers importée depuis la comptabilité ou un fichier Excel. **En option : vérification automatique par IA** du document déposé (bon type, date de validité, numéro SIRET qui correspond).
- **Ce qui ne bouge pas** : « Vos données restent en Europe, dans une instance qui n'est qu'à vous, ou sur votre propre serveur. »

## 9. Outil 1 — Rapports PDF (`/app/reports`)

L'idée à faire passer : **« vos documents récurrents sortent tout seuls, à vos couleurs, à partir de vos données »**.

### Gabarits de démo
1. **Rapport d'activité mensuel** (par agence) : KPI (CA, chantiers en cours, heures, évolution vs mois précédent), un tableau, un graphique en barres en HTML/CSS.
2. **Attestation employeur** (RH) : choisir un salarié → document d'une page.
3. **Synthèse de chantiers** : alimentée par un **fichier Excel ou CSV déposé** (colonnes attendues documentées dans l'écran, fichier d'exemple téléchargeable). Montre le cas « on part de vos exports ».

### Parcours « générer » (`viewer` et plus)
1. Liste des gabarits en cartes, avec une miniature HTML du document.
2. Paramètres (agence + mois, salarié, ou fichier déposé). Les choix dépendent du rôle.
3. **Aperçu HTML** à droite, mis à jour en direct (HTMX), puis « Télécharger le PDF ».

### Parcours « personnaliser » (`editor`)
Un écran en deux colonnes : formulaire à gauche, **aperçu en direct** à droite (rafraîchi à chaque changement, avec une transition douce).
- **Identité** : logo (fichier image déposé, ou logo texte), couleur principale (sélecteur + 6 couleurs proposées), police des titres (3 choix).
- **Textes** : titre du document, paragraphe d'introduction, mentions de pied de page, signataire (nom, fonction).
- **Contenu** : sections affichées ou masquées (KPI, tableau, graphique, commentaire), ordre des sections (glisser-déposer simple ou flèches haut / bas), colonnes du tableau.
- Boutons « Enregistrer » (en mémoire), « Revenir aux réglages par défaut ».
- Encart « Besoin d'un gabarit entièrement sur mesure ? C'est une prestation » (texte seulement).

Les réglages sont stockés par gabarit dans l'état en mémoire et appliqués au PDF comme à l'aperçu (variables CSS injectées dans le gabarit Jinja).

### Qualité du PDF
En-tête avec logo, pied de page avec date de génération et « Généré par Toolbox », numéros de page, typographie soignée. Un PDF moche ruine la démo.

## 10. Outil 2 — Collecte de documents (`/app/collect`)

L'idée à faire passer : **« les documents arrivent sans courir après »**.

### Concepts
- **Type de document** : attestation URSSAF (validité 6 mois), extrait Kbis (3 mois), attestation d'assurance décennale (12 mois), RIB (permanent), liste des salariés étrangers (6 mois).
- **Profil de tiers** : la liste des documents exigés pour un type de tiers.
- **Tiers** : une entreprise externe, avec un contact et un profil.
- **Dépôt** : un fichier déposé pour un type de document, avec une date d'expiration et un statut `pending` (à valider) → `accepted` ou `rejected` (avec motif).
- **Statut d'un tiers**, calculé dans `service.py` (fonction pure, testée) :
  - **rouge** : un document exigé manque, est expiré ou a été refusé sans nouveau dépôt ;
  - **orange** : un document expire dans moins de 30 jours, ou attend une validation ;
  - **vert** : tout est valide.

### Écrans internes
1. **Tableau de bord** : compteurs animés (à jour / bientôt / manquant), puis la liste des tiers avec leur pastille de statut et une **mini-matrice** documents × état. Filtres par statut et par profil, recherche.
2. **Fiche d'un tiers** : ses documents (aperçu du fichier, dates, statut), **historique** (invitation, relances, dépôts, validations), boutons :
   - « Copier le lien de dépôt » et **« Ouvrir le portail du tiers »** (nouvel onglet) : c'est le moment clé de la démo ;
   - « Relancer maintenant » (`reviewer`) ;
   - « Valider » / « Refuser avec un motif » sur chaque dépôt en attente (`reviewer`).
3. **À valider** : la file des dépôts en attente, traitable à la suite.
4. **Réglages** (`manager`) : tiers (ajouter, modifier, désactiver), types de documents, profils, règles de relance.
5. Badge ⓘ « Vérification automatique » → modale qui décrit l'option IA de la vraie version, sans appel réel.

### Portail externe du tiers (`/p/<token>`)
Comment ça marche, et pourquoi c'est possible dans notre stack : c'est une **page publique de l'application, hors connexion**, dont l'adresse contient un **jeton signé** (itsdangerous) qui identifie le tiers. Qui a le lien peut déposer, et seulement pour ce tiers. Pas de compte à créer.
- La page est aux couleurs d'Acme (réglages d'identité des rapports réutilisés), pas à celles de Toolbox, avec la mention « Propulsé par Toolbox ».
- Elle liste les documents demandés avec leur état : « à fournir », « expire le… », « reçu, en cours de vérification », « refusé : motif ».
- Dépôt par glisser-déposer ou sélection (PDF, JPG, PNG, 5 Mo max), saisie de la date d'expiration si le type en a une, barre de progression et confirmation animée.
- Jeton invalide ou modifié → page d'erreur propre. En production, le jeton expire et peut être révoqué (dit dans la modale « En production », pas codé).
- La page est utilisable sur téléphone : c'est souvent là qu'un artisan dépose.

### Relances et horloge de démo
- Règles par défaut (`reminders.json`, modifiables par le `manager`) : invitation à l'ajout du tiers ; relance à J+7 et J+14 si un document manque ; rappel 30 jours et 7 jours avant expiration ; alerte interne au `manager` quand un document expire.
- `service.run_reminders(today)` calcule les e-mails dus et les envoie dans la **boîte d'envoi simulée** (`core/outbox.py`), sans doublon.
- **Horloge de démo** : un bouton « Avancer de 30 jours » (menu utilisateur et panneau Guide) décale `clock.today()`, relance `run_reminders`, et affiche un toast « 4 relances envoyées ». Le tableau de bord change de couleurs. « Réinitialiser la démo » remet l'horloge à zéro.

### Boîte d'envoi simulée (`/app/outbox`)
Accessible depuis l'en-tête (icône enveloppe avec un compteur). Liste des e-mails « envoyés » : destinataire, objet, date de démo, et le **rendu du mail** tel que le tiers le recevrait (HTML, aux couleurs d'Acme, avec le lien de dépôt cliquable). Bandeau : « Démo : aucun e-mail n'est réellement envoyé. »

## 11. Portail (`/app`)

Fonctionnement inchangé (tuiles selon les droits, rôle affiché, tuiles « Bientôt », lien Administration, 403 propre). Ajouts :
- Accueil : en plus des tuiles, un bandeau d'**activité récente** (« 3 documents reçus cette semaine », « 12 rapports générés ce mois-ci ») qui donne vie au portail.
- En-tête : icône de la boîte d'envoi, bouton « Guide de la démo ».
- Tuiles « Bientôt » : Suivi des échéances, Consolidation de fichiers Excel, Annuaire, chacune avec une modale qui décrit le cas d'usage en 3 lignes.

## 12. Landing page (`/`)

Elle doit **expliquer tout le projet** à un dirigeant de PME qui ne connaît rien, et donner envie d'ouvrir la démo. Page unique, longue, très soignée. **Pas de capture d'écran figée** : les visuels sont des **maquettes vivantes en HTML/CSS** du produit (mêmes composants que l'app), animées.

Sections :
1. **Accroche** : promesse centrée sur les tâches répétitives (ex. « Vos tâches répétitives, automatisées. Vos outils internes, au même endroit. ») + sous-titre + boutons « Voir la démo » et « Comment ça marche ». Visuel : la maquette du portail, dont les tuiles apparaissent une à une.
2. **Le problème** : ce que vivent les PME (relancer des documents par mail, refaire le même rapport chaque mois dans Excel, des fichiers partout). Chiffres présentés comme des exemples, pas comme des statistiques.
3. **Deux histoires, deux outils phares** :
   - **Collecte** : animation qui raconte « demande envoyée → relance automatique → document reçu → validé », avec une matrice qui passe du rouge au vert.
   - **Rapports** : animation « vos données (tableau Excel) → gabarit à vos couleurs → PDF ».
4. **Ce qu'on peut automatiser chez vous** : grille d'exemples (suivi des échéances, consolidation de fichiers Excel, onboarding d'un salarié, annuaire, demandes internes…). Message : « vous n'y aviez peut-être pas pensé ».
5. **L'offre** : les trois étages (socle en abonnement, outils paramétrables, sur-mesure en prestation). Pas de prix tant que le pricing n'est pas décidé.
6. **Comment ça marche** : 3 étapes (on échange sur vos tâches, on paramètre vos outils, votre équipe se connecte avec son compte Google ou Microsoft).
7. **Sécurité et données** : instance dédiée hébergée en Europe ou installée chez vous, accès par rôle, sauvegardes, aucune donnée revendue.
8. **FAQ** courte (4 à 6 questions : « et si j'ai déjà un outil ? », « combien de temps pour démarrer ? », « mes données ? »…).
9. **Appel final** : « Voir la démo » + contact (texte seulement).

Tous les textes passent par l'i18n, un bloc de template par section pour pouvoir réécrire facilement. Navigation fixe qui se compacte au défilement, ancres vers les sections.

## 13. Visite guidée et panneau « Guide de la démo »

But : qu'un prospect seul comprenne la démo en 3 minutes, et qu'Alex ait un fil conducteur en live.

### Panneau « Guide de la démo »
- Bouton flottant en bas à droite sur toutes les pages `/app` (et le portail du tiers), qui ouvre un panneau latéral.
- Contenu : le **scénario de démo** (§17) sous forme de liste d'étapes cochables, chaque étape avec une phrase d'explication et un bouton « Y aller » (change de compte si besoin, puis navigue). Les étapes se cochent seules quand l'action est faite (ex. un document déposé) ; l'état est gardé dans `localStorage`.
- Raccourcis : « Avancer de 30 jours », « Ouvrir la boîte d'envoi », « Réinitialiser la démo ».

### Visite guidée (bulles)
- Composant maison `tour.js` (Alpine, environ 150 lignes, pas de librairie) : le reste de la page s'assombrit, l'élément visé est mis en avant, une bulle explique, avec « Suivant », « Précédent », « Passer » et un indicateur d'étape. Navigation au clavier, Échap pour quitter.
- Une visite par écran clé (portail, tableau de bord de la collecte, portail du tiers, personnalisation d'un gabarit, administration), déclenchée automatiquement **à la première visite** de l'écran, relançable depuis le panneau.
- Les étapes sont déclarées dans le template de l'écran (attributs `data-tour-step`, `data-tour-text` avec une clé i18n) : ajouter une étape ne demande pas de JS.

## 14. Design

Objectif : que le site soit **vraiment beau**, au niveau d'un bon SaaS récent, tout en restant léger.

- **Design system en CSS** (`static/css/tokens.css`) : couleurs (une couleur de marque, neutres chauds, couleurs de statut vert / orange / rouge accessibles), échelle typographique, espacements, rayons, ombres, durées et courbes d'animation. Changer la couleur de marque = une variable.
- **Typographie** : Inter pour le texte, une police de titres à caractère pour la landing et les grands titres. Chiffres tabulaires dans les tableaux et compteurs.
- **Composants soignés** : boutons (états survol, focus, chargement), champs, sélecteurs, cartes, pastilles de statut, tableaux, onglets, toasts, modales, états vides illustrés (SVG inline simple), squelettes de chargement pour les remplacements HTMX.
- **Animations** (`motion.css`) :
  - apparition des sections de la landing au défilement, maquettes animées en boucle discrète ;
  - transitions de page et de contenu HTMX via View Transitions ;
  - micro-interactions : compteurs qui défilent, pastille qui change de couleur, confirmation de dépôt, toast qui glisse ;
  - tout respecte `prefers-reduced-motion` (animations coupées, contenu identique).
- **Illustrations et icônes** : SVG inline uniquement (jeu d'icônes cohérent au trait, comme aujourd'hui dans `templating.py`). Pas d'images bitmap hormis le logo déposé par l'utilisateur.
- **Mode sombre** : pas en v2 (les variables le permettront plus tard).
- **Responsive** : la landing et le portail du tiers doivent être impeccables sur téléphone ; l'app interne doit rester utilisable sur tablette.
- **Accessibilité** : contrastes AA, focus visibles, modales et visite guidée utilisables au clavier.

## 15. Tests (minimum)

- `permissions`, `i18n`, routes : inchangés, adaptés aux nouveaux outils (un `viewer` de la collecte reçoit 403 sur « Valider » ; un non connecté est redirigé vers le login).
- `reports` : le PDF se génère pour chaque gabarit ; les réglages de personnalisation se retrouvent dans le HTML rendu (couleur, textes, sections masquées) ; un fichier Excel et un CSV d'exemple alimentent la synthèse ; un fichier aux mauvaises colonnes donne une erreur claire.
- `collect` :
  - statut d'un tiers (vert / orange / rouge) selon les dépôts et la date ;
  - `run_reminders` envoie les bons e-mails aux bonnes dates et jamais deux fois ;
  - dépôt par le portail externe avec un jeton valide ; jeton modifié → refus ; fichier trop gros ou mauvais format → refus ;
  - valider / refuser selon le rôle.
- `outbox` : un envoi apparaît dans la boîte, le reset la vide.

## 16. Ordre de réalisation (migration depuis la v1)

1. **Ménage** : retirer l'outil salles, la tuile congés, leurs données, textes et tests. Ajouter les tuiles « Bientôt » de la v2. → l'app démarre, les tests passent.
2. **Design system** : tokens, polices, composants, `motion.css`, retrait de Pico ; restyler `base.html`, le login, le portail et l'admin.
3. **Socle de la démo** : `clock.py`, `outbox.py` + écran boîte d'envoi, bouton « Avancer de 30 jours », reset étendu.
4. **Collecte** : données, `service.py` (statuts, relances) + tests, écrans internes.
5. **Portail externe du tiers** (`/p/<token>`) + tests.
6. **Rapports v2** : personnalisation par formulaire avec aperçu en direct, gabarit « Synthèse de chantiers » alimenté par Excel / CSV, nouvelles données Acme Bâtiment.
7. **Popups « Source des données »** : contenus mis à jour.
8. **Landing** refondue avec maquettes animées.
9. **Visite guidée + panneau Guide de la démo.**
10. **README** : lancement, comptes, scénario de démo.

À chaque étape : l'app tourne et les tests passent.

## 17. Scénario de démo (à mettre dans le README et dans le panneau Guide)

1. **Landing** → « Voir la démo ».
2. **Karim** (conducteur de travaux, `manager` de la collecte) : tableau de bord, 2 sous-traitants en rouge. Il ouvre la fiche de « Bati-Sud », voit qu'il manque l'attestation URSSAF et les relances déjà parties.
3. « Ouvrir le portail du tiers » : nouvel onglet, page aux couleurs d'Acme, sans connexion. Dépôt de l'attestation (un PDF d'exemple est proposé en téléchargement dans le panneau Guide).
4. Retour : le document est « à valider ». « Voir en tant que » **Julie** (`reviewer`) le valide → Bati-Sud passe au vert.
5. « Avancer de 30 jours » : des pastilles passent à l'orange, la boîte d'envoi montre les relances automatiques.
6. **Rapports** (Karim, `editor`) : personnaliser le rapport d'activité (logo, couleur, sections) avec l'aperçu en direct, puis télécharger le PDF. Déposer le fichier Excel d'exemple dans « Synthèse de chantiers ».
7. « Voir en tant que » **Claire** (superadmin) : administration → donner la collecte en `manager` au groupe Administratif → retour sur Julie, ça a changé.
8. Ouvrir une popup « Source des données » : « chez vous, ce serait votre comptabilité, votre SharePoint, votre compte Microsoft ».
9. Passer en anglais.
