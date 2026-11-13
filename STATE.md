# État projet — 13 novembre 2026

## État actuel & Commits certifiés
- Correctif initial : a3af29c0f855ffdb127f4c8acb4e4922ad66ccd7,
  branche codex/w1-general-worker ; non déployé.
- Production observée : source 1805eceb5763e8e59d621924a0a8ab252a337ccc,
  Python 3.11.2, Alembic 0029 ; live/ready HTTP200 version 4.8.0.
- Cinq services historiques actifs ; quatre heartbeats frais.
- Alerte conservée : quatre calendar dead letters ; aucun job running observé.
- Candidat ciblé : a2059639f221e75ba3a2d5923ed7d1f6cd0947bc, base production.
- Branche dédiée codex/competences-production-hotfix ; audit final local PASS.
- Seul changement runtime : relecture COMPETENCES owner/admin ; TTL automatique
  et quotas inchangés ; aucune dépendance, migration ou bascule worker.
- Test ENT130 échoue sur base puis passe : S6/A/5ECTS, total56→61.
- 112 tests ciblés et 1185 tests complets PASS (51 warnings SQLite), Ruff OK.
- Audit indépendant : source locale PASS ; livraison REJECT faute de preuves.
- Wheel local préparé ; ce n'est pas le bundle CI déployable exigé.
- Aucune mutation production, sauvegarde nouvelle, sync réelle ou rollback exécuté.

## Pièges & Invariants
- Ne pas livrer toute la branche W1 : TAF/0030 et autres travaux hors périmètre.
- Parseur M1 compatible : grade null utilise grade_calcule ; Semestre2→S6.
- Seul bundle admis : release-artifact puis release-artifact-roundtrip du SHA exact.
- Déployeur installé scellé sur un ancien candidat M2, pas sur ce hotfix M1.
- Adaptateur concurrent désormais présent mais fixe M1→M2 ; ne pas l'écraser
  ni prétendre que l'ancien constat « adaptateur absent » reste actuel.
- Ne pas contourner le scellé par des changements manuels de liens/runtime.
- ENT130/61 ECTS seulement prouvés synthétiquement, effet réel non vérifié.
- Aucun accès Parcours privé/archive originale ; aucun push ni service synthétique.
- W17 : 27463903bdcadaa1b3b45ab7b0ce3d6f929ae0f8, run43080391564,
  budget3/3 consommé ; non rejoué, Actions non modifié.

## Prochain Jalon
1. Obtenir une voie existante vérifiée pour le SHA du hotfix M1 et son rollback,
   puis son bundle CI exact ; sauvegardes vérifiées avant activation.
2. Déployer sans migration ni mode worker ; sync normale puis ENT130/total61 réels.
3. Ensuite W18 : anciens appelants/parser, mappings déployés et autorités/HA
   restent à prouver ; W17 ne certifie pas la production.
