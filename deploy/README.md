# Release IMTégrale

La production utilise deux liens atomiques :

- `/opt/botnote/current` vers le code et le frontend d'une release ;
- `/opt/botnote/runtime` vers son environnement Python immuable.

## Préparation

### W1 — worker général, source locale uniquement

`botnote worker general` exécute calendar, outbox et scheduler dans trois
threads du même processus. Chaque thread appelle la boucle existante, qui ouvre
ses propres sessions ; aucun Session SQLAlchemy ni claim n'est partagé. Calendar
et outbox traitent un élément par itération et attendent deux secondes à vide.
Le scheduler conserve sa cadence configurée (60 secondes par défaut), ses lots
existants et la maintenance horaire. Un cycle scheduler bloqué ne sérialise pas
les deux consommateurs. Les transactions, leases, backoffs et dead letters
restent ceux des services de domaine existants.

Les exceptions ordinaires gardent leur traitement actuel. Une sortie fatale
d'un thread arrête les autres et fait échouer le processus ; systemd devra alors
redémarrer l'ensemble. SIGTERM/SIGINT interdit les nouvelles itérations et laisse
au travail engagé un budget commun de 15 secondes. Au-delà, le processus échoue
et ses threads daemon ne prolongent pas sa durée de vie : les claims inachevés
restent à récupérer par expiration du lease, sans acknowledgement artificiel.
Comme auparavant, cela ne donne pas de livraison Telegram « exactly once ».
Les heartbeats restent séparés par composant, avec le PID commun et un identifiant
d'instance frais ; les critères de readiness ne changent pas.

Le rôle `general` exige PostgreSQL, la clé utilisée par calendar/outbox et le token pepper
utilisé par scheduler, ainsi qu'au moins trois connexions PostgreSQL possibles.
Il accepte le credential canary du scheduler, sans accès au login propriétaire
ni aux credentials HPKE du sync isolé. Les trois rôles actuels utilisent déjà
`botnote:botnote` et le même profil d'environnement ; leurs limites mémoire
indépendantes et leurs redémarrages séparés ne subsistent pas dans le mode commun.

**Aucune unité n'est changée ou activée par W1.** Après qualification Linux, un
mode exclusif pourrait remplacer `botnote-job-worker@calendar.service`,
`botnote-job-worker@outbox.service` et `botnote-scheduler.service` par une seule
unité généraliste, en gardant web et sync isolé : cinq processus vers trois.
Ne jamais démarrer les deux modes ensemble. La future unité devra recevoir le
credential canary du scheduler et un timeout d'arrêt supérieur aux 15 secondes
internes ; ses limites mémoire/CPU, credentials, KillMode/cgroup, comportement
OOM, arrêt forcé et contrats de déploiement doivent être qualifiés sous Linux.
La concurrence Python ne constitue pas une garantie de latence temps réel.

### Préparation existante

1. Exécuter les tests backend, les tests frontend, le typecheck, le build, le scan de secrets, les audits de dépendances et l'audit de l'artefact. La CI construit le wheel et le frontend depuis les locks, génère un SBOM CycloneDX, contrôle leurs frontières, produit un manifeste SHA-256 puis exécute le smoke-test sur le wheel installé.
2. Copier `deploy/network.env.example` vers `/etc/default/botnote-network` sur le PVE, remplacer toutes les valeurs d'exemple, puis installer ce fichier en `root:root 0600`. Les configurations Nginx, dnsmasq, Proxmox et nftables du dépôt décrivent le même réseau d'exemple : les rendre avec ces valeurs avant installation et contrôler le diff produit.
3. Créer un dump PostgreSQL chiffré et un `vzdump` du conteneur, puis tester l'archive Zstandard. Pour un lancement manuel depuis une session administrative durcie, exécuter `umask 022; vzdump ...` dans un sous-shell : le `umask 027` interactif empêcherait sinon l'utilisateur mappé du conteneur non privilégié de traverser le répertoire temporaire.
4. Construire un wheel avec `pip wheel --no-deps` dans l'environnement de build isolé et fixé par `pyproject.toml`, depuis un arbre sans ancien dossier `build/`, puis exécuter `scripts/audit_release.py` sur le wheel, le frontend et le SBOM. `setuptools` peut sinon conserver dans le wheel un module supprimé mais encore présent dans `build/lib`.
5. Créer l'archive avec `COPYFILE_DISABLE=1` et `tar --no-xattrs`; exclure `build`, `dist`, `*.egg-info`, `__pycache__`, `*.pyc`, les tests, `node_modules` et les caches.
6. Vérifier les SHA-256 après chaque transfert.

### Artefact GitHub vérifié

Le seul bundle déployable est l'artefact `imtegrale-<sha>` produit par le job
`release-artifact`, puis retéléchargé et accepté par
`release-artifact-roundtrip`. L'upload inclut explicitement les fichiers cachés,
mais le vérificateur n'en autorise qu'un :
`frontend/.vite/manifest.json`. Tout autre fichier caché, lien, hardlink, fichier
spécial, permission dangereuse, fichier supplémentaire ou digest incohérent fait
échouer la CI.

Le manifest Vite n'est actuellement pas chargé par FastAPI en production. Il est
néanmoins généré volontairement par Vite, utilisé pendant le contrôle des budgets
et conservé comme inventaire vérifiable du graphe frontend audité. Sa suppression
éventuelle relève d'un changement d'architecture séparé.

Pour préparer une release, télécharger le bundle exact du workflow vert dans un
répertoire de staging vide, puis exécuter avant toute installation :

```bash
gh run download <run-id> \
  --name "imtegrale-<sha>" \
  --dir /var/tmp/imtegrale-<sha>
python scripts/verify_release_artifact.py /var/tmp/imtegrale-<sha>
```

Le vérificateur relit `release-manifest.json`, contrôle le wheel unique, le SBOM,
chaque fichier frontend, le manifest Vite, les SHA-256, les tailles, les secrets
et la frontière pédagogique. Il refuse aussi tout fichier non inventorié. Le
smoke-test doit ensuite utiliser directement le wheel et le dossier `frontend`
de ce même répertoire.

Il est interdit de reconstruire le frontend ou le wheel après téléchargement,
de restaurer manuellement `.vite/manifest.json`, ou de remplacer un fichier par
une copie locale portant seulement le même SHA Git. Un manifest absent implique
un échec fermé avant la bascule. Conserver la release active comme cible de
rollback jusqu'à la fin des vérifications.

### Qualification académique locale

Depuis un checkout du candidat avec les dépendances de développement installées
et les binaires PostgreSQL 15 dans le `PATH`, lancer `python scripts/qualify_academic_release.py`.
Le contrôle rejoue les Golden Fixtures PASS, les contrats du connecteur HUB/CAS,
la reprise de session et l'import COMPÉTENCES partiel. Il utilise ensuite le
cluster jetable sur socket Unix pour vérifier le rang en GPA et en moyenne avec
le consentement existant. Une suite en échec, sans preuve ou avec un test ignoré
rend la commande non nulle. Ce contrôle ciblé complète la suite de qualification
de la release.

### U4 — préparation seule, sans activation

Réutiliser la construction et l'audit existants (`pip wheel --no-deps`, build
frontend depuis le lock, `generate_sbom.py`, `audit_release.py`), puis vérifier
le bundle exact. Aucun nouveau constructeur, ordonnanceur ou service n'est ajouté.
La CLI d'audit produit toujours V3 ; ne pas inventer un runtime V4 pour franchir
une étape. Les contrôles et budgets du build restent des prérequis distincts ;
le rapport ci-dessous ne les exécute pas et ne recherche aucune nouvelle version.
U5 aligne les deux étapes pnpm du workflow sur la déclaration du projet ; Node 22
reste la ligne CI existante, sans activation ni exécution distante du workflow.

Pour un candidat déjà disponible localement, une commande en lecture seule donne
un résultat JSON borné, sans installation ni accès à une base :

```bash
python scripts/verify_release_artifact.py <bundle-local> --qualification-report
```

Avec un V4 disposant déjà de preuves, ajouter `--runtime-root <preuves-runtime>`
et `--schema-revision <revision-observee>`. Cette dernière est une observation
fournie par l'appelant, pas une interrogation PostgreSQL effectuée par la commande.
Une révision installée inconnue ne doit jamais être remplacée par la tête locale.

| Classification | Signification |
| --- | --- |
| `INTEGRITY_INVALID` | Échec du vérificateur d'artefact existant, y compris métadonnées malformées |
| `INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN` | Intégrité acceptée, mais V3, runtime absent ou schéma inconnu |
| `COMPATIBILITY_REJECTED` | Intégrité acceptée, mais échec runtime/schéma, y compris migration requise |
| `OFFLINE_COMPATIBILITY_VERIFIED` | Contrôles V4 hors ligne acceptés uniquement |

`reason` indique le premier refus rencontré. Le code de sortie vaut 1 sauf pour
`OFFLINE_COMPATIBILITY_VERIFIED` (0). **Même un code 0 n'autorise pas une activation.**
Tous les rapports portent explicitement `automatic_activation_authorized=false`,
`linux_lifecycle_certified=false` et `artifact_provenance_verified=false`.
Un digest n'authentifie pas l'éditeur. Les fixtures V4 synthétiques prouvent le
comportement du vérificateur, pas un runtime Linux. Une migration requise ne donne
aucune permission d'exécuter Alembic. Le contrôle de rollback existant reste
`--check-compatibility --previous-release ...` ; son succès hors ligne ne prouve
pas une restauration opérationnelle. L2 reste **NOT CERTIFIED**.

Politique pour une automatisation ultérieure, sans changement de dépendances ici :

| Classe | Préparation automatisable avec les outils établis | Application automatique |
| --- | --- | --- |
| Application/frontend | Construire, auditer et vérifier un commit sélectionné et ses locks ; conserver les preuves et le rapport | Bloquée actuellement ; exige provenance, runtime réel, schéma observé, santé et récupération Linux qualifiés |
| Python/npm | Un outil de propositions de dépendances met à jour les locks dans une branche et lance les contrôles existants | Uniquement après qualification du nouveau tuple ; jamais de mise à jour en place du runtime actif |
| Debian/Tailscale | Mécanismes natifs de paquets : découverte, téléchargement et contrôle des sources signées, versions exactes et simulation | Bloquée sans qualification Linux ; Tailscale, connectivité et redémarrages exigent une voie de récupération indépendante |
| PostgreSQL/Alembic | Paquets moteur vérifiés, revue des migrations et tests sur données synthétiques/restauration isolée | Migrations non autorisées automatiquement ; changement majeur moteur/destructif soumis à approbation et restauration éprouvée |

Un timer systemd pourra plus tard invoquer ces commandes bornées sur Linux ; il
ne constitue pas une autorisation. Ne pas créer quatre agents de mise à jour.
Un retour applicatif compatible ne restaure ni base ni effets externes ; les
migrations destructives, mises à niveau OS/moteur et changements Tailscale ne
disposent d'aucune promesse de retour arrière automatique.

Validation U4 sur Python 3.12.15/macOS : 95 tests ciblés et 1269 tests applicatifs
acceptés, avec 51 avertissements SQLite déjà présents. Ruff, lint sécurité,
compilation Python, cohérence des dépendances et contrôles de diff acceptés.
Les tests réutilisent les fixtures synthétiques existantes et vérifient la lecture
seule ainsi que les trois autorisations/preuves toujours à `false` ; aucun runtime
Linux réel, éditeur de confiance ou déploiement n'est qualifié.

### U5 — build local reproductible et propositions existantes

`frontend/package.json` reste l'autorité pnpm (`12.3.4`) et autorise Node
`^22.18.0 || ^24.18.1`. Les deux pins CI `11.9.0` sont corrigés sans modifier
Node. Le dry run local utilise Node **24.18.1** et pnpm **12.3.4**.

Le premier install gelé a démontré une incohérence supplémentaire : pnpm 12
exige son entrée `packageManagerDependencies`, absente du lock historique.
Une exécution de `pnpm install --lockfile-only --ignore-scripts` ajoute uniquement
le document d'environnement pnpm 12.3.4 et ses intégrités. Le document applicatif
du lock est inchangé, sans mise à jour de dépendances. L'installation suivante
avec `--frozen-lockfile` passe. Le lecteur SBOM existant parcourt désormais tous
les blocs `packages` afin de conserver pnpm **et** les dépendances frontend.
Voir la [structure standard du lock pnpm](https://pnpm.io/lockfile).

`.github/dependabot.yml` propose déjà des groupes pip, npm et GitHub Actions
hebdomadaires (limite de cinq PR par écosystème). Configuration inchangée ; son
état d'exécution distant n'a pas été inspecté ou activé.

Dry run : installation gelée → contrôles frontend/build → wheel avec les outils
fixés dans `pyproject.toml` → SBOM/audit existants → vérification/smoke du bundle
exact → `--qualification-report`. Sorties locales ignorées : `tmp/u5/artifacts`
et `tmp/u5/qualification.json`. Le résultat V3 reste
`INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN`, raison `COMPATIBILITY_REQUIRED`,
code 1 attendu ; les trois preuves/autorisations du rapport restent `false`.
Le smoke et le contrôle OpenAPI passent avec `deploy/requirements.lock` installé
dans un environnement Python 3.12.15/macOS isolé. Aucun changement de l'API n'est
fait pour accommoder les différences de génération des dépendances dev plus récentes.

Deux builds frontend donnent les mêmes 116 fichiers ; deux wheels sont identiques
avec `SOURCE_DATE_EPOCH` fixé au timestamp du commit source. Cela démontre la
répétabilité locale, pas la reproductibilité entre OS ni une provenance de confiance.
Validation : 202 tests frontend, 98 tests ciblés de release/audit et 1270 tests
applicatifs passent (51 avertissements SQLite existants). API générée, lint/format,
typecheck, budgets, politique d'audit, Ruff/sécurité, syntaxe, cohérence Python,
scan de secrets des fichiers U5 et diff vérifiés. Aucun nouveau lanceur, service,
format de manifeste, runtime Linux ou mécanisme d'activation n'est ajouté.

La révision `0017` supprime physiquement les anciennes colonnes de mot de passe IMT. Si l'opérateur choisit l'exception facultative pour son unique compte propriétaire, il doit créer **avant** la migration `/etc/botnote/owner-imt-password`, sans passer le secret dans l'historique du shell, puis l'installer en `botnote:botnote 0400`. Conserver uniquement `BOTNOTE_OWNER_IMT_PASSWORD_FILE` dans le profil privé du sync worker et fournir le login par le credential systemd root-only `owner-imt-username`. Aucun autre service et aucun autre compte ne doivent recevoir cet identifiant ou ce secret local.

## Installation LXC

1. Extraire dans `/opt/botnote/releases/<release>` avec `--no-same-owner`.
2. Installer `age`, déposer uniquement la clé publique de sauvegarde dans `/etc/botnote/backup-age-recipient` en `root:botnote 0640`, et conserver la clé privée de restauration hors du PVE et du LXC. Installer `deploy/backup.sh` en `/usr/local/libexec/botnote-backup`, propriétaire `root:root` et mode `0755` ; l'unité ne dépend ainsi jamais du contenu d'une release applicative. Un dump n'est valide qu'après restauration testée depuis son fichier `.dump.age` sur une base isolée.
3. Créer un environnement neuf avec `python3 -m venv /opt/botnote/venvs/<release>` ; ne jamais recopier un ancien venv, car ses scripts contiennent des chemins absolus. Installer `deploy/requirements.lock`, puis le wheel IMTégrale avec `python -m pip install --no-deps`. Vérifier que les shebangs de `bin/botnote` et `bin/alembic` pointent vers le nouveau chemin, puis appliquer `chown -R root:botnote-runtime` et `chmod -R g+rX,o-rwx` à la release et au venv. Les utilisateurs `botnote` et `botnote-sync` appartiennent au groupe de lecture borné `botnote-runtime`. Ne pas compter sur l'`umask` seul : une archive tar conserve ses propres modes.
4. Installer une copie adaptée de `botnote-runtime.env` en `root:botnote 0640`; `BOTNOTE_BIND_HOST` doit être l'adresse privée du conteneur et `BOTNOTE_TRUSTED_PROXY_IPS` ne doit contenir que le frontal. Les secrets et surcharges privées du web, scheduler, calendar et outbox restent dans `botnote.env`. Le worker sync charge à la place `botnote-sync.env`, installé `root:root 0600`, et ne reçoit ni secrets Telegram, ni mTLS, ni configuration Parcours. En production, les clés de chiffrement doivent être des valeurs base64 URL-safe de 32 octets, les peppers doivent contenir au moins 32 octets et toutes ces valeurs doivent être distinctes. `BOTNOTE_PASS_SESSION_MAX_DAYS` ne doit jamais dépasser 30. Pour Parcours, conserver `BOTNOTE_LEARNING_CONTENT_ROOT=/opt/botnote-learning` et `BOTNOTE_LEARNING_STUDENT_STATUS_MAX_AGE_DAYS=30`, ou réduire cette dernière durée après analyse d'impact. Cette fraîcheur est indépendante de la session : seule une authentification IMT réussie la renouvelle, jamais une passkey, un token ou une consultation. Le mode `cohort` conserve le comportement FIP 2028 existant. Une release personnelle doit sélectionner explicitement `BOTNOTE_LEARNING_ACCESS_MODE=personal` dans le fichier privé et renseigner une audience distincte préfixée `personal:`, l'allowlist de logins IMT et l'allowlist réseau exactes décrites plus bas ; une liste absente ou vide, ou l'audience générale `fip:2028`, fait échouer la configuration.
   Les identifiants d'exécution ne sont jamais des variables d'environnement en
   production. Installer leurs sources sous `/etc/credstore`, répertoire
   `root:root 0700`, fichiers réguliers `root:root 0400`, sans lien ni hardlink :
   `autonomous-sync-canary-account-ids` pour web/scheduler/sync,
   `learning-allowed-imt-usernames` pour le web personnel et
   `owner-imt-username` pour le sync worker utilisant l'exception propriétaire.
   Les deux listes utilisent JSON ; le login propriétaire est une ligne unique.
   Calendar, outbox et `operations-check` ne reçoivent aucun de ces credentials.
   Web et sync conservent leurs chargeurs HPKE inchangés : leurs unités montent
   une vue systemd en lecture seule contenant seulement les noms HPKE déjà
   autorisés, tandis que le chargeur d'identifiants lit le répertoire credential
   complet de l'unité via un chemin non identifiant. Aucun contenu n'est copié,
   transformé ou placé dans l'environnement du processus.
   Pour G7A, vérifier aussi que
   `BOTNOTE_AUTONOMOUS_SYNC_ROLLOUT=off`,
   `BOTNOTE_AUTONOMOUS_SYNC_ENABLED=false`,
   `BOTNOTE_AUTONOMOUS_SYNC_ENROLLMENT_ENABLED=false` et que le credential
   canary est absent. Toute ancienne variable brute, même vide, ou combinaison
   production incohérente doit faire échouer la validation. Les clés G3 sont
   provisionnées hors Git et injectées uniquement par `LoadCredential`; elles
   ne doivent jamais être ajoutées à un environnement. Depuis G4, le web reçoit
   exactement `pass-service-session-public`; G5 ne lui ajoute pas la clé
   publique credential. Le worker reçoit les quatre credentials et G6 lui donne
   l'accès minimal au cycle de vie de `imt_sync_credentials`, mais le rollout
   et le runtime fermés empêchent toute lecture d'enveloppe en production. Le fichier
   `botnote-sync.env` final ne
   contient ni
   `BOTNOTE_CREDENTIAL_KEY`, ni `BOTNOTE_CREDENTIAL_PREVIOUS_KEYS`; leur
   présence fait échouer le profil sync normal. La procédure de migration et de
   contraction est décrite
   dans
   [`pass-session-hpke-migration.md`](../docs/security/pass-session-hpke-migration.md).
5. Définir `BOTNOTE_ADMIN_ALLOWED_IDENTITIES` dans `/etc/botnote/botnote.env`. Une liste vide garde toutes les routes admin invisibles. Installer séparément `/etc/botnote/botnote-operations.env` en `root:botnote 0640` depuis l'exemple non identifiant ; l'unité `operations-check` ne charge ni `botnote.env`, ni secret, ni credential d'identifiant.
6. Valider les unités avec `systemd-analyze verify`, nftables avec `nft -c -f`, puis exécuter `alembic upgrade head` sous l'utilisateur `botnote`.
7. Suivre la procédure [d'isolation du worker sync](../docs/security/sync-worker-isolation.md) pour créer l'identité Unix, les groupes, les locks, le rôle PostgreSQL, les règles `pg_hba` bornées à la base `botnote`, les deux paires HPKE et le fichier sync privé. Vérifier `pg_hba_file_rules` avant le reload PostgreSQL. Installer `botnote-web.service`, `botnote-scheduler.service`, `botnote-sync-worker.service`, `botnote-job-worker@.service`, `botnote-operations-check.service`, `botnote-operations-check.timer` et le CLI, puis exécuter `systemctl daemon-reload`. Arrêter, désactiver et empêcher le redémarrage de `botnote-job-worker@sync.service`; le template et le CLI refusent désormais cette instance. Calendar et outbox conservent le template générique.
8. Pour G4A, arrêter le scheduler et le worker sync, appliquer `0026`, basculer
   le web avec sa clé publique, puis exécuter la migration HPKE d'abord en
   dry-run et ensuite réellement. Ne redémarrer le worker qu'après
   `remaining_legacy=0`, `failed=0` et un contrôle opérationnel sans mixed ni
   métadonnée invalide. Redémarrer ensuite calendar, outbox et le scheduler dans
   une fenêtre sans travail sync dû. Attendre leur premier heartbeat avant de
   tester `/health/ready`; aucun de ces contrôles ne doit appeler PASS.
   Après la migration `0025`, contrôler uniquement des agrégats : le nombre de
   lignes `manual` doit correspondre aux comptes dont
   `auto_sync_enabled=false`, `session_only` à ceux dont le booléen vaut `true`,
   et les compteurs `autonomous` et `imt_sync_credentials` doivent être nuls.
   Ces lectures ne doivent ni modifier le consentement ni réserver un job.
   Pour la contraction G4B, conserver une copie root-only exacte du fichier
   sync G4A pour le rollback, retirer les deux variables symétriques du fichier
   actif, puis vérifier le heartbeat `isolated-sync-v3`, l'inventaire legacy à
   zéro et `operations-check` avant de redémarrer le scheduler.
   Pour G5A, vérifier d'abord que `imt_sync_credentials` est vide, arrêter le
   scheduler dans une fenêtre sans job ni lease, puis appliquer `0027`. La
   migration resserre uniquement les contraintes et ne charge aucune clé. Après
   bascule, contrôler `active=invalid=revoked=autonomous=0`, les sessions HPKE
   inchangées et `operations-check` vert. G5A devient alors le rollback
   applicatif de G5B, sans downgrade de la base.
   Pour G5B, ne modifier ni `LoadCredential` du web, ni les deux flags fermés.
   Déployer uniquement l'artefact round-trip, vérifier que l'enrôlement est
   refusé avec `AUTONOMOUS_SYNC_ENROLLMENT_UNAVAILABLE`, puis contrôler à
   nouveau `active=invalid=revoked=autonomous=0`. Les routes de révocation et
   de purge restent disponibles afin de détruire un ancien secret, mais aucun
   smoke-test de production ne doit les appeler sur un compte réel.
   Pour G6A, vérifier que les compteurs credential et autonomous restent nuls,
   arrêter le scheduler sans supprimer de job, appliquer `0028`, puis
   reprovisionner `botnote-sync` avec `SELECT` sur
   `imt_sync_credentials` et `UPDATE` limité aux colonnes de cycle de vie.
   Le script de provisionnement accorde aussi les séquences strictement
   nécessaires aux écritures autorisées dans `auth_attempts`, `events` et
   `pass_denials`; leur absence doit faire échouer la validation du rôle.
   `INSERT`, `DELETE`, les colonnes de consentement et le DDL doivent rester
   refusés. Déployer ensuite l'artefact round-trip avec les deux flags fermés,
   redémarrer le worker et vérifier le heartbeat `isolated-sync-v3`. Cette
   étape ne doit réserver aucune opération PASS.
   Pour G6B, préparer une génération v2 pour chaque purpose, arrêter scheduler
   et worker sync après expiration des leases, puis appliquer la procédure
   [`hpke-operational-rotation.md`](../docs/security/hpke-operational-rotation.md).
   Le dry-run doit afficher `failed=invalid_metadata=mixed_active=0` et
   `remaining_source=source_found`. Après l'écriture puis `--verify-only`,
   exiger en plus `remaining_source=0` avant la bascule.
   Installer ensuite les unités dont les quatre mappings worker et l'unique
   mapping web pointent vers v2. Les deux flags restent `false`, le web ne
   reçoit aucune clé privée ni clé publique credential, et aucun smoke-test ne
   contacte PASS.
   Pour G7A, conserver exactement cette frontière et ajouter seulement le
   mécanisme produit : rollout `off`, runtime et enrôlement `false`, allowlist
   vide. Ne modifier aucune clé ni aucun `LoadCredential`. Vérifier la
   readiness, `operations-check`, les vues propriétaire et viewer, puis
   contrôler par agrégats `active=invalid=revoked=autonomous=0`. L'endpoint
   d'enrôlement et `PATCH autonomous` doivent échouer avant tout appel réseau.
   Le rollback direct est G6B, base `0028` et keysets v2 inchangés.
   G7B et G7C suivent la procédure séparée
   [`autonomous-sync-rollout.md`](../docs/security/autonomous-sync-rollout.md) ;
   ils ne doivent jamais être combinés à un déploiement G7A.
9. Créer le répertoire dédié avec `install -d -o botnote -g botnote -m 0700 /var/lib/botnote-admin`, puis amorcer le premier compte avec `botnote admin-bootstrap --username <nom> --output /var/lib/botnote-admin/initial-credentials.txt`. Le fichier doit rester `0600`, être supprimé après lecture et le mot de passe doit être changé à la première connexion. La première session permet ensuite d'enrôler une passkey pendant dix minutes. Après cet enrôlement, toute nouvelle session admin exige cette passkey et les mutations sensibles exigent un step-up de moins de dix minutes. Conserver au moins deux passkeys administrateur sur des dispositifs distincts ; la dernière ne peut pas être supprimée depuis l'interface. Ne pas relâcher les permissions du répertoire legacy `/var/lib/botnote`.

Un redémarrage Nginx complet est volontaire lors d'un changement d'upstream : un reload gracieux peut conserver un ancien worker tant qu'une connexion SSE reste ouverte.

### Rotation des secrets applicatifs

La rotation des clés de chiffrement et peppers suit la procédure détaillée dans [`docs/security/key-rotation.md`](../docs/security/key-rotation.md). En résumé, installer d'abord la nouvelle valeur active et conserver l'ancienne dans `BOTNOTE_CREDENTIAL_PREVIOUS_KEYS` ou `BOTNOTE_TOKEN_PREVIOUS_PEPPERS`, redémarrer tous les processus, puis lancer :

```bash
botnote keys-reencrypt --dry-run
botnote keys-reencrypt --batch-size 100
botnote keys-reencrypt --dry-run
```

La commande est transactionnelle par lot, reprenable et n'affiche ni secret ni donnée académique. Ne retirer une ancienne clé qu'après un inventaire à zéro, une sauvegarde restaurée et la validation de tous les processus. Pour un pepper, laisser la période de coexistence couvrir la durée maximale des sessions et tokens, ou les révoquer explicitement avant retrait.

### Rotation HPKE du worker sync

Le keyset `/etc/botnote/sync-hpke` est géré exclusivement par root. Préparer et
activer une génération sont deux actions distinctes :

```bash
deploy/security/provision-sync-hpke-keys prepare-rotation \
  --purpose pass-service-session
deploy/security/provision-sync-hpke-keys verify
deploy/security/provision-sync-hpke-keys activate-generation \
  --purpose pass-service-session --generation 2 \
  --confirm ACTIVATE-HPKE-GENERATION
```

Sur une installation neuve, `provision` crée la génération v1 de bootstrap,
mais les unités G6B publiées dans ce dépôt ciblent v2. Il faut donc préparer et
activer v2 pour les deux purposes avant d'installer ou démarrer ces unités.
L'inventaire d'enveloppes doit alors être nul ; aucun service ne doit être lancé
avec un mapping vers un fichier absent.

Avant activation session, exécuter `botnote hpke-rotate-envelopes` dans une
unité opérationnelle isolée recevant seulement l'ancienne clé privée, la
nouvelle clé privée et la nouvelle clé publique. Commencer par `--dry-run`,
répéter avec `--confirm ROTATE-HPKE-ENVELOPES`, puis terminer par
`--verify-only`. Les identifiants de clés sont lus localement depuis le
manifeste et ne sont jamais copiés dans un rapport. La commande ne construit
rien, ne contacte aucun service et ne modifie ni compte, ni consentement, ni
donnée académique.

Cette unité utilise le rôle applicatif `hpke-rotation`, le profil
`BOTNOTE_SYNC_RUNTIME_PROFILE=migration`, l'utilisateur Unix `botnote-sync` et
la connexion peer `postgresql+psycopg:///botnote`. Elle ne charge aucun
`EnvironmentFile` applicatif : la présence de la clé symétrique générale, du
token pepper ou de leurs anciennes valeurs provoque un échec fermé.

Refuser la bascule si `failed`, `invalid_metadata`, `mixed_active` ou
`remaining_source` est non nul. Après rotation, les unités normales ne
reçoivent que les fichiers v2. Le retrait de v1 exige un inventaire de
références à zéro et une confirmation explicite. Une restauration de base
révoque toutes les sessions et tous les credentials avant remise en service.

## Release privée IMTégrale Parcours

Parcours est une capacité optionnelle de l'application. Le code public contient le chargeur, les schémas, les contrôles d'accès, le renderer générique et des fixtures explicitement fictives. Les documents, métadonnées de droits, catalogues et index réels restent dans le dépôt privé puis dans un volume de production distinct : ils ne sont jamais copiés dans `/opt/botnote/current`, `frontend/public`, `frontend/dist` ou `backend/app/static`.

Le stockage de production suit cette structure :

```text
/opt/botnote-learning/                 root:botnote 0750
├── releases/                          root:botnote 0750
│   ├── demo-fictif-001/               release compilée, immuable
│   └── RELEASE_ID/                    release privée compilée, immuable
└── current -> releases/RELEASE_ID     lien basculé atomiquement
```

`BOTNOTE_LEARNING_CONTENT_ROOT` désigne `/opt/botnote-learning`, pas une release particulière. Le serveur résout uniquement son lien `current`, puis les IDs déclarés dans le manifest. Nginx ne possède ni `root` ni `alias` vers ce dossier : catalogue, sources, PDF, images et téléchargements traversent tous `/api/v1/learning/...` et l'autorisation FastAPI. Les assets acceptent une seule plage HTTP par requête : l'autorisation précède l'ouverture, une plage valide reçoit `206`, une plage invalide `416`, et aucune erreur ne contient de chemin. Les locations dédiées à cette API et aux deep links `/parcours/...` omettent URI, arguments, référent et corps de requête de leurs journaux, neutralisent le journal d'erreur susceptible de recopier l'URI, désactivent le cache et renvoient les headers privés même lorsque Nginx produit lui-même une erreur de limite. Le même format expurgé et la même neutralisation du journal d'erreur sont appliqués au niveau du serveur afin de couvrir les requêtes rejetées pendant le parsing, avant toute sélection de location. Les métriques de statut agrégées remplacent donc les logs d'erreur détaillés sur ce serveur public.

### Portée personnelle optionnelle

Le mode `personal` est une restriction générique de déploiement, pas une donnée du frontend. Il conserve les invariants owner primaire, compte actif, absence de token partagé, méthode IMT/passkey, preuve académique et fraîcheur IMT, puis exige en plus :

- `BOTNOTE_LEARNING_AUDIENCE_ID` identique à l'audience unique du bundle actif et préfixé `personal:` ; l'audience générale `fip:2028` est refusée dans ce mode ;
- exactement un login IMT stable dans le credential web-only `learning-allowed-imt-usernames` ; ni le nom affiché ni un nom transmis par React ne sont utilisés ;
- l'identité exacte produite par le frontal dans `BOTNOTE_LEARNING_ALLOWED_IDENTITIES`, exclusivement sous forme `lan:…` ou `tailnet:…`.

Les valeurs réelles restent dans `/etc/botnote/botnote.env`, en `root:botnote 0640`, jamais dans le dépôt ou le manifest public. Pour une identité LAN, réserver l'adresse du terminal dans DHCP avant de déclarer `lan:<adresse>` ; pour Tailnet, utiliser l'identité de connexion exacte fournie par Tailscale Serve. Le frontal classe en `peer:…` toute combinaison de port ou d'en-têtes qu'il ne reconnaît pas ; seul son listener LAN 443 produit `lan:…`. Ne jamais autoriser `internet:…`, `peer:…`, un préfixe, un joker ou un sous-réseau entier. `BOTNOTE_TRUSTED_PROXY_IPS` doit continuer à ne contenir que le frontal mTLS : un header `X-BotNote-Client-Identity` envoyé directement par un autre pair est ignoré.

Le même garde réseau sert les API, assets, téléchargements et deep links `/parcours`. La vue de session masque également le CTA hors ingress. L'allowlist de comptes précède l'accès académique et les grants : un grant temporaire ne peut donc pas ajouter un autre compte en mode personnel. Changer de compte ou d'audience exige une nouvelle configuration privée, un bundle portant exactement cette audience et le redémarrage contrôlé du service.

L'unité web déclare `ReadOnlyPaths=-/opt/botnote-learning`. Le préfixe `-` autorise l'absence du dossier : sans bundle, sans lien `current` ou avec un bundle invalide, l'application principale démarre normalement et seul Parcours répond de manière indisponible. Lorsqu'il existe, le volume reste en lecture seule dans l'espace de montage du service, en plus des permissions Unix.

Le chargeur borne une release v1, v2 ou v3 à un manifest de 32 Mio, un index de recherche de 16 Mio et 10 000 documents, un asset de 512 Mio, et 2 Gio cumulés. Il recalcule intégralement chaque SHA-256 lors de l'activation. Ensuite, une ouverture d'asset vérifie uniquement que le descripteur est toujours un fichier régulier avec un seul lien physique et que son identité immuable enregistrée (`device`, inode, taille, `mtime`, `ctime`) n'a pas changé ; le payload n'est donc pas lu une première fois avant son streaming. Cette optimisation suppose impérativement une release réellement immuable et non modifiable par l'utilisateur du service. Une modification, un remplacement ou un hardlink après validation rend l'asset indisponible, mais un administrateur privilégié capable de falsifier le stockage reste hors de cette frontière de confiance.

La recherche prépare les textes normalisés et les rattachements structurels une fois au chargement, applique les filtres avant le matching, refuse plus de quatre recherches CPU simultanées par processus et conserve la limite par compte. La solution reste un parcours linéaire borné : mesurer latence et RSS avec le pire index synthétique avant d'augmenter l'une de ces limites. Toute augmentation doit être alignée avec le compilateur privé et les tests de charge, sans fallback silencieux.

### Compiler et valider

La compilation s'exécute sur un hôte de build séparé, depuis `IMTegrale-Parcours-Private`. Le service web de production ne reçoit ni dépôt privé, ni compilateur, ni OCR, ni outil de conversion ou d'import. Avant tout transfert :

1. compiler une release dans un nouveau dossier portant un `release_id` stable et unique ;
2. vérifier les droits de chaque source pour chaque audience, résoudre toutes les références et refuser toute entrée inconnue ;
3. produire les SHA-256 après la normalisation finale, puis figer le manifest et le rapport de validation ;
4. exécuter, depuis le dépôt privé, `python tools/validate_release.py <release_dir>` ;
5. exécuter les tests génériques publics, le garde anti-fuite et l'inventaire de l'archive ;
6. transférer uniquement la release compilée et son rapport par un canal administratif protégé, puis revérifier les SHA-256 sur la cible.

Le validateur doit échouer avant installation pour un schéma inconnu, une clé supplémentaire, un checksum faux, un droit incompatible, une référence non résolue, un chemin absolu, une traversée ou un lien symbolique sortant. Le chargement runtime refait les contrôles qui protègent la frontière web ; un rapport de compilation ne remplace jamais cette validation.

Les formats v1 et v2 restent acceptés afin de ne pas interrompre une release
active. Pour compiler une bibliothèque personnelle v3, suivre le [guide de
migration générique](../docs/presentation-schema-v3.md) : mettre à jour ensemble
le manifest et l'index, déclarer les droits par action, écrire les extraits
lecteur, valider les mathématiques, puis recalculer les checksums. Ne jamais
convertir le dossier pointé par `current` sur place.

### Installer et basculer

Créer `/opt/botnote-learning` et `releases` avec `root:botnote 0750`. Extraire la candidate dans un nouveau `/opt/botnote-learning/releases/RELEASE_ID` sans conserver les propriétaires de l'archive, puis appliquer récursivement :

- propriétaire et groupe `root:botnote` ;
- mode `0750` pour les dossiers ;
- mode `0640` pour les fichiers réguliers ;
- aucun fichier modifiable par l'utilisateur `botnote` ;
- aucun lien symbolique non déclaré et validé à l'intérieur de la release.

Contrôler le manifest, les checksums, les droits et `readlink -e` avant de rendre la candidate active. La bascule utilise un lien temporaire dans le même système de fichiers, puis un renommage atomique. Avec `demo-fictif-001` comme identifiant exclusivement fictif :

```bash
ln -s releases/demo-fictif-001 /opt/botnote-learning/.current.demo-fictif-001.new
mv -Tf /opt/botnote-learning/.current.demo-fictif-001.new /opt/botnote-learning/current
systemctl restart botnote-web.service
```

Ne jamais modifier une release déjà active. Une correction produit un nouvel ID, de nouveaux checksums et un nouveau rapport. Conserver la cible précédente jusqu'à la fin de la période d'observation.

### Smoke-test sans intégration externe

Le smoke-test authentifié s'exécute d'abord dans un environnement isolé sur l'artefact exact à installer. Il utilise uniquement le catalogue `DÉMO FICTIVE`, un compte synthétique et des sessions générées par les aides de test. Les transports PASS, HUB, INPASS, Telegram et Drive sont remplacés par des doubles qui échouent si un appel réseau est tenté ; l'egress du runner doit aussi être bloqué.

Le scénario vérifie au minimum l'accès, le catalogue, une leçon, un exercice, une source, un asset, la recherche côté serveur et une mutation de progression. Il vérifie aussi qu'un token `owner` est refusé, qu'un compte non éligible ne découvre rien, que les headers privés sont présents et qu'aucun chemin ou nom de fichier privé n'apparaît dans la réponse ou les logs capturés. Aucun véritable compte étudiant ne sert de smoke-test.

Après la bascule, contrôler le healthcheck de l'application principale et l'état systemd sans appeler une intégration académique. Le test de release isolé constitue le smoke authentifié ; il ne faut ni créer de faux compte en production, ni lancer une reconnexion PASS/IMT pour « tester » le déploiement.

### Rollback et sauvegarde privée

Noter la cible exacte de `current` avant la bascule. En cas d'échec, créer un nouveau lien temporaire vers la release précédente déjà validée, le renommer sur `current` avec `mv -Tf`, puis redémarrer `botnote-web.service`. Vérifier à nouveau le healthcheck principal et le smoke isolé. Ne pas supprimer la candidate défaillante avant d'avoir conservé ses checksums, son rapport et les journaux expurgés nécessaires au diagnostic.

Les releases Parcours, rapports de validation et métadonnées de droits sont des sauvegardes privées, distinctes des archives du dépôt public. Les conserver chiffrés avec une clé de restauration hors de l'hôte, en enregistrant l'ID actif et la cible précédente. La progression reste dans PostgreSQL et suit la procédure de dump chiffré existante. Tester périodiquement la restauration du bundle et de la base dans un environnement isolé ; ne jamais restaurer une archive Parcours dans un checkout public, un dossier statique Nginx ou un artefact Vite.

Le test mensuel de base doit être installé sur un hôte de validation distinct,
jamais sur le LXC ou le PVE de production. Créer l'utilisateur non privilégié
`botnote-restore`, une base jetable portant exactement le nom
`botnote_restore_test`, puis installer la clé privée age en
`/etc/botnote-restore/age-identity` avec le mode `0400`. Le fichier
`/etc/botnote-restore/restore-test.env`, également en `0400`, contient
uniquement l'URL de cette base isolée et le chemin de la copie chiffrée.
Installer `botnote-restore-test.service` et son timer sur cet hôte. Le script
déchiffre directement vers `pg_restore`, refuse tout autre nom de base, vérifie
la tête Alembic, révoque toutes les sessions PASS/HUB restaurées, révoque
ensuite tous les credentials IMT restaurés, puis exige un inventaire ciphertext
à zéro dans les deux tables. Il ne crée jamais de dump en clair et ne contacte
aucun service externe. Transférer préalablement la sauvegarde `.dump.age` par le
canal administratif ; la clé privée de restauration ne doit pas revenir en
production.

## Vérifications

- Le healthcheck de vivacité doit répondre `200`. Le readiness doit répondre `200` après le démarrage des quatre workers et `503` si PostgreSQL, la migration ou un heartbeat interne est périmé ; il ne doit jamais contacter PASS.
- Le PVE doit joindre `8443` avec son certificat client ; le même appel sans certificat doit échouer au handshake.
- `8080` doit être fermé et un accès Tailnet direct à `8443` doit être bloqué.
- La révision Alembic, les volumes de données et `pg_stat_activity` doivent être contrôlés. Restaurer un fichier `.dump.age` dans une base isolée avec la clé privée hors hôte ; aucun `.dump` en clair ne doit rester sur le LXC.
- Les colonnes `encrypted_imt_password` et `credentials_updated_at` ne doivent plus exister. Une reconnexion publique doit créer une seule ligne active dans `pass_service_sessions`, sans valeur de cookie lisible, et sa révocation doit effacer immédiatement le ciphertext.
- Après `0025`, `accounts.auto_sync_mode` doit contenir uniquement `manual` ou
  `session_only` selon le booléen historique, et
  `imt_sync_credentials` doit être vide. Le flag autonome doit rester fermé.
- Après `0026`, toute session active doit avoir exactement une enveloppe HPKE de
  65 652 octets. Legacy, mixed et métadonnées invalides doivent être à zéro
  en G4B. Le worker sync normal ne doit contenir aucune variable symétrique. Ni
  l'API ni l'administration ne doivent exposer le format, le `key_id` ou
  l'enveloppe.
- Après `0027`, une enveloppe credential active possède exactement 3 172 octets
  et un `key_id` hexadécimal minuscule de 64 caractères. En production G5, les
  agrégats `active`, `invalid`, `revoked` et `autonomous` doivent tous rester à
  zéro ; le flag d'enrôlement est fermé et le web n'a pas la clé publique
  credential.
- Après `0028` et G6B, vérifier les mappings v2, zéro source v1, zéro
  `mixed_active`, zéro métadonnée invalide, zéro credential et zéro compte
  autonome. Le runtime et l'enrôlement restent fermés ; le worker normal ne
  reçoit aucune ancienne clé et le web reçoit uniquement la clé publique
  session v2.
- Après G7A, vérifier en plus `rollout=off`, une allowlist vide, l'absence de
  clé publique credential dans le web, deux modes seulement pour un
  propriétaire primaire et une vue autonome neutre pour viewer/token.
  `/health/ready` conserve son comportement G6 lorsque le rollout est fermé.
- `systemctl --failed` doit être vide sur PVE et LXC.
- Depuis le LAN, `/api/v1/admin/auth/session` doit répondre `404`. Depuis l'identité Tailscale autorisée, il doit répondre sans révéler de compte tant que l'authentification admin n'est pas faite.
- Vérifier qu'une session admin obtenue par mot de passe seul ne peut pas ouvrir le portail après l'enrôlement initial, qu'une passkey est exigée et qu'une mutation sensible refuse un step-up vieux de plus de dix minutes avec `ADMIN_STEP_UP_REQUIRED`. Une lecture non destructive doit rester disponible après expiration du step-up.
- Exécuter `botnote keys-reencrypt --dry-run` et vérifier que `remaining` et `calendar_digests_remaining` valent zéro avant de retirer une ancienne clé ou un ancien pepper.
- Vérifier qu'un nouveau participant est visible par un participant actif dès son inscription, mais ne reçoit lui-même ni lignes ni compteur avant l'échéance de 48 heures. Son retrait et l'effacement de ses données doivent rester immédiats ; il peut se réinscrire aussitôt, mais cette activation redémarre les 48 heures avant consultation. Chaque ligne doit publier seulement le rang, l'identité, le score, la date de vérification et la fraîcheur. Un profil vieux de 30 jours reste visible sans rang actif. Ses coefficients doivent provenir de la dernière génération complète d'ECTS officiels COMPETENCES.
- Vérifier qu'une synchronisation avec métadonnées échues importe depuis COMPETENCES les intitulés, semestres, grades, crédits obtenus et crédits alloués, marque leur source officielle et empêche leur modification par l'étudiant. La migration `0011` ajoute ces champs et restaure les valeurs PASS brutes pour les anciennes notes localement modifiées ou masquées.
- Vérifier qu'un propriétaire peut créer indépendamment cinq simulations GPA et cinq simulations de notes, importer ses UE et évaluations, modifier uniquement la copie du scénario, retrouver son autosauvegarde, comparer deux projections et rebaser explicitement une source modifiée. Un token de partage ne doit voir ni route, ni événement, ni contenu de simulation.
- Vérifier qu'un propriétaire peut connecter son lien iCalendar INPASS, que le secret n'est jamais renvoyé par l'API, qu'un token de partage reçoit `403`, et que le cache des cours est conservé si INPASS devient indisponible. Contrôler une actualisation conditionnelle, l'échéance horaire et l'instance `botnote-job-worker@calendar.service` sans déclencher plusieurs requêtes concurrentes.
- Vérifier qu'un propriétaire peut générer un relevé académique complet ou filtré, avec ou sans identité et annexe PASS. Le PDF doit rester sélectionnable, contenir ses liens PASS, COMPETENCES et GitHub, ne jamais être écrit sur le serveur et répondre avec `Cache-Control: no-store`. Un token de partage doit recevoir `403`.
- Vérifier que `botnote-worker.timer`, `botnote-worker.service` et `botnote-job-worker@sync.service` sont désactivés, que l'API ne possède aucun thread d'ordonnancement, et que `botnote-scheduler.service`, `botnote-sync-worker.service`, `botnote-job-worker@calendar.service` et `botnote-job-worker@outbox.service` sont `active`.
- Vérifier que `botnote-operations-check.timer` est actif et que sa dernière exécution renvoie uniquement `{"ok":true,"alerts":[]}`. Les codes d'alerte ne contiennent ni compte, ni URI, ni donnée académique.
- Depuis le portail admin privé, contrôler latence et erreurs HTTP, connexions SSE, files, dead-letters, fraîcheur des workers, circuit/quota PASS et résultats iCalendar agrégés. Cet endpoint ne doit jamais être exposé hors de l'ingress administratif.
- Vérifier dans PostgreSQL que les demandes acceptées possèdent un job `queued`, `running` ou `succeeded`, qu'aucun bail `running` n'est expiré durablement et que tout état `dead_letter` déclenche une investigation. Les payloads de jobs ne doivent contenir que des identifiants techniques, jamais un cookie, mot de passe, token Telegram ou contenu académique.
- Vérifier qu'une demande propriétaire acceptée bloque le même compte pendant dix minutes, qu'une répétition avec la même clé est idempotente et qu'un forçage admin exige un motif audité.
- Vérifier l'état du verrou global, le repos de 60 secondes, les budgets `3/h` et `8/24 h`, ainsi que les fenêtres de métriques admin sans lancer de sonde.

## Rollback

Rebasculer ensemble `current` et `runtime` vers la version précédente, puis
restaurer les unités compatibles avant de redémarrer l'API et Nginx. Pour G7A,
la cible immédiate est G6B : conserver Alembic `0028`, les mappings v2 et les
flags fermés, sans migration ni modification de clé. Pour G6B, la cible
immédiate est G6A : conserver Alembic `0028` et les mappings v2, sans
réintroduire v1 ni downgrader. Pour G4B,
le rollback immédiat est exclusivement G4A : restaurer son fichier sync
temporaire, conserver Alembic `0026` et ne jamais recréer de legacy. Un
downgrade de `0026` est refusé dès qu'une enveloppe existe.

Les migrations historiques restent additives sauf mention contraire. `0017`
supprime irréversiblement les mots de passe stockés ; `0020` introduit les jobs
durables ; `0021` le MFA admin ; `0022` l'observabilité ; `0023` les décimaux ;
`0024` retire les index redondants ; `0025` ajoute le miroir de mode et la table
credential vide ; `0026` ajoute le stockage HPKE des sessions ; `0027` durcit
le cycle de vie credential avant toute première écriture ; `0028` ajoute
l'observabilité et les pauses runtime G6. G5B se rollbacke vers
G5A sans downgrade de la base ni modification des clés systemd. Un rollback
applicatif conserve la base migrée. Ne pas downgrader `0017` en production et
révoquer toutes les sessions avant tout retour antérieur à G4.

### Connexion IMT via le worker et réseau du web

Le schéma 0032 ajoute une file pour les demandes IMT. La connexion IMT utilise
une paire X25519 dédiée dans le credstore systemd. Générer
la paire avec `X25519PrivateKey.generate()` depuis le runtime installé et écrire
les 32 octets de `private_bytes_raw()` et `public_key().public_bytes_raw()`
dans `/etc/credstore/imt-login-request-private` et
`/etc/credstore/imt-login-request-public`, fichiers `root:root 0400`.
Provisionner la paire en staging avant de démarrer les unités. Le web reçoit
uniquement le fichier public. Les sessions web existantes restent accessibles
en cas d’absence de cette paire.
Drainer les demandes actives avant une rotation, puis relancer les deux unités
avec la nouvelle paire. Les demandes ont une durée de vie maximale de cinq minutes.

Installer `botnote-web.socket` avec `botnote-web.service`. Le socket écoute
par défaut sur `127.0.0.1:8443`. Pour un proxy distant, définir un drop-in
systemd pour le socket et reprendre l’adresse privée précédemment fournie par
`BOTNOTE_BIND_HOST` en vidant d’abord `ListenStream=` puis en définissant
`ListenStream=ADRESSE_PRIVÉE:8443`. Le web attend son unique descripteur
d’écoute de systemd et conserve le mTLS. Son réseau privé refuse les sockets
IP créés par le processus, tandis que PostgreSQL reste accessible par socket
Unix. Les reconnexions PASS et les vérifications d’enrôlement utilisent la
file IMT du worker sync, traitée indépendamment de la file de synchronisation.
Le test Telegram passe par le worker outbox.

Appliquer le script de provisionnement du rôle PostgreSQL après la migration
0032. Le worker sync peut alors créer le compte initial et stocker les
résultats validés. La session web et son jeton CSRF sont délivrés par le web
lors de la consommation du ticket. Définir `BOTNOTE_ALLOW_IMT_SIGNUP` à la
même valeur pour le web et le worker sync, dans leur environnement commun.
