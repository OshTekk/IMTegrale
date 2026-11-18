# STATE — Phase 1.2, capture académique chiffrée

## État actuel et commits certifiés

- Branche `codex/phase1-leaderboard-integration`, depuis l’intégration auditée `23fc80c`. Journal et publication atomique en `2ed4284`. Rejeu déterministe préparé en `3e19de3`. Preuves antérieures dans ces commits.
- Le commit qui porte cet état ajoute la capture age avant parsing des exports PASS HTML4.0 et des réponses HUB `resultat_ue`, ainsi que leur rejeu avec `botnote academic-replay` sur le schéma 0031.
- Les documents et fixtures du dépôt attestent l’export PASS HTML4.0. Aucun flux structuré autorisé attesté localement. Le parseur HTML existant reste en service.
- Livraison de `d4c6ac0` sur PostgreSQL 0029 en attente d’une décision dédiée. Aucun accès à CT105 ni aux portails réels, recherche de reçus, CI distante ou déploiement.

## Qualification locale

- Preuves sous `tmp/phase12-academic-archive/` dans le workspace principal. `pass-format-audit.log` consigne la lecture locale. `red.log` contient les six échecs initiaux attendus.
- PostgreSQL 15, socket Unix privé, TCP désactivé et données synthétiques. La qualification vérifie la capture avant parseur, l’exclusion SSO et secrets, le blocage des écritures sur échec de capture, l’expiration J+30 et la rotation.
- `replay-proof.json` retrace la capture, le déchiffrement autorisé et le rejeu. Deux exécutions du même lot conservent un import et quatre révisions sans notification.

- Qualification finale avec age 1.3.2. 132 tests PostgreSQL et 1 286 tests backend réussis. Ruff et revue indépendante PASS (`reviewer-final.log`). Le rouge du cookie court et les preuves de purge par propriétaire ont été conservés. Arrêt du cluster et suppression des données synthétiques confirmés (`cleanup.log`).

## Pièges et invariants

- Les réponses admises sont les seuls corps d’export PASS et de résultats UE HUB. Aucun en-tête, URI, échange d’authentification ou clé privée dans l’archive. Les identités age natives restent hors ligne.
- L’archive n’est publiée qu’après écriture chiffrée et synchronisation du fichier et du répertoire. L’échec remonte au worker et interrompt l’import gardé avant ses écritures de publication.
- La capture reste inactive avec les deux réglages absents. Le refus de rejeu à J+30 est exact. Le scheduler et le worker sync purgent les répertoires configurés, et les anciennes clés restent disponibles hors ligne jusqu’à expiration de leur dernière capture.
- Budgets historiques intacts. PCT, W17, CI et Linux composants à 3/3. Registre de livraison à 9/9.

## Prochain jalon

- Poursuivre l’isolation du web et la première connexion asynchrone de l’ADR. Garder la promotion 0029 dans son circuit de décision dédié.
