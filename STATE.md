# État projet — 15 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; dernière production observée13nov :1805eceb5763e8e59d621924a0a8ab252a337ccc.
- Dernière santé13nov : Python3.11.2/schema0029,cinqPIDM1,live/ready200,quatrebeats frais ; aucun accès prod ce15nov.
- Candidat2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1 ; CI43455963407 sixjobs verts
  dont release-artifact+roundtrip ; bundles M1/hotfix revérifiés localement121fichiers chacun14nov.
- Lifecycle7/7 ÉPUISÉ ; sept échecs conservés ; aucun essai8 ni déploiement autorisé.
- Essai7 : stop5/start4/stop4/start4/stop4, sans scheduler/ingress ; rollback NON QUALIFIÉ.
- Cause7 INCONNUE : observation sérialisée ou preuve parallèle non distinguées ; erreurs masquées.
- Correctif diagnostic privé5e25b359a7b04029f93f95163da3164bf5c8d8f0 : rôle/étape/composant,
  codes sortie, primaire/repli/nettoyage conservés, transport borné ;116tests+9sous-tests/SOURCE+PLANPASS.
- Payloadv10/26modules horsM2 local/noninstallé ; reçu lié à ingress réussi ET opération.
- Contrôle PCT distinct autorisé15nov : pilote privé eeb0279,30tests locaux/pré-auditPASS,
  /private/tmp/imtegrale-competences-deployer ; cinq conditions restrictives posées horsligne.
- Un bootCT203, puis arrêt AVANT fixtures faute de preuve initiale d'isolation.
- finalpass=false, primary command_failed:pct ; détail de commande préalable non conservé.
- AUCUN diagnostic succès/commande/timeout/interruption validé sur PCT réel ; aucun retry.
- Nettoyage indépendant15nov : CT203stoppé/démonté,5dropins temporaires absents,
  21entrées protégées inchangées, liensM1/transactionrollback_required identiques ; registre hash7/7identique.
- Timer contrôle inactif ; Actionsenabled=false vérifié indépendamment15nov ; aucunrunCI.
- Audit final reviewer VERDICT: PASS compte rendu+plan seulement ; contrôle réel ÉCHEC/nonqualifié.
- Preuves privées : Operations-Private/competences-hotfix-20261113/delivery/transport-control-20261115/.
- REPORT.md actualisé avec historiques conservés ;11digests preuves1–7 inchangés.
- Backups PG/LXC/restauration0029 antérieurs valides ; dump frais ET restauration isolée
  requis avant activation ; compte1updated depuisdump lors dernièrelecture, budgetbackup2/3inchangé.
- Aucun agent/SQL/migration/modeworker/lien/runtime/code production modifié ; trust/sealprod absents.
- ENT130S6/A/5 et61ECTS NON VÉRIFIÉS ; aucune sync posthotfix, dernière UI antérieure56.
- Phase2produit7c8b5f1 etétude57c84d3 séparés/non déployés ; modèle5jours :
  hotfix58/7c86 nonconformes24h,full24=102/coordonnée90 ; +28freshness puis+4PASS.
- 12appels économisés conditionnels dans modèle, aucun gain réseauproduction démontré.

## Pièges & Invariants
- Zéro TAF0030/admission/transaction préparée modifié ; travaux concurrents M1→M2 préservés.
- W17reste3/3 ; CI3/3 et Linuxcomposants3/3 nonréinitialisés ; PCTdistinct ne remet rien à zéro.
- Aucunpush/main/force/secret/Parcoursprivé/archive originale ; prod saine ne certifie pas rollback.

## Prochain Jalon
- Arrêt des opérations actives après preuve d'isolation manquante ; aucune relance implicite.
- Corriger/auditer LOCALMENT le diagnostic des commandes préalables du pilote (étape/code,
  observations bornées préservées avant cleanup) ; cause du refus d'isolation encore inconnue.
- Nouvelle autorisation nécessaire avant autre bootCT203 ; exiger isolation5unités puisPCTcasréelsPASS.
- Essai8 livraisonETrollback borné25min reste adapté mais NON PRÊT/NON AUTORISÉ :
  transport/préflightM1/auditPASS et autorisationbudgétaire explicite avant toute réservation.
