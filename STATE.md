# STATE — 17 novembre 2026
## Objectif
Livrer 2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1, puis observer ENT130 S6/A/5 et 61 ECTS par sync normale.
Production NON DÉPLOYÉE. M1 actif après refus de la préparation à froid le 17 novembre. Cinq processus préservés, quatre heartbeats ok, mTLS live/ready 200 (4.8.0).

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
- Dump frais et restauration isolée obligatoires avant production ; budget sauvegarde/restauration consommé avec succès à 3/3.

## Prochain jalon
- Restauration hors réseau PASS cycle 3/3, schéma 0029, zéro enveloppe. SHA chiffré commun 21d5f6d3, données temporaires retirées, audit réel PASS.
- Net0 rétabli à l’octet, CT203 arrêté/démonté, Actions false et qualification 9/9 inchangée.
- M1 revalidé, dump frais sans dérive avant préparation. Préparation CT105 REFUSÉE seal_database_scope, alias /var/run/postgresql non normalisé.
- Artefacts et cinq gardes inactifs présents, aucun sceau/transaction ni activation. Garde check-start retourne 0. Ent130 et ECTS non mesurés.
- Preuves privées production-trial9-20261117/RESTAURATION-HORS-RESEAU.md. Reprise conditionnée à une préparation scellée auditée et à une preuve de fraîcheur applicable.
