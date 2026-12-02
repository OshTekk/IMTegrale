# Candidat local 0033 avec les correctifs de build

Base `e640dc2c0ef114198ab43c3f969bfe52d3ae7773`, branche `codex/full-release-0033`. Livraison **NO-GO**. CT105 et les portails réels restent hors intervention. La recette VM qualifie le paquet historique `6d77a27`, dont le SHA-256 est `5048c647fa197045533b9f5406fd0f3f54d53239a7e77acaa173e2d49584e7e3`. Le nouveau candidat exige sa propre preuve de promotion et sa propre qualification du paquet exact. Budget historique VM consommé **2/3**. [Recette et provenance historiques](release-0033-preparation-6d77a27.md)

## Résolution et construction

Le contrôle des versions échoue sur le verrou de `6d77a27` avec PostCSS 8.5.19 et source-map-js 1.2.1, puis passe sur le nouveau verrou. Les overrides pnpm fixent PostCSS à 8.5.23 pour Vite et source-map-js à 1.2.2 pour PostCSS et css-tree via jsdom. L’installation à verrou figé confirme ces chemins. SHA-256 du nouveau verrou `a1715b54cd73b48fcce5642fb620774d960e583218023573861c4c003e4514f7`.

Node 24.18.1 et pnpm 12.3.4. TypeScript, build Vite, ESLint, vérification du client OpenAPI, validation des expressions Parcours, 206 tests Vitest et tous les budgets passent. Le gzip agrégé hors PDF mesure 538 774 octets pour un plafond de 538 880. La comparaison récursive du frontend construit avec le frontend historique est vide. En Chromium, l’ouverture des Résultats mesure 49,8 ms au p95 à chaud pour un plafond de 50 ms et 392 ms au p95 à froid.

Playwright en profil CI synthétique local termine avec 127 scénarios réussis et un scénario ignoré par configuration. L’installation native PWA requiert le profil Chromium de bureau dédié.

## Scans et décisions

Le [registre candidat](release-0033-avis-build.tsv) conserve les 43 lignes historiques par avis et copie et ajoute les deux avis propres au résultat pnpm. La comparaison Trivy 0.76.2 utilise la base historique scellée, SHA-256 `f906254b7daab3532bec3925489345132de78718967d7e5dd98093d0a9ed0f21`. Le graphe de production compte les mêmes 72 paquets npm et 49 paquets Python. Le SBOM du verrou complet compte 476 composants.

| Contrôle | Résultat |
| --- | --- |
| Trivy production, `pnpm audit --prod`, `pip-audit` du verrou Python | Zéro correspondance signalée. |
| Trivy verrou complet | 41 correspondances Node, zéro Python. Retrait des deux correspondances PostCSS et source-map-js. Aucun ajout dans cette base. |
| `pnpm audit` avec dépendances de développement | Sortie 1, 43 avis. Zod et un second avis Minimatch s’ajoutent aux correspondances Trivy après rapprochement par identifiant et paquet. |

Les **33** correspondances Trivy à instruire restent ouvertes. PostCSS 8.5.23 résout toujours Nanoid 3.3.16. Dans `lib/input.js`, PostCSS importe `nanoid/non-secure` et appelle `nanoid(6)` pour nommer les entrées CSS dépourvues de fichier. L’avis reste ouvert jusqu’à la vérification du profil de promotion ou d’un correctif. Undici 7.28.0 reste dans jsdom. Node 24.18.1 embarque séparément Undici 7.29.0, à instruire selon le producteur effectif.

Les **8** exceptions restent bornées au profil CI Ubuntu versionné. Pour les deux avis propres à l’audit pnpm, vérifier l’origine des motifs reçus par Minimatch 10.2.5 dans ESLint et TypeScript ESLint, puis les valeurs validées avec Zod 4.4.3 via eslint-plugin-react-hooks. Les décisions figurent dans le registre. Aucun de ces résultats ne lève le **NO-GO**.

Les rapports, les SBOM et `imtegrale-0033-candidat-build-local.tar.gz` sont dans `tmp/phase3-maintenance-0033/0033-build-postcss-source-map/` sous le dépôt principal. Le reçu et le manifeste `preuves.sha256` ont été relus et relient le paquet assemblé localement à `705e3f6`. Le dossier d’instruction détaille les 35 correspondances ouvertes, les huit décisions bornées et les preuves manquantes de qualification VM et de promotion. [Instruction locale](release-0033-instruction-promotion.md)
