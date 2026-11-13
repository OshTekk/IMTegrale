# État projet — 13 novembre 2026

## État actuel & Commits certifiés
- Hotfix NON DÉPLOYÉ ; production conservée à1805eceb5763e8e59d621924a0a8ab252a337ccc,
  Python3.11.2, Alembic0029. Cinq PID réels cwdM1/exe/usr/bin/python3.11 vérifiés.
- Live200/ready200 mTLS direct ; quatre heartbeatsok âgés4–30s ; jobsrunning0.
- Quatre calendar dead letters historiques ; anciens workers générique/sync inactifs.
- Candidat public2cccdcbacb29bdc2f49cc2bce918e409a10ad5f1,
  branche codex/competences-production-hotfix-public, aucun push main.
- Code/test COMPETENCES identiques906afe0/a205963 ; STATE privé jamais publié.
- Owner/admin relisent COMPETENCES ; TTL/quota inchangés ; aucune migration/TAF0030.
- KaTeX0.18.2 + cinq pins corrigés autorisés ; Soup Sieve4 exige Python>=3.11.5.
- CPython3.11.18 séparé compilé Debian12 ; pip26.3/setuptools84.1.0/wheel0.47.0.
- CI complète PASS run43455963407/workflow0e67b329, source exacte2cccdcb :
  backend/couverture/audits, PostgreSQL, frontend/E2E/audit, release + roundtrip.
- Bundle GH exact121fichiers et smoke local PASS, aucune reconstruction locale.
- Actions enabled=false GET indépendant final ; CI3/3 consommés.
- 1185 tests locaux nouveaux pins PASS ; frontendNode22 142PASS/build/audit0.
- Linux composants3/3 épuisés :1185PASS cycle2 ; audit0/112ciblés cycle3,
  mais74erreurs PG faute de schéma ; aucune certification de ces74cas.
- Déployeur privé /private/tmp/imtegrale-competences-deployer, commits
  ad93e76/3ec7bca/e871341/d1e44e4/842fbd5 ; travaux M1→M2 préservés.
- Lifecycle déployeur3/3 ÉCHOUÉS avant toute bascule : SQL_ASCII ; reset refusé
  mais shell continué ; readiness M1 refusée (allowlist admin synthétique absente).
- Allowlist synthétique corrigée en source, RED/GREEN local PASS ; PAS rejouée Linux.
- Audits SOURCE et procédure restauration PASS ; aucun audit livraison production PASS.
- Nouveau dump PG chiffré/transfert hash vérifié ; clé privée uniquement Mac, ignorée Git.
- Nouvelle archive vzdump105 + testZstandard PASS, permissions privées restaurées.
- Restauration isolée validée (2/3) :0029, CLIrévocations, enveloppes service0/sync0,
  zéro autre session ; CT203 arrêté/timersinactifs indépendamment vérifiés.
- Interface propriétaire observée :56ECTS ; aucune sync réelle ni note/crédit modifié.
- ENT130 S6/A/5 et total61 NON VÉRIFIÉS après livraison puisqu'elle n'a pas eu lieu.
## Pièges & Invariants
- Aucun accès Parcours privé/archive originale ; aucun secret publié.
- Zéro migration/modeworker/admission/transaction préparée modifiée en production.
- Voie scellée uniquement ; garde pending crash/reboot, neutre hors transaction pour M2.
- Ne pas contourner qualification échouée ni réinitialiser ses budgets.
- W17 :3/3 épuisés, run43080391564 ; non rejoué, ne certifie pas la production.

## Prochain Jalon
- Blocage : budget lifecycle épuisé, aucune preuve M1→hotfix→M1 réelle ; nouveau budget
  explicitement autorisé nécessaire avant qualification corrigée et reviewerlivraisonPASS.
- Ensuite déployer via voie auditée, vérifier PID/runtime/santé puis syncnormale ENT130/61.
- W18 ensuite : appels historiques/mappings/autorités privilégiées/HA non certifiés.
