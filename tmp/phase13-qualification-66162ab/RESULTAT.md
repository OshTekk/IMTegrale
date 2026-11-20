# Phase 1.3 — Résultat du précontrôle du 18 novembre 2026

La qualification de `66162abd87a53b14bc86e570b836817c351527ac` reste en attente. La préparation a progressé le 20 novembre. La mise en service reste en attente de la décision distincte prévue par `4be805e`.

## Dernier essai unique du 20 novembre 2026

La VM Debian 12 arm64 a démarré sous QEMU/HVF, avec systemd PID 1, sans carte réseau ni route IPv4 ou IPv6 dans les tables principales. Les applications restent les artefacts scellés `39b9e2e` (0029) et `0b48fe6` (0032). ISO `qualification-seed-final-check.iso`, nouveau journal série `guest-qualification-final-check.log` et empreintes `final-check-preuves.sha256` dans `support-arm64/`. Un seul lancement pour cette reprise.

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Migration, témoin et rapprochement | 0030, 0031 et 0032 appliquées, témoin concordant, contrats SQL et score matérialisé vérifiés. La doublure Telegram a reçu le premier envoi. Sur le cluster restauré distinct, la note est rejouée, le statut Telegram est rapproché avec 1 puis 0 mise à jour, et le web 0029 répond. | PASS pour ces contrôles |
| Reprise 0029 | Répertoire de verrous `2770 root:botnote-sync-lock`. Le drop-in limité au calendrier accorde le groupe et le montage inscriptible. Les trois workers ont démarré et le worker sync a parsé PASS. Les trois `PermissionError` antérieures ne réapparaissent pas dans le journal. Le script s’arrête environ deux secondes après le démarrage des workers et avant le marqueur final. L’assertion exacte n’est pas journalisée. Ni le second comptage Telegram, ni le scheduler, ni le délai global n’ont de preuve terminale. | PARTIEL, reprise complète non qualifiée |
| Sondes 0032 | Le noyau refuse AF_INET et AF_INET6 avec errno 97 au web et la lecture PostgreSQL par socket Unix passe. La sonde mTLS corrigée vérifie l’identité du serveur, le rejet avant HTTP et la présentation effective du certificat non approuvé. Le scénario s’est arrêté avant d’atteindre cette sonde, l’inspection des clés natives, la capture inactive après import et les parcours 503/202, ticket et CSRF. | PASS pour l’isolation web, autres parcours NON EXÉCUTÉS |
| Nettoyage | Marqueurs de nettoyage applicatif et PostgreSQL, arrêt invité, suppression de l’overlay. Contrôle hôte indépendant dans `final-check-host-cleanup.txt` avec 0 processus QEMU et 0 disque temporaire de recette. | PASS |

Audit indépendant du support et du compte rendu : `VERDICT: PASS`. L’arrêt est une assertion de recette après restauration, de cause exacte inconnue. QEMU a démarré et s’est arrêté. La Phase 1.3 reste ouverte. Aucun second lancement, accès à CT105 ou aux portails réels, CI distante ou déploiement. Journaux antérieurs conservés, capture inactive, `d4c6ac0` dans le circuit PostgreSQL 0029, budgets historiques intacts.

## Essai du 20 novembre de 22:13 à 22:17 CET avec l’image demandée

Commande depuis `support-arm64` `python3 boot-offline.py qualification-seed-next.iso guest-qualification-next.log`. Empreinte de l’ISO vérifiée avant le démarrage. Journal série et empreintes de l’image, du lanceur et des trois journaux antérieurs dans `essai-next-preuves.sha256`. Seuils conservés de la section Préparation et provenance.

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Plateforme et isolation | Debian 12 ARM64, systemd 252.39 en PID 1, QEMU sans carte réseau, seule interface `lo`, tables principales IPv4 et IPv6 sans route. `BOTNOTE_ISOLATION_OK` à 22:16:05 CET. Compatibilité avec le profil cible à établir pour les unités et la chaîne mTLS. | PASS pour l’isolation de la VM |
| Provisionnement | PostgreSQL 15.20 installé depuis les seuls paquets locaux. Runtimes 0029 et 0032 installés, dépendances vérifiées par `pip check`. Le support scelle les roues applicatives `7a03f88f…` et `f5694102…` dans `application-wheels.sha256`. | PASS |
| Témoin et sauvegarde 0029 | Premier cluster ID `7710365839293448734`. Révision 0029 vérifiée. Un compte, une note, un profil, quatre jobs et deux notifications synthétiques. Aucun autre backend client au contrôle avant le dump. SHA-256 témoin `4288d202662bb6adf868d356777998acc5ad11a09eb2c48c3fbe1bcf1a1c2213`, dump custom `9aff5f25738071b4a14efabe5fd6e82e544ca497a25ebebec3f9b12d9ed08b3b`. | PASS pour le témoin et le dump |
| Migration | Alembic a terminé les upgrades avec lecture des révisions 0030, 0031 et 0032. Temps granulaire affiché de 1 s, 0 s et 1 s. `cmp` a passé sur les colonnes métier et files incluses dans le témoin, avant toute relance applicative. | PASS pour les révisions et le périmètre du témoin |
| Contrats 0032 | L’initialisation des entrées de recette `imt_login` et `telegram_test` a échoué à 22:17:24 CET. Le script importait uniquement `app.models_operations` dans ce processus. SQLAlchemy ne pouvait pas résoudre le modèle `accounts` au flush et a levé `NoReferencedTableError`. | ÉCHEC du scénario de recette |
| TAF, historique et scores matérialisés | Aucun contrôle pendant cet essai. | NON EXÉCUTÉ |
| Restauration et rapprochement | Mise à jour synthétique de la note de 14 à 15 observée par le script côté migré, puis arrêt à l’insertion des deux entrées ci-dessus. Aucun second cluster créé et aucun rejeu. | NON EXÉCUTÉ |
| Unités, clés natives, refus de sockets et SQL depuis le web, socket hérité, mTLS, capture et clé publique absente | Les deux runtimes étaient disponibles. Le support embarqué ne lance aucun service applicatif. | NON EXÉCUTÉ |
| Admission, PASS HTML4.0, HUB/CAS, ticket, CSRF, files et outbox | Le support embarqué ne lance ni application ni doublures. | NON EXÉCUTÉ |
| Nettoyage | Arrêt PostgreSQL confirmé, répertoire de travail enlevé, VM éteinte et overlay supprimé. Marqueurs `BOTNOTE_DATABASE_CLEANUP_OK` et `BOTNOTE_HOST_OVERLAY_CLEANUP_OK`. Le lanceur s’est terminé avec le code 1 attendu suite à l’arrêt de recette. | PASS |

## Première correction du support, de 22:18 à 22:22 CET

ISO dérivée `qualification-seed-followup.iso`, lancée avec le même `boot-offline.py` et le journal neuf `guest-qualification-followup.log`. Flux de données inchangé et import de `app.models.Account` ajouté au script d’insertion de recette. Ajout de sondes HTTP et SQL sur le support local. Les artefacts applicatifs 0029 et 0032 restent les mêmes.

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Profil de recette | QEMU sans interface externe. PASS, HUB, CAS et Telegram résolus sur `127.0.0.1`. Mode `development`, TLS synthétique direct sur le socket, PostgreSQL par socket Unix explicite, secrets synthétiques. Web sous `botnote`, `PrivateNetwork=yes`, `ProtectSystem=strict`, `RestrictAddressFamilies=AF_UNIX`. Fragment d’origine et drop-in de sonde `ExecStartPre` déclaré. Le chemin de distribution frontend visait un sous-répertoire absent. Proxy, filtrage de production et mode production restent hors équivalence de cette mesure. | PASS pour les paramètres observés, profil cible incomplet |
| Accès réseau du web | Requête Unix réussie sur 0029 et 0032. Sur 0032, échec de la création d’un socket IPv4 puis IPv6 avec errno 97. `botnote-web.socket` démarré et requête de santé authentifiée sur ce point d’entrée. | PASS |
| Clés et capture | La sonde web 0032 a vérifié l’illisibilité de la source privée et l’absence des variables de capture dans le web. Le contrôle de lecture seule était conditionnel à la présence de la clé publique, sans preuve positive de ce montage dans le journal. Les montages du worker et l’inventaire des écritures après import restent à vérifier. | PASS pour les assertions web inconditionnelles, NON EXÉCUTÉ pour la preuve complète |
| Migration et contrats SQL | Web 4.8.0 actif avant la quiescence. Dump scellé à 22:22:36 CET, versions 0030, 0031, 0032 mesurées à 1, 0 et 1 s. Témoin inchangé sur les colonnes prélevées. Les états de publication initiaux sont nuls et les tables d’historique sont vides. TAF ordonné et refus `23514` et `23505`. Rejeu synthétique appliqué dans une transaction annulée, score 15,33, vérification au 1er janvier 2026 à 12:00 UTC, segment présent, blocage faux, rattachement à l’import, six révisions liées au même compte. Mutations refusées avec `42501` et référence intercomptes avec `23503`. Les deux types 0032 acceptés. Types hors liste non testés lors de cet essai. | PASS pour les contrôles mesurés |
| Restauration et écritures | Identifiants des clusters `7710367175718883880` et `7710367205784134462`. Empreinte du dump vérifiée, `pg_restore --exit-on-error`, révision 0029 et témoin initial concordants. La note 14 → 15 a été rejouée avec garde `WHERE raw_score=14` et relue à 15 deux fois. Les deux entrées propres à 0032, seules pertes prévues dans ce registre, sont absentes de la restauration. Le web 4.8.0 a répondu sur le second cluster en 2 s mesurées du déclencheur à la santé du web. Aucun consommateur hérité ni effet externe de recette rejoué dans cet essai. | PASS pour la restauration SQL, le rapprochement des trois écritures et la santé 0029 |
| mTLS et parcours | Le client de confiance a obtenu HTTP 200. Le sans-certificat a reçu une fermeture avant HTTP. Le test est sorti en erreur car il attendait uniquement une exception TLS plutôt que la fermeture observée par le client. Le certificat non approuvé et les suites d’admission n’ont pas été atteints. | ÉCHEC du scénario de preuve mTLS |
| Nettoyage | Arrêts applicatifs et des deux clusters, arrêt invité et suppression de l’overlay, confirmés par les trois marqueurs de nettoyage et par l’extinction invitée à 22:22:44 CET environ. | PASS |

## Deuxième correction du support, de 22:23 à 22:27 CET

ISO dérivée `qualification-seed-followup-r2.iso`, même lanceur, journal neuf `guest-qualification-followup-r2.log`. Chemin du frontend corrigé et sonde mTLS passée à OpenSSL pour distinguer la fermeture avant HTTP. Le manifeste `correction-r2-preuves.sha256` lie l’image au journal.

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Migration et contrôles 0032 | Témoin 0029 identique après 0030, 0031 et 0032. Contrôles TAF, historique et score répétés. Types hérités présents, `imt_login` et `telegram_test` acceptés, types hors liste refusés par `ck_durable_jobs_kind` et `ck_notification_outbox_kind` avec `23514`. | PASS |
| Restauration sur le second cluster et santé | Empreinte du dump vérifiée, révision 0029 et témoin relus, mêmes trois écritures rapprochées. Le web 4.8.0 a interrogé PostgreSQL par socket Unix, puis login synthétique et tableau de bord ont répondu HTTP 200. PASS et HUB/CAS n’ont appelé que les doublures. Délai affiché de 3 s, jusqu’à ce parcours. | PASS pour la restauration SQL, le rapprochement des trois écritures et le parcours 0029 |
| Configuration 0032 | Mode `development`, fragments d’origine, drop-in web de sonde et aucun drop-in worker/socket. Le listener effectif est `127.0.0.1:8443`. Le web a relu PostgreSQL par socket Unix et le noyau a refusé la création des sockets IPv4/IPv6 avec errno 97. Aucun proxy cible ni filtrage de production mesuré. | PASS pour les paramètres observés, profil cible incomplet |
| mTLS | Client de confiance HTTP 200. OpenSSL a vérifié la chaîne serveur puis reçu un EOF avant HTTP sans certificat client. Le script imposait une alerte TLS explicite et a arrêté la séquence sur cet EOF. Le certificat client non approuvé reste non testé. | ÉCHEC du scénario de preuve complet |
| Configuration du worker en exécution, capture et parcours 0032 | Le script n’a pas atteint la vérification des montages natifs worker, de la capture après PASS/HUB sur 0032, du 503 sans clé, de l’admission HTTP 202 ni des tickets et du CSRF. La capture n’a été configurée dans aucun environnement. | NON EXÉCUTÉ |
| Nettoyage | Marqueurs applicatif, PostgreSQL et overlay présents. Extinction invitée et fin du lanceur vérifiées. | PASS |

## Troisième correction du support, de 22:27 à 22:33 CET

ISO `qualification-seed-queue-recovery.iso` et journal neuf `guest-qualification-queue-recovery.log`. Le scénario des files utilise un nouveau témoin 0029 et des doublures sur la boucle locale pour PASS, HUB, CAS, Telegram et le calendrier. Le calendrier résout vers une adresse assignée uniquement à `lo`, confirmée par la route locale avant tout service. Les tables de routage principales restent vides. Les empreintes et la vérification hôte sont dans `files-reprise-preuves.sha256`.

| Contrôle | Observation | Statut |
| --- | --- | --- |
| État initial et migration | Login et tableau de bord sur le web 0029. Cas en attente et terminés dans les files, état du calendrier et notification en attente reliée à la note synthétique. Sur 0030, 0031, 0032, durée affichée de 0, 1 et 0 s, témoin comparé sans divergence dans le périmètre des colonnes relevées. Les contrôles SQL 0032 ont de nouveau passé. | PASS |
| Effet sur 0032 | Une livraison pour la notification héritée `fixture-pending` en une tentative et 1 s affichée. Un seul appel à la doublure Telegram avant arrêt, entrée historique `fixture-delivered` inchangée. Les workers sync et calendar du candidat ne faisaient pas partie de ce scénario. | PASS pour le seul effet Telegram |
| Restauration et rapprochement | Clusters `7710369317103940131` et `7710369372726768589`. Dump scellé relu et vérifié, restauration avec `pg_restore --exit-on-error` et révision 0029. Témoin initial concordant avant rejeu. Note préservée à 15, deux entrées propres à 0032 absentes comme prévu. Le statut de la notification envoyée avant restauration a été rapproché sous garde sur le second cluster, avec une ligne modifiée au premier passage et zéro au second. Web 0029 en santé sur le cluster restauré. | PASS pour la restauration SQL, la note et le rapprochement du statut Telegram |
| Reprise après restauration | Démarrage des workers sync, calendar et outbox à 22:31:06 CET. Sync a parsé un export PASS d’une note, avec avertissements de rafraîchissement du profil et de COMPETENCES. Le succès terminal de son job n’a pas été vérifié. Calendar a journalisé `PermissionError` aux tentatives 1, 2 et 3. Le détail de l’opération refusée n’est pas dans le journal. Le critère de deux jobs réussis en une tentative n’a pas été atteint au seuil de 120 s. Le contrôle du nombre final d’envois Telegram et le démarrage du scheduler étaient après ce point. | ÉCHEC pour la reprise, NON EXÉCUTÉ pour le compte final d’envois et le scheduler |
| Délai global de restauration | Déclencheur à 22:31:03 CET. L’échec du contrôle des files a interrompu le scénario avant le dernier contrôle attendu. Le délai global de récupération de toutes les fonctions n’est pas qualifié. | ÉCHEC |
| Nettoyage | Arrêt du web, des workers et des doublures, arrêt des deux clusters, extinction invitée et suppression de l’overlay. À 22:33:27 CET, contrôle hôte indépendant par `ps` et `find` sans processus QEMU de qualification ni overlay résiduel. | PASS |

Les trois cycles correctifs locaux sont consommés. Les quatre nouveaux journaux et les trois essais précédents sont conservés. La qualification locale de bout en bout reste en attente. Restent ouverts la matrice du profil cible, les montages natifs, la capture après import sur 0032, le certificat client non approuvé, les parcours 503 et 202, les tickets et le CSRF sur 0032, ainsi que la reprise complète et sans doublon des files. Aucun flux PASS structuré autorisé n’a été établi. Aucun accès à CT105 ou aux portails réels, aucune recherche de reçus, aucune CI distante et aucun déploiement. Capture inactive, `d4c6ac0` dans le circuit PostgreSQL 0029, PCT/W17/CI/Linux composants à 3/3 et livraison à 9/9.

## Préparation et essais du 20 novembre à 18:33 CET

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Support hors ligne | Sous `support-arm64/`, image Debian 12 ARM64 et DVD vérifiés contre les manifests Debian, deux archives Git, 49 roues Linux épinglées par version, source Python 3.11.18 vérifiée contre le verrou, deux roues applicatives construites hors ligne, deux builds frontend et 104 paquets Debian dont PostgreSQL 15.20. Empreintes dans `support-manifest.txt` et les manifests associés. | PASS (préparation) |
| Isolation effective | QEMU 11.1.3, ARM64, accélération HVF, 4 vCPU et 4 Gio. Les trois VM ont démarré Debian 12 avec systemd PID 1, seulement `lo`, et sans route IPv4 ou IPv6 dans la table principale. Voir les marqueurs `BOTNOTE_ISOLATION_OK` dans `guest-bootstrap*.log`. La comparaison des unités dans `configuration-source.txt` reste statique. | PASS (isolation VM) |
| Provisionnement | R1 : noms Joliet modifiés et empreintes illisibles. R2 : paquet recherché sur le média au lieu du répertoire extrait. R3 : APT a résolu 69 nouveaux paquets puis `--no-download` a provoqué une erreur de chemin interne avant l’installation. La correction désactive les sources APT et conserve la VM sans carte réseau. Elle a installé PostgreSQL 15.20 à partir des seuls paquets locaux dans un conteneur Debian ARM64 jetable sans réseau. Voir `apt-offline-check.log`. | VM en échec, correctif APT vérifié en conteneur |
| Migration et restauration | Les trois essais VM se sont arrêtés avant la création du premier cluster. `migrate-restore-guest.sh` prépare un témoin synthétique, un dump scellé, les trois révisions et la restauration sur un cluster distinct. Il reste à l’exécuter en VM, puis à mesurer les unités effectives et les parcours HTTP, mTLS et de reprise des files prévus au protocole. | NON EXÉCUTÉ |
| Nettoyage | Les trois exécutions QEMU sont terminées, leurs disques temporaires ont été supprimés et aucun conteneur de préparation ou de contrôle ne subsiste. Vérification à 18:33:04 CET dans `support-arm64/cleanup-20nov.txt`. | PASS |

La nouvelle image de support `support-arm64/qualification-seed-next.iso` intègre la correction vérifiée, avec empreinte `qualification-seed-next.sha256`. Les trois essais sont conservés. Cette image n’a pas été démarrée lors de cette série. Aucun accès à CT105 ou aux portails réels, aucune CI distante, aucune recherche de reçus et aucun déploiement. Capture inactive, circuit 0029 séparé et budgets historiques intacts.

## Reprise du 20 novembre 2026 à 17:54 CET

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Support VM Debian 12 avec systemd et PostgreSQL 15 | Aucun support exploitable identifié dans le dépôt, les emplacements VM usuels et les supports locaux lisibles examinés. L’initialisation de l’inventaire Parallels et celle du démon OrbStack ont échoué sous les restrictions de la session. L’inventaire Docker était indisponible. | ÉCHEC (prérequis non établi) |
| Dépendances Linux des deux versions | Les seules roues repérées lors de cette reprise sont des artefacts applicatifs locaux. Aucun ensemble de dépendances hors ligne complet pour les deux versions n’a été identifié. | ÉCHEC (prérequis non établi) |
| Configuration cible, migration 0029 → 0032 et restauration sur un second cluster | Arrêt au précontrôle. Aucun démarrage de VM de recette demandé, aucun cluster synthétique initialisé. | NON EXÉCUTÉ |
| Nettoyage | Aucun artefact de recette créé pendant ce précontrôle. Vérification globale des processus de l’hôte indisponible car `ps` est interdit par le bac à sable. | AUCUNE RESSOURCE DE RECETTE CRÉÉE |

Mise en service en attente et capture inactive. `d4c6ac0` reste dans le circuit PostgreSQL 0029 et hors de l’ascendance du candidat. Budgets historiques conservés. Aucun accès à CT105 ou aux portails réels, aucune recherche de reçus, aucune CI distante et aucun déploiement.

## Reprise du 18 novembre 2026 à 21:52 UTC

| Contrôle | Observation | Statut |
| --- | --- | --- |
| Support Debian 12 hors ligne avec systemd et PostgreSQL 15 | Inventaires Parallels et OrbStack vides. Aucun support VM Debian 12 adapté dans les emplacements locaux examinés. L’image Docker `debian:bookworm-slim` est un conteneur Linux arm64. Le cache Homebrew contient une archive de l’émulateur QEMU. | ÉCHEC (prérequis) |
| Dépendances Linux des deux versions | Les roues natives Linux repérées dans `/private/tmp` sont x86_64. Aucun ensemble hors ligne complet pour les deux versions et un invité compatible n’a été identifié. | ÉCHEC (prérequis) |
| Configuration cible, migration 0029 → 0032 et restauration sur un second cluster | Arrêt au précontrôle. Aucun invité démarré, aucun cluster initialisé. Toutes les lignes de la matrice d’exécution restent en attente. | NON EXÉCUTÉ |
| Nettoyage | Vérification à 21:52:52 UTC. Inventaires Parallels et OrbStack vides, aucun conteneur Docker actif et aucun processus QEMU, Parallels invité ou PostgreSQL détecté. Aucun dump, clé synthétique ou service créé pendant cette reprise. | PASS |

Mise en service en attente, capture inactive et `d4c6ac0` maintenu dans son circuit PostgreSQL 0029. L’absence de ce commit dans l’ascendance du candidat a été revérifiée localement. Budgets PCT, W17, CI et Linux composants à 3/3, registre de livraison à 9/9. Aucun accès à CT105 ni aux portails réels, aucune recherche de reçus, aucune CI distante et aucun déploiement pendant cette reprise.

## Préparation et provenance

| Attendu | Observation | Statut |
| --- | --- | --- |
| Identifier les deux sources | Départ `39b9e2e710c3e89f565c98ef60581f2b521bce44`, dernier fichier de révision 0029. Candidat `0b48fe671913110a8701d79705599e320d3afc8e`, dernier fichier de révision 0032. SHA-256 des archives source Git et des verrous de dépendances dans `preflight.txt`. | PASS (source) |
| Rattacher les références historiques | Seul `STATE.md` diffère pour `7323bae` et `7e8aa64` par rapport au candidat. L’empreinte du journal VM historique correspond au protocole. | PASS (source) |
| Préparer hors ligne une VM jetable avec systemd et PostgreSQL 15, ainsi que les dépendances Linux des deux versions | La VM historique et son disque ont été supprimés. Inventaire local des VM Parallels et machines OrbStack vide. Docker dispose d’une image conteneur `debian:bookworm-slim` arm64. Le cache QEMU et les fichiers internes d’OrbStack ne fournissent pas une image Debian 12 équipée de systemd et PostgreSQL 15. Les archives Python Linux repérées dans `/private/tmp` contiennent des roues natives x86_64. Aucun ensemble local complet et compatible n’a été identifié. | ÉCHEC (prérequis) |
| Vérifier la compatibilité applicative 0029, l’identité du cluster et les artefacts exécutables, la configuration rendue, les routes, les sorties et les URL effectives | Aucun invité ou cluster de recette n’a été démarré. Les empreintes source ne certifient pas un artefact exécutable. | NON EXÉCUTÉ |

Seuils fixés en prévision de la reprise. Migration ≤ 120 s par révision et ≤ 300 s au total. Admission HTTP ≤ 5 s et reprise ≤ 120 s à partir du démarrage des consommateurs, avec au plus un effet par entrée due. Restauration ≤ 300 s du déclencheur au dernier contrôle réussi. Perte admissible de zéro ligne sauvegardée et de zéro écriture métier post-sauvegarde. Au plus deux écritures post-sauvegarde propres à 0032, désignées à l’avance dans le registre de recette, peuvent être abandonnées. Zéro sortie externe, divergence inexpliquée ou duplication. Arrêt sur prérequis manquant, destination indéterminée, dépassement, perte non autorisée ou effet non rapproché.

## Matrice des contrôles en attente

| Contrôle et attendu | Observation au précontrôle | Statut |
| --- | --- | --- |
| Configuration cible. Comparer noyau, systemd, PostgreSQL, unités et drop-ins, identités, droits, sockets, filtrage et chaîne mTLS au profil local. | Aucune configuration effective d’invité. | NON EXÉCUTÉ |
| Clés natives. Lecture seule, clé publique pour le web, paire pour le worker et clé privée illisible pour le web. | Aucun service lancé. | NON EXÉCUTÉ |
| Réseau et base. Refus IPv4/IPv6 dans le web, requête PostgreSQL par socket Unix, socket web hérité et trafic worker vers les doublures. | Aucune mesure de runtime. | NON EXÉCUTÉ |
| mTLS. Réponse applicative avec certificat de confiance, refus sans certificat ou avec certificat non approuvé. | Aucune requête de recette. | NON EXÉCUTÉ |
| Capture inactive. Variables absentes des processus et zéro fichier après PASS/HUB. | Aucune capture activée et aucun processus de recette lancé. La vérification d’environnement et d’écritures reste à effectuer en VM. | NON EXÉCUTÉ |
| Clé publique absente. HTTP 503, aucun job ni appel portail, maintien du tableau de bord et déconnexion CSRF, retour à l’admission après rétablissement. | Aucun parcours exécuté. | NON EXÉCUTÉ |
| Migration. Témoin métier et files sur 0029, quiescence, dump scellé, upgrades 0030, 0031, 0032 et comparaison avant redémarrage. | Aucun cluster, jeu de données, dump ou chronométrage. | NON EXÉCUTÉ |
| Contrôles 0032. Préférences TAF, historique des imports, scores matérialisés et types de jobs et notifications. | Aucune écriture de recette ni vérification SQL. | NON EXÉCUTÉ |
| Admission et reprise. Demande chiffrée HTTP 202, PASS HTML4.0 et HUB/CAS, ticket et CSRF, reprise des files et outbox avec un seul effet. | Aucun job ou effet à mesurer. Le flux PASS structuré autorisé reste indéterminé. | NON EXÉCUTÉ |
| Restauration. Second cluster 0029 distinct, dump vérifié, comparaison du témoin, rapprochement des écritures et effets, santé et reprise sans duplication. | Aucun registre post-sauvegarde, dump, cluster secondaire ou chronométrage. | NON EXÉCUTÉ |

## Nettoyage et périmètre

Le contrôle `cleanup.txt` relève l’absence de VM, d’émulateur, de cluster ou de processus créé pour cette qualification. Seul le dossier de preuve local est conservé. Aucun accès à CT105 ou aux portails réels, aucune recherche de reçus, aucune CI distante et aucun déploiement. Aucune activation de capture. `d4c6ac08e4dd8e7eda08d5d6a24150c526c301e5` demeure dans le circuit PostgreSQL 0029, hors de l’ascendance du candidat. Les budgets PCT, W17, CI et Linux composants restent à 3/3 et le registre de livraison à 9/9.
