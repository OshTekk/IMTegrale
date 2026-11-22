# STATE — 22 novembre 2026

## État actuel et commits certifiés

- Branche `codex/phase2-results`. Jalon Résultats et contrat OpenAPI `3a4dded` documenté dans [la qualification Résultats](docs/phase2-results/RESULTAT.md).
- Jalon Phase 2 rang du propriétaire et note cible `c5245c4`, reviewer PASS. 1 309 tests backend, 137 PostgreSQL, 206 Vitest et 20 scénarios Chromium PASS. Quatre captures dans [la qualification Classement](docs/phase2-leaderboard/RESULTAT.md).
- Suite de la Phase 2 qualifiée localement depuis `c5245c4`, reviewer PASS. Installation Chromium autonome, réseau dégradé, SWR et purge inter-onglets à la déconnexion ou au refus d’accès. p95 à chaud 48,2 ms sur 30 clics, p95 à froid 392,8 ms sur cinq démarrages. Voir [le dossier PWA](docs/phase2-pwa/RESULTAT.md).
- Reprise depuis `a9fedc5`. Le renommage de la fixture en `academic-freshness.json` lève les deux refus du contrôle d’index. Index, build frontend et 123 tests Python ciblés PASS en local.
- Branche de reprise `codex/w1-general-worker` issue de `8f20ba4`. Candidat 0032 `0b48fe6` intégré en `b1340f5` pour atteindre le runtime et le bandeau concernés. Aucun déploiement.
- Historique détaillé et preuves des anciens essais consultables dans `537f904:STATE.md`. Lignée 0029 et reçu `d4c6ac0` séparés. Dernier état de production documenté `39b9e2e`, PostgreSQL 0029 et résultats à 63 ECTS. Aucun contrôle de production réalisé pendant cette reprise.
- Phase 1.3 hors ligne, essai unique `537f904`. Migration 0029 → 0032, témoin, contrats SQL, restauration sur second cluster, web 0029 et rapprochement du premier envoi Telegram vérifiés.
- VM arrêtée sur une assertion non identifiée après démarrage des workers restaurés. Drop-in calendrier ciblé, trois `PermissionError` absentes du journal de cet essai. Reprise complète sous 120 s et absence de doublon sans preuve terminale.
- Web 0032, PostgreSQL Unix et refus noyau IPv4/IPv6 vérifiés. Sondes mTLS, clés natives et parcours 503/202, ticket et CSRF préparés, non atteints dans cet essai. Nettoyage invité et hôte vérifié, zéro processus QEMU et zéro disque temporaire. Revue de la preuve PASS. Voir `tmp/phase13-qualification-66162ab/RESULTAT.md`.
- Reprise Phase 1.3 depuis `343058e`. [Correctif de journalisation](docs/phase13-qualification/README.md) préparé sur une copie locale du support. Contrôles nommés avec début et résultat, tests locaux sans services ni réseau, seuil de reprise 120 s conservé.
- Correctif PASS et COMPETENCES `51c66c1`, reviewer PASS, Ruff PASS, 102 tests ciblés et 1 307 backend PASS. PostgreSQL 15 sur socket Unix, 137 PASS et 2 baselines opt-in ignorées, nettoyage vérifié. Fixtures dans `tests/fixtures/golden/` et journaux dans `tmp/phase13-pass-regression/`.
- Phase 1.3, unique essai VM hors ligne depuis `3a044b6`. Les deux jobs restaurés réussissent en une tentative, mais `restore.calendar.subscription-succeeded` échoue. Un envoi Telegram et rapprochement 1 puis 0 vérifiés. Reprise terminale, contrôle après scheduler et admission 0032 non atteints. Extinction et nettoyage vérifiés. Voir [le compte rendu](docs/phase13-qualification/RESULTAT.md).
- Analyse locale depuis `99cb8ec`. L’URL calendrier de la fixture embarquée déclenche `CALENDAR_URL_INVALID` dans le validateur 0029 scellé. `queue@imta.fr` passe ce contrôle local pour le compte synthétique. Le statut SQL réel de la VM demeure inconnu. Voir [le diagnostic](docs/phase13-qualification/RESULTAT.md#diagnostic-local-depuis-99cb8ec).
- Reprise depuis `d101d1e`. Copie du support sous `tmp/phase13-qualification-d101d1e/support/`, avec seul `seed-queues.py` modifié pour encoder `queue%40imta.fr`. Validateur 0029 scellé PASS après rejet de l’original, cinq tests locaux PASS. Voir [la correction locale](docs/phase13-qualification/RESULTAT.md#correction-du-support-local-depuis-d101d1e).
- Recontrôle depuis `c1aaa84`. Inventaire et SHA-256 des 18 fichiers conformes. ISO historique vérifié et correctif reproduit depuis son extraction, seul `seed-queues.py` diffère. Validateur 0029 scellé et cinq tests locaux PASS. Qualification VM en attente d’autorisation explicite.
- Qualification VM hors ligne autorisée depuis `da01212`. Dernier démarrage PASS, `last_status=success`, reprise des files en 6 s, restauration globale en 8 s et admission 0032 qualifiée. Zéro processus QEMU et zéro overlay après extinction. [Compte rendu et preuves](docs/phase13-qualification/RESULTAT.md#qualification-vm-hors-ligne-depuis-da01212).
- Propositions S01 à S09 documentées depuis `54cc7a8` pour la recette synthétique isolée. NO-GO, 12 contrôles non exécutés, 9 décisions à approuver. Aucun accès à la production ni déploiement.
- [Fiche unique d’approbation Phase 1.3](docs/decisions/phase-1.3-fiche-approbation-recette-isolee.md) préparée depuis `a3c43e9`. Manifeste S03 chiffré, neuf accords ouverts, 12 contrôles NON EXÉCUTÉS, NO-GO.

## Pièges et invariants

- Les DTO Résultats, le statut des sources et la fixture Playwright suivent les types générés. Le contrôle de régénération compare les octets depuis un répertoire temporaire. La date affichée par source est celle de la dernière publication.
- Le service worker précache la coque publique et ses ressources compilées déclarées. Les données académiques restent en mémoire sous la clé du compte. Un changement de session purge les requêtes privées et vérifie la session avant de réafficher les vues authentifiées.
- Le rang dense est établi après le filtre campus et avant le filtre TAF. Le schéma 0033 lie les UE privées de simulation au score publié par une empreinte. Les scores historiques sans empreinte gardent leur rang et attendent une publication vérifiée avant simulation. Le gain de places nécessite un classement de moyenne sans filtre TAF et un rang courant.
- Le parseur couvre quatre évaluations ELP110 à 11,68 et le rattachement des sous-codes connus. Un export à pagination annoncée et incomplète échoue avec `PASS_REPORT_INCOMPLETE`. Les RAT1 SIT140/SIT150 conservent leur coefficient 1.
- HTML4.0 demandé avec `rc:Section=0` et `rc:Toolbar=false`. L’équivalence côté PASS et les exports structurés demeurent à établir dans un cadre autorisé.
- Le dashboard et le PDF lisent les mêmes dates de publication. Le statut COMPETENCES vient du journal académique. La date de lot complet reste distincte pour la vérification métier.
- Le nom `source-freshness.json` déclenchait les règles des données pédagogiques à cause de `source`. La fixture de fraîcheur académique conserve ses données synthétiques et le scanner conserve ses règles.
- Capture académique inactive par défaut. Tout rejeu demeure isolé, avec accès aux seules captures chiffrées admissibles et aux clés autorisées.
- PCT, W17, CI et Linux composants à 3/3, livraison à 9/9. Préserver les essais et les budgets historiques. Avant une mise en service, vérifier le dump et sa restauration isolée.
- Aucun push direct sur main, force-push, écriture destructive en production ou exposition de secrets ou d’artefacts privés. Garder Actions désactivées hors qualification autorisée et arrêter les ressources synthétiques.
- Le job calendrier 0029 peut être `succeeded` sans succès de l’abonnement. Garder le contrôle du statut métier et la borne stricte de reprise de 120 s.
- Contrôler les modes dans l’ISO final. `sql-contracts.py` doit être lisible par `postgres`. La sonde d’admission doit exécuter ses requêtes sous l’identité système `postgres` pour conserver l’authentification locale `peer`.

## Prochain jalon

- Phase 1.3. [Décision](docs/decisions/phase-1.3-mise-en-service.md), [matrice VM/cible](docs/decisions/phase-1.3-ecarts-cible.md), [fiche de collecte](docs/decisions/phase-1.3-collecte-preuves-cible.md) livrée en `ac6d294` et [dossier de recette isolée](docs/decisions/phase-1.3-recette-isolee.md) préparé en `54cc7a8`. Après approbation des propositions et désignation des responsables, la recette synthétique isolée requiert une autorisation de lancement. La collecte cible relève d’un cadre distinct.
- Phase 3. `unattended-upgrades`, timer `systemd` et validation des dépendances avec les Golden Fixtures. Déploiement atomique, migrations non destructives et restauration `pg_dump` sous quiescence si rollback watchdog. Alerte webhook uniquement sur échec ou rollback.
- Avant publication finale, exécuter `$security-audit` conformément à l’ADR.
