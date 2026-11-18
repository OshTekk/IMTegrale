# STATE — 18 novembre 2026
## Objectif
Production active sur 2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1 (4.8.0), Python 3.11.18, schéma 0029. Cinq processus prouvés, quatre heartbeats ok et sondes mTLS live/ready HTTP 200. Activation et preuves réelles auditées PASS.

## État et preuves
- Base M1 : 1805eceb5763e8e59d621924a0a8ab252a337ccc ; runtime système 3.11.2 et schéma 0029 vérifiés.
- CI 43455963407 relue le 17 : six jobs success, artifact et roundtrip ; bundles 121 fichiers revérifiés.
- Livraison CT203 : essai 9 unique qualifié livraison ET rollback ; registre success, budget 9/9, huit essais préservés.
- PCT 3/3 épuisé ; W17 3/3, CI 3/3 et Linux composants 3/3 inchangés. Aucun budget remis à zéro.
- Ancien échec 7 : cause initiale toujours UNKNOWN ; ne pas lui attribuer les nouveaux défauts.
- TLS renouvelé même autorité/clés da4de14 ; récupération M1 R7 / 42216aa6 et nettoyage réellement PASS, audits PASS.
- Préflight R7 REFUSÉ preflight.inspect/python_tree_changed, exit20 AVANT réserve 8 ; refus conservé.
- Inspection froide R2 / 76f09f03 réelle : 9964 fichiers, zéro ajout/manque, quatre pyc seuls changés (contenu/GID).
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
- Dump frais et restauration isolée obligatoires avant production ; budget sauvegarde/restauration consommé avec succès à 4/4.

## Reprise du 18 novembre
- Préparateur privé 4356966 : identité de l’alias PostgreSQL vérifiée sur cible, sceau strict, 54 tests et audit PASS. Reprise des cinq gardes existants, absence de transaction et santé M1 vérifiées.
- Cycle 4/4 autorisé, restauration hors réseau PASS. Dump et restauration liés par f2b1821eb7b3302c14b9bafa70c1f42ab61fd9ca9fb08daf96061db1895b3dda. Trois cycles précédents conservés.
- Données isolées retirées avant retour du net0 original. CT203 arrêté et démonté, Actions false. Aucune dérive, dump âgé de 264,29 s à la bascule.
- Preuves privées production-trial9-20261117/resume-20261118/REPRISE-PRODUCTION.md.

## Prochain jalon
- Sync manuelle : erreur réseau PASS sans statut HTTP. Sync automatique réussie à 08:01 ; UI après succès : ENT130 sans semestre, A calculé depuis PASS, ECTS indisponibles, 56 ECTS validés.
- Écart fonctionnel à investiguer sur la résolution de la donnée officielle ENT130. Phase 2 reste hors livraison.
