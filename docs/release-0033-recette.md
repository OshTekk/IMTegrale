# Recette de release complète 0029 → 0033

## Comparaison des sources

| Référence | Éléments transportés ou vérifiés |
| --- | --- |
| `563d0df` | Correctif Prettier de `imtLogin.ts`. |
| `39b9e2e` | Synchronisation explicite qui repasse par COMPÉTENCES malgré le cache, maintien des résultats en cas de crédits invalides, fraîcheur des sources, origine des erreurs et reprise HUB avec le credential consenti. Ces comportements sont présents sur la base `65aa712`. La release garde le journal académique et la protection contre les exports PASS incomplets. |
| `d4c6ac0` | Le module de réparation et ses tests worker et réparation legacy ont le même contenu qu'en `01cc688`. La branche 0033 conserve ses propres publications atomiques, le rang propriétaire et l'empreinte de simulation. Le circuit de réparation 0029 garde son artefact et sa procédure propres. |
| Dépendances | Verrou Python identique à `39b9e2e`, configuration de CPython 3.11.18 et de ses outils conservée, build Setuptools 84.1.0, KaTeX 0.18.2. La configuration pnpm 12.3.4 et les autres entrées du verrou frontend proviennent de la base 0033. |

## Précontrôles locaux

- La barrière académique exige les parcours nommés, dont le passage de 56 à 61 ECTS par synchronisation explicite, l'exclusion des UE masquées, les deux reprises HUB et le classement dans les variantes worker et réparation legacy. Le test de la barrière refuse désormais un rapport sans la preuve de rafraîchissement explicite ou sans la preuve de filtrage des UE.
- La suite backend seule donnait 86,13 % de lignes, car les parcours classement, journal, reprise et archivage PostgreSQL sont exécutés à part. La CI combine les traces des deux suites et applique les seuils existants. Mesure avec la configuration finale à 90,23 % pour les lignes et 75,57 % pour les branches, sur 1 319 tests backend et 137 PostgreSQL réussis. Deux scénarios PostgreSQL optionnels sont restés désactivés.
- Installation frontend verrouillée, lint, Prettier, client OpenAPI, build et budgets de taille valides. 206 Vitest et 127 scénarios Chromium réussis. Le test local optionnel d'installation PWA est exclu par le parcours CI. Pour Résultats, p95 de 47,6 ms à chaud sur 30 clics et de 426,5 ms à froid sur cinq contextes.
- Sur macOS, PostgreSQL 15.20 à sockets privés uniquement. Témoin 0029 créé par la source exacte `39b9e2e`, migration vers 0033, note synthétique et ECTS conservés, et écriture d'un import propre à 0033. Arrêt du candidat et restauration du dump chiffré dans un troisième cluster. Empreintes identiques entre deux restaurations indépendantes, témoin initial intact et lecture puis écriture réussies par la source `39b9e2e` sur 0029 restaurée. Les trois clusters jetables ont été arrêtés et supprimés. Cette preuve locale couvre la base et le retour du code 0029. Les démarrages d'unités, la bascule et les interruptions sous Linux restent à qualifier.

## Préparer le laboratoire Linux

1. Utiliser une VM jetable sans NIC, avec console série, disque en overlay et fixtures PASS, HUB et calendrier locales. Vérifier l'identité de la VM, les montages et l'absence de route vers les portails avant de démarrer un service. CT9203 et CT105 restent hors périmètre. Utiliser exclusivement des données et clés synthétiques.
2. Construire le témoin exact `39b9e2e` et le candidat exact à partir de deux exports Git distincts. Se servir de leurs propres verrous, wheels, dist, unités et fichiers de configuration. Préparer en amont les wheels dépendants de la plateforme et les exécutables pour l'architecture du guest. Attester les SHA Git et les empreintes des artefacts, des verrous, de toutes les migrations et des unités. Le manifeste CI lie le fichier 0030. Pour la recette, sceller aussi l'export source qui fournit 0031, 0032 et 0033.
3. Préparer PostgreSQL 15 avec `initdb`, `pg_ctl`, `pg_dump`, `pg_restore`, `psql` et `createdb` issus de la même installation. Prévoir des clusters distincts pour le témoin 0029, le candidat et la restauration. Distinguer les rôles web, sync et migration. Vérifier les unités avec `systemd-analyze verify`, les credentials synthétiques natifs, les permissions du socket web, le rôle sync fourni par chaque version et `pg_hba_file_rules`. Garder `BOTNOTE_ACADEMIC_ARCHIVE_DIR` et `BOTNOTE_ACADEMIC_ARCHIVE_RECIPIENT` absentes des environnements effectifs.

## Séquence à qualifier

1. Démarrer `39b9e2e` auprès du témoin 0029. Relever la révision, la santé des unités, les chemins effectifs, le statut de la séquence opérationnelle et les résultats synthétiques de référence. Fermer l'admission, arrêter le socket, les workers, le scheduler et les timers capables d'écrire et vérifier la quiescence PostgreSQL. Produire un dump custom chiffré et vérifier son empreinte avant chaque restauration.
2. Restaurer le dump sur le cluster candidat avec `pg_restore --single-transaction --exit-on-error`. Vérifier 0029, la séquence et les lignes de référence. Restaurer une seconde copie dans le cluster de secours et établir l'empreinte du témoin restauré avec un dump logique reproductible entre restaurations. Contrôler aussi les invariants de la base témoin avant et après. PostgreSQL peut reformater les contraintes lors d'une restauration, ce qui rend fragile la comparaison brute entre le dump de la source et celui de la restauration.
3. Avec les écritures toujours arrêtées, appliquer `alembic upgrade 0033` depuis l'export candidat vérifié et confirmer les quatre transitions jusqu'à 0033. Installer ses unités et droits PostgreSQL, sélectionner ensemble le code, le runtime et la base, lancer `daemon-reload` puis démarrer les services du candidat. Vérifier la révision active et réaliser une lecture et une écriture synthétiques à travers l'application. Exercer connexion IMT asynchrone, calendrier, PASS multipage et tronqué, reprise HUB, COMPÉTENCES partielles, classement GPA et moyenne, interface Résultats et séparation des sessions. Garder l'admission externe fermée.
4. Exercer le scénario nominal et les interruptions après migration et après bascule, ainsi que la perte de signal de vie worker ou PostgreSQL. Sur incident, arrêter d'abord le candidat et ses écritures, restaurer à neuf dans un cluster distinct depuis le dump scellé, contrôler 0029, données, séquence et absence des tables propres à la release, puis sélectionner le code, le runtime, les unités et le rôle PostgreSQL de `39b9e2e` ensemble avec la base restaurée. Rejouer un parcours académique et une écriture 0029 et comparer le témoin initial. Le rollback opérationnel utilise la restauration du dump 0029.
5. Capturer révisions, chronométrages, résultats métier, état des unités et arrêté effectif de l'invité. Sceller le journal série et les empreintes. Vérifier l'arrêt des services et clusters jetables, l'absence de processus QEMU correspondant et le retrait de l'overlay, puis laisser les runners temporaires désactivés.

Conserver les bornes historiques de restauration de 300 s et de reprise des files 0029 strictement inférieure à 120 s, et observer la stabilité du candidat pendant au moins 60 s dans le scénario nominal. Les budgets historiques restent à 3/3 pour Phase 1.3, staging et les qualifications PCT, W17, CI et Linux composants, à 1/1 pour l'essai VM supplémentaire et à 9/9 pour les livraisons. Les essais dédiés COMPÉTENCES 0029 restent dans leur dossier. Le lanceur VM Phase 1.3 attend des marqueurs 0032 et ne constitue pas une preuve 0033. Qualifier le support et les marqueurs 0033 avant toute réservation d'un cycle Linux.

## Support Linux de la release 0033

Le diff récupéré du support est conservé dans `tmp/release-0033-reprise-20261126/worktree-recovery.patch` sous le dépôt principal. La qualification en invité reste ouverte. Tout démarrage exige un nouveau budget explicite.

Sur macOS ARM64, depuis la racine de ce worktree, préparer un nouveau répertoire de preuve. `historical` désigne le dossier `tmp/phase13-qualification-66162ab/support-arm64` du worktree qui conserve les ressources Debian ARM64. Le constructeur vérifie leurs empreintes, le manifeste de livraison et les deux archives source par comparaison avec Git. Il relit le média ISO avant de le sceller. Les deux applications et leurs frontends viennent de la livraison de `4c059060` et de `39b9e2e`.

```bash
historical=/chemin/vers/tmp/phase13-qualification-66162ab/support-arm64
delivery=/tmp/botnote-full-0033-delivery
evidence=/tmp/botnote-0033-linux-nouveau-cycle
bios=/opt/homebrew/share/qemu/edk2-aarch64-code.fd

bash scripts/prepare_release_0033.sh "$delivery" "$historical" "$evidence"
(cd "$evidence" && shasum -a 256 --status -c image.sha256)
python3 -B scripts/boot_release_0033.py "$evidence/vm" \
  --base "$historical/debian-12-generic-arm64.qcow2" \
  --seed "$evidence/qualification.iso" --bios "$bios" --timeout 900
```

Le lanceur exige les preuves dans l’ordre, les bornes de temps, l’arrêt du guest et le retrait de l’overlay. Le superviseur écrit `vm/output.log` et `vm/supervisor.jsonl`. Le lanceur scelle ces deux fichiers dans `vm/serial.sha256`. Les scénarios utilisent le même dump 0029 chiffré et des clusters recréés pour chaque restauration. Le témoin 0029 reste isolé sur son socket privé. Les URLs des fixtures de portail se résolvent sur la boucle locale du guest, avec une autorité de certification et des clés éphémères. La capture académique reste inactive.

| Scénario | Point de contrôle |
| --- | --- |
| Nominal | Lectures et écritures par la connexion IMT synthétique 0033, santé et heartbeat du worker pendant au moins 60 s, puis rollback de répétition. |
| Après migration | Reprise depuis le dump 0029 au point où le schéma candidat est prêt et les services sont encore arrêtés. |
| Après bascule | Reprise depuis le dump après démarrage et écriture par le candidat. |
| Worker indisponible | Suspension du worker, constat que son heartbeat cesse d’avancer, puis arrêt forcé et reprise. |
| PostgreSQL indisponible | Arrêt du cluster candidat et constat d’échec de la sonde de disponibilité avant restauration. |

La recette opérationnelle en VM emploie les fixtures PASS et HUB du laboratoire historique, ainsi que les files calendrier, sync et outbox restaurées. Les parcours complémentaires PASS multipage et tronqué, COMPÉTENCES partielles, classement GPA et moyenne et interface Résultats sont vérifiés par les suites du candidat scellé. Ils exigent encore un rejeu intégré avant une qualification Linux complète au sens de la séquence ci-dessus.

## Résultat des essais dédiés du 26 novembre 2026

- Les deux archives sources coïncident avec les exports Git exacts. Le bundle 0033 et sa copie roundtrip passent le contrôle des 122 fichiers. L’ISO du troisième essai a été relu et scellé à l’ancien chemin `/tmp/botnote-0033-linux-cycle3/qualification.iso`. Les 17 tests de supervision et de contrat passent, ainsi que ShellCheck. Le rejeu PostgreSQL 15 local réussit la migration, l’écriture 0033, la restauration chiffrée 0029 et une écriture par `39b9e2e`. Les 128 tests académiques ciblés réussissent aussi en local.
- Cycle 1. Le superviseur a atteint le délai de 900 s avant les preuves cloud-init. Cycle 2. L’isolement est confirmé et l’installation des paquets se termine. Le journal cloud-init du disque jetable indique `EIO` sur la sortie directe vers `ttyAMA0`. La journalisation par `tee` est rétablie dans l’ISO suivant.
- Cycle 3. L’isolement et la fin de l’installation hors ligne sont observés sur la console. QEMU cesse de progresser avant la preuve d’installation des deux runtimes. Le temps CPU et la taille du disque jetable sont restés fixes pendant plus de deux minutes. Le lanceur a constaté l’absence de preuve terminale après l’arrêt demandé de QEMU. La cause de l’arrêt de progression reste à établir.
- Les trois rapports du superviseur confirment la suppression de l’overlay. Les journaux et leurs empreintes étaient conservés sous `/tmp/botnote-0033-linux-cycle{1,2,3}/vm/`, effacés lors du redémarrage. Aucun runner temporaire n’a été créé.
- Budget dédié 0033 consommé **3/3**. **NO-GO Linux/systemd**. Les cinq scénarios opérationnels restent à exécuter jusqu’à leur preuve terminale. Les preuves PostgreSQL locales et les suites du candidat restent valides dans leur environnement. Le circuit `d4c6ac0` sur 0029 et les budgets historiques sont préservés. CT9203, CT105 et les portails réels sont restés hors intervention.
- Après revue, le support vérifie explicitement l’arrêt des unités capables d’écrire et l’absence de connexions au cluster 0029 restauré avant de l’arrêter. L’ISO corrigé avait été scellé à l’ancien chemin `/tmp/botnote-0033-linux-support/qualification.iso` puis exécuté lors de la reprise ci-dessous.

## Reprise avec un budget Linux distinct

- Le dernier journal série historique contient des échecs de vidage et de fermeture de `guest.qcow2` portant `No space left on device` après le signal d’arrêt. La cause du blocage antérieur reste indéterminée. Le lanceur 0033 exige 2 Gio libres sur le volume de preuve avant de créer l’overlay. Il demande à QEMU de signaler les erreurs d’écriture au guest et rejette une preuve terminale accompagnée d’un `ENOSPC` QEMU.
- L’ISO d’origine correspond à `7e03e0cfce43e1af326b0067f35b8a7c4cdfadb1b1efad577db14a9fa3763d67`. Le manifeste interne est valide et les deux sources embarquées correspondent octet pour octet aux exports Git `39b9e2e` et `4c05906`.
- Essai 1 du nouveau budget, `/tmp/botnote-0033-linux-retry-1/vm`. Démarrage sans NIC, installation Debian et compilation Python atteintes. L’installation des runtimes échoue sur la dépendance de build `packaging>=24.0` demandée par `wheel`. Extinction et retrait de l’overlay vérifiés. L’installateur retire `wheel` de l’environnement d’exécution, qui installe des wheels préconstruits, et conserve les verrous applicatifs et les artefacts des deux releases.
- Le rejeu local confirme 126 tests académiques, deux parcours de classement PostgreSQL et cinq scénarios Chromium, plus la migration et la restauration chiffrée avec lecture et écriture par le code exact de `39b9e2e`. Les journaux avaient été scellés à l’ancien chemin `/tmp/botnote-0033-linux-retry-local`.
- Essai 2, `/tmp/botnote-0033-linux-retry-2/vm`. Les deux runtimes s’installent et le cluster témoin atteint 0029. Le chargement des fixtures échoue sous l’identité PostgreSQL qui hérite du répertoire du support réservé à root. L’extinction et le retrait de l’overlay sont vérifiés. Le script corrigé démarre dans un répertoire traversable et transmet la fixture sous contrôle de root par l’entrée standard.
- Le seuil historique S04 de reprise des files commence juste avant le démarrage des workers, suivant la [fiche Phase 1.3](decisions/phase-1.3-fiche-approbation-recette-isolee.md). Le lanceur 0033 mesure aussi la restauration depuis le point d’interruption jusqu’à la quiescence vérifiée du cluster restauré.
- Essai 3, démarré à 20 h 16 CET sur un troisième ISO dont le manifeste et le script invité ont été vérifiés avant lancement. À 20 h 20 CET, le guest sans NIC avait terminé l’installation Debian et QEMU était encore actif. Le redémarrage de l’hôte à 20 h 45 a effacé le worktree temporaire, les ISO et les journaux de `/tmp`. Le résultat terminal du troisième essai est indéterminé. Le chemin d’overlay a disparu avec `/tmp` et aucun processus QEMU de recette n’est actif. La preuve que le superviseur a effectué son nettoyage reste indisponible pour cet essai.
- Les extraits récupérés dans la session Codex sont répertoriés et scellés dans `tmp/release-0033-reprise-20261126/extraits.sha256` sous le dépôt principal. Les deux premières issues et leur nettoyage avaient été vérifiés avant le redémarrage. Les extraits conservent ces observations et la dernière observation de l’essai 3. Les journaux complets et les manifestes originaux de `/tmp` restent indisponibles.
- Nouveau budget consommé **3/3**. **NO-GO Linux/systemd**. La bascule, les interruptions, le retour vers `39b9e2e` et le rejeu métier complet en invité restent à prouver. La restauration chiffrée et la lecture-écriture 0029 sont prouvées dans le rejeu PostgreSQL local. Les cinq scénarios Chromium ont tourné localement avec des fixtures synthétiques.

## Préparation durable du 27 novembre 2026

- Les deux manifestes récupérés ont été contrôlés et le patch a passé `git apply -R --check` sur le worktree de reprise à `ae39c59`, avant les modifications locales. Les journaux historiques complets du troisième essai restent indisponibles.
- Sous le dépôt principal, `tmp/release-0033-local.U7uz4AKF/` est un répertoire ignoré et durable. `delivery/` contient les exports Git de `39b9e2e710c3e89f565c98ef60581f2b521bce44` et `4c0590606931c65771394a93b63acb5cd474be23`, les wheels construites depuis leurs sources et les frontends issus de leurs verrous gelés. Les wheels utilisent Python 3.12, Setuptools 84.1.0, wheel 0.47.0 et le timestamp de chaque commit. Les frontends utilisent Node 24.18.1 et pnpm 12.3.4. Les octets de cette reconstruction ont leur propre empreinte. Le vérificateur de bundle 0033 a validé 122 fichiers.
- `delivery/SHA256SUMS` couvre 241 fichiers et a pour SHA-256 `c6ddc0ed6ad993c0d184a2050625994933ce30c38df60c2432bda52614828e3e`. Fournir cette empreinte en quatrième argument de `prepare_release_0033.sh` pour reconstruire depuis ce lot. Le mode à trois arguments conserve l’empreinte historique. Le constructeur compare les exports sources complets à Git et applique les patchs des fixtures dans un répertoire isolé de la découverte du dépôt parent.
- `linux/qualification.iso` a pour SHA-256 `ba88b2e8686a9ca39931a415727ccdac000cf62c23b71a160931f3fe3672c827`. Le constructeur a relu le média, vérifié le manifeste interne et la comparaison des 239 fichiers 0029 et 0033 embarqués a réussi. `linux/host/host.sha256` scelle la copie du disque Debian de référence et le firmware ARM64.
- `collecte-synthetique/` contient les preuves d'un processus local émettant une sortie série complète, incomplète ou avec `ENOSPC`. Le lanceur et le superviseur ont validé le premier cas, rejeté les deux autres, nettoyé les trois espaces de travail et scellé chaque paire `output.log` et `supervisor.jsonl`. Les 7 tests du support, les 13 tests du superviseur et ShellCheck au niveau avertissement passent. Aucun démarrage de VM. Les deux budgets 0033 restent à **3/3** et le statut reste **NO-GO Linux/systemd**.
