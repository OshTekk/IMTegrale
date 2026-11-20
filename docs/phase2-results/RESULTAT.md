# Qualification locale · Résultats et contrat OpenAPI

Branche `codex/phase2-results`, depuis `2761e7a`. La qualification a utilisé Chromium sur le serveur Vite de boucle locale. Les fixtures Playwright interceptent les routes API et bloquent les origines externes, et chaque scénario de capture vérifie qu’aucune requête externe n’a été tentée. Les données et l’horloge des captures sont synthétiques.

## Contrat et régression

- Le tableau de bord, les UE, les évaluations, les événements et les statuts de synchronisation utilisent les types issus d’OpenAPI. La fixture E2E du tableau de bord est compilée contre le type généré.
- Le test Playwright rouge ne trouvait pas l’état et l’âge des sources. Une sonde distincte a introduit une ligne de dérive dans une copie du client. L’ancien contrôle signalait l’écart en écrasant cette ligne. Le nouveau contrôle renvoie le code 1 et laisse la copie intacte. Le client versionné se régénère à l’identique.
- Le relevé reste réservé au propriétaire primaire. Le statut des sources suit la visibilité de `manual_sync` imposée par le backend.

## Reproduire les captures

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm exec playwright install chromium
pnpm build
env -u CI TZ=UTC pnpm test:e2e:ci e2e/results.spec.ts --grep 'preuve visuelle' --reporter=line
```

Les PNG pleine page sont écrits sous `frontend/test-results/` par Playwright. La taille du viewport est fixée à 1440 × 900 ou 390 × 844 pixels CSS. La barre de navigation fixe apparaît à sa position dans le viewport initial sur les captures mobiles.

## Revue visuelle

L’inspection a porté sur l’ordre de lecture, l’alignement des chiffres, la densité, le contraste, les libellés et les actions. La première passe a conduit à supprimer l’espace de grille réservé aux UE absentes, aligner les chiffres sur mobile, rapprocher les titres de semestre et retirer l’action de dépliage des UE sans évaluation.

| Capture | Points contrôlés |
| --- | --- |
| [1440 px · clair](results-1440-light.png) | Hiérarchie de la synthèse, grille des UE, navigation et filtres |
| [1440 px · sombre](results-1440-dark.png) | Séparation des surfaces, provenance et états de validation |
| [390 px · clair](results-390-light.png) | Alignement des chiffres, libellé du relevé, filtres et densité |
| [390 px · sombre](results-390-dark.png) | Contraste des textes et états, largeur et navigation mobile |

Les tests contrôlent aussi les débordements de 320 à 1440 px, les cibles de 44 px, la navigation clavier et les détections axe de gravité sérieuse ou critique sur les règles WCAG A/AA activées.

## Résultats des vérifications

- Export FastAPI à diff nul, 5 tests du contrat backend et régénération TypeScript à diff nul pour les 16 fichiers du client.
- TypeScript strict, build, budgets de bundle, ESLint, Prettier sur les fichiers modifiés et 203 tests Vitest validés. Prettier global signale `src/lib/imtLogin.ts`, identique à `2761e7a`.
- Playwright a validé les 21 scénarios Résultats dans la suite complète. Sur les 110 scénarios, 109 ont réussi et axe a signalé une fois le contraste de `.profile-copy > small` dans la simulation de notes à 1024 px. Ce scénario, le parcours Résultats en lecture seule et les quatre captures ont réussi sur le build final lors de la relance ciblée.
- Les quatre PNG inspectés sont identiques octet pour octet aux captures régénérées sur le build final.
- Revue indépendante du diff et des captures. **VERDICT: PASS** pour le jalon Résultats.

## Périmètre de qualification

CT105, les portails réels, la CI distante et le déploiement sont hors de cette qualification. La Phase 1.3 VM reste ouverte. Les volets classement, simulation et PWA de la Phase 2 restent à qualifier.
