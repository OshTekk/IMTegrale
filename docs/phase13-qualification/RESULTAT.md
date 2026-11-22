# Phase 1.3 — Essai VM hors ligne du 21 novembre 2026

La qualification reste ouverte. L’unique essai autorisé depuis `3a044b6a38ffb5b9c13e99a5109c4e296dfbae9a` s’est déroulé de 06:25:12 à 06:28:52 UTC. Le scénario a échoué à l’assertion `restore.calendar.subscription-succeeded` avec le code 1.

Les quatre tests locaux de journalisation ont passé. Le support `final-check` a été vérifié par empreinte et instrumenté dans une copie. Chaque fichier du nouvel ISO a été comparé à cette copie, y compris le script de restauration dans l’archive embarquée. Les runtimes de recette proviennent des artefacts scellés `39b9e2e` pour 0029 et `0b48fe6` pour 0032. Le seuil de reprise reste strictement inférieur à 120 s. L’ISO `qualification-seed.iso` a pour SHA-256 `d327fb8c36d6a37907e8566dbf79341a7b2c450337270821d0e4d697385b96f6`.

| Contrôle | Preuve dans `serial.log` | Résultat |
| --- | --- | --- |
| Isolation | `BOTNOTE_ISOLATION_OK`. QEMU avec `-nic none`, seule interface `lo` et tables principales IPv4 et IPv6 sans route. | PASS |
| Migration et restauration | 0030, 0031 et 0032 appliquées, témoin de migration concordant. Empreinte du dump, cluster restauré distinct, révision 0029, témoin et deux rejeux de la note vérifiés. Le web restauré répond. | PASS pour ces contrôles. Le délai global de 300 s reste non qualifié. |
| Files 0029 | Lignes 3379 à 3384. Les jobs sync et calendrier passent à `succeeded` en une tentative. La demande sync passe aussi. `BOTNOTE_ASSERT_FAIL id=restore.calendar.subscription-succeeded exit=1`. | ÉCHEC. Le statut attendu était `success`. La valeur observée n’est pas journalisée. Le décompte des événements et appels, le scheduler, l’absence de jobs en attente et `BOTNOTE_0029_QUEUES_OK` restent sans preuve terminale. |
| Telegram | Lignes 3307 et 3333. `BOTNOTE_0032_OUTBOX_EFFECT_OK` atteste un appel synthétique en 2 s. `BOTNOTE_OUTBOX_LEDGER_RECONCILED` atteste 1 puis 0 mise à jour lors des deux rejeux. | PASS pour l’envoi et le rapprochement. Les comptages avant et après le scheduler et les deux états terminaux de l’outbox restaurée n’ont pas été contrôlés. |
| Admission 0032 | Lignes 3395 à 3413. PostgreSQL par socket Unix, refus IPv4 et IPv6 avec `errno=97`, clé publique lisible et montée en lecture seule, clé privée illisible pour le web et variables de capture absentes du web. | Précontrôles web PASS. Les scénarios mTLS, HTTP 202 et 503, import, ticket, CSRF et l’inspection des clés du worker n’ont pas été exécutés. `BOTNOTE_0032_ADMISSION_QUALIFIED` absent. |
| Nettoyage | Lignes 3460, 3465, 3607 et 3609. Nettoyage applicatif et PostgreSQL, extinction invitée, nettoyage de l’overlay. `host-cleanup.txt` confirme zéro processus QEMU, zéro répertoire d’overlay et la suppression de la copie de préparation. | PASS |

## Diagnostic local depuis `99cb8ec`

L’ISO conservé contient une fixture calendrier invalide pour 0029. Dans `seed-queues.py`, le paramètre `login=queue` échoue à la validation qui exige un identifiant `@imta.fr`. Le test local a exécuté `validate_feed_url` extrait du code scellé sur l’URL embarquée et a reproduit `CALENDAR_URL_INVALID`. Le même test accepte `login=queue%40imta.fr` pour le compte synthétique `queue@example.test`, car la comparaison au compte porte sur la partie avant `@`. L’empreinte de `source-39b9e2e.tar.gz` correspond au manifeste de l’ISO. `calendar_feed.py` et `jobs.py` correspondent octet pour octet au commit `39b9e2e`.

Dans `calendar_feed.py:630–694`, cette erreur intervient avant la résolution réseau et la récupération du flux. Si le rafraîchissement atteint ce contrôle, il enregistre `last_status=error` et `last_error_code=CALENDAR_URL_INVALID`, valide la transaction et renvoie `False`. Dans `jobs.py:618–633` et `jobs.py:729–754`, le worker ignore ce booléen et marque le job `succeeded` lorsque le gestionnaire se termine sans exception. Cette séquence explique les marqueurs observés. Le journal série ne contient ni la valeur SQL réelle ni le code d’erreur métier, ce qui laisse le chemin exact de l’exécution VM sans confirmation directe.

Le changement de login a été testé en mémoire uniquement. Le support, le validateur et les assertions restent identiques à ceux de l’essai. Le contrôle exige toujours `last_status=success` et le scénario impose un délai strictement inférieur à 120 s depuis le repère précédant le démarrage des workers. Le parcours complet reste à qualifier.

Les preuves locales sont dans `tmp/phase13-qualification-3a044b6/`. `image.sha256` et `evidence.sha256` ont été revérifiés après l’arrêt. La copie de préparation et le disque temporaire ont été supprimés. L’ISO et les preuves sont conservés. Aucun accès à CT105 ni aux portails réels, aucune CI distante et aucun déploiement.

## Correction du support local depuis `d101d1e`

La copie extraite de l’ISO dans `tmp/phase13-qualification-d101d1e/support/` contient `login=queue%40imta.fr` dans `seed-queues.py`. La comparaison des manifestes de la copie avant et après application du [correctif](calendar-fixture.patch) identifie ce seul fichier modifié. L’ISO et l’archive embarquée ont conservé leurs empreintes.

Le contrôle local a vérifié l’archive 0029 contre le manifeste de l’ISO et comparé `calendar_feed.py` octet pour octet au commit `39b9e2e`. `validate_feed_url`, chargé depuis ce fichier, renvoie `CALENDAR_URL_INVALID` avec la fixture d’origine et accepte l’URL corrigée sous sa forme canonique pour `queue@example.test`. Les cinq tests locaux de journalisation passent, y compris le refus d’un statut métier `error` et la limite qui accepte 119 s et refuse 120 s. `queues.sh` et `assertions.sh` conservent leurs empreintes d’origine.

La copie est prête pour une qualification distincte, soumise à autorisation explicite. Le parcours complet, le statut métier en VM et le temps de reprise réel restent à mesurer. [Reproduction locale](README.md#corriger-la-fixture-calendrier-sur-une-copie-de-liso).

## Qualification VM hors ligne depuis `da01212`

Les traces sont dans `tmp/phase13-qualification-da01212/`. Chaque démarrage a utilisé un overlay neuf sur la même image Debian ARM64. QEMU a été lancé avec `-nic none`. Les runtimes scellés sont issus de `39b9e2e` pour 0029 et de `0b48fe6` pour 0032.

Les deux premiers ISO ont été créés à partir de `tmp/phase13-qualification-d101d1e/support/`. Avant chaque démarrage, l’image a été extraite et comparée au support. L’inventaire et les 18 SHA-256 correspondent au manifeste `corrected-support.sha256`. Les descripteurs ISO9660 et Joliet portent le label `CIDATA`. Le validateur calendrier 0029 scellé et les cinq tests locaux passent.

Le premier démarrage, de 06:49:45 à 06:53:56 UTC le 21 novembre 2026, a atteint la migration 0032 et la comparaison du témoin. Il s’est arrêté lorsque `postgres` a tenté de lire `sql-contracts.py` en mode `0600` dans l’ISO. Le journal série indique `Permission denied` à la ligne 3193, puis le nettoyage invité et l’extinction à la ligne 3366. Le contrôle hôte confirme zéro processus QEMU, zéro overlay et les entrées de la VM inchangées. SHA-256 du premier ISO `4f739b8223522346bd14a789ed21605764536620619342738892d92c7ed6aff9`.

Le second média reprend les modes du média historique, avec `sql-contracts.py` en `0644` et `payload.tar` en `0600`. Le contrôle des modes a été effectué sur l’ISO final. La préparation a utilisé une copie privée temporaire qui a été supprimée avant le démarrage. SHA-256 du second ISO `65b20be5f42faa8e392a1b1692e26026a8461d79fffbec03ba08233ff76ecb9a`.

Ce second démarrage, de 06:54:47 à 06:59:12 UTC, a validé les contrats SQL, la restauration 0029 sur un cluster distinct et le redémarrage web. L’assertion SQL donne `last_status=success` pour l’abonnement calendrier à la ligne 3318. Les files reprennent en 5 s (ligne 3357) et la restauration globale prend 9 s (ligne 3367). L’unique envoi Telegram, le rapprochement en 1 puis 0 écriture et les états terminaux après démarrage du scheduler sont vérifiés. Les trois cas mTLS passent aux lignes 3416, 3427 et 3428.

L’admission HTTP s’arrête avant le premier POST. La sonde `app-client.py` tourne sous root et demande une connexion sous le rôle PostgreSQL `postgres`, que le cluster local configuré en `peer` refuse à la ligne 3438. Le journal atteste ensuite le nettoyage des services, l’arrêt des deux clusters et l’extinction à la ligne 3648. Le contrôle hôte confirme zéro processus QEMU, zéro overlay et la suppression du répertoire de préparation.

Le troisième ISO est dérivé d’une copie du même support. Le [correctif de la sonde d’admission](admission-peer.patch) exécute ses lectures SQL sous l’identité système `postgres` avec `runuser` et `psql`, sur le socket existant. Le cluster conserve son authentification `peer`. Les requêtes et assertions métier sont conservées. Le contrôle d’inventaire confirme que seul `app-client.py` diffère du support fourni et vérifie les 18 fichiers extraits contre le manifeste de cette copie. SHA-256 du troisième ISO `386380be050c2b22ebf46eee35777f517c93b8cb5700ecc31b2f65e8c6790235`. Le test local sur PostgreSQL 15 vérifie le refus d’une identité incohérente, les retours entiers et JSON et la remontée des erreurs SQL.

La qualification complète passe sur ce troisième démarrage, de 07:00:34 à 07:04:57 UTC. Les lignes ci-dessous renvoient au fichier `admission-peer/serial.log`.

| Contrôle | Preuve |
| --- | --- |
| Isolation et migration | Ligne 943. Seule `lo`, tables de routage IPv4 et IPv6 vides. Lignes 3216 à 3242. Migrations 0030 à 0032, témoin et contrats TAF, publication académique, jobs et outbox. |
| Restauration 0029 | Lignes 3308 à 3366. Cluster distinct, empreinte du dump, témoin, deux rejeux de la note et web restauré. Ligne 3430. Restauration globale en **8 s**. |
| Reprise des files | Ligne 3381. La requête `SELECT last_status FROM calendar_subscriptions` donne `success`. Ligne 3420. Reprise en **6 s**, strictement sous 120 s depuis le repère précédant le démarrage des workers. Un export PASS, une récupération calendrier et un événement. Les deux jobs ont réussi en une tentative. |
| Telegram | Lignes 3304, 3330 et 3389 à 3398. Un seul envoi synthétique, rapprochement SQL en 1 puis 0 mise à jour, compteur toujours à 1 après démarrage du scheduler et deux états terminaux attendus. |
| Admission 0032 | Lignes 3479 à 3516. Certificat de confiance accepté, certificats absent et non approuvé refusés avant HTTP. HTTP 202 en **116 ms**, job chiffré, zéro session et zéro appel portail à l’admission. |
| Import et session 0032 | Lignes 3519 à 3548. Import PASS HTML4.0 avec CAS/HUB, session en **1,058 s**, ticket lié au navigateur et rejeu refusé. Lignes 3549 à 3659. Contrôles des clés natives et des services, HTTP 503 en l’absence de clé publique, tableau de bord accessible, déconnexion protégée par CSRF, HTTP 202 après rétablissement et marqueur final `BOTNOTE_0032_ADMISSION_QUALIFIED`. |
| Arrêt et nettoyage | Lignes 3665, 3670, 3808 et 3810. Nettoyage applicatif et PostgreSQL, extinction invitée et suppression du disque temporaire. `admission-peer/host-cleanup.txt` confirme zéro processus QEMU, zéro overlay, suppression de la préparation et empreintes de la base et du lanceur inchangées. |

Le lanceur et la vérification du journal sortent chacun avec le code 0. Les trois manifestes d’ISO et de preuves ont été revérifiés après extinction. SHA-256 du manifeste `admission-peer/evidence.sha256` `7bdce41a6cca4c6438216b314314e417fa28687042e12228093672d4348698eb`. L’essai portait sur une VM synthétique hors ligne, avec ses portails simulés en boucle locale.

## Essai isolé depuis e5c6347

Le 22 novembre 2026 de 08:53:02 à 08:57:42 (Europe/Paris), un seul lancement QEMU borné à 660 s a utilisé un overlay neuf, `-nic none` et l’ISO historique scellé de la sonde PostgreSQL `peer`. Les SHA-256 du lanceur, du disque de base et de l’ISO ont été vérifiés avant le lancement. Les runtimes restent ceux de `39b9e2e` (0029) et `0b48fe6` (0032). Les quatre régressions académiques sont vérifiées séparément sur le code de `e5c6347`.

| Contrôles | Observations dans le journal série |
| --- | --- |
| C01 à C05 | Runtime 0029 observé, artefacts vérifiés, montages de clés contrôlés, PostgreSQL par socket Unix, IPv4 et IPv6 refusés au web. Frontal mTLS de test avec certificat reconnu accepté et les deux autres cas refusés. |
| C06, C11 | HTTP 202 nominal en **361 ms**, suivi d’un import PASS et HUB/CAS sur doublures et d’un ticket lié au navigateur, rejeté au rejeu. HTTP 503 en l’absence de clé, effets nuls et déconnexion protégée par CSRF. Aucun fichier de capture académique écrit. |
| C07, C09 | Dump neuf scellé avant migration. Révisions 0030, 0031 et 0032 relevées en **1 / 0 / 1 s** à la résolution du scénario. Témoin et contrats SQL vérifiés. Restauration du dump sur le second cluster, remontée du web 0029 et retour global mesuré à **10 s**. |
| C08, C10 | Reprise des files restaurées en **7 s**, calendrier à `success`, un effet Telegram, rapprochement en **1 puis 0** écriture et compteur toujours à 1 après démarrage du scheduler. Note métier rejouée et absence des deux entrées techniques S08 vérifiée en 0029. |
| C12 | Le lanceur et le vérificateur du journal sortent à 0, avec **31 vérifications PASS** sur le support historique. Arrêt invité vérifié, zéro processus QEMU de cet essai et zéro overlay temporaire. Les trois entrées du lanceur conservent leurs empreintes. |

Le support scellé exécute un seul parcours nominal S02 complet. Les cinq demandes, le sync exigible après ces imports, l’échantillonnage S03 avec fenêtre scheduler de 120 à 150 s, les dumps par scénario et la simulation S09 au seuil de 120 s restent à démontrer. Ces écarts laissent la qualification complète du [manifeste S01 à S09](../decisions/phase-1.3-fiche-approbation-recette-isolee.md) ouverte.

Traces locales dans `tmp/phase13-qualification-e5c6347/`. Le SHA-256 de `serial.log` est `05e53ec175b628bc09947ecee68ec354bad1e79bece1b97cd2ecd288c5bb2fd4`.

### Régressions sur e5c6347

Les Golden Fixtures existantes couvrent ELP110 à 11,68 avec quatre évaluations et disparition de l’UE fantôme, le rejet de `1 sur 2 ?` avec conservation des résultats publiés, les RAT1 SIT140/SIT150 de coefficient 1 et la date COMPÉTENCES alignée sur la dernière publication partielle malgré un échec PASS. Le scénario API–worker–PostgreSQL vérifie la ligne du propriétaire en GPA et en moyenne après import partiel, avec consentement inchangé.

Backend **1 309 PASS**, PostgreSQL sur cluster jetable **137 PASS, 2 ignorés**, build frontend et **30 scénarios Chromium PASS** avec API simulée. Les relances PostgreSQL et Chromium ont levé les restrictions locales de sockets. Les journaux sont `backend.log`, `postgres-retry.log` et `frontend-retry.log`. La vérification n’a nécessité aucun changement du parseur, de la publication, du classement ni des fixtures.
