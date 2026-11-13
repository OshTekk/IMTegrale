# État projet — 13 novembre 2026

## État actuel & Commits certifiés
- Branche `codex/w1-general-worker` ; base `9fd84a8`, correctif cache `9b91e34`.
- Jalon courant : recentrage ENT130 sur les champs COMPETENCES réels.
- Lecture CUA de la réponse resultat_ue : ENT130, intitulé entreprise S6,
  semestre « Semestre 2 », grade null, grade_calcule A, crédits 5.00 / 5.00.
- Le parseur initial lit correctement cette ligne : S6, A, 5 ECTS.
- UI live avant/après sync : métadonnées 16 octobre, ENT130 sans semestre,
  grade calculé PASS, ECTS absents ; total 56 au lieu des 61 COMPETENCES.
- Défaut reproduit : le gateway initial ignore COMPETENCES avec un cache de
  28 jours ; le correctif force sa relecture pour owner/admin, quotas maintenus.
- Retrait du support spéculatif des UE sans semestre ajouté au premier correctif.
- Qualification locale : 115 tests PASS (sync_control, leaderboard, imt_parser,
  pass_access, property_contracts, integrations) et Ruff OK.
- Test HTTP : grade_calcule A prioritaire malgré grade null pour ENT130.
- Test API → job → dashboard : cache 28 jours, 18 UE, ENT130 S6/A/5ECTS,
  total 56 → 61, S6 38ECTS, aucune UE sans crédits officiels après import.
- Qualification SQLite jetable, réseau externe bloqué ; aucun service temporaire.
- Aucun déploiement du correctif : les résultats live restent incorrects.
- Travaux antérieurs : W5 `57432f0`, W3 `464e9fc` ; cycle Linux réel non certifié.

## Pièges & Invariants
- COMPETENCES fait foi : Semestre 2 → S6 ; ne pas déduire ENT130 → S7.
- grade peut être null : utiliser grade_calcule pour le résultat officiel.
- Une sync explicite doit relire COMPETENCES même si PASS n'a pas changé.
- La sync automatique conserve son TTL ; quotas et cooldowns restent applicables.
- Le test conserve la ligne académique ENT130 sans identité ni identifiants
  étudiant ; titres et grades des autres UE sont synthétiques.
- La réponse actuelle ENT130 a un semestre : ne pas confondre défaut de cache
  et défaut de parsing, ni prétendre qu'un commit local est déjà déployé.
- Sync garde ses credentials isolés ; général et anciens consommateurs exclusifs.
- TAF exige Alembic0030 ; migration/rollback réels restent à établir.
- Aucun push direct main/force-push ; ne jamais publier de secrets/contenu privé.

## Prochain Jalon
1. Passer le correctif audité dans la procédure de release habituelle, puis vérifier
   live ENT130 S6/A/5ECTS et total61 après sync ; backend live non modifié ici.
2. Reprendre W5/W4 : qualification Linux jetable avant toute bascule du worker.
