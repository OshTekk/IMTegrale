# Phase 2 · Qualification Résultats, Classement et PWA

Reprise depuis `b9cf860` sur `codex/phase2-results`. Chromium 149 utilise le build de production sur `127.0.0.1`. Playwright intercepte les API et bloque les origines externes. Les comptes, notes, filtres et dates des captures sont synthétiques.

## Régressions reproduites et corrigées

- **Résultats.** La date affichée à côté du statut pouvait être comprise comme celle de l’échec ou du lot partiel. Chaque source affiche l’état de son import et l’âge de sa dernière publication. Une source sans date indique « Aucune publication datée ». Le test API confirme qu’un échec PASS préserve sa date de publication et l’état du dernier import COMPÉTENCES.
- **Classement.** Les filtres conservent le focus pendant la requête. La zone « Ton rang » annonce le chargement puis le rang ou son absence. Les lignes et la projection attendent la réponse du filtre courant. Le filtre TAF conserve le rang calculé avant filtrage et explique la disparition de la ligne, y compris si le score est trop ancien pour avoir un rang. Le filtre campus explique l’exclusion du campus propriétaire.
- **OpenAPI.** Avec des dépendances flottantes, l’export perdait quatre contraintes `pattern` sur des chaînes décimales. La CI backend utilise le verrou de dépendances du runtime. L’export FastAPI avec Python 3.11 et 3.12 et la régénération des 16 fichiers TypeScript donnent un diff nul.

## Captures des Résultats

Les deux sources ont des dates distinctes. PASS affiche un échec après une publication réussie et COMPÉTENCES un import partiel. Les captures sont pleine page et utilisent des viewports de 1440 × 900 et de 390 × 844 pixels CSS.

| Capture | Revue visuelle |
| --- | --- |
| [1440 px · clair](results-1440-light.png) | Statuts et dates distincts, chiffres et filtres alignés |
| [1440 px · sombre](results-1440-dark.png) | Lisibilité des dates, séparation des surfaces et états des UE |
| [390 px · clair](results-390-light.png) | Sources empilées, synthèse et commandes sans débordement |
| [390 px · sombre](results-390-dark.png) | Lisibilité des deux sources et navigation fixe |

## Contrôles locaux

- 53 scénarios Chromium distincts réussis sur le build final. Les tests couvrent le clavier, le rang propriétaire en GPA et en moyenne, les filtres, le contraste automatisé, les débordements, l’installation native et les mesures à chaud et à froid. Un test supplémentaire livre la réponse de classement du compte A après le passage au compte B et vérifie que seule la ligne de B reste visible.
- 1 309 tests backend et 206 tests Vitest réussis. 57 tests backend ciblés rejoués sous Python 3.12. ESLint, TypeScript strict, Ruff standard, build et budgets validés. Le contrôle Ruff `S` signale deux `S603` hérités de `b9cf860` dans la capture académique, inactive par défaut. Le workflow distant reste hors recette.
- La recette PWA couvre l’installation, le lancement en mode autonome, la désinstallation, le cache public hors ligne, la revalidation après erreur et la purge des données privées lors d’un changement de session. Le premier cycle a dépassé le délai de fermeture de Chromium après une désinstallation réussie. Le parcours isolé a réussi, les profils jetables ont été supprimés et le serveur de recette a été arrêté.
- Latence Résultats mesurée avec le protocole de la qualification PWA existante. Premier cycle à chaud au p95 de 62,6 ms. Série isolée finale de 30 clics au p95 de **48,7 ms**, sous le seuil de 50 ms. Cinq démarrages à froid, médiane de 400,5 ms et p95 de 481,8 ms.
- Revue indépendante du diff et des preuves, y compris le nouveau test intercomptes. **VERDICT PASS**.
