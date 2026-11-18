# Rejeu académique synthétique

`botnote academic-replay` lit un export HTML PASS et une enveloppe JSON HUB
depuis des fichiers locaux UTF-8. Le compte cible doit être actif et avoir une
adresse `@example.test`. Utiliser un PostgreSQL migré en 0031, une base dont le
nom se termine par `_test`, `BOTNOTE_ENVIRONMENT=test` et une URL psycopg avec
`?host=/chemin/vers/le/socket`. Le répertoire de socket doit être privé et le
serveur doit avoir `listen_addresses=''`.

```sh
botnote academic-replay --account "$SYNTHETIC_ACCOUNT_ID" \
  --pass-html backend/postgres_tests/fixtures/academic_replay/pass.html \
  --hub-json backend/postgres_tests/fixtures/academic_replay/hub.json \
  --captured-at '2026-01-01T12:00:00Z' --parser-version 1
```

Le rapport JSON est écrit sur la sortie standard. `result` identifie la capture
par version de parseur, horodatage UTC et SHA-256. `diff` détaille les révisions
prévues, l'état COMPÉTENCES et le score avant et après. En mode par défaut, la
transaction est annulée, y compris les modifications des notes et du journal.
`--apply` valide cette transaction dans la base synthétique. Les deux modes
fonctionnent sans accès aux portails et sans créer de notification.

L'enveloppe HUB regroupe des réponses académiques sous `ues`, `blocs` et
`acquis`. Chaque section présente contient `data`. Les UE passent par le parseur
COMPÉTENCES en usage. Les blocs et acquis ont un code, un nom et un état de
validation. Chaque acquis référence par son code un bloc de la capture ou du
journal du compte. Les sections omises conservent les entités déjà observées.

Passer `--partial-pass` pour une capture PASS incomplète. Les notes absentes
restent actives et le dernier score complet conserve son horodatage. Un crédit
contesté bloque la publication jusqu'à une nouvelle couverture vérifiée.
Traiter les captures dans l'ordre chronologique. Rejouer une capture déjà
appliquée restitue le même `result` avec un diff de révisions vide. Incrémenter
la version lors d'un changement du contrat de parsing ou de canonicalisation.
