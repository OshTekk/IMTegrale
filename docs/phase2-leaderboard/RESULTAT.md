# Qualification locale · Rang et note cible

Le jalon part de `3a4dded` sur `codex/phase2-results`. Les essais API et navigateur utilisent des comptes, des résultats et une horloge synthétiques. Chromium utilise une prévisualisation Vite sur `127.0.0.1`. Les fixtures interceptent les API et bloquent les origines externes.

## Parcours vérifiés

- Le propriétaire accède à son rang dense après le délai de consultation. Le filtre TAF peut masquer sa ligne en conservant le même rang. Un filtre campus qui exclut son campus explique cette absence. Un score trop ancien reste sans rang. Le contrat OpenAPI expose la raison sans ajouter de détail privé aux lignes des autres participants.
- La simulation remplace la moyenne finale d’une UE déjà notée, avec les ECTS du calcul publié. Elle accepte une note d’UE ou cherche la note minimale au centième pour atteindre une moyenne générale affichée. Les cas testés couvrent 0, 20, la saisie décimale française, les cibles impossibles et les arrondis au centième.
- Pour une moyenne cible de 16/20, le scénario synthétique demande 17,99/20 dans SIT130 et passe du rang dense 3 au rang 2, à égalité avec deux autres participants. Les tests couvrent aussi un rang inchangé et une perte de place. Le calcul se fait dans le navigateur. Avec un filtre TAF, la moyenne reste simulable et la projection de rang demande de réafficher tous les TAF.
- La migration additive 0033 enregistre une empreinte privée des moyennes et des ECTS par UE au moment de la publication du score. Si deux UE échangent leurs moyennes en conservant le score global, la divergence bloque la simulation. Les scores historiques calculés à la lecture ou matérialisés sans empreinte conservent leur rang. La simulation s’ouvre après une publication vérifiée.

## Preuves

- Rouge avant implémentation. Le test API échouait sur l’absence de `owner_rank` et le test Vitest sur l’absence du module de projection. Les revues ont demandé de prouver que les moyennes d’UE appartiennent à la publication. Les tests d’échange de deux moyennes et de score historique calculé à la lecture échouaient avant d’exiger l’empreinte dans tous les cas.
- 1 309 tests backend PASS. Sur PostgreSQL 15 isolé par socket Unix, 137 tests PASS et 2 baselines opt-in ignorées. La qualification couvre la publication worker, la réparation historique, le rejeu, les rôles PostgreSQL et le passage 0032 → 0033 → 0032 → 0033. Le cluster, son socket et son répertoire temporaire ont été supprimés après les essais.
- Node 24.18.1 et pnpm 12.3.4. 206 tests Vitest PASS. Ruff, ESLint, Prettier ciblé, TypeScript strict, export OpenAPI et régénération des 16 fichiers du client PASS. Build et budgets PASS. Le bundle applicatif hors PDF passe de 536 216 à 537 817 octets gzip. Son plafond gzip augmente de 2 Kio, à 526 Kio.
- Chromium local. 20 scénarios classement, TAF et déconnexion PASS. Les quatre variantes contrôlent les débordements et les règles axe WCAG A/AA applicables au panneau. Le test fonctionnel vérifie le passage clavier du choix d’UE à la saisie de la cible.
- Revue indépendante du diff et des preuves finales. **VERDICT: PASS**.

| Capture | Revue visuelle |
| --- | --- |
| [1440 × 900 · clair](classement-1440-light.png) | Ordre de lecture, filtres et cohérence entre projection et tableau |
| [1440 × 900 · sombre](classement-1440-dark.png) | Séparation des surfaces et lisibilité des valeurs |
| [390 × 844 · clair](classement-390-light.png) | Formulaire en colonne, résultat et navigation mobile |
| [390 × 844 · sombre](classement-390-dark.png) | Contraste du formulaire et hiérarchie des résultats |

Sur mobile, la capture est centrée sur le panneau de projection. Sur ordinateur, la première passe a révélé que la largeur intrinsèque du filtre TAF débordait. Les filtres peuvent désormais se répartir sur plusieurs lignes.

## Rejouer la qualification navigateur

```sh
cd frontend
pnpm build
env -u CI TZ=UTC pnpm exec playwright test e2e/leaderboard-projection.spec.ts e2e/leaderboard-taf.spec.ts e2e/logout.spec.ts --reporter=line
```

Le périmètre couvre le classement et la simulation. La qualification PWA, le réseau dégradé, le cache intercomptes et le seuil p95 sur 30 navigations restent à traiter. La qualification VM Phase 1.3 reste ouverte. Aucun accès à CT105 ou aux portails réels, aucune CI distante et aucun déploiement.
