# STATE — Phase 1.2, provenance et publication du classement

## État actuel et commits certifiés

- Branche `codex/phase1-leaderboard-integration`. Départ certifié `23fc80c7b8eb2a342eeb8d7db823f5cb850112d5`. Qualification et invariants de la Phase 1 dans `23fc80c:STATE.md`.
- Jalon Phase 1.2 dans le commit qui porte cet état. Migration additive 0031 pour les imports, les révisions chaînées et les scores matérialisés. Le premier import à la connexion et les synchronisations réussies alimentent le journal.
- Livraison de `d4c6ac0` sur PostgreSQL 0029 en attente d’une décision dédiée. Aucun accès à CT105, recherche de reçus, CI distante ou déploiement pour ce jalon.

## Qualification locale

- Preuves sous `tmp/phase12-academic-publication/` dans le workspace principal. `red.log` reproduit l’absence du journal et la disparition du score lors d’un import insuffisant sur 0030.
- PostgreSQL 15 sur socket Unix privé et données synthétiques. Les échecs de fixture et le rouge de l’effacement concurrent sont conservés. Aller-retour 0030 → 0031 → 0030 → 0031 vérifié, compte et schéma TAF conservés. Revenir à 0030 supprime les preuves du journal et les scores matérialisés.
- 108 tests PostgreSQL et 1 286 tests backend réussis. Ruff et audit indépendant PASS (`reviewer-final.log`). Droits des rôles et cascade d’effacement vérifiés (`roles-final.log`). Arrêt et nettoyage du cluster confirmés (`cleanup.log`).
- Les contrats couvrent consentement et cohorte, fraîcheur retenue, grades et ECTS contestés, instantané de lecture concurrente, claim révoqué, rejeu sans révision supplémentaire, droits PostgreSQL, effacement concurrent et rollback commun import/journal/score/outbox.

## Pièges et invariants

- La publication conserve le dernier score complet et sa date si la couverture ECTS du dernier import est insuffisante. Un crédit officiel contesté bloque la publication jusqu’à une nouvelle couverture vérifiée. Le consentement, la suspension et le segment déterminent sa visibilité. Le délai de 48 heures limite la consultation du nouvel inscrit.
- Ordre de verrouillage job → compte → requête → profil. Import, changements, score matérialisé et notification sont écrits avant le même commit. La lecture du classement reste en REPEATABLE READ.
- Après 0031, le script de provisionnement transfère la propriété du journal au rôle de maintenance NOLOGIN. Les identités applicatives y ont SELECT et INSERT. La suppression administrative auditée d’un compte conserve sa cascade sur les imports et le journal.
- Budgets historiques intacts. PCT, W17, CI et Linux composants à 3/3. Registre de livraison à 9/9. Aucune réservation historique réinitialisée.

## Prochain jalon

- Continuer la Phase 1.2 avec le rejeu déterministe, les flux PASS/HUB autorisés et la validation des blocs et acquis. Conserver la promotion sur 0029 dans son circuit de décision dédié.
