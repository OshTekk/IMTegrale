# État projet — 13 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; SHA réellement actif : 1805eceb5763e8e59d621924a0a8ab252a337ccc.
- Production Python 3.11.2 / Alembic 0029 ; cinq PID/invocations M1 inchangés,
  live/ready200, quatre heartbeats ok frais liés aux bons PID ;4 dead letters historiques / 0 tâche en cours.
- Candidat exact : 2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1, CI 43455963407 : 6 jobs verts dont release-artifact+roundtrip ; bundle de 121 fichiers vérifié, aucun rebuild.
- Budget lifecycle total 7/7 ÉPUISÉ ; sept échecs conservés sans reset ; aucun huitième essai autorisé.
- Essai 7 après préflight réel v7 PASS + audit PASS : refus agent/artefact PASS,
  première livraison échoue ; double démarrage du groupe de quatre puis arrêt, sans scheduler/ingress.
- CT203 arrêté ; sélecteurs synthétiques M1 mais état rollback_required : rollback NON certifié.
- Preuve delivery/lifecycle-ledger-total7.json ; registre6 antérieur conservé séparément.
- Cause racine de l’essai 7 INCONNUE : exceptions initiale/repli masquées par agent_failed.
- Déployeur réellement essayé : v7 / 1dc429a ; qualification complète et livraison reviewer REJECT.
- Correctif observabilité LOCAL ef19fcd, privé /private/tmp/imtegrale-competences-deployer :
  diagnostics mémoire bornés, pipe nonbloquant, aucunI/O critique ;81 tests + 4 sous-tests PASS,
  reviewer SOURCE PASS seulement ; payload v9 / 25 modules non installé/non qualifié sous Linux.
- Préflight privé corrigé : chemins/owners/modes/exes/profils/allowlist/artefacts/capacité,
  PGsetting READONLY admin sur le même cluster sans GRANT ; alias socket prouvé ; SYSV noyau exact.
- Guard ExecStartPre (credentials prêtes) et démarrages bornés sérialisés ; composant natif
  états fictifs, ownermort/reboot/refus puis reprise sansresetPASS ; ne certifie pas livraison.
- Préparateur froid5d41c00 et seal6c06ec2 auditésSOURCEPASS mais NON exécutés en production.
- CAtrust/seal production absents ; aucun code/runtime/lien/worker prod modifié.
- Backups PG/LXC/restauration0029 valides ;28fichiers identiques au backup.
- Notes0changée depuis dump, compte1updated : dump frais/restauration requis avant activation.
- Budget backup2/3 inchangé ; scriptsrenouvellement audités/6testsPASS, non exécutés.
- Actionsfalse vérifié ; CT203stoppé et temporaires absents/inactifs ; anciens échecs préservés.
- Aucune sync posthotfix ; ENT130S6/A/5 et total61 NON VÉRIFIÉS ; dernière UI antérieure56.
- Phase2produit7c8b5f1d533a775e5ddc4bf597f5dfa0f074b689 séparée/non déployée.
- Étude57c84d370a021d515b7553f687aed5e251edca49, worktree
  /private/tmp/imtegrale-sync-freshness-study :4tests/reviewerSTUDYPASS ; aucunpush.
- Modèle5jours nominal : hotfix58/7c86 nonconformes24h ; full24=102/coordonnée90.
- Fraîcheur/manuels +28 hotfix→7c puis+4PASS ; gainconditionnel12 vsfull24,
  aucun gain réseauprod mesuré ni économie à qualité égale en panne.

## Pièges & Invariants
- Zéro migration/TAF0030/modeworker/admission/transaction préparée modifié en production.
- W17 reste3/3 ; CI3/3 et Linuxcomposants3/3 non réinitialisés ; M1→M2 concurrent préservé.
- Aucunmainpush/forcepush/secret/Parcoursprivé/archive originale ; phase2 excluehotfix.

## Prochain Jalon
- Blocage : qualification livraisonETrollback7 échouée et budget épuisé ; aucun replay/recovery.
- Nouvel essai nécessite autorisation explicite ; d’abord qualifier diagnostic/transport bornés,
  identifier l’erreur masquée, corriger puis requalifier ; aucune activation avant preuvePASS.
