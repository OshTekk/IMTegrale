# STATE — 27 novembre 2026

## État actuel et commits certifiés

- Branche `codex/full-release-0033`, depuis `4c059060`. Le propriétaire autorise les tests locaux et les recettes synthétiques isolées dans [AGENTS.md](AGENTS.md). Les seuils S01 à S09 et les fixtures historiques sont dans le [manifeste](docs/decisions/phase-1.3-fiche-approbation-recette-isolee.md).
- Phase 1.3, un seul essai VM hors réseau. Support historique à 31/31, reprise en 7 s, retour en 10 s, HTTP 202 en 361 ms. Extinction et nettoyage vérifiés. Recette S01 à S09 partielle, avec cinq parcours S02, observation S03 et simulation S09 encore à démontrer. [Preuves VM](docs/phase13-qualification/RESULTAT.md#essai-isolé-depuis-e5c6347).
- PASS et COMPÉTENCES corrigés dans `51c66c1`, reviewer PASS historique. Sur `e5c6347`, 1 309 tests backend, 137 PostgreSQL et 30 Chromium PASS. [Vérifications académiques](docs/phase13-qualification/RESULTAT.md#régressions-sur-e5c6347).
- Résultats et contrat OpenAPI `3a4dded`. [Qualification Résultats](docs/phase2-results/RESULTAT.md).
- Rang du propriétaire et note cible `c5245c4`, reviewer PASS historique. [Qualification Classement](docs/phase2-leaderboard/RESULTAT.md).
- PWA et SWR par compte `a9fedc5`, reviewer PASS historique. p95 à chaud 48,2 ms sur 30 clics et p95 à froid 392,8 ms sur cinq démarrages. [Qualification PWA](docs/phase2-pwa/RESULTAT.md).
- Phase 2 UI, commit de cette mise à jour, reviewer PASS. 53 scénarios Chromium synthétiques, 206 Vitest, 1 309 tests backend et quatre captures inspectées. Contrat OpenAPI à diff nul. PWA au p95 de 48,7 ms à chaud sur 30 clics et de 481,8 ms à froid sur cinq démarrages. [Qualification](docs/phase2-ui/RESULTAT.md).
- Candidat de release 0033, reviewer PASS pour l'intégration et la préparation. 1 319 tests backend, 137 PostgreSQL, 206 Vitest et 127 Chromium réussis. Couverture combinée 90,23 % lignes et 75,57 % branches. La mise en service reste **NO-GO**. [Recette](docs/release-0033-recette.md).
- Support Linux distinct sur `codex/full-release-0033` depuis `4c059060`. Sources, wheels et frontends 0029 et 0033 scellés. 17 tests de supervision et de contrat, 128 tests académiques et rejeu PostgreSQL 15 avec restauration chiffrée PASS en local. VM dédiée **3/3**, arrêt avant les services et nettoyage attesté. Reviewer REJECT pour la qualification VM. [Preuves](docs/release-0033-recette.md#résultat-des-essais-dédiés-du-26-novembre-2026).
- Nouveau budget 0033 consommé **3/3**. `ENOSPC` au vidage de l’overlay après le signal d’arrêt historique. Cause du blocage initial indéterminée. ISO d’origine vérifié. Essai 1 bloqué par `wheel`, essai 2 par le répertoire de travail PostgreSQL après migration initiale 0029. Essai 3 observé après installation Debian, sans preuve terminale conservée après le redémarrage de l’hôte. [Preuves](docs/release-0033-recette.md#reprise-avec-un-budget-linux-distinct).
- Reprise locale du 27 novembre. Artefacts reconstruits depuis `39b9e2e` et `4c059060`, ISO et entrées hôte scellés hors `/tmp`, 239 fichiers relus dans l’ISO. 20 tests et trois parcours synthétiques de collecte PASS. Aucun démarrage VM. [Preuves et empreintes](docs/release-0033-recette.md#préparation-durable-du-27-novembre-2026).
- Essai VM distinct sur `4089704`, consommé **1/1**. Runtimes, témoin 0029 et migration nominale jusqu’à 0033 vérifiés. HTTP 409 à l’inscription au classement. La fixture de profil PASS omet l’iframe attendue. Preuves scellées, extinction de l’invité et retrait de l’overlay vérifiés. **NO-GO Linux/systemd**. [Essai autorisé](docs/release-0033-recette.md#essai-vm-distinct-du-27-novembre-2026).
- Historique des essais, limites et budgets dans `e5c6347:STATE.md`. Dernier état de production documenté `39b9e2e`, PostgreSQL 0029 et résultats à 63 ECTS. Le reçu `d4c6ac0` reste sur sa lignée 0029.
- Phase 3, supervision locale du lanceur. Treize tests sur processus jetables vérifient les issues, la preuve terminale et le nettoyage, sur trois versions de Python. Aucune VM démarrée. Phase 1.3 **NO-GO**, budgets VM consommés **3/3** et **1/1**. [Recette](docs/phase3-supervision.md).
- Phase 3, contrôle académique local `scripts/qualify_academic_release.py`. Golden Fixtures PASS, connecteur HUB/CAS, import partiel et rang GPA/moyenne sur PostgreSQL jetable. Une suite absente ou ignorée bloque le contrôle.
- Correctif local COMPÉTENCES. Ignorer les UE en attente sans grade ni crédits prévus ou acquis. Préserver les rejets de crédits réellement invalides et la fraîcheur publiée. 1 317 tests backend, 2 scénarios PostgreSQL et 80 tests ciblés après application du parseur sur une copie jetable de `39b9e2e`. Preuves sous `tmp/competences-pending-ects/`. NO-GO maintenu.

## Pièges et invariants

- Les Golden Fixtures synthétiques couvrent quatre évaluations ELP110 à 11,68 sans UE fantôme. Un export annoncé incomplet échoue avec `PASS_REPORT_INCOMPLETE` et préserve les données publiées. Les RAT1 SIT140/SIT150 conservent leur coefficient 1.
- HTML4.0 est demandé avec `rc:Section=0` et `rc:Toolbar=false`. La compatibilité de ces options avec PASS réel et la disponibilité d’un export structuré restent à établir.
- Le dashboard et le PDF lisent les dates de publication. Le journal académique fournit le statut COMPÉTENCES. La date du dernier lot complet sert aux vérifications métier.
- La ligne du propriétaire est couverte en GPA et en moyenne via API, worker et PostgreSQL. Le rang dense est calculé après le filtre campus et avant le filtre TAF. La simulation exige une empreinte du schéma 0033 qui lie les UE privées au score publié.
- Les DTO Résultats et les fixtures Playwright suivent OpenAPI. Le service worker précache la coque publique. Les données académiques restent en mémoire sous la clé du compte. Un changement de session purge les requêtes privées.
- L’état d’import et l’âge de la dernière publication sont affichés séparément. Le classement conserve le focus du filtre sans afficher les lignes précédentes pendant la requête. La réponse tardive d’un compte ne réapparaît pas dans celui qui le remplace.
- Capture académique inactive par défaut. Aucun accès à CT105 ni aux portails réels dans cette reprise. Zéro secret ou donnée personnelle dans Git. Garder les services et runners synthétiques arrêtés hors recette.
- Le job calendrier 0029 peut réussir malgré un abonnement en erreur. Vérifier `last_status=success` et garder la borne de reprise stricte de 120 s. Contrôler les droits dans l’ISO final et exécuter les sondes PostgreSQL `peer` sous l’identité système `postgres`.
- Le lanceur 0033 vérifie la marge du volume APFS de l’overlay et refuse une preuve avec `ENOSPC`. Pour les runtimes, installer uniquement les outils nécessaires aux wheels déjà construites.
- Sceller et conserver les journaux, médias et diffs nécessaires à la suite dans un dossier ignoré hors `/tmp`. Le redémarrage du 26 novembre a supprimé les originaux de l’essai dédié.
- La fixture de profil PASS doit servir `iframe#frm0` à l’entrée de l’annuaire, puis les champs officiels à l’URL `.opx` du dossier sur la même origine. Le contrat client et la validation du classement restent applicables.

## Prochain jalon

- Release complète 0033 sur `4c059060`. **NO-GO Linux/systemd** et mise en service. Reproduire et corriger localement le contrat de la fixture PASS, puis resceller l’ISO. Attendre un nouveau budget explicite avant tout démarrage et conserver les preuves de ce futur cycle dans un dossier durable distinct. [Recette](docs/release-0033-recette.md).
- Le classement `d4c6ac0` garde son circuit 0029. Capture académique inactive. Aucun accès à CT9203, CT105 ou aux portails. Budgets préservés, dont Phase 1.3 3/3 puis 1/1 hors budget, staging 3/3 et livraisons 9/9.
- Prochain chantier Phase 3. `unattended-upgrades`, timer `systemd`, qualification des dépendances avec les Golden Fixtures, déploiement atomique et rollback sur dump vérifié sous quiescence.
- Exécuter `$security-audit` avant publication finale, conformément à l’ADR.
