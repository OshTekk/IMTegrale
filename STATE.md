# État projet — 15 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; dernière production observée13nov :1805eceb5763e8e59d621924a0a8ab252a337ccc.
- Dernière santé13nov Python3.11.2/schema0029/cinqPIDM1/live-ready200/quatrebeats ; aucun accès prod depuis.
- Candidat2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1 ; CI43455963407 sixjobs verts dont release-artifact+roundtrip ; bundles M1/hotfix vérifiés localement121fichiers chacun14nov.
- Livraison lifecycle7/7 ÉPUISÉ, sept échecs conservés ; cause7 toujours inconnue,
  activation et repliM1 masqués ; aucun rollback opérationnel certifié.
- Diagnostic privé5e25b35 : étape/rôle/composant/exitcodes/erreurs primaire-repli-cleanup préservés.
- Nouveau contrôle PCT : extension3/3 consommée, deuxéchecs puis SUCCÈS réel3 ; aucun quatrième.
- EssaiPCT1 b946d20 : manifesteexit1/importosmanquant avantcontrollerstart ; défaut corrigé,
  scriptgénéré réellement exécuté dans tests. Certification indépendante6ee1751 : contrôleurjamaiscréé,
  CTarrêté/démonté/21éléments intacts ; ajoutpreuveSHA sans effacer échec ni halt historique.
- EssaiPCT2 76c2bce : observation_invalid/condition_not_observed web, codecommande0,
  Conditionsunprintable ; arrêtavantfixtures, nettoyageindépendantPASS/Actionsfalse.
- EssaiPCT3 codequalifié8bea700e60a5a930bf69bb0f9ef0a69395d64644,
  /private/tmp/imtegrale-competences-deployer : conditionsD-Bustypéesexactes etfalse attestées,
  cinqunitésinactive/PID0/ControlPID0/cgroupsvides/proc contrôlés AVANT chaque fixture.
- Septfixtures réelles PASS : succès,commandefactice23/paquet20,exit23sanspaquet,
  JSONinvalide,timeout,interruptionSIGTERM Popenoriginal(-15),bornagestderr.
- Aucunrésidufactice ; primaire/repliSIMULÉ distincts transmis ; aucunagent/appsync/SQL appelé.
- Toutescommandes préalables locales/hôte journalisées bornées/expurgées ; launcherfencéavantcleanup.
- 120tests locaux PASS ; auditspréparatoiresPASS puis reviewer FINALPASS sur preuves PCT réelles
  etplan ; ceci NE QUALIFIE PAS livraison/rollback/app-runtime/readiness après transition.
- Nettoyage3 indépendant PASS : CT203arrêté/démonté,5dropins retirés,21entréesprotégéesinchangées,
  liensM1/transactionrollback_required conservés,barrièrepilotefermée/timerinactif ; Actionsfalse.
- Preuvesprivées : Operations-Private/competences-hotfix-20261113/delivery/pct-extension-20261115/ ;
  ledger3entrées, anciencontrôle15nov séparé, livraison7hashinchangé ; REPORT.md actualisé/historiquesgardés.
- Backups PG/LXC/restauration0029 antérieurs ; dump FRAIS+restauration isolée requis avant activation.
- Backup2/3 inchangé ; aucun runtime/code/lien/schema/modeworker/admission/transaction préparée prod modifié.
- ENT130S6/A/5 et61ECTS NON VÉRIFIÉS ; aucune sync posthotfix, dernière UI antérieure56.
- Phase2produit7c8b5f1 etétude57c84d3 séparés/non déployés ;12appelséconomisés restent simulés,
  aucun gain réseauproduction mesuré. W18 reste distinct/incomplet.

## Pièges & Invariants
- W17reste3/3 ; CI3/3 et Linuxcomposants3/3 inchangés ; PCTdistinct ne remet aucunbudget à zéro.
- Travaux concurrents M1→M2 préservés ; aucunpush/main/force/secret/Parcoursprivé/archiveoriginale.
- Succès de fixtures PCT ne prouve ni santé applicative ni rollback ; historiquehalt conservé.

## Prochain Jalon
- Arrêt au succès PCT3 : aucun essai8 ni déploiement autorisé ; aucun replay/recovery implicite.
- Essai8 nécessiterait autorisation budgétaire explicite, artefact-déployeur figé/testé/audité,
  préflightcompletfrais et compatibilitéM1 séparée ; récupérationpending7 via mécanisme scellé DANS8,
  puis preuvesM1 fraîches avant livraisonETrollback hotfix, borne25min/arrêtpremièreerreur.
