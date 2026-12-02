# Paquet de promotion 0033 destiné à CT105

**NO-GO.** Le paquet est assemblé localement et ses octets sont vérifiés. CT105 et les portails réels sont restés hors intervention. Les contrôles CT01 à CT12 restent NON EXÉCUTÉS. [Critères de GO](ct105-bascule-0033.md#fiche-ct105-pour-la-décision-de-go)

Le paquet décrit ci-dessous est le point de départ. Le candidat corrigé `6d77a27`, son paquet exact et les décisions sur les avis figurent dans le dossier de suivi. [Décisions et paquet corrigé](ct105-decisions-dependances-0033.md)

## Reçu et provenance

Le paquet local `imtegrale-0033-4c059060-ct105.tar.gz` a pour SHA-256 `6451460c9652563461b2d128826689bd385e6e1eab4bed4b6f47e20aa018800f`. Deux assemblages sont identiques octet pour octet. Les 134 fichiers de l’archive ont été relus et leurs empreintes vérifiées. `recu-promotion.json` lie l’archive au commit, au manifeste interne et aux composants. Il atteste l’assemblage local. La provenance du job de promotion et l’autorisation d’ouvrir l’admission restent à établir.

| Élément | Rattachement |
| --- | --- |
| Source, wheel et frontend | Les 120 fichiers sous `0033/` correspondent au manifeste du tuple lu dans l’ISO Phase 3 du cycle `8cd31aa`. L’archive source correspond à l’export Git de `4c0590606931c65771394a93b63acb5cd474be23`. Le wheel `4.9.0` garde le SHA-256 `6ffe6af3a42536ad7cfab100988eee4af2b80e04945be98118a959fc1fd0a108`. Les 117 fichiers frontend correspondent au même essai. [Preuves historiques](security/audit-release-0033.md#identité-du-candidat-et-chaîne-de-preuves) |
| Verrous et contrats | Le verrou Python relu dans l’ISO correspond à `deploy/requirements.lock` du candidat. Le verrou pnpm complet à deux documents, sa configuration, la version Node, les manifestes de dépendances et OpenAPI correspondent à l’archive source et aux objets Git du même commit. |
| Migrations | Les quatre migrations 0030 à 0033 sont disponibles dans l’archive source et sous `promotion/migrations/`. Les copies correspondent aux octets Git et au manifeste historique. La chaîne de révisions 0029 → 0030 → 0031 → 0032 → 0033 a été vérifiée statiquement. |
| SBOM | CycloneDX complet de 476 composants et vue de production de 121 composants. Le relevé par parseur YAML confirme les 427 références npm des deux documents. Le périmètre de production comprend les 49 pins Python et 72 dépendances npm atteignables depuis les 11 racines frontend. Les 13 exigences directes du wheel sont satisfaites par les versions du verrou Python. |

Le SBOM du paquet corrige une erreur de comptage du générateur. Quatorze clés imbriquées de métadonnées npm étaient interprétées comme des références. Le test ajouté reproduit l’ancien comportement. Les **98 tests** des contrôles de release et du vérificateur ainsi que le contrôle de contenu sur le wheel et le frontend passent. Les octets de l’application et ses verrous restent ceux du candidat testé.

Le paquet garde `soupsieve==4.0` du verrou 0033. La variante `4.1.3` de la qualification de dépendance Phase 3 reste un profil de recette distinct. Les deux SBOM inventorient les versions verrouillées. La sélection des roues natives et les bibliothèques liées sur le profil effectif CT105, le système, le runtime Python et la configuration rendue devront être relevés avant promotion. [Qualification Phase 3](phase3-maintenance.md)

## Analyse des dépendances du paquet exact

Trivy 0.76.2 a lu les SBOM du paquet **sans réseau**, avec une base publique importée séparément et mise à jour le 1er décembre 2026 à 13:06 UTC. Les 121 et 476 identités des entrées correspondent aux résultats du scanner. Le reçu d’analyse relie les SHA-256 du paquet, des SBOM, de la base et des rapports bruts. Les niveaux ci-dessous sont ceux de la base d’avis. L’applicabilité de chaque avis à la configuration et aux chemins du produit reste à établir.

| Périmètre | Avis relevés | Écart à solder |
| --- | --- | --- |
| Production frontend | `react-router 7.18.2`, deux avis élevés `CVE-2026-139995` et `CVE-2026-139996`, un moyen `CVE-2026-139994`. Le verrou le rattache à `react-router-dom`, utilisé par le navigateur. | Examiner l’applicabilité au frontend statique et à ses routes. La base indique que `7.18.5` couvre les trois avis dans la branche 7. Un changement demande un nouveau build et une requalification. |
| Verrou Python d’exécution | `Mako 1.3.12`, avis moyen `CVE-2026-102991`. Alembic le déclare comme dépendance. | Examiner son usage dans les opérations de migration. La base indique `1.4.2` comme version corrigée. Un changement du verrou doit être lié au paquet et retesté. |
| Reste du verrou npm | 46 correspondances en plus, dont une critique, 18 élevées, 23 moyennes et quatre faibles. La critique `CVE-2026-137199` concerne `cross-spawn 7.0.6`, atteint via ESLint depuis les dépendances de développement. Aucune chaîne ne le rattache aux racines de production du verrou. | Examiner l’exposition de la construction et de la CI aux entrées non approuvées, ainsi que les dépendances de plateforme. Le rapport complet conserve chaque correspondance, sa version et la référence d’avis. |

Le dossier reste bloqué sur les avis de production, le traitement des écarts de construction selon la politique de promotion, la preuve de résolution sur le profil cible et la validation CT01 à CT12. Toute correction de version change le jeu à promouvoir et exige un nouveau reçu et les contrôles correspondants.

## Preuves conservées

Le dossier local ignoré `tmp/phase3-maintenance-0033/0033-promotion.WpObullQ/` contient l’archive, les deux reçus, les manifestes, les rapports bruts Trivy et `avis-dependances.tsv`. SHA-256 de `preuves-promotion.sha256` `37568f3ec1abe7353f5c846c5a4b29162b8be030b363aa5d03ac5eb887b76498`.
