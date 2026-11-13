# Instructions pour Claude

Démo + landing de **Toolbox**. La spec complète est dans `SPEC.md` : lis-la avant toute tâche et suis l'ordre de réalisation (§16).

- Langue : code et noms en anglais, textes d'interface via l'i18n (fr / en), échanges et commits en français.
- Démo jetable mais propre : c'est aussi un boilerplate. Pas de sur-architecture, pas de dépendance non listée dans la spec sans le dire.
- Aucun CDN : les libs front sont dans `app/static/vendor/`.
- Aucun texte d'interface en dur : tout passe par `t()`, et `fr.json` / `en.json` gardent les mêmes clés.
- Un outil = un dossier dans `app/tools/` + une entrée dans `registry.py`.
- Les droits se calculent uniquement dans `app/core/permissions.py`.
- On n'écrit jamais dans `data/` : l'état modifié vit en mémoire.
- Après chaque étape : l'app démarre (`docker compose up` ou `uv run uvicorn app.main:app --reload`) et `uv run pytest` passe.
- Règle absolue : rien d'Agicap (ni code, ni schéma, ni doc interne). Tout est écrit de zéro.
- Commits courts en français (`salles: refus des réservations en conflit`), auteur **dauczer** : `git -c user.name=dauczer -c user.email=170800472+dauczer@users.noreply.github.com commit …`.
