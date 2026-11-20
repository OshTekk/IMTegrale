# Phase 2 — Qualification locale PWA et SWR

Base `c5245c46976ce06642ecb11ede9939657be1fba2`, branche `codex/phase2-results`, 20 novembre 2026. Build de production servi sur `127.0.0.1:4173` avec proxy API désactivé. Les comptes, les résultats et les erreurs API sont synthétiques. Aucun accès à CT105 ni aux portails réels, aucune CI distante, aucun déploiement.

| Contrôle | Preuve |
| --- | --- |
| Installation Chromium | Manifeste et installabilité sans erreur, installation CDP, lancement dans une fenêtre en mode `standalone`, désinstallation puis échec du lancement. Le profil temporaire a été supprimé. |
| Coupure réseau | En navigation interne, les résultats déjà chargés restent visibles. Après rechargement hors ligne, le service worker sert la coque publique et l’interface indique que la session est indisponible. L’API renvoie une erreur réseau, l’administration ne reçoit pas de coque hors ligne et les résultats reviennent à la reconnexion. |
| Revalidation SWR | L’API synthétique répond en 503 après 600 ms sur des résultats devenus périmés. Les données en mémoire restent visibles avec un avis. La relance remplace la donnée périmée par la nouvelle réponse. |
| Isolation et déconnexion | Deux onglets passent du compte A au compte B après vérification de session. La déconnexion confirmée retire les résultats de B dans les deux onglets. La reconnexion sur A dans le second onglet exige une nouvelle réponse API. |
| Refus d’accès | Une session expirée (401) ou un compte désactivé (403) entraîne la purge des données des deux onglets. L’invalidation annule les requêtes du dashboard en vol. |
| Persistance | Cache Storage contient le HTML, le manifeste, l’icône et les dépendances statiques du shell, de l’accueil et des résultats. Les API, les documents privés et les pages d’administration passent par le réseau. |

## Mesures

Chromium 149.0.7827.55 sans interface, Apple M2, macOS 27.3, Node 24.18.1, zone de rendu 1440 × 900, animations actives. Le point d’arrivée est la carte de l’UE fictive `UE-DEMO`, dans la zone visible au cours de deux frames consécutives sans transition de vue active. Le chronométrage côté navigateur inclut une opportunité de rendu.

- **À chaud, p95 de 48,2 ms sur 30 clics**, sous le seuil strict de 50 ms. Clics réels d’Accueil vers Résultats après un aller-retour d’amorçage. Le départ est l’horodatage de l’événement `click`. Aucun nouvel appel au dashboard pendant la série. Le p95 est le 29ᵉ échantillon trié.
- **À froid, médiane de 385,1 ms et p95 de 392,8 ms sur cinq démarrages.** Chaque accès direct à `/results?view=ues` utilise un contexte navigateur neuf, avec une requête de session et une requête de dashboard. Le départ est l’origine temporelle de la navigation. Le seuil de 50 ms s’applique à la série à chaud.

Les relevés bruts sont dans [mesures.json](mesures.json).

## Rejouer

```sh
cd frontend
pnpm build
pnpm exec playwright test e2e/pwa-swr.spec.ts e2e/results-latency.spec.ts --reporter=line
BOTNOTE_NATIVE_PWA=1 pnpm exec playwright test e2e/pwa-install.local.spec.ts --reporter=line
pnpm exec playwright test --reporter=line
pnpm lint
pnpm check:api
pnpm test
```

La commande d’installation utilise le Chromium graphique livré avec Playwright. Le pilote CDP choisit explicitement le mode fenêtre après l’installation.

## Contrôles et suivi

- Régressions reproduites avant correction. Absence de service worker contrôlant la page, perte des résultats lors d’une revalidation, session bloquée après reconnexion réseau et maintien des données chaudes après un 403.
- Build, typecheck, budgets, lint, contrat OpenAPI, 206 tests Vitest, 101 tests Python ciblés, huit scénarios Chromium de qualification et 55 scénarios Chromium de non-régression PASS sur le candidat. La suite Chromium intermédiaire a passé 120 scénarios et révélé le défaut de reconnexion, corrigé et rejoué dans la qualification finale.
- Les quatre captures Résultats du candidat à 1440 et 390 px en clair et sombre ont les mêmes empreintes SHA-256 que [les captures de référence inspectées](../phase2-results/RESULTAT.md).
- Le scan des 117 fichiers du build passe. Le contrôle de l’index Git signale deux règles sur `tests/fixtures/golden/source-freshness.json`, présent depuis `51c66c1`. Cette anomalie est héritée de la base.
- Revue indépendante `VERDICT: PASS`. Désinstallation, suppression du profil Chromium et arrêt des serveurs temporaires vérifiés.
- La qualification VM Phase 1.3 reste ouverte dans [STATE.md](../../STATE.md).
