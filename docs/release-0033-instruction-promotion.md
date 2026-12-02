# Instruction locale des avis et de la provenance 0033

Reprise de `codex/full-release-0033` à `705e3f642c3c0cbdc05fa40b9ac32f65cbde4912`. La livraison et CT01 à CT12 restent **NO-GO**. CT105 et les portails réels sont hors intervention. La revue a relu les sources versionnées, le code des dépendances déjà installées et les preuves scellées. Aucun code cible, job CI ou cycle VM n’a été exécuté pendant cette instruction.

## 35 correspondances de build ouvertes

Le registre TSV est identique à sa copie scellée. La relecture rapproche les 41 correspondances du scan Trivy complet avec les 43 avis de l’audit pnpm complet. Pour 39 d’entre elles, le paquet et le GHSA figurent dans les deux rapports. Pour Nanoid et baseline-browser-mapping, le rapprochement repose sur le paquet, le diagnostic concordant et le seuil de correction de la branche installée. Les 35 ci-dessous comprennent 33 correspondances Trivy et deux propres à pnpm. Le registre conserve la version, la sévérité et le seuil du scanner pour chaque copie. Les scans de production conservés sont à zéro et les deux corrections locales PostCSS et source-map-js sont confirmées dans le verrou et le scan candidat. [Registre TSV](release-0033-avis-build.tsv) · [Qualification du build et rapports](release-0033-candidat-build.md#scans-et-décisions)

| Copie et avis | Indices locaux | Preuve encore requise pour le producteur |
| --- | --- | --- |
| `baseline-browser-mapping 2.10.43` · CVE-2026-45819 | Browserslist dépend de cette copie et branche sur `getCompatibleVersions` pour des requêtes Baseline. Aucun paramètre Baseline explicite dans les configurations versionnées examinées. | Identifier le consommateur actif et les paramètres Baseline effectifs, s’il y en a. Une installation résolue ne démontre ni l’appel ni la validité des options. |
| `browserslist 4.28.6` · CVE-2026-73088, CVE-2026-73089 | Le verrou relie la copie à `@babel/helper-compilation-targets`. Vite fixe `build.target` à `es2022`. Browserslist peut aussi lire `BROWSERSLIST`, `BROWSERSLIST_CONFIG` et les configurations recherchées depuis le répertoire courant. | Consigner les requêtes réelles, les variables et les fichiers de configuration effectivement résolus pour les jobs qui chargent Browserslist. |
| `brace-expansion 5.0.7` · CVE-2026-102276, CVE-2026-102278, CVE-2026-14257, CVE-2026-69152, CVE-2026-102277 | Le verrou relie la copie à Minimatch. Son constructeur développe les accolades quand les options le permettent. Le lint lance `eslint .` et la configuration versionnée fournit les motifs de sélection et d’exclusion. | Établir l’origine de ces motifs sur le checkout admis, les options effectives et les autres sources de motifs chargées par ESLint et ses extensions. |
| `minimatch 10.2.5` · CVE-2026-118764 | ESLint et `@eslint/config-array` construisent des matchers. `typescript-estree` peut aussi comparer les chemins à `allowDefaultProject`. La configuration ESLint versionnée utilise la configuration TypeScript recommandée, sans `allowDefaultProject` déclaré. | Relever la configuration ESLint et TypeScript réellement chargée et borner les motifs compilés, y compris ceux provenant du checkout. |
| `minimatch 10.2.5` · GHSA-c859-jr93-m5j4 | L’audit pnpm rapporte la même version dans les chaînes ESLint, `@eslint/config-array` et `typescript-estree`. Les appels observés dans ces chemins utilisent `Minimatch` et `minimatch()`. Le diagnostic pnpm vise spécifiquement `escape()`. | Vérifier si un appel effectif à `escape()` alimente ensuite un matcher dans les gates retenus, et documenter l’origine de son entrée. Le constat sur les motifs d’ESLint ne suffit pas pour cet avis. |
| `nanoid 3.3.16` · CVE-2026-67213 | Vite résout PostCSS 8.5.23. Dans `lib/input.js`, PostCSS importe `nanoid/non-secure` et passe la constante 6 à `nanoid(6)` pour un CSS sans fichier. L’avis du rapport vise les générateurs personnalisés avec une taille nulle. L’appel identifié ne présente pas cette condition. | Vérifier les autres appelants éventuels et le graphe réellement chargé par le producteur. Conserver l’avis ouvert au-delà du chemin PostCSS établi. |
| `zod 4.4.3` · GHSA-mrhx-c7xc-m3w5 | L’audit pnpm fournit les chemins directs via `eslint-plugin-react-hooks` et via `zod-validation-error`. Le bundle du plugin contient des validations de configuration du compilateur avec `safeParse`. La configuration ESLint versionnée active `exhaustive-deps` et `rules-of-hooks`, sans activer une configuration recommandée du compilateur. | Établir quels schémas sont réellement évalués, si une collection contrainte peut leur parvenir et qui contrôle sa taille. Le chargement du plugin seul ne démontre pas ce chemin. |
| `undici 7.28.0` · CVE-2026-109383, CVE-2026-84961, CVE-2026-87018 | Le verrou place cette copie sous jsdom 29.1.1. Le code jsdom dispose d’un dispatcher réseau. Les tests jsdom configurés et les fixtures synthétiques donnent une indication sur les entrées, sans trace de connexions TLS ni de sélection d’agent ou de pool. | Établir les destinations, les appels TLS et les options effectives d’Agent ou BalancedPool, ou leur absence, dans le processus concerné. |
| `undici 7.28.0` · CVE-2026-109829, CVE-2026-13697, CVE-2026-14643, CVE-2026-84933, CVE-2026-85008 | Les fixtures sont synthétiques. Le verrou et les scripts ne prouvent pas l’activation d’un intercepteur de cache, la gestion des redirections, ni l’origine de tous les en-têtes HTTP. | Vérifier la configuration de cache, les redirections, les en-têtes et les méthodes effectivement traités par cette copie. |
| `undici 7.28.0` · CVE-2026-109869, CVE-2026-84890, CVE-2026-87029 | jsdom embarque un intercepteur de décompression adapté d’Undici. Cette présence ne renseigne ni sur l’utilisation de l’intercepteur d’Undici visé ni sur l’encodage des réponses reçues. | Établir qui fournit les réponses, les encodages reçus et quel chemin de décompression est effectivement chargé. |
| `undici 7.28.0` · CVE-2026-19534, CVE-2026-109932, CVE-2026-85014, CVE-2026-85024 | L’implémentation WebSocket de jsdom importe celle d’Undici. Une prévisualisation HTTP Chromium sur boucle locale ne démontre pas l’usage de ce client dans les tests Node. | Établir la création éventuelle de clients WebSocket ou WebSocketStream, l’origine de leurs pairs et les modes négociés. |
| `undici 7.28.0` · CVE-2026-16728, CVE-2026-18149, CVE-2026-18540 | Les scripts des surfaces examinées ne configurent pas explicitement d’intercepteur de retry Undici. Les retries Playwright relancent des tests. | Établir si un dispatcher ou appelant indirect active le retry HTTP et l’origine des réponses qu’il reçoit. |
| `undici 7.28.0` · CVE-2026-109841, CVE-2026-109924, CVE-2026-15157, CVE-2026-16729, CVE-2026-84947 | Le setup Vitest active MSW avec erreur sur requête non traitée. Les routes Playwright des fixtures relues bloquent les requêtes HTTP(S) hors de leur origine. Ces contrôles s’appliquent aux requêtes interceptées dans ces contextes. | Identifier les chemins réels de contrôle d’intégrité, EventSource, construction de corps et de cookies et traitement des réponses HTTP. Prouver l’origine des entrées et les sorties réseau du processus. |

Les annotations jsdom et le setup MSW établissent un profil de tests, avec les limites d’une lecture statique. Le workflow installe aussi les dépendances, Chromium et lance un audit. Les sources relues n’attestent pas une politique de sortie réseau pour le job entier. L’Undici intégré à Node est une autre copie que celle de jsdom. La qualification locale précédente indique Node 24.18.1 et Undici intégré 7.29.0. Le workflow demande Node 22 sans figer son patch. La copie native du producteur effectif reste à inventorier et à rapprocher des avis pour sa propre version. [Workflow CI](../.github/workflows/ci.yml) · [Configuration et interception Vitest](../frontend/vitest.config.ts) · [Setup MSW](../frontend/src/test/setup.ts) · [Configuration Playwright](../frontend/playwright.config.ts) · [Verrou pnpm](../frontend/pnpm-lock.yaml)

## Huit décisions bornées au profil CI

Le workflow versionné est le même aux deux commits (blob `9ab7c90694106f19f22748541bc7298ae97c13d4`). Les jobs frontend et d’assemblage utilisent Ubuntu. Les commandes vérifiées lancent `vite build`, `vitest run` et Playwright avec `vite preview` sur `127.0.0.1:4173`. En CI, Playwright démarre son propre serveur en mode synthétique et Vite désactive le proxy du preview. Le script de développement `vite` figure dans `package.json` et reste hors de ces commandes. Les configurations relues ne déclarent ni Browser Mode, ni plugin mocker autonome, ni middleware HTML personnalisé. [Workflow CI](../.github/workflows/ci.yml) · [Scripts frontend](../frontend/package.json) · [Configuration Vite](../frontend/vite.config.ts) · [Configuration Vitest](../frontend/vitest.config.ts) · [Configuration Playwright](../frontend/playwright.config.ts)

| Copie et avis | Motif de la décision `hors_profil_ci` |
| --- | --- |
| `vite 8.1.4` · CVE-2026-112942 | Le chemin launch-editor concerné passe par le middleware de développement et les traitements de chemins Windows décrits par l’avis. Les jobs examinés exécutent build et preview sous Ubuntu. |
| `vite 8.1.4` · CVE-2026-112943 | La variante launch-editor dépend du traitement d’arguments par Windows. Les jobs examinés utilisent Ubuntu. |
| `vite 8.1.4` · CVE-2026-112944 | Le chemin de lancement d’un éditeur via le middleware de développement est absent des commandes CI. |
| `vite 8.1.4` · CVE-2026-112946 | Le profil de preview sert le bundle construit. Le serveur de développement qui réalise l’analyse d’imports à la demande est hors profil. |
| `vite 8.1.4` · CVE-2026-112945 | Les configurations relues ne transmettent pas les URL reçues par un middleware personnalisé à `transformIndexHtml`. |
| `@vitest/mocker 4.1.10` · CVE-2026-112949 | Le mode CI n’expose pas le plugin d’interception des mocks manuels à un navigateur via un serveur de développement. |
| `@vitest/mocker 4.1.10` · CVE-2026-84373 | Aucun plugin mocker autonome ou Browser Mode n’est configuré dans les commandes et fichiers versionnés examinés. |
| `vitest 4.1.10` · CVE-2026-84373 | Le registre conserve cette seconde copie. Le job exécute `vitest run` avec des tests Node et jsdom et sans Browser Mode déclaré. |

Les huit décisions s’appliquent au profil versionné. Elles doivent être réexaminées pour un autre système, une configuration modifiée ou un autre mode serveur. L’identité et le profil d’un producteur de promotion restent à prouver.

## Provenance du paquet exact

Les deux reçus locaux déclarent Node 24.18.1, pnpm 12.3.4 et le statut **NO-GO**. Pour chaque archive, la relecture couvre le digest externe, les 135 membres réguliers, le manifeste interne, le reçu, la provenance embarquée, les SBOM liés aux rapports de scan et la correspondance des sources décompressées avec `git archive` du commit annoncé. Les deux frontends embarqués sont identiques octet pour octet. Chaque archive conserve Mako 1.4.2 et Soup Sieve 4.0 dans son verrou runtime.

| Paquet local | SHA-256 du tarball | SHA-256 de `contents.sha256` | Qualification liée aux octets |
| --- | --- | --- | --- |
| `imtegrale-0033-6d77a27-ct105.tar.gz` · `6d77a27` | `5048c647fa197045533b9f5406fd0f3f54d53239a7e77acaa173e2d49584e7e3` | `47a79cd103c5f69b36183ffed4b454e299f7a53ab8d0c1be3f120f94a45a4e4c` | Cycle 02 PASS en VM isolée. Budget historique **2/3**. Archive relue sans écriture. |
| `imtegrale-0033-candidat-build-local.tar.gz` · `705e3f6` | `deac80b7102624be345883c2a03146c99401a1bdbc4d071309d52352b8d85708` | `9b98d1bd43d94826f891dc27e1c4b7f6b503dcf32410f7637710f832a2d663fe` | Build et vérifications frontend locaux documentés. La recette VM du tarball candidat reste à établir. |

Quatre sceaux relus avec `shasum -a 256 --status -c`, depuis les dossiers correspondants sous `tmp/phase3-maintenance-0033/` du dépôt principal.

| Dossier et sceau | Entrées | SHA-256 du sceau |
| --- | ---: | --- |
| `0033-build-postcss-source-map/preuves.sha256` | 24 | `1455c370f113988ec469094b1e111e3c70d425ef9504e71abee7831319ccdf0f` |
| `0033-dependencies.iaTPFN94/preuves-qualification.sha256` | 36 | `f4842addeeabaaadcb915e09f6a7fe30f83cccf717a814a60a22d51341b9600f` |
| `0033-vm-6d77a27/preuves.sha256` | 8 | `f71e4741fc512f269a9f1e856d6eb2fb19bb6a10d9fa53a1c0c85f655b2c50cf` |
| `0033-vm-6d77a27/cycle-02/preuves-cycle.sha256` | 14 | `4d1349f485a556c0df050d7aba28203581636924ac6393861f51d4fb1c62d303` |

La capture historique scellée du 2 décembre à 06:43:49 UTC concerne les SHA `6d77a27` et `1c07f8a`. Elle précède l’assemblage de `705e3f6`. [Capture historique et limites](release-0033-preparation-6d77a27.md#provenance-du-job-de-promotion)

Le workflow versionné permet un push vers `main` ou une PR. Son job `release-artifact` conditionné par les gates backend, PostgreSQL et frontend construit sous Node 22 et publie le dossier `artifacts/` avec l’export explicite de la migration 0030. Le job roundtrip vérifie le transfert de cet artefact dans le même run. Les tarballs examinés contiennent chacun les exports de 0030 à 0033, et le workflow ne les assemble ni ne les atteste. L’intégrité du transfert Actions porte donc sur un autre livrable. [Workflow CI](../.github/workflows/ci.yml)

### Contrôle GitHub du candidat

La reprise de `codex/full-release-0033` part de `0f9219b2c7d7cbb60090cee3e9768767857f02ba`. Le 2 décembre 2026 à 12:37:20 UTC, les requêtes GitHub authentifiées en lecture seule sur `OshTekk/IMTegrale` donnent les résultats suivants.

| Maillon | Résultat observé |
| --- | --- |
| Admission du producteur | Actions désactivées. Zéro environnement et zéro ruleset visibles, aucune règle active sur `main` et protection classique signalée absente. Aucun dossier d’admission identifiant un producteur pour ce digest dans les preuves locales examinées. |
| Run et tentative | Recherche de `705e3f642c3c0cbdc05fa40b9ac32f65cbde4912` par l’API des commits, HTTP 422 « No commit found for SHA ». Ref `codex/full-release-0033`, HTTP 404. L’API Actions retourne HTTP 200 et zéro run pour le SHA comme pour la branche. Aucun run, numéro de tentative ou job réussi à rattacher au digest. |
| Profil effectif | Le reçu et la provenance interne déclarent l’assemblage local avec Node 24.18.1 et pnpm 12.3.4. Le journal d’installation confirme pnpm et l’usage du verrou figé. La qualification locale rapporte Undici natif 7.29.0. Aucun journal de tentative d’un producteur autorisé ne permet d’établir le runner, le checkout, l’environnement, les outils, les gates et la politique réseau effectifs pour la promotion. |
| Livrable et attestation | Quatre artefacts Actions visibles pour d’autres SHA. Zéro résultat aux deux noms recherchés, `imtegrale-0033-candidat-build-local.tar.gz` et `imtegrale-705e3f642c3c0cbdc05fa40b9ac32f65cbde4912`. Zéro GitHub Release. La recherche d’attestation par `sha256:deac80b7102624be345883c2a03146c99401a1bdbc4d071309d52352b8d85708` répond HTTP 404. |

Cette capture décrit les résultats visibles dans ce dépôt à l’instant du contrôle. La recherche par SHA porte sur le `head_sha` des runs et les artefacts listés couvrent ceux encore visibles. Un producteur externe ou une exécution dont les preuves ont expiré nécessiterait son propre dossier. La capture expurgée et ses identifiants de requête sont conservés dans `tmp/phase3-maintenance-0033/0033-promotion-provenance.e2bCHFTY/` sous le dépôt principal. SHA-256 de `github-readonly.json` : `6c17e25cdff235cc98c9f6638ab15e2d8a226c78b577310ae00cbc7f53230691`.

### Lien entre le reçu local et les octets

Le reçu adjacent `imtegrale-0033-candidat-build-local.tar.gz.receipt.json` (SHA-256 `3800b0ed119131eb6eccd0f4892433d3777a2618a6c9ba9b0328d258ded2331e`) est couvert par le sceau de 24 entrées ci-dessus. Il nomme le tarball, ses 7 327 294 octets, son SHA-256 et celui de `contents.sha256`. La relecture confirme les 135 membres réguliers, la concordance du reçu avec `promotion/provenance.json` et celle de l’archive source décompressée avec `git archive 705e3f6`. Le verrou pnpm embarqué a pour SHA-256 `a1715b54cd73b48fcce5642fb620774d960e583218023573861c4c003e4514f7`. Le reçu local porte le statut **NO-GO** et ne contient ni identifiant de run ou de tentative, ni signature d’un producteur autorisé.

Les quatre sceaux ci-dessus et les deux tarballs ont repassé les contrôles d’intégrité. Le sceau de 12 entrées `apt-guest.Zxnq5AA9/preuves-runtime-0029.sha256` est valide. La comparaison en lecture seule des deux ISO historiques scellés confirme l’identité des chemins, modes et SHA-256 des 119 fichiers réguliers de `0029/` (ISO source `dff7e8228705e6df0b74957b94b73c4799a48786ed7f7acb21ed3488307887aa`, ISO cycle 02 `745ac69c3697a829c744a53efd8bdcb9487911ec74f8b2c0901702ca6af787e9`). Le cycle 02 reste lié à `6d77a27`. Aucun job, démarrage VM, accès CT105 ou accès aux portails réels pendant ce contrôle.

### Conditions de levée du NO-GO

| Preuve de promotion manquante | Critère d’acceptation |
| --- | --- |
| Autorisation et exécution | Règles d’admission et identité du producteur autorisé à l’exécution. Dépôt, événement, ref admise, run, tentative, job réussi, SHA réellement extrait, workflow et révision exécutée. Une PR éligible au workflow ne vaut pas une promotion autorisée. |
| Profil et gates effectifs | Image et architecture du runner, versions exactes des outils et de l’Undici natif, verrou réellement installé, entrées autorisées de build, environnement et politique réseau. Relier les résultats des gates à la même tentative et les rapprocher des 35 avis et des huit décisions. |
| Attestation et octets | Identifiant du livrable, preuve vérifiable émise par le producteur autorisé, nom et SHA-256 du tarball exact comme sujet. Recalculer le digest après récupération, comparer le manifeste interne et relier la preuve de qualification aux mêmes octets. |
| Qualification du candidat `705e3f6` | Preuve liée à son SHA-256 et au média utilisé. Préserver le tuple 0029, vérifier Mako 1.4.2 et Soup Sieve 4.0 avant migration et conserver les résultats de restauration et de nettoyage. Toute variation des octets exige un nouveau digest, un nouveau reçu et une qualification liée. |

La provenance de promotion des deux tarballs reste **non établie**. Le reçu local et le cycle 02 établissent l’intégrité et la qualification isolée de `6d77a27`. Le reçu du candidat établit l’intégrité et le lien d’assemblage local à `705e3f6`. Le **NO-GO** reste applicable.
