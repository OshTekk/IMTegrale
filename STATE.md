# État projet — 14 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; dernière production observée13nov :1805eceb5763e8e59d621924a0a8ab252a337ccc.
- Dernière santé13nov : Python3.11.2/schema0029, cinqPIDM1, live/ready200,
  quatreheartbeats frais/PIDconcordants,4DL historiques/0jobrunning ; aucun accès distant ce14nov.
- Candidat2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1 ; CI43455963407 :6jobs verts
  dont release-artifact+roundtrip ; bundles M1 et hotfix revérifiés localement121fichiers chacun.
- Lifecycle7/7 ÉPUISÉ ; sept échecs conservés, aucun essai8 ni production autorisé ce14nov.
- Essai7 : préflight/refus agent/refus artefactPASS ; stop5/start4/stop4/start4/stop4,
  aucun scheduler/ingress ; dernier état conservé CT203arrêté/sélecteursM1/rollback_required.
- Cause initiale INCONNUE : après soumission quatrième start, avant scheduler ;
  observation sérialisée ou preuve parallèle non distinguées. Erreurs activation/repli perdues.
- Défauts certains : masquage agent/PVE, exitcodes perdus, stderr non drainé,
  bornage fragment seulement, nettoyage susceptible de remplacer la première erreur.
- Correctif privé5e25b359a7b04029f93f95163da3164bf5c8d8f0, worktree
  /private/tmp/imtegrale-competences-deployer ; étape/rôle/composant/codes avant/aprèscleanup,
  premières erreurs activation/repli/nettoyage conservées, transport borné/stdoutvalidé/stderrécarté.
- Reçu exige ingress réussi et cible liée à deploy/rollback/recover ; aucun contrôle assoupli.
- 116tests+9sous-tests locauxPASS ; reviewer VERDICT: PASS SOURCE+PLAN seulement.
- Payloadv10/26modules horsM2, local/noninstallé ; transportLinux/livraison/retourM1 NON QUALIFIÉS.
- Preuves originales inchangées ; analyse/plan/tests/digests dans Operations-Private/
  competences-hotfix-20261113/delivery/diagnostics-20261114/ ; REPORT.md actualisé/ancien conservé.
- Backups PG/LXC/restauration0029 antérieurs valides ;28fichiers identiques lors dernièrelecture.
- Compte1updated depuisdump/notes0 : dump frais ET restauration isolée requis avant activation.
- Budgetbackup2/3 inchangé ; CAtrust/seal prod absents ; aucun runtime/code/lien prod modifié.
- Aucun SSH/PCT/bootCT203/Actions ce14nov ; derniers constats13nov Actionsfalse/CT203stoppé.
- Aucune sync posthotfix ; ENT130S6/A/5 et61ECTS NON VÉRIFIÉS ; dernière UI antérieure56.
- Phase2produit7c8b5f1 et étude57c84d3 séparés/non déployés/inchangés ; étude4tests/STUDYPASS.
- Modèle5jours : hotfix58/7c86 nonconformes24h ; full24=102/coordonnée90.
- +28appels fraîcheur/manuels puis+4PASS ;12économisés conditionnels vsfull24,
  aucun gain réseauprod mesuré ni économie à qualité égale en panne revendiqués.

## Pièges & Invariants
- Zéro migration/TAF0030/modeworker/admission/transaction préparée modifié ; M1→M2 préservé.
- W17reste3/3 ; CI3/3 et Linuxcomposants3/3 nonréinitialisés ; aucunpush/main/force/secret.
- Aucun accès Parcours privé/archive originale ; prod saine ne certifie jamais le rollback.

## Prochain Jalon
- Contrôle transport réel préparé : bootCT203 nécessaire, cinq unités bloquées horsligne,
  petits programmes factices viaPCT, aucun agenttransaction ; périmètre présenté avant autorisation.
- Essai8 seulement après autorisation budgétaire explicite, transport/préflightPASS et revue.
- Plan borné25min livraisonETrollback ; arrêt à première erreur, récupération M1 si compatibilité
  démontrée sinon confinement/UNKNOWN/CTstoppé ; aucun assouplissement ni compteur remis à zéro.
