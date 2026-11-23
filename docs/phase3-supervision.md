# Phase 3 — Supervision locale du lanceur de qualification

L’[essai VM supplémentaire](phase13-qualification/RESULTAT.md#essai-vm-supplémentaire-autorisé-du-23-novembre-2026) a perdu le lanceur et QEMU pendant l’attente. Le journal série ne contenait ni statut de sortie ni preuve d’extinction invitée. Le lanceur scellé de cet essai reste dans le dossier de preuves.

Le nouveau point d’entrée `scripts/boot_qualification_offline.py` reprend le lancement ARM64 hors réseau et place l’overlay sous `work/`, dans un répertoire de preuves neuf et privé. Il prend les chemins de la base, de l’ISO et du firmware via `--base`, `--seed` et `--bios`. `--timeout` borne l’exécution supervisée, préparation de l’overlay comprise. Le répertoire de preuves est l’argument positionnel. Le superviseur détaché possède le groupe de processus et surveille la fermeture du tube de vie du lanceur. À la fin, il arrête le groupe, attend le processus principal et vérifie que le groupe ne compte plus de processus vivants et que le tube de sortie est fermé. Il supprime ensuite `work/` avant de publier le verdict. Il conserve `work/` si un contrôle de nettoyage échoue.

| Preuves | Lecture |
| --- | --- |
| `output.log` | Sorties du processus et, pour le lanceur hors ligne, console série de l’invité. |
| `supervisor.jsonl` | Événements horodatés en UTC, synchronisés sur disque, avec PID au démarrage, issue, code de sortie ou signal réel, durée et résultat du nettoyage. |
| Dernier événement `finished` | `exited`, `signaled`, `timed_out`, `launcher_lost` ou `supervisor_error`. Un verdict `pass` exige une sortie 0, la preuve terminale et le nettoyage. Sans cet événement, le dossier est incomplet. |

Le lanceur hors ligne exige, dans l’ordre, l’isolation, les runtimes 0029 et 0032, les marqueurs de migration et de restauration, le succès S01–S09, les nettoyages applicatif et PostgreSQL, puis la ligne noyau `reboot: Power down`. Une ligne `BOTNOTE_ASSERT_FAIL` ou `BOTNOTE_PREPARATION_FAILED` invalide la preuve. La supervision est conçue pour `qemu-img` et QEMU au premier plan, dans le même groupe et sous la même identité. Un processus qui crée sa propre session tout en gardant la sortie ouverte bloque le succès. Une commande qui se détache et ferme la sortie sort du périmètre de la supervision. La perte du superviseur lui-même ou de l’hôte peut empêcher l’écriture du verdict et le nettoyage.

## Recette sans VM

```sh
python3 -B tests/test_supervise_qualification.py -v
```

La suite utilise des processus jetables et des doublures privées pour les deux binaires QEMU. Elle déclenche notamment une sortie 0, un `SIGTERM` du processus géré, un dépassement de délai et un `SIGKILL` du lanceur pendant l’attente. Elle vérifie la suppression de l’overlay, la disparition du processus principal et la fermeture d’un FIFO tenu par un descendant. Elle rejette une sortie 0 avec une preuve terminale invitée absente, une assertion en échec ou une sortie maintenue ouverte par un descendant détaché. Pour conserver les journaux de la suite, définir `BOTNOTE_SUPERVISION_EVIDENCE_ROOT` vers un répertoire local existant.

Les 13 tests de la recette locale macOS couvrent aussi le nettoyage lorsque la commande est introuvable. La suite tourne avec Python 3.11, 3.12 et 3.14. Les journaux et les tests rouges sont conservés sous `tmp/phase3-supervision/`. Les empreintes des preuves des cycles 2 et 3, de la préparation `dead_letter` et de l’essai VM supplémentaire ont été revérifiées.

Cette recette locale laisse le statut de mise en service à **NO-GO**, la capture académique inactive et `d4c6ac0` dans le circuit 0029. Les budgets VM restent consommés à **3/3** et **1/1**.
