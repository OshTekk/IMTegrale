# Préparation de la recette VM 0033 sur `6d77a27`

Le paquet local `imtegrale-0033-6d77a27-ct105.tar.gz` a été vérifié avec son reçu et le manifeste de qualification. Son SHA-256 est `5048c647fa197045533b9f5406fd0f3f54d53239a7e77acaa173e2d49584e7e3`. La livraison reste **NO-GO**. CT105 et les portails réels sont hors intervention.

## Média et réception de la preuve

Les éléments locaux sont sous `tmp/phase3-maintenance-0033/0033-vm-6d77a27/` à la racine du dépôt principal. L’ISO a pour SHA-256 `745ac69c3697a829c744a53efd8bdcb9487911ec74f8b2c0901702ca6af787e9`. Le média de référence est celui du cycle isolé `8cd31aa`. Son verrou 0033 a d’abord échoué à la comparaison, avec Mako 1.3.12 au lieu de 1.4.2.

La relecture intégrale du nouvel ISO confirme les octets du wheel, du frontend, des sources et du verrou 0033 du paquet. L’archive source décompressée correspond à `git archive 6d77a27`. Le tuple 0029 est conservé. Le wheel Mako 1.4.2 est ajouté au stock hors ligne. Le test de dépendance Phase 3 garde Soup Sieve 4.1.3 dans un environnement de test séparé. Le runtime qui participe à la migration et aux retours conserve Mako 1.4.2 et Soup Sieve 4.0. Les différences de contenu avec le média historique portent sur 42 chemins. [Cycle historique](phase3-maintenance.md#qualification-des-cinq-retours-et-du-nettoyage-invité)

Depuis le worktree `codex/full-release-0033`, vérifier les entrées scellées et utiliser un dossier de cycle inédit.

```bash
evidence="$(cd ../phase3-maintenance-0033/0033-vm-6d77a27 && pwd)"
base="$evidence/../apt-reference-recovered.LbVsHCCJ/debian-12-generic-arm64.qcow2"
bios=/opt/homebrew/share/qemu/edk2-aarch64-code.fd
package="$evidence/../0033-dependencies.iaTPFN94/imtegrale-0033-6d77a27-ct105.tar.gz"
cycle="$evidence/cycle-NN"
(
  cd "$evidence" &&
  printf '%s  %s\n' \
    f71e4741fc512f269a9f1e856d6eb2fb19bb6a10d9fa53a1c0c85f655b2c50cf preuves.sha256 |
    shasum -a 256 --status -c - &&
  shasum -a 256 --status -c preuves.sha256
) &&
printf '%s  %s\n' \
  97a181ea6e74f7621cea6fa8db4fc5062e21ae4ea163e3ca978f3ea378a3cc0d "$base" \
  47765fe344818cbc464b1c14ae658fb4b854f5c2ceffa982411731eb4865594d "$bios" \
  5048c647fa197045533b9f5406fd0f3f54d53239a7e77acaa173e2d49584e7e3 "$package" |
  shasum -a 256 --status -c - &&
python3 scripts/boot_release_0033.py "$cycle" \
  --base "$base" --seed "$evidence/qualification.iso" --bios "$bios" --phase3 --exact-runtime --timeout 1100
```

Le lanceur prépare un overlay et impose `-nic none`. Pour conclure le cycle, exiger sa sortie 0 et le marqueur `BOTNOTE_0033_EXACT_RUNTIME mako=1.4.2 soupsieve=4.0` dans la console scellée. Examiner la migration 0029 → 0033, les contrôles métier, les pertes worker et PostgreSQL, les cinq retours, la restauration et l’extinction. Contrôler l’absence du processus QEMU et de son overlay, puis revérifier disque, firmware, paquet et ISO.

## Recette VM du 2 décembre 2026

Le cycle 01 a démarré depuis `fa077f4`. La console atteste le runtime exact, les deux pertes, les cinq retours, le nettoyage et l’extinction. QEMU est sorti avec le code 0 et l’overlay a été retiré. Le lanceur a renvoyé 1 avec `terminal_proof=false`. Sa séquence historique rejette le marqueur préfixé `BOTNOTE_0033_` entre `RUNTIMES` et `WITNESS`. Ce cycle reste **FAIL**. Le sceau `cycle-01/preuves-cycle.sha256` a pour SHA-256 `64df3b94d5eda0fba588235a919944ea006bfc7923c11424d368fe2da3af5520`.

Le mode `--phase3 --exact-runtime` exige le marqueur à cet emplacement avec les deux versions exactes. Les seize preuves Phase 3 et les critères de la recette 0033 restent exigés. Le mode historique conserve sa séquence d’origine. Vingt tests locaux passent, ainsi que la relecture du cycle 01 en mode exact et du cycle historique `8cd31aa` en mode historique. Le paquet et l’ISO contiennent les mêmes 120 fichiers sous `0033/`, vérifiés par SHA-256.

Le cycle 02 a passé la recette avec le même paquet et le même ISO, sur QEMU sans carte réseau. Le runtime exact a été confirmé avant les cinq migrations `0029,0030,0031,0032,0033`. Les contrôles métier passent, dont PASS à 11,68 et les classements GPA et moyenne. Le scénario nominal est resté stable 60 s. Le dump altéré a été rejeté sous quiescence. Le dump valide a restauré la révision 0029 avec les données du témoin.

| Retour en 0029 | Restauration (s) | Reprise des files (s) |
| --- | ---: | ---: |
| Nominal | 10 | 7 |
| Après migration | 10 | 7 |
| Après bascule | 11 | 7 |
| Perte du worker | 48,14 | 8,25 |
| Perte de PostgreSQL | 10,47 | 7,12 |

Le worker a gardé un heartbeat inchangé durant 35,04 s après confirmation de l’état arrêté, puis a été tué. L’arrêt du cluster PostgreSQL 0033 a laissé le témoin 0029 joignable et le même processus web a répondu HTTP 503. Le timer de test a été désactivé et contrôlé inactif. La console atteste le nettoyage invité puis l’extinction. Le lanceur a renvoyé 0 avec preuve terminale validée en 523,223 s. Le processus QEMU et l’overlay sont absents. Les scellés du paquet, de l’ISO, du disque et du firmware ont été revérifiés après chaque cycle.

Les preuves locales sont dans `cycle-01/` et `cycle-02/` sous le dossier indiqué plus haut. Le sceau à 14 entrées `cycle-02/preuves-cycle.sha256` a pour SHA-256 `4d1349f485a556c0df050d7aba28203581636924ac6393861f51d4fb1c62d303`. Budget consommé **2/3**. **PASS pour le cycle 02 isolé. Livraison NO-GO.** CT105 et les portails réels sont restés hors intervention.

## Provenance du job de promotion

Le 2 décembre à 06:43 UTC, l’API du dépôt public renvoie zéro run pour `6d77a27` et `1c07f8a`, zéro artefact au nom attendu et `Actions enabled=false`. La recherche d’attestation par digest retourne HTTP 404. La liste des règles actives de `main` est vide et l’API de protection classique répond « Branch not protected ». Le reçu scellé identifie un assemblage local. Le dossier historique `0033-final-link` contient un identifiant local.

Le workflow du candidat déclenche CI sur les PR et les push vers `main`. Les jobs `release-artifact` et `release-artifact-roundtrip` ne filtrent pas l’événement. Ils utilisent Ubuntu et Node 22, reconstruisent les artefacts et font contrôler le digest de téléchargement dans le même run. Le paquet exact a été assemblé avec Node 24.18.1 et un manifeste différent. La CI exporte explicitement la migration 0030 et ne produit pas d’attestation pour ce tarball. Il manque un reçu de promotion qui lie un run, sa tentative, son événement, le SHA source, le SHA du workflow, l’identité du producteur et le digest de l’archive exacte. La provenance reste **non vérifiée**. [Workflow du candidat](../.github/workflows/ci.yml) · [Attestations GitHub](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations)

## Décisions sur les 43 correspondances du scan build

Le registre local `avis-build.tsv` reprend les 43 lignes dans l’ordre Trivy, avec copie, version, décision et première version corrigée indiquée par la base. Il conserve les deux copies signalées par CVE-2026-84373. La décision porte sur le build de promotion et repose sur le workflow et le verrou de `6d77a27`. L’exploitabilité sur un producteur de promotion reste à établir. [Inventaire et liens d’avis](ct105-decisions-dependances-0033.md)

| Décision | Nombre | Avis et justification |
| --- | ---: | --- |
| Corriger avant une nouvelle promotion | 2 | **PostCSS CVE-2026-69153** et **source-map-js CVE-2026-93749**. Vite traite des entrées CSS et le verrou de PostCSS résout source-map-js 1.2.1. Le job qui publie le bundle compile le checkout, y compris sur PR. `sourcemap: false` porte sur le résultat Vite et ne prouve pas l’absence de lecture de cartes entrantes. Le contrôle `from` et l’absence de cartes non fiables ne sont pas attestés sur un job de promotion. Corriger les deux copies vers 8.5.23 et 1.2.2 ou ultérieures compatibles avant de produire un nouvel artefact. [Avis PostCSS](https://github.com/postcss/postcss/security/advisories/GHSA-fxqj-rqcc-2cmp) |
| Applicabilité à vérifier avant promotion | 33 | **Undici (23)** via jsdom dans les tests. Prouver l’origine des réponses et l’absence des clients ou modes réseau visés dans les gates, et inventorier séparément l’Undici intégré à Node. **Brace-expansion (5), minimatch (1), Browserslist (2), baseline-browser-mapping (1)** relèvent des motifs et paramètres d’outillage. Borner leurs entrées au profil de build et de lint retenu. **Nanoid (1)** est transitive de PostCSS. Retrouver l’appel et l’origine des paramètres visés. Ces correspondances restent ouvertes si le profil ou son isolation manque. |
| Correctif non requis sur le profil CI versionné | 8 | **Vite (5)** et **Vitest/mocker (3)**. Builds Vite, `vitest run` et prévisualisation Playwright sur boucle locale. Le profil n’emploie ni serveur Vite de développement, ni middleware HTML personnalisé, ni Vitest Browser Mode ou plugin mocker autonome. La variante Windows de launch-editor est hors du profil Ubuntu. Réouvrir pour un profil différent ou une exposition de ces modes. [Vite](https://github.com/vitejs/vite/security/advisories/GHSA-9jrq-w75r-8gcw) · [Vitest](https://github.com/vitest-dev/vitest/security/advisories/GHSA-82fw-gwwq-j7x9) |

Les deux recommandations immédiates sont des décisions conservatoires sur la chaîne de livraison. Les 33 avis en attente exigent une preuve de périmètre ou une correction avant GO. Aucun scénario d’exploitation n’a été exécuté.
