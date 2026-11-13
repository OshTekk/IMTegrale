# État projet — 13 novembre 2026

## État actuel & Commits certifiés
- Branche de travail : `codex/w1-general-worker`, base `9fd84a8` (16 octobre).
- Jalon ENT130 : correctif local du rafraîchissement COMPETENCES ; commit associé à ce STATE.
- Sync explicite owner/admin : relit grades et ECTS malgré le cache de 30 jours.
- Import : conserve les UE officielles complètes sans semestre ; rejette les résultats
  incomplets et continue à ignorer les lignes vides et statuts hors périmètre.
- Preuves locales : 79 tests réussis sur test_sync_control, test_leaderboard,
  test_imt_parser, test_pass_access, test_property_contracts ; Ruff et diff --check OK.
- Reproduction initiale : 5 échecs ciblés avant correction ; audit reviewer final PASS.
- Qualification synthétique : API /sync → job → dashboard, grade officiel B
  prioritaire sur PASS A, ECTS acquis/alloués récupérés, statut succeeded.
- SQLite jetable et réseau externe interdit ; aucun runner/service temporaire activé.
- Aucun déploiement ni contrôle du payload COMPETENCES réel du compte utilisateur.
- Travaux antérieurs : W5 local `57432f0` (24 octobre), W3 `464e9fc` ;
  templates systemd/tmpfiles et isolation préparés, cycle Linux réel non certifié.
- GitHub et état distant non revérifiés ; checkout local ≠ état déployé.

## Pièges & Invariants
- Le cache COMPETENCES ne doit pas empêcher une synchronisation explicite ;
  la sync automatique garde son TTL et les quotas/cooldowns restent applicables.
- Ne pas inventer semestre, grade ou ECTS depuis le code/les notes PASS.
- Les valeurs des fixtures ENT130 sont synthétiques, pas les données du compte réel.
- Une ligne officielle partielle doit échouer explicitement, pas disparaître.
- Sync conserve identité et credentials isolés du worker général ; général et
  anciens consommateurs doivent être mutuellement exclusifs.
- TAF exige Alembic 0030 ; migration/rollback réels restent à établir.
- Un rollback applicatif ne restaure pas la base ; aucun push direct main/force-push.
- Ne jamais publier de contenu privé ; restaurer tout service de test désactivé.

## Prochain Jalon
1. Déployer le correctif par la procédure habituelle puis vérifier ENT130 après sync
   sur le compte réel ; examiner le payload source si une donnée reste absente.
2. Reprendre W5/W4 : qualifier templates Linux jetables, credentials, isolation,
   arrêt/reprise, limites/OOM, runtime/schéma/santé/rollback avant toute bascule.
