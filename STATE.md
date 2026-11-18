# STATE — Phase 1, intégration classement et HUB/CAS

## État actuel et commits

- Branche `codex/phase1-leaderboard-integration`, issue de `d253abd8f8ee12edd80635255ce736346b77ec26`. ADR et état source lus sur `codex/phase1-pass-leaderboard` à `0a30e829e97ef5bfec1dd2f30c5b6f4f90a3ef65`.
- Classement `d4c6ac08e4dd8e7eda08d5d6a24150c526c301e5` reporté en `01cc688181d51bbdf771119adcc75c0894c55b50`. Repli HUB/CAS `39b9e2e710c3e89f565c98ef60581f2b521bce44` reporté en `86b22c2af11916e3c493d28cf9cea0f2b5e295e8`.
- Prérequis COMPÉTENCES reportés en `4e50ac4`, `d081c97` et `4c6d558`. Candidat applicatif `c15ff813e5aae08a539db93d63fe10b21b73a7d9`. Diff SHA-256 `d2f62ed15e67072b8e464f8e31d62e1bbfa86f92e700cacd1aee5270d87530c1`.
- Production CT105 conservée sur le déploiement de référence `39b9e2e`, schéma 0029. Aucun déploiement, push, changement de runner ou accès à la base de production pendant ce jalon. Rollback historique `54b85570a0d4373baaa65e1cd1b1d93025bfd89e`.

## Qualification et preuves

- Reçus locaux sous `tmp/phase1-integration-evidence/` dans le workspace principal. `hub-red.log` et `ranking-red.log` reproduisent les régressions sur la base avant report.
- Application, PostgreSQL 15.20 sur socket privé, head 0030 : 103 tests PASS et deux tests de référence opt-in ignorés. GPA et moyenne rétablis sans nouveau consentement, réparation idempotente, isolation de la publication et garde des écritures concurrentes. Cycle 1 conservé (assertion héritée 0029), cycle 2 PASS (`postgres-0030-contracts-r2.log`).
- Migration 0030 héritée de la base, fichier inchangé. Cluster indépendant à socket privé, TCP désactivé, données synthétiques. Aller-retour et rejeu 0029 → 0030 → 0029 → 0030 PASS. Table additive, comptes conservés, contraintes de rang, de code, d’unicité et de clé étrangère vérifiées, effacement en cascade vérifié. Le retour à 0029 supprime les vœux TAF. Cycles 1 et 2 conservés (socket trop long, fixture obsolète), cycle 3 PASS (`migration-0030-r3.log`).
- Backend 1 286 tests PASS, couverture 87,95 % lignes et 72,34 % branches (`backend-final.log`). Ruff, analyse statique, contrôle secrets, frontière de contenu, OpenAPI avec versions épinglées et client généré PASS. Node 22 : 202 Vitest, 106 Playwright, lint, typecheck, build et budgets de bundle PASS (`frontend-node22.log`). L’essai hors matrice sous Node 26 est conservé.
- Audit indépendant final `VERDICT: PASS` sur le candidat et les preuves complètes (`reviewer-final.log`). Le premier verdict `REJECT` est conservé et portait sur les preuves Playwright et STATE encore en cours.
- Vérification après tests (`cleanup.log`) : postmasters, répertoires et sockets de test absents, port 4173 sans écoute. GitHub Actions `enabled=false` lu via l’API. Aucun CT démarré durant ce jalon.

## Pièges et invariants

- Un lot `partial` suffit lorsque toutes les UE PASS actives ont des ECTS officiels positifs et vérifiés par UE. Un conflit maintient la base et le consentement, et rend la ligne privée jusqu’à validation.
- Lire le classement dans un seul instantané PostgreSQL REPEATABLE READ. La garde de la lignée cible verrouille job, compte et requête avant les écritures du worker, puis le classement verrouille le profil.
- Le repli HUB/CAS est borné à une demande propriétaire et au consentement existant. Contrôler la session attendue jusqu’au commit et refuser son remplacement concurrent.
- Les budgets historiques PCT, W17, CI et Linux composants restent à 3/3, registre de livraison à 9/9. Restaurations et réservations historiques intactes. Détail dans `d253abd8f8ee12edd80635255ce736346b77ec26:STATE.md` et `0a30e829:STATE.md`.
- Aucune preuve source ne vaut preuve d’activation. Aucun push main ou forcé. Avant toute bascule réelle, conserver l’autorité existante, un dump frais et une restauration isolée vérifiée.

## Prochain jalon

- Conserver CT105 sur 0029. Utiliser le circuit de livraison autorisé pour toute promotion et maintenir 0030 hors de ce circuit 0029.
