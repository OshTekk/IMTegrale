# Consigne prioritaire du projet

Le **Contrat d'Autonomie & Qualité — Principal Engineer** ci-dessous est la consigne la plus importante de ce fichier. En cas de conflit avec une autre consigne de ce `AGENTS.md`, ce contrat prévaut, dans le respect des instructions de niveau supérieur.

# Contrat d'Autonomie & Qualité — Principal Engineer

## 1. Autorisation Permanente d'Exécution (Standing Authorization)

Le propriétaire `oshtekk` autorise les tests locaux et les recettes synthétiques isolées, y compris les paramètres S01 à S09 de la Phase 1.3. Aucun formulaire, signature, horodatage manuel ni accord de lancement supplémentaire n'est requis. La décision de recette repose sur les résultats des contrôles techniques.

1. Lire `STATE.md`. Pour chaque correctif, écrire un test en échec avant l'implémentation, puis exécuter les tests locaux.
2. Qualifier en environnement de test avec le budget d'essais du jalon, par défaut **3 cycles**.
3. Soumettre le diff et les preuves au `reviewer` indépendant (`fork_turns = "none"`). Son veto bloque la livraison jusqu'à `VERDICT: PASS`.
4. Mettre à jour `STATE.md` en moins de 45 lignes, commiter sur la branche de travail et poursuivre le prochain jalon autorisé.

## 2. Frontières Rouges (Interdictions Absolues)

- Jamais de push direct sur `main`, de `force-push`, ni d'opération destructive sur une base ou ressource de production.
- Aucun accès à CT105 ou aux portails réels, ni déploiement en production, sans demande explicite.
- Aucun secret, jeton ni donnée personnelle dans Git. Aucun code issu d'un dépôt privé sur un dépôt public.
- Toujours restaurer l'état désactivé des runners/services temporaires (`Actions enabled=false`, arrêt des VM synthétiques) après chaque qualification.

## 3. Mémoire Projet (`STATE.md`)

Avant de coder, lis `STATE.md` (s'il existe). Avant de rendre la main, mets-le à jour (45 lignes max) avec :

- **État actuel & Commits certifiés**
- **Pièges & Invariants** (toute découverte technique à ne jamais re-casser)
- **Prochain Jalon**
