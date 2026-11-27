# Phase 3 — Maintenance et retour en environnement synthétique

La recette part de `dc67e81e7cabe8effe2cbf29300752e405ebd873` sur `codex/full-release-0033`. Elle réutilise le média scellé de la [recette 0033](release-0033-recette.md#recette-linuxsystemd-des-deux-pertes), le disque de référence Debian 12 ARM64 et des fixtures servies en boucle locale dans une VM sans NIC. Le témoin applicatif reste `39b9e2e`, PostgreSQL 0029. La capture académique reste inactive et la lignée `d4c6ac0` reste sur 0029. CT9203, CT105 et les portails réels sont hors périmètre. La mise en service reste **NO-GO**.

## Contrôles

- **APT.** Charger les règles `unattended-upgrades` du LXC et le drop-in d’`apt-daily-upgrade.timer` dans la VM. Vérifier l’unité, le redémarrage automatique désactivé et exécuter `unattended-upgrade --dry-run` avec sources et index vides. Comparer l’inventaire `dpkg` avant et après. Ce contrôle couvre la configuration et le dry-run hors ligne. Un plan de paquets système signés, son point de retour et le redémarrage de 04:00 restent à qualifier.
- **Dépendance applicative.** Rejouer un changement effectif de Soup Sieve de `4.0` à `4.1.3` avec le reste du lock Python 0033 reconduit. Construire un environnement de qualification séparé avec les dépendances de test épinglées. Vérifier `pip check`, les Golden Fixtures PASS, HUB/CAS et COMPÉTENCES, puis les deux voies de calcul du rang PostgreSQL. Python 3.11.18, PostgreSQL 15 et le frontend de la recette restent les entrées du scénario. Les autres versions Python, Node, navigateurs, l’audit et la chaîne CI/SBOM restent des contrôles de promotion distincts.
- **Timer applicatif.** Vérifier le calendrier du lundi à 02:00 Europe/Paris dans le gestionnaire `systemd` de l’invité. Pour observer une échéance en quelques secondes, installer un drop-in temporaire qui remplace le calendrier par `OnActiveSec=2s`. Vérifier le déclenchement effectif du service, son code de sortie et le résultat des Golden Fixtures. Rejouer la même unité à la demande puis vérifier le timer désactivé et inactif. Le compte système dédié `botnote-qualification` lit un candidat préparé et lance la qualification en espace réseau privé.
- **Bascule et restauration.** La VM 0033 sélectionne `current -> releases/<révision>` par renommage atomique. Le chemin `runtime` reste une indirection fixe vers `current/runtime`. Les unités de la VM lisent `current/source`, avec PostgreSQL et les unités reconfigurés pendant l’arrêt des consommateurs. La recette vérifie les trois composants du tuple et l’inode du lien de compatibilité. Rejeter un dump altéré avant création du cluster de restauration, puis vérifier le dump chiffré à chaque restauration. Comparer les données, la séquence et la révision au témoin. Comparer aussi l’empreinte logique intégrale des restaurations neuves entre elles, avant redémarrage. Reprendre les parcours nominal, interruption après migration, interruption après bascule, perte du worker et perte de PostgreSQL avec les critères de rapprochement des files de 0033.

## Rejouer la recette

1. Vérifier les scellés historiques du média, du disque et du firmware. Préparer les roues et les paquets Debian listés dans le [manifeste des entrées](phase3-maintenance-inputs.sha256). Les roues ont été comparées aux SHA-256 de PyPI et les paquets au catalogue Debian Bookworm ARM64.
2. Construire le média dans un répertoire neuf. Le script relit le contenu du média créé et scelle l’ISO.

   ```sh
   bash scripts/prepare_phase3_release.sh "$iso_0033" "$wheels" "$debs" "$media"
   ```

3. Lancer le superviseur ARM64 local avec un nouveau dossier de preuves. L’option `--phase3` exige les marqueurs propres au timer, à la bascule à lien unique et au dump altéré, en plus de la preuve complète 0033 et de l’extinction.

   ```sh
   python3.12 -B scripts/boot_release_0033.py "$cycle" --phase3 \
     --base "$disque" --seed "$media/qualification.iso" --bios "$firmware" --timeout 1100
   ```

## Résultats du 28 novembre 2026

- **Cycles VM 1 et 2.** Au premier cycle, les 126 tests académiques passent sous le timer, puis `initdb` échoue sous le compte dynamique. Au deuxième, le compte système dédié permet aussi aux deux scénarios PostgreSQL de passer. Le lancement manuel termine avec succès. Le contrôle fondé sur l’horodatage de l’unité échoue et est remplacé par la vérification d’une nouvelle entrée du journal.
- **Cycle VM 3.** Debian 12 sans NIC confirme le lundi à 02:00 Europe/Paris, le déclenchement de l’unité à l’échéance de test, les Golden Fixtures, le lancement manuel et le retrait des unités temporaires. `unattended-upgrade --dry-run` réussit avec inventaire `dpkg` identique. Le service 0029 démarre à partir du tuple sélectionné. Sous quiescence, le dump chiffré altéré est rejeté avant création d’un cluster. Le superviseur rend **FAIL** après la première restauration, à la comparaison textuelle du dump logique avec le témoin.
- **Diagnostic et rejeu local.** PostgreSQL 15 réécrit des casts de tableaux dans les contraintes `CHECK` quand il restaure le SQL. Le rejeu local reproduit cette différence. Le harnais compare désormais les données au témoin et les dumps intégraux des restaurations neuves entre eux. Sur des clusters jetables à sockets privés, la migration `0029 → 0033`, le retour `0033 → 0029` sur un cluster neuf, le rejet du dump altéré, la séquence et la quiescence passent. Le code, le runtime Soup Sieve et le frontend sont sélectionnés avec le lien `current`, puis le retour resélectionne le tuple 0029. Le témoin reste identique et les clusters sont arrêtés.
- **Régressions.** Les tuples macOS avec Soup Sieve 4.0 et 4.1.3 passent chacun les 126 tests académiques et les deux scénarios PostgreSQL. Le candidat passe 1 319 tests backend et 137 contrats PostgreSQL. Les deux mesures PostgreSQL à opt-in passent dans un rejeu séparé. Les 41 contrôles ciblés et 35 sous-tests du déploiement et du support, Ruff et ShellCheck passent.
- **Preuves et limites.** Les trois cycles VM sont consommés, éteints et leurs overlays retirés. Le média corrigé est construit et vérifié hors ligne. La recette Linux intégrée de la bascule et des cinq retours reste à rejouer. La mise en service reste **NO-GO**. Le dossier `tmp/phase3-maintenance-0033/` du dépôt principal contient le résumé VM `cycle-03-phase3.log`, le rejeu PostgreSQL `mac-roundtrip-final.log` et le sceau `qualification.sha256`, d’empreinte `b7c2995a97a2fac07e05d5cb3fad4fa3c220ca0a36b180b095b82fdd2eebd3bd`.
