# Capture académique chiffrée et rejeu

L’export PASS attesté par les fixtures est l’export `HTML4.0` annoncé par
`ExportUrlBase`. Sa réponse et la réponse JSON de `resultat_ue` dans HUB sont
les seules sources capturées. Le garde d’admissibilité vérifie la destination
finale, le type et la structure attendus avant la capture. Le parseur académique
consomme ensuite la réponse d’origine. Les routes CAS, le profil d’annuaire
PASS, l’accueil HUB, CSRF, login, profil et logout ne fournissent aucun artefact.

Configurer conjointement `BOTNOTE_ACADEMIC_ARCHIVE_DIR` et
`BOTNOTE_ACADEMIC_ARCHIVE_RECIPIENT`. Le répertoire absolu doit appartenir à
l’identité Unix de l’écrivain et être privé (`0700`). Installer le binaire
natif `age`, et fournir uniquement un destinataire public X25519 au processus
de capture. Avec les deux réglages absents, la capture reste inactive. Une
configuration incomplète ou l’échec d’une capture requise arrête l’import
avant la publication. Le format admissible a été qualifié sur des fixtures
synthétiques locales.

Chaque fichier `0600` contient une enveloppe age avec la réponse brute
et sa provenance. Celle-ci contient la source, la route logique, l’opération,
l’horodatage UTC, la date d’expiration, le SHA-256 du corps, la version du
parseur et l’empreinte du destinataire. Les URL, en-têtes et données
d’authentification sont exclus. La destination publique permet de chiffrer
sans permettre le déchiffrement. Le garde exclut aussi les échos de valeurs
de session présentes dans l’échange, quelle que soit leur longueur.

Les captures expirent exactement à J+30 en UTC pour le rejeu. Le scheduler
et le worker sync purgent chaque heure leurs répertoires respectifs.
Les unités fournies donnent au web et au scheduler l’identité `botnote`
et les mêmes fichiers d’environnement. L’unité sync utilise `botnote-sync`
et son fichier privé. En cas de changement de cette topologie, planifier
`botnote academic-archive-prune` toutes les heures sous chaque identité
d’écriture qui ne dispose plus d’un worker du même UID. Fournir à ces unités
l’accès en écriture ciblé (`ReadWritePaths`) à leur répertoire d’archives
lorsque `ProtectSystem=strict` est actif. À la rotation, remplacer
le destinataire public pour les captures suivantes et conserver l’ancienne
identité hors ligne jusqu’à expiration de la dernière capture correspondante.
Le fichier d’identité peut regrouper les clés natives de ces générations.

Sur PostgreSQL 0033 isolé, appliquer le [contrat de rejeu synthétique](academic-replay.md)
avec le fichier d’identité age privé de l’opérateur (mode `0600` ou `0400`).

```sh
botnote academic-replay --account "$SYNTHETIC_ACCOUNT_ID" \
  --pass-archive "$PASS_CAPTURE" --hub-archive "$HUB_CAPTURE" \
  --age-identity "$OFFLINE_IDENTITY"
```

Les deux archives doivent provenir de la même opération. Le rejeu déchiffre
en mémoire, prend la date et la version dans la provenance et produit le diff à
blanc par défaut. `--apply` valide le résultat dans la base synthétique.
