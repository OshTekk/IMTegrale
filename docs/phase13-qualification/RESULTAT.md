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
