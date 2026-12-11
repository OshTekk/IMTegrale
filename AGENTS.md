# AGENTS.md — IMTégrale (Codex + Antigravity)

## 1. Architecture projet
- **Stack** : API FastAPI + SQLAlchemy/Alembic (PostgreSQL, socket UNIX) + frontend SPA Vite/React/TypeScript (`frontend/dist` servi par l'API).
- **Isolation** : service web derrière socket systemd mTLS (`PrivateNetwork=true`), worker de synchronisation isolé avec chiffrement HPKE pour les sessions/requêtes d'authentification, workers durables (`scheduler`, `calendar`, `outbox`).
- **Module Parcours** : optionnel et désactivé par défaut (`BOTNOTE_LEARNING_CONTENT_ROOT=` vide) — ne jamais l'activer sans demande explicite.
- **Topologie d'hébergement locale** : pour l'infra personnelle non versionnée (hôte, IP, reverse-proxy, timers), lire `AGENTS.local.md` s'il est présent.

## 2. Règle n°1 — Vérité terrain d'abord
- Toujours inspecter l'état réel (`git status`, code actuel, migrations, et l'environnement cible en lecture seule si infra concernée) avant toute proposition ou modification. Ne jamais supposer d'après un ancien document.

## 3. Interdictions strictes (KISS / YAGNI)
- **Zéro sur-ingénierie** : ne pas créer de `STATE.md`, de scripts de qualification jetables, de VM synthétiques ni d'archives temporaires dans le dépôt.
- **Zéro fuite de données** : aucun secret, identifiant, IP privée, domaine personnel, chemin local ou donnée étudiante dans Git, stdout ou logs.
- **Zéro alerte technique vers les utilisateurs** : les notifications applicatives (`notification_outbox`) ne servent jamais à l'alerting d'exploitation.
- Jamais de `force-push` sur `main`.

## 4. Règle de livraison
- **Cycle unique** : `1 lot = 1 branche = tests métier verts = 1 tag / GitHub Release`.
- **Validation locale obligatoire** :
  - Backend : `pytest backend/tests` + `python scripts/check_secrets.py` + `python scripts/check_content_boundary.py`
  - Frontend : `cd frontend && pnpm test && pnpm build`
- Toute migration Alembic doit rester additive et réversible avec sauvegarde logique préalable.

## 5. Format de réponse mobile obligatoire
Pour toute proposition ou validation, répondre en 3 blocs courts :
- **Constat** (2 lignes max, factuelles)
- **Action recommandée** (1 ligne max, directe)
- **Validation** : question fermée `(Oui / Non)`
