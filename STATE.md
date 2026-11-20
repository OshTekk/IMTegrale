# STATE — 18 novembre 2026
Production CT105 active sur 39b9e2e710c3e89f565c98ef60581f2b521bce44. Cinq processus et sondes mTLS PASS après sync propriétaire. Schéma 0029. Rollback CT203 qualifié vers 54b85570a0d4373baaa65e1cd1b1d93025bfd89e.
## État et preuves
- Base M1 : 1805eceb5763e8e59d621924a0a8ab252a337ccc ; runtime système 3.11.2 et schéma 0029 vérifiés.
- CI 43455963407 relue le 17 : six jobs success, artifact et roundtrip ; bundles 121 fichiers revérifiés.
- Livraison CT203 : essai 9 unique qualifié livraison ET rollback ; registre success, budget 9/9, huit essais préservés.
- PCT 3/3 épuisé ; W17 3/3, CI 3/3 et Linux composants 3/3 inchangés. Aucun budget remis à zéro.
- Ancien échec 7 : cause initiale toujours UNKNOWN ; ne pas lui attribuer les nouveaux défauts.
- TLS renouvelé même autorité/clés da4de14 ; récupération M1 R7 / 42216aa6 et nettoyage réellement PASS, audits PASS.
- Préflight R7 REFUSÉ preflight.inspect/python_tree_changed, exit20 avant réserve 8, refus conservé. Inspection froide R2 / 76f09f03 sur 9964 fichiers, seuls quatre pyc changés (contenu/GID).
- Mécanisme reproduit localement : -I ignore PYTHONDONTWRITEBYTECODE ; -B/post-inspect 5becebca ; cause réelle des caches inconnue.
- Recette privée 166a65d06e56965ce0ac9c1efd3bed00dcdb2ef8 : journal six objets, anciens inodes conservés.
- Sceau synthétique 5571dab4, état f0052bf1, arbre Python 612ca8af ; M1 et protections inchangés hors liaison prévue.
- Capsule R8 ffc585e5 / commit f8d721b1451db5692b813d734e9d4758b75b58d2 : 693 tests +33 sous-tests, audit source PASS.
- Préparation et préflight frais R8 réellement PASS, audits indépendants PASS ; certificat f707aff2 avant réserve8.
- Essai8 : activation/start_and_prove_group/deadline_expired ; sync et calendar timeout, outbox abandonné.
- Cause élémentaire UNKNOWN. Dernier prédicat, observation bloquante et budgets restants de l’essai 8 inconnus.
- Restauration d'échec M1 native complete:m1 ; indépendant PASS, CT arrêté, aucun montage du disque, Actions false.
- Essai 9 R2 préflight refusé avant réserve : point d’entrée hérité arrêtait M1 ; R3 retire ce chemin, garde délais et contrôles.
- Preuves privées : competences-hotfix-20261113/REPORT.md et delivery/eighth-20261117-r{7,8} ; tous les refus conservés.
- Baseline essai 9 d3480fa4 issue du reçu8 ; target historique hotfix lié au boot, sceau et état exact M1.
- Déployeur 8032795 intègre 1d0a039, preuves 5 services incluant scheduler ; lot R3 4b292493, préflight 84b65337 audit PASS.
- Phase 2 : 7c8b5f1 / étude 57c84d3 séparés, non déployés ; les 12 appels économisés restent SIMULÉS.
- 435 tests +4 sous-tests ; réserve9 avant deploy, reçus hotfix ef0619c3 et rollback M1 8a25bed2, santé concordante.
- Audit final PASS ; CT arrêté/démonté et Actions false indépendants. Preuves privées delivery/ninth-20261117-r3/RESULTAT.md.
## Invariants
- Aucun push main/force, secret publié, Parcours privé ou archive originale interdite.
- Aucune migration, bascule de workers, réouverture d'admission ou résolution PG préparée.
- PASS source/diagnostic/maintenance ne qualifie jamais une exécution applicative.
- Après interruption : arrêt/démontage indépendants et Actions enabled=false ; UNKNOWN impose confinement.
- Dump frais et restauration isolée obligatoires avant production. Les quatre cycles historiques sont conservés. Le cycle 5 autorisé a passé et son reçu est séparé.
## Reprise du 18 novembre et prochain jalon
- Préparateur privé 4356966 : identité de l’alias PostgreSQL vérifiée sur cible, sceau strict, 54 tests et audit PASS. Reprise des cinq gardes existants, absence de transaction et santé M1 vérifiées.
- Cycle 4/4 autorisé, restauration hors réseau PASS, dump lié par f2b1821eb7b3302c14b9bafa70c1f42ab61fd9ca9fb08daf96061db1895b3dda. Trois cycles précédents conservés. Données retirées avant retour de net0, CT203 arrêté/démonté, Actions false. Dump âgé de 264,29 s à la bascule.
- Preuves privées production-trial9-20261117/resume-20261118/REPRISE-PRODUCTION.md. Phase 1.3 (`66162ab`), reprise locale du 20 novembre. ISO demandée puis 3 cycles correctifs, trois essais antérieurs conservés. PASS migration 0029 → 0032, témoin et contrats SQL, restauration sur second cluster avec parcours 0029, note rejouée et rapprochement du statut d’un envoi Telegram. Synthèse dans `tmp/phase13-qualification-66162ab/RESULTAT.md`. Qualification globale en attente : sondes mTLS arrêtées sur EOF sans certificat, calendrier PermissionError et seuil files 120 s atteint. Prochain jalon : reprendre mTLS, clés natives et HTTP 0032, diagnostiquer calendar et vérifier la reprise complète et sans doublon. Nettoyage hôte et invité vérifié. Mise en service en attente, capture inactive, `d4c6ac0` dans le circuit 0029. Budgets historiques intacts.
## Correctif résultats officiels
- SHA actif revérifié 2cccdcbacb29b. Source propriétaire vérifiée pour les deux UE. Le lot COMPETENCES des syncs 08:01 et 08:46 est rejeté sur les ECTS prévus, avec dernière génération officielle au 16 octobre. PASS importé, tableau à 56 ECTS.
- Candidat 54b85570a0d4373baaa65e1cd1b1d93025bfd89e ; 1188 tests, reviewer PASS, six jobs CI 44266894014 et artefact PASS. Actions false. Phase 2 séparée.
- R1 mTLS, R2 délai calendrier, R3 propriétaire du staging, R4 lien Python du rollback, R5 `link_metadata_invalid` avant réservation. Historiques R1–R5 intacts et registre à 9/9. R6 avec d9196a6 PASS : UID/GID 0:0 vus dans CT203, livraison du candidat et rollback vers le SHA actif 2cccdcbacb29, cinq processus et mTLS. Correctif privé fdf51092, préparation production de0f95e1, reprises 176f8899 et 0cdee05b, 34 tests PASS.
- Sous `umask 0077` transmis par pct, parent tmpfs créé en 0700 et `initdb` refusé. Journal intégral via cd86c07b, chmod 0755 explicite via 87e275c0, données 0700. Correctif retesté sur CT203 sous 0077. 456 tests +4 sous-tests PASS, échecs hors périmètre identiques au témoin.
- Cycle 5 : dump b4b51d0c restauré hors réseau et audit PASS, schéma 0029 et zéro enveloppe. CT203 arrêté/démonté, config d’origine au SHA e38408ec, onboot=0, Actions false.
- COMPETENCES : deux syncs prod 12:28/12:42, PASS réussi, session réutilisée, quatre requêtes chacune, `ImtFetchError`, 56 ECTS. Compte avec enveloppe autonome active et consentie. Sonde anonyme HUB 302 puis IdP 200. Rejeu HTTP/worker/PG0029 sur `1939945` reproduit l’arrêt à `_complete_hub_sso:793`, branche historique prod inconnue. Correctif `39b9e2e710c3e89f565c98ef60581f2b521bce44` sur `codex/competences-full-batch-fix`, repli SSO borné au consentement existant et protection contre le remplacement concurrent de session jusqu’au commit. Rejeu 4 PASS, 63 ECTS, ENT130 S6/A/5, MGP210 S7/A/2, import `partial`. 108 tests ciblés, 1192 backend, Ruff et reviewer PASS. Qualification locale privée `/private/tmp/imtegrale-server-diagnostic.lPnRRwjb`.
- Livraison COMPETENCES : CI 44308781275 (workflow `dce0cbc`) six jobs et roundtrip PASS. Contrôleur privé `2c633c0` et assembleur `10b56ef`, 60 tests +4 sous-tests PASS. Autorité `1097a370`, réservation 1, livraison `39b9e2e` et rollback `54b85570a0d4` PASS sur CT203, cinq services et mTLS chacun. Sauvegarde filtrée à la source `781ee21`, chiffré `69386736` retenu sur CT105, restauration isolée PostgreSQL 15/0029 PASS et audit avant bascule PASS. Comptes pseudonymisés, reliaison calendrier nécessaire et état d’authentification/autorisation exclu. Les essais historiques sont conservés.
- Synchronisation propriétaire réelle 14:41:58–14:42:05 CET, réussie, COMPETENCES `partial` : 19 UE acceptées, 2 métadonnées mises à jour. Base : ENT130 S6/A/5, MGP210 S7/A/2. Écran IMTégrale et base : 63 ECTS. CT203 arrêté et démonté, config originale `e38408ec`, onboot=0. Actions `enabled=false`, workflow `disabled_manually`. Preuves privées `full-batch-39b9e2e710c3/safe-restore/RESULTAT.md`. Vérification hors ligne du candidat `d4c6ac0` sur `39b9e2e` et PostgreSQL 0029 close sans nouveau reçu de livraison depuis `0f1d7c7:STATE.md`. Reprendre uniquement à réception de nouvelles preuves pour ce candidat et garder la phase 2 séparée.
