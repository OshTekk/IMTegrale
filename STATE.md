# STATE — Phase 1.2, rejeu académique déterministe

## État actuel et commits certifiés

- Branche `codex/phase1-leaderboard-integration`, depuis l’intégration auditée `23fc80c`. Provenance, journal immuable et publication atomique livrés localement à `2ed4284`. Preuves et droits PostgreSQL dans `2ed4284:STATE.md`.
- Le commit qui porte cet état ajoute `botnote academic-replay` sur le schéma 0031. PASS utilise son parseur HTML et les UE HUB leur parseur JSON existant. Les blocs et acquis de l’enveloppe synthétique alimentent le même journal.
- La livraison de `d4c6ac0` sur PostgreSQL 0029 demeure en attente d’une décision dédiée. Aucun accès à CT105, recherche de reçus, CI distante ou déploiement.

## Qualification locale

- Preuves sous `tmp/phase12-academic-replay/` dans le workspace principal. `red.log` reproduit l’absence du rejeu sur `2ed4284`. Les journaux des cycles précédents conservent les problèmes de sortie JSON et de fuseau de la fixture.
- Les rapports `diff-a-blanc.json` et `diff-a-blanc-conteste.json` couvrent une importation complète et un crédit contesté dans un lot partiel. Deux diffs à blanc du même lot sont identiques et le second rejeu appliqué n’ajoute ni import, ni révision, ni notification.
- Qualification sur PostgreSQL 15, socket Unix privé, TCP désactivé, données synthétiques. Les tests couvrent rejeux concurrents, référence de bloc, omissions partielles, rétablissement après contestation, rollback et refus des connexions distantes.

- 119 tests PostgreSQL et 1 286 tests backend réussis. Ruff et revue indépendante PASS (`reviewer-final.log`). L’injection après écriture confirme le rollback des notes, révisions, score, outbox et séquence. Arrêt et suppression du cluster confirmés (`cleanup.log`).

## Pièges et invariants

- Le rejeu exige l’environnement test, une base `_test` et un compte actif `@example.test`. Le diff à blanc annule la transaction et n’avance pas les séquences. La version du parseur et l’horodatage UTC font partie du SHA-256 du lot.
- Une capture PASS déclarée partielle conserve les notes absentes et la date du dernier score complet. Une contestation des ECTS maintient le score privé jusqu’à vérification. Les blocs et acquis absents d’un lot restent dans le journal.
- La clé d’import lie le compte et le lot versionné. Les rejeux concurrents se sérialisent par verrouillage compte → profil. Les workers de synchronisation conservent la garde du claim avant ces verrous.
- Budgets historiques intacts. PCT, W17, CI et Linux composants à 3/3. Registre de livraison à 9/9.

## Prochain jalon

- Poursuivre l’ADR avec la vérification d’un flux PASS structuré autorisé et la capture des réponses académiques admissibles en vue du rejeu hors réseau. Garder la promotion sur 0029 dans son circuit de décision dédié.
