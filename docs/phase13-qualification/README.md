# Préparation locale de la reprise VM Phase 1.3

La préparation historique part de `343058e` et du support `final-check` de l’[essai VM du 20 novembre](../../tmp/phase13-qualification-66162ab/RESULTAT.md). Le journal de cet essai s’arrête après le démarrage des workers restaurés. Les essais locaux et synthétiques isolés relèvent de l’accord permanent défini dans [AGENTS.md](../../AGENTS.md).

## Journal et preuves attendues

Les contrôles de restauration et d’admission émettent `BOTNOTE_ASSERT_START`, puis `BOTNOTE_ASSERT_PASS` ou `BOTNOTE_ASSERT_FAIL` avec le même identifiant. Un `START` sans résultat signale une interruption pendant le contrôle. Les marqueurs omettent les arguments et valeurs privés. La première assertion en échec interrompt le scénario et laisse le nettoyage existant s’exécuter.

| Séquence | Preuve attendue dans le prochain journal série |
| --- | --- |
| Restauration 0029 | Cluster distinct, empreinte du dump, témoin intact, note rejouée deux fois avec le même résultat et lignes propres à 0032 absentes. Délai global conservé à 300 s depuis le déclencheur. |
| Files 0029 | Jobs sync et calendrier réussis en une tentative, statut de la demande sync, statut calendrier, un événement, un export PASS, une requête calendrier, scheduler actif, aucune tâche queued ou running. Marqueur `BOTNOTE_0029_QUEUES_OK` avec délai strictement inférieur à 120 s depuis le repère existant précédant le démarrage des workers. |
| Telegram | Un seul envoi synthétique côté candidat, rapprochement en 1 puis 0 écriture SQL, compte final de 1 avant et après le scheduler et contrôle des deux états terminaux de l’outbox. |
| Admission 0032 | mTLS avec certificat de confiance, refus sans certificat et avec certificat non approuvé. HTTP 202 en 5 s au plus, job chiffré, aucune session ni appel portail à l’admission, ticket lié au navigateur et à usage unique. Import avec export synthétique HTML4.0 et HUB/CAS, clés natives en lecture seule et capture inactive. HTTP 503 sans clé publique, tableau de bord et déconnexion CSRF, puis retour au 202 après rétablissement. |

## Reproduire la préparation sur les scripts locaux

Depuis la racine du dépôt, les commandes suivantes vérifient les scripts sources, appliquent le correctif à une nouvelle copie du support et exécutent des tests avec doublures sans réseau.

```sh
repo=$PWD
support=$repo/tmp/phase13-qualification-66162ab/support-arm64
delivery=$repo/docs/phase13-qualification
set -e
(cd "$support/final-check" && shasum -a 256 -c "$delivery/final-check-scripts.sha256")
staging=$(mktemp -d "$support/assertion-logging.XXXXXX")
cp -R "$support/final-check/." "$staging"
(cd "$staging" && GIT_CEILING_DIRECTORIES="$support" git apply --no-index --check --unidiff-zero "$delivery/assertion-logging.patch")
(cd "$staging" && GIT_CEILING_DIRECTORIES="$support" git apply --no-index --unidiff-zero "$delivery/assertion-logging.patch")
BOTNOTE_QUALIFICATION_SUPPORT="$staging" python3 "$delivery/check_assertion_logging.py" -q
```

La copie contient les scripts à intégrer dans une nouvelle image de recette. Le support et les preuves de l’essai précédent sont conservés. Cette préparation couvre l’application du correctif, la syntaxe des scripts et les tests locaux de journalisation. Pour l’exécution en VM, suivre les [conditions techniques du dossier de recette](../decisions/phase-1.3-recette-isolee.md).

## Corriger la fixture calendrier sur une copie de l’ISO

Depuis la racine du dépôt, vérifier l’ISO conservé, extraire une copie privée et vérifier la provenance du validateur 0029 avant de l’exécuter.

```sh
set -eu
umask 077
repo=$PWD
evidence=$repo/tmp/phase13-qualification-3a044b6
delivery=$repo/docs/phase13-qualification
work=$(mktemp -d "$repo/tmp/phase13-calendar.XXXXXX")
mkdir "$work/support" "$work/sealed"
(cd "$evidence" && shasum -a 256 --status -c image.sha256)
bsdtar -xf "$evidence/qualification-seed.iso" -C "$work/support"
(cd "$work/support" && shasum -a 256 --status -c "$evidence/scripts.sha256")
(
    cd "$work/sealed"
    bsdtar -xf "$work/support/payload.tar" sources.sha256 source-39b9e2e.tar.gz
    rg '  (\./)?source-39b9e2e\.tar\.gz$' sources.sha256 > source-0029.sha256
    shasum -a 256 --status -c source-0029.sha256
    bsdtar -xOf source-39b9e2e.tar.gz backend/app/services/calendar_feed.py > calendar_feed.py
)
git show 39b9e2e:backend/app/services/calendar_feed.py > "$work/sealed/calendar_feed.git.py"
cmp "$work/sealed/calendar_feed.py" "$work/sealed/calendar_feed.git.py"
(
    cd "$work/support"
    GIT_CEILING_DIRECTORIES="$work" git apply --no-index --check "$delivery/calendar-fixture.patch"
    GIT_CEILING_DIRECTORIES="$work" git apply --no-index "$delivery/calendar-fixture.patch"
)
python3 -B "$delivery/check_calendar_fixture.py" "$work/support/seed-queues.py" "$work/sealed/calendar_feed.py"
BOTNOTE_QUALIFICATION_SUPPORT="$work/support" python3 -B "$delivery/check_assertion_logging.py" -q
```
