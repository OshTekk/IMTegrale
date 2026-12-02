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

Le reçu scellé relie l’archive exacte au commit `6d77a27924f40549651ad5b77cbe2dfb205cfd4f` et au SHA-256 du manifeste interne `47a79cd103c5f69b36183ffed4b454e299f7a53ab8d0c1be3f120f94a45a4e4c`. Il indique un assemblage local avec Node 24.18.1 et pnpm 12.3.4. Le cycle 02 atteste la qualification de ces octets en VM isolée. L’identifiant `0033-final-link.DF12B7qw` désigne un audit local historique du candidat `4c059060`.

La capture scellée `provenance.log` du 2 décembre à 06:43:49 UTC consigne zéro run pour `6d77a27` et `1c07f8a`, zéro artefact au nom attendu, `Actions enabled=false` et HTTP 404 pour l’attestation recherchée par digest. La liste des règles actives de `main` était vide et l’API de protection classique répondait « Branch not protected ». Ces observations sont datées.

Le seul workflow versionné dans le candidat est `.github/workflows/ci.yml` (objet Git `9ab7c90694106f19f22748541bc7298ae97c13d4`). Les jobs `release-artifact` et `release-artifact-roundtrip` sont éligibles sur PR et sur push vers `main`. Le premier construit sur Ubuntu avec Node 22, exporte explicitement la migration 0030 et publie le dossier `artifacts/` avec son propre manifeste. Le second contrôle le digest de l’artefact Actions téléchargé dans le même run. La chaîne locale attendue porte sur le SHA-256 du tarball avec les migrations 0030 à 0033. Le workflow versionné ne publie ni ce tarball ni une attestation à son nom. [Workflow CI](../.github/workflows/ci.yml)

| Preuve manquante | Critère de vérification |
| --- | --- |
| Exécution et source | Identifier le dépôt, le run, la tentative et le job abouti. Conserver l’événement, la ref, le SHA réellement extrait, le chemin du workflow et le SHA de la révision exécutée. Le SHA source attendu est celui de `6d77a27`. Établir l’admission de cette ref et de ce job selon les règles de promotion en vigueur à l’exécution. |
| Producteur et profil | Établir l’identité du producteur et le runner effectif, dont image et architecture, versions des outils, verrou installé et entrées d’assemblage. Relier les contrôles effectivement exécutés et leurs résultats au même run et à la même tentative. |
| Artefact exact | Conserver l’identifiant de l’artefact et un reçu ou une attestation vérifiable émise par le producteur autorisé. Le sujet doit être le tarball `imtegrale-0033-6d77a27-ct105.tar.gz` avec le SHA-256 d’ouverture de ce dossier. Vérifier ce digest sur les octets récupérés et le lien avec le manifeste interne et le paquet qualifié en cycle 02. |

La provenance de promotion reste **non vérifiée**. Toute variation des octets exige un nouveau digest, un nouveau reçu et une qualification liée au nouvel artefact. Les contrôles CT01 à CT12 et l’autorisation de livraison restent ouverts. Livraison **NO-GO**.

## Décisions sur les 43 correspondances du scan build

Le registre local `avis-build.tsv` reprend les 43 lignes dans l’ordre Trivy, avec copie, version, décision et première version corrigée indiquée par la base. Il conserve les deux copies signalées par CVE-2026-84373. La décision porte sur le build de promotion et repose sur le workflow et le verrou de `6d77a27`. L’exploitabilité sur un producteur de promotion reste à établir. [Inventaire et liens d’avis](ct105-decisions-dependances-0033.md)

| Décision | Nombre | Avis et justification |
| --- | ---: | --- |
| Corriger avant une nouvelle promotion | 2 | **PostCSS CVE-2026-69153** et **source-map-js CVE-2026-93749**. Vite traite des entrées CSS et le verrou de PostCSS résout source-map-js 1.2.1. Le job qui publie le bundle compile le checkout, y compris sur PR. `sourcemap: false` porte sur le résultat Vite et ne prouve pas l’absence de lecture de cartes entrantes. Le contrôle `from` et l’absence de cartes non fiables ne sont pas attestés sur un job de promotion. Corriger les deux copies vers 8.5.23 et 1.2.2 ou ultérieures compatibles avant de produire un nouvel artefact. [Avis PostCSS](https://github.com/postcss/postcss/security/advisories/GHSA-fxqj-rqcc-2cmp) |
| Applicabilité à vérifier avant promotion | 33 | **Undici (23)** via jsdom dans les tests. Prouver l’origine des réponses et l’absence des clients ou modes réseau visés dans les gates, et inventorier séparément l’Undici intégré à Node. **Brace-expansion (5), minimatch (1), Browserslist (2), baseline-browser-mapping (1)** relèvent des motifs et paramètres d’outillage. Borner leurs entrées au profil de build et de lint retenu. **Nanoid (1)** est transitive de PostCSS. Retrouver l’appel et l’origine des paramètres visés. Ces correspondances restent ouvertes si le profil ou son isolation manque. |
| Correctif non requis sur le profil CI versionné | 8 | **Vite (5)** et **Vitest/mocker (3)**. Builds Vite, `vitest run` et prévisualisation Playwright sur boucle locale. Le profil n’emploie ni serveur Vite de développement, ni middleware HTML personnalisé, ni Vitest Browser Mode ou plugin mocker autonome. La variante Windows de launch-editor est hors du profil Ubuntu. Réouvrir pour un profil différent ou une exposition de ces modes. [Vite](https://github.com/vitejs/vite/security/advisories/GHSA-9jrq-w75r-8gcw) · [Vitest](https://github.com/vitest-dev/vitest/security/advisories/GHSA-82fw-gwwq-j7x9) |

### Deux corrections build prioritaires

| Avis | Correction proposée sur un prochain candidat |
| --- | --- |
| `CVE-2026-69153` · `postcss 8.5.19` · moyenne | Relever la version résolue par Vite à **8.5.23** au minimum selon la base Trivy scellée. Vérifier la résolution effective après installation à verrou figé et le build CSS. |
| `CVE-2026-93749` · `source-map-js 1.2.1` · élevée | Relever la version transitive à **1.2.2** au minimum selon la même base. Vérifier qu’aucune copie signalée ne subsiste dans le verrou du build. |

Le verrou exact établit la chaîne `vite → postcss → source-map-js`. Pour qualifier les corrections, vérifier d’abord que le contrôle de résolution détecte les deux versions de `6d77a27`. Après correction, vérifier le build, les budgets du bundle, les tests frontend et les scans production et verrou complet. Rejouer le registre sur le nouveau verrou, notamment Nanoid qui dépend de la résolution de PostCSS. Les deux corrections restent à appliquer.

### Registre des 33 avis ouverts

Les identifiants ci-dessous reprennent les correspondances `applicabilite_a_verifier` du registre scellé. Les versions corrigées sont les seuils signalés par la base locale pour la branche indiquée. Chaque ligne reste ouverte jusqu’à une preuve sur les jobs et entrées effectifs de promotion ou jusqu’à la vérification d’une correction.

| Copie résolue | Sévérité et avis | Seuil de correction signalé et preuve à obtenir |
| --- | --- | --- |
| `undici 7.28.0` | Élevée · CVE-2026-109383, CVE-2026-109829, CVE-2026-109869, CVE-2026-13697, CVE-2026-19534, CVE-2026-84961, CVE-2026-87018 | 7.30.1 couvre les seuils 7.x de ce groupe. Pour les trois groupes Undici, relever les modes et clients réseau réellement utilisés par les tests via jsdom, l’origine des réponses et les sorties réseau autorisées du runner. Inventorier séparément l’Undici intégré à la version de Node exécutée. |
| `undici 7.28.0` | Moyenne · CVE-2026-109841, CVE-2026-109924, CVE-2026-109932, CVE-2026-14643, CVE-2026-15157, CVE-2026-16728, CVE-2026-16729, CVE-2026-18149, CVE-2026-84890, CVE-2026-84933, CVE-2026-85014, CVE-2026-85024, CVE-2026-87029 | 7.30.1 couvre les seuils 7.x de ce groupe. Appliquer le même contrôle du profil réseau. |
| `undici 7.28.0` | Faible · CVE-2026-18540, CVE-2026-84947, CVE-2026-85008 | 7.29.1 couvre les seuils 7.x de ce groupe. Appliquer le même contrôle du profil réseau. |
| `brace-expansion 5.0.7` | Élevée · CVE-2026-102276, CVE-2026-102278, CVE-2026-14257, CVE-2026-69152 | 5.0.11 couvre les seuils 5.x de ce groupe. Pour les deux groupes Brace Expansion, identifier les motifs consommés par le lint et la sélection de fichiers ainsi que leur origine. |
| `brace-expansion 5.0.7` | Moyenne · CVE-2026-102277 | 5.0.12. Appliquer le même contrôle des motifs. |
| `minimatch 10.2.5` | Moyenne · CVE-2026-118764 | 11.0.1. Vérifier l’origine des motifs et la compatibilité des appelants avant un changement de version majeure. |
| `browserslist 4.28.6` | Élevée · CVE-2026-73088, CVE-2026-73089 | 4.28.7. Relever les requêtes de compatibilité et leur provenance dans la configuration et l’environnement du job. |
| `baseline-browser-mapping 2.10.43` | Moyenne · CVE-2026-45819 | 2.11.0. Vérifier les paramètres transmis par Browserslist dans le profil effectif. |
| `nanoid 3.3.16` | Élevée · CVE-2026-67213 | 3.3.18 sur la branche 3.x. Identifier l’appel utilisé par PostCSS et l’origine de ses paramètres. |
