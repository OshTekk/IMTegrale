# État projet — 15 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; dernière production observée13nov :1805eceb5763e8e59d621924a0a8ab252a337ccc.
- Aucun accèsprod cette opération ; santé actuelle, ENT130S6/A/5 et61ECTS NON VÉRIFIÉS.
- Candidat2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1 ; CI43455963407 relue sixjobs success,
  dont artifact+roundtrip ; source2ccc dans manifeste, workflow0e67b329 distinct ; bundles121fichiersPASS.
- Budget livraison AUTORISÉ8, sept échecs conservés, essai8 NON RÉSERVÉ ; aucun9.
- Causehistorique7 inconnue ; diagnostics privés5e25b35 et PCTqualifié8bea700 inchangés.
- PCTextension3/3 ÉPUISÉ : deuxéchecs puis succès3/septfixtures ; aucune nouvelle fixture.
- Lotpréparation ea3d08f, worktree /private/tmp/imtegrale-competences-deployer,
  empreinte aec9f454d0d77c29696bd06de596d161ec49b6e8e21b80242aebc05596c19310 ; audit sourcePASS.
- 179tests+4sous-tests locaux avant exécution ; ceci ne certifie pas le lifecycle.
- PréparationCT203 réelle ÉCHOUÉE avant essai8 : prepare.inactive_controller exit20,
  preflight/retained_m1 RuntimeError/internal_error, sansframe ; cause précise UNKNOWN.
- Stagingtransféré ; aucun nouveaucontrôleur installé, aucun recover invoqué, aucune livraison.
- Incident SYNTHÉTIQUE : transactionrollback_required/ciblehotfix, propriétaireancienmort,
  sélecteursM1 ; aucune récupération ni rollback qualifiés. Aucun incidentprod correspondant établi.
- Confinement indépendantPASS : CT203arrêté/démonté, contrôleurterminal/fencé, timerinactif,
  21entrées protégées inchangées, préfixeseptpréservé ; Actionsenabledfalse vérifié indépendamment.
- profiles_verifiedfalse : reçu séparé des profils nonproduit, ne pas les déclarer certifiés.
- Correctif LOCAL8f740f9 : retained_native/unit+role/jobs/processes, codespostconditionsfixes,
  critèresinchangés ; NON EXÉCUTÉ surCT203. 181tests+4sous-tests PASS, reviewerPASS
  sur correction/confinementdisponible/plan seulement ; exécutionpréparation resteFAIL.
- Preuves : Operations-Private/competences-hotfix-20261113/delivery/eighth-20261115/,
  PREFLIGHT-RESULT.md + final-proof-digests.json ; onzeempreintes historiques revérifiées.
- REPORT.md actualisé, sauvegardehistorique conservée ; aucune preuve/compteur supprimé.
- Backups PG/LXC/restauration0029 antérieurs ; dumpFRAIS+restaurationisolée requis avantprod.
- Backup2/3inchangé ; aucun runtime/code/lien/schema/modeworker/admission/prepared modifié enprod.
- Phase2produit7c8b5f1 etétude57c84d3 séparés/non déployés ;12appelséconomisés SIMULÉS,
  aucun gain réseauproduction mesuré. W18distinct/incomplet ; travauxM1→M2préservés.

## Pièges & Invariants
- W17reste3/3 ; CI3/3 et Linuxcomposants3/3 inchangés ; aucune remiseàzéro des budgets.
- PASS du plan/source/PCT/confinement ne qualifie pas livraisonETrollback ni santéM1 aprèsretour.
- Aucunpushmain/force/secret/Parcoursprivé/archiveoriginale ; premièreerreur conservée.

## Prochain Jalon
- Conserver CT203arrêté/incidentUNKNOWN ; source8f740f9 différente des lots existants : ne pas les confondre.
- Nouveau lotdiagnostic figé/audité, profils horsligne séparément, puis établir la précondition M1 exacte.
- Aucune réservation8 avant récupérationM1 réelle, préflightfrais et reviewerPASS lié aucertificat.
- Si8livraisonETrollbackPASS : auditfinalPASS, étatprod recontrôlé, dumpfrais/restaurationisolée,
  puis procédure scellée sansmigration ni basculeworkers ; syncnormale ENT130/61 observée.
