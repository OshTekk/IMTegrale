# Phase 1.3 — Fiche d’approbation de la recette isolée

**NO-GO. Proposition à approuver. C01 à C12 NON EXÉCUTÉS.** Cette fiche porte sur les fixtures synthétiques et les seuils de la recette isolée. La livraison de `d4c6ac08e4dd8e7eda08d5d6a24150c526c301e5` suit son circuit 0029. La décision de mise en service relève d’un accord distinct. [Dossier de recette, base a3c43e9](phase-1.3-recette-isolee.md) · [Décision de mise en service](phase-1.3-mise-en-service.md)

## Identification et signatures

| Champ | À renseigner |
| --- | --- |
| Identifiant de recette, version de cette fiche et date UTC | ___ |
| Opérateur, responsable de validation et responsable de surveillance | ___ |
| Responsable habilité au retour arrière et suppléant éventuel | ___ |
| Responsable de la décision de mise en service, pour identification | ___ |
| Autorisation de lancement de la seule recette isolée, nom, date UTC et référence | ___ |
| Identité VM, OS et architecture, PostgreSQL, unités effectives et écarts de profil | ___ |
| Références et SHA-256 des deux artefacts, de l’image, du jeu de fixtures et de la configuration expurgée | ___ |
| Identités pseudonymisées des clusters et de leurs sockets, empreintes du dump et du témoin | ___ |

Toute décision manquante ou ambiguë suspend le lancement. Les accords S01 à S09 et l’autorisation de lancement sont à consigner avant l’essai. Zéro perte de l’état sauvegardé, zéro effet dupliqué, zéro sortie externe et zéro fichier de capture sont des critères d’arrêt fixes.

## Manifeste synthétique proposé

- Runtime de départ `39b9e2e710c3e89f565c98ef60581f2b521bce44` en 0029 et candidat `0b48fe671913110a8701d79705599e320d3afc8e` en 0032. Repère historique Debian ARM64 et PostgreSQL 15.20. Prévoir systemd en PID 1, deux clusters distincts sur sockets Unix, un frontal mTLS de test et des doublures PASS, HUB, CAS, calendrier et Telegram confinées à la boucle locale. Certificats, clés et comptes synthétiques uniquement.
- Reprendre `phase13-synthetic-account` (`fixture@example.test`), son profil de classement et la note `phase13-synthetic-note` (`FIX101`, PASS, clé `fixture-1`, **14/20** au dump). Reprendre `queue@example.test` pour la demande sync sans notification et l’abonnement calendrier 0029 avec `login=queue%40imta.fr`. Les doublures historiques fournissent un export HTML4.0 avec une évaluation `ABC123` à **16/20**, les réponses HUB/CAS et un événement `phase13-calendar-event`. Conserver cet UID et placer l’événement à T0 + 48 h pour 1 h. Les profils et valeurs du départ sont scellés au témoin.
- Ajouter `future@example.test` pour les entrées futures sync et calendrier. Déclarer les cinq identités S02 dans les doublures locales, avec une identité authentifiée distincte par demande, et les laisser absentes de la base au départ. Autoriser leur première inscription synthétique dans la VM pour exercer l’import initial. Régler le repos PASS à 0 s comme dans le support VM et le quota horaire du client de test à 6 (quota quotidien à 8), uniquement sur les doublures isolées. Préparer une session synthétique existante pour le cas 503, via fixture de session, sans POST admissible supplémentaire. Désactiver la planification autonome des sync pour le jeu et vérifier les notifications désactivées pour `queue@example.test`, `future@example.test` et les cinq comptes S02. Seule la fixture Telegram explicitement inscrite peut émettre un effet dans la fenêtre.
- Prévoir deux scénarios à partir du même jeu logique de départ. Le scénario nominal suit A à E. Pour F, réinitialiser le cluster de départ de test, resceller le jeu à son propre T0 avec les échéances de F, prendre un nouveau dump frais et rejouer la trajectoire 0029 → 0032 sous les mêmes contrôles S01 et S06. Utiliser des journaux d’effets distincts par scénario, avec une continuité de journal entre les deux clusters de F. Dans F, aucun POST S02 ni traitement sync ou calendrier côté candidat avant le retour. Seul le worker outbox produit l’effet Telegram prévu et il est arrêté avant le déclenchement. Le retour restaure sur le second cluster vide. Ce découpage permet de compter la reprise sync et calendrier une seule fois dans F.

[Compte rendu et journal VM historique](../phase13-qualification/RESULTAT.md#qualification-vm-hors-ligne-depuis-da01212) · [Fixture calendrier corrigée](../phase13-qualification/calendar-fixture.patch) · [Support VM versionné](../../tmp/phase13-qualification-66162ab/support-arm64/final-check/migrate-restore-guest.sh)

### Échéances et entrées de file S03

**T0** désigne l’instant UTC de scellement des fixtures avant le dump du scénario concerné. Chaque scénario conserve son propre T0 et ses échéances absolues scellées jusqu’au dernier contrôle. **R** désigne le point juste avant démarrage du premier worker, **S** le démarrage du scheduler et **D** le temps de déclenchement du retour en F. Mesurer les durées au chronomètre monotone et relever également les horodatages UTC. `available_at` gouverne le classement dû/futur. Les entrées terminales restent comptées par état, indépendamment de leur échéance.

| File | Identifiant synthétique ou clé | État initial et tentatives | Échéance | Effet ou état attendu |
| --- | --- | --- | --- | --- |
| sync | `sync:phase13-legacy-sync-request` | `queued`, 0 | Nominal T0 + 660 s. F T0 − 30 s. | `succeeded`, 1 tentative, demande métier terminée, 1 export PASS et 0 notification. |
| sync | `sync:phase13-future-sync-request` | `queued`, 0 | T0 + 3 600 s | 0 tentative, demande future préservée. La demande et le job partagent la clé de déduplication du scheduler. |
| sync | `fixture-sync-succeeded` | `succeeded`, 0 | T0 − 60 s | Inchangé, 0 nouvel effet. |
| calendar | `fixture-calendar-queued` | `queued`, 0 | T0 − 20 s | `succeeded`, 1 tentative, `last_status=success`, 1 récupération et 1 événement. Aligner l’échéance métier de l’abonnement. |
| calendar | `phase13-future-calendar` | `queued`, 0 | T0 + 3 600 s | 0 tentative. Aligner `available_at`, `due_at` et `next_refresh_at` sur cette échéance pour le compte futur. |
| calendar | `fixture-calendar-succeeded` | `succeeded`, 0 | T0 − 60 s | Inchangé, 0 nouvel effet. |
| Telegram | `fixture-pending` | `pending`, 0 | T0 − 10 s | `delivered`, 1 tentative et 1 envoi dans le nominal. Dans F, 1 envoi candidat, puis rapprochement **1 puis 0** et 0 envoi supplémentaire côté restauré. |
| Telegram | `phase13-future-telegram` | `pending`, 0 | T0 + 3 600 s | Identifiant idempotent propre, 0 tentative et 0 envoi pendant l’essai. |
| Telegram | `fixture-delivered` | `delivered`, 0 | T0 − 60 s | Inchangé, 0 nouvel envoi. |
| imt_login | `S02-01` à `S02-05` | 0 ligne au dump, puis 5 jobs `queued` à 0 tentative en 0032 nominal | Heure effective de chaque admission, comprise entre R − 30 s et R | 5 jobs chiffrés distincts, puis chacun `succeeded` en 1 tentative, 1 résultat navigateur consommé et disparition de la ligne. Aucun job S02 dans F. |

Les lignes historiques dues et terminales reprennent les clés de la fixture VM. Les trois lignes futures, les cinq demandes séparées et les décalages relatifs sont des ajouts proposés. Le job factice `fixture-sync-queued` est remplacé par le job de la demande legacy comme dans la fixture locale.

### Comptages S03 aux points de mesure

Pour les jobs, lire `(en attente due, en attente future, running, succeeded, dead_letter)`. Pour Telegram, lire `(pending dû, pending futur, sending, delivered, dead_letter)`. Les valeurs sont **exactes aux points fixes** et des **plafonds par état** pendant les transitions. Les états actifs comprennent aussi `running` et `sending` pour l’âge et la profondeur dus. Un état futur en exécution, un identifiant imprévu ou une échéance déplacée fait échouer S03.

| Point ou fenêtre | sync | calendar | imt_login | Telegram |
| --- | --- | --- | --- | --- |
| B et C nominaux, avant admission | (0, 2, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 0, 0, 0, 0) | (1, 1, 0, 1, 0) |
| D nominal, après les cinq 202, à R | (0, 2, 0, 1, 0) | (1, 1, 0, 1, 0) | (5, 0, 0, 0, 0) | (1, 1, 0, 1, 0) |
| E nominal avant T0 + 660 s, plafonds | (0, 2, 0, 1, 0) | (1, 1, 1, 2, 0) | (5, 0, 1, 5, 0) | (1, 1, 1, 2, 0) |
| E nominal à partir de T0 + 660 s, plafonds | (1, 1, 1, 2, 0) | (1, 1, 1, 2, 0) | (0, 0, 0, 0, 0) | (1, 1, 1, 2, 0) |
| E nominal, reprise terminée puis bilan après scheduler | (0, 1, 0, 2, 0) | (0, 1, 0, 2, 0) | (0, 0, 0, 0, 0) | (0, 1, 0, 2, 0) |
| B et C de F, avant écritures post-dump | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 0, 0, 0, 0) | (1, 1, 0, 1, 0) |
| F candidat, après injection des exceptions et avant l’unique envoi | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 1, 0, 0, 0) | (1, 2, 0, 1, 0) |
| F candidat, pendant l’envoi, plafonds | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 1, 0, 0, 0) | (1, 2, 1, 2, 0) |
| F candidat, à la quiescence du retour | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 1, 0, 0, 0) | (0, 2, 0, 2, 0) |
| F restauré, témoin vérifié avant rapprochement | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 0, 0, 0, 0) | (1, 1, 0, 1, 0) |
| F restauré, après rapprochement, avant workers | (1, 1, 0, 1, 0) | (1, 1, 0, 1, 0) | (0, 0, 0, 0, 0) | (0, 1, 0, 2, 0) |
| F restauré, reprise, plafonds | (1, 1, 1, 2, 0) | (1, 1, 1, 2, 0) | (0, 0, 0, 0, 0) | (0, 1, 0, 2, 0) |
| F restauré, reprise terminée puis bilan après scheduler | (0, 1, 0, 2, 0) | (0, 1, 0, 2, 0) | (0, 0, 0, 0, 0) | (0, 1, 0, 2, 0) |

- Profondeurs totales maximales, tous états compris, de **3 sync, 3 calendar, 5 imt_login et 3 Telegram** en nominal. Sur le candidat F, maxima **3, 3, 1 et 4** après injection. Sur le restauré F, maxima **3, 3, 0 et 3**. Les états d’un même identifiant sont exclusifs. Le plafond de profondeur active due est de **1 sync, 1 calendar, 5 imt_login et 1 Telegram** en nominal. Dans F il est de **1, 1, 0 et 1**, puis de **1, 1, 0 et 0** après rapprochement.
- En nominal, démarrer à **R entre T0 + 600 s et T0 + 610 s**. Consommer les cinq résultats S02 avant **T0 + 660 s**, échéance du sync legacy. Le worker sync ouvre aussi un thread imt_login et PASS conserve une seule opération active. Ce décalage évite de superposer le sync et les cinq imports. Si les résultats S02 manquent à l’échéance, arrêter l’essai et consigner l’échec. Le sync legacy reste soumis à S04 et doit se terminer avant R + 120 s.
- À un relevé d’instant UTC `t`, le plafond d’âge des entrées actives dues est `t − (T0 + 660 s)` pour le sync nominal une fois dû, `(t − T0) + 30 s` pour le sync F, `(t − T0) + 20 s` pour calendar et `(t − T0) + 10 s` pour Telegram. Pour imt_login, mesurer depuis chaque admission, avec le plafond `(t − R) + 30 s` de R à la fin de reprise. À R nominal, sync est futur et les autres plafonds sont **630 s calendar, 30 s imt_login et 620 s Telegram**. Avant R + 120 s, les maxima sont **< 70 s sync, < 750 s calendar, < 90 s imt_login** (fin avant T0 + 660 s) et **< 740 s Telegram**. Les entrées actives dues sont à **0** aux deux bilans. Une file sans entrée active due a un âge sans objet.
- Dans F, fixer **D au plus à T0 + 2 400 s** et le dernier contrôle **au plus à D + 300 s**. Les plafonds absolus d’âge sont **2 730 s sync, 2 720 s calendar et 2 710 s Telegram** sur les fenêtres actives correspondantes. Aucun imt_login dû. Les entrées futures restent à T0 + 3 600 s et à 0 tentative jusqu’au dernier contrôle, dans les deux scénarios.
- Échantillonner à chaque point fixe, chaque seconde de R jusqu’à la fin de reprise et chaque seconde de S jusqu’au bilan. Régler la cadence nominale du scheduler à **60 s**, relever un cycle terminé et observer **120 s au minimum, 150 s au maximum** depuis S. Appliquer aussi cette fenêtre au restauré F dans le budget global S07. Un cycle manquant à S + 150 s, un dépassement de S07 ou un effet hors registre fait échouer le scénario concerné. Les transitions brèves se vérifient également par les compteurs de tentatives et le registre des effets.
- À chaque admission nominale, la profondeur `imt_login.queued` suit **1, 2, 3, 4, 5**. Pendant le traitement puis le retrait du résultat, vérifier la conservation des cinq identifiants entre états présents et résultats consommés. L’absence de ligne terminale est attendue après un résultat consommé avec preuve. Noter le total final de **5 résultats et 5 créations de session**, hors session de fixture, avec 0 retrait en double.

### Cinq demandes S02

Les cinq POST utilisent le certificat de confiance, des contextes navigateur neufs distincts et une identité synthétique distincte, de première inscription. Envoyer en série dans les 30 secondes précédant R, worker sync arrêté. Mesurer chaque réponse complète et son statut. Attendre **1 job chiffré dû à 0 tentative par demande**, **0 nouvelle session et 0 appel portail** avant R, puis **1 résultat dans le navigateur lié** par demande. Vérifier un seul import PASS et le passage HUB/CAS par demande après R via les doublures. Consommer le premier résultat seulement après avoir vérifié le refus depuis un autre navigateur, puis vérifier le refus du rejeu. La première demande sert aussi de preuve de rétablissement du 202 après le cas 503.

| ID de corrélation | Compte synthétique | Contexte | Effet attendu après R |
| --- | --- | --- | --- |
| S02-01 | `login-01@example.test` | navigateur 01 | 1 import et 1 session, avec vérification du lien au navigateur et du refus du rejeu. |
| S02-02 | `login-02@example.test` | navigateur 02 | 1 import et 1 session. |
| S02-03 | `login-03@example.test` | navigateur 03 | 1 import et 1 session. |
| S02-04 | `login-04@example.test` | navigateur 04 | 1 import et 1 session. |
| S02-05 | `login-05@example.test` | navigateur 05 | 1 import et 1 session. |

Rapprocher chaque ID avec l’identifiant du job dans les preuves expurgées. Les tickets, cookies et clés restent hors de la fiche et du registre de preuves.

### Registre post-dump et exceptions S08

Dans F, ouvrir le registre au scellement et le fermer à la quiescence effective. Comparer d’abord la restauration au témoin intégral, puis appliquer les décisions suivantes avant de redémarrer les consommateurs.

| Identifiant | Entrée ou effet post-dump | Traitement 0029 et preuve attendue |
| --- | --- | --- |
| `phase13-synthetic-note` | PASS `FIX101`, 14 → 15/20 | Préserver. Rejouer le changement sous 0029 et vérifier le résultat **15/20**, avec le second rejeu sans nouvelle modification. |
| `fixture-pending` | 1 effet Telegram déjà émis sur le candidat F | Préserver la concordance de l’effet. Rapprocher l’entrée restaurée, avec **1 puis 0** mise à jour et compteur d’envoi inchangé à **1**. |
| `phase13-0032-only-login` | Exception 1, `imt_login` synthétique, `queued`, 0 tentative, `available_at = T0 + 3 600 s` | Abandon proposé après preuve de 0 effet dû et de 0 effet observé. 0 ligne correspondante en 0029. |
| `phase13-0032-only-telegram` | Exception 2, `telegram_test` synthétique, `pending`, 0 tentative, `available_at = T0 + 3 600 s` | Abandon proposé après preuve de 0 effet dû et de 0 effet observé. 0 ligne correspondante en 0029. |

Fermer l’admission et déclarer l’échec si une autre écriture ou un effet reste sans traitement vérifiable. Le journal VM historique sépare la note à préserver des deux exceptions à la ligne 3243. Le rapprochement est documenté à la ligne 3330. [Compte rendu VM](../phase13-qualification/RESULTAT.md#qualification-vm-hors-ligne-depuis-da01212)

### Repères du déclencheur S09

| Repère | Condition ou témoin à consigner | UTC et référence |
| --- | --- | --- |
| Préparation F | Dump vérifié, modifications S08 inscrites, envoi unique candidat attesté, stade prêt pour la simulation. | ___ |
| R simulé | Repère fictif précédant le démarrage des workers dans le scénario de déclenchement. Inscrire les états dus fictifs et le temps monotone de scénario à 0 s. | ___ |
| D, R simulé + 120 s | Simuler au seuil strict une reprise encore incomplète, avec statut métier terminal ou rapprochement dû manquant. Le responsable nommé horodate le déclenchement effectif et démarre S07. | ___ |
| Fermeture et quiescence | Fermer admission et socket, arrêter scheduler et consommateurs puis attester qu’aucune écriture ne reste en cours. Consigner l’heure de chaque action et clôturer le registre S08. | ___ |
| Dernier contrôle réussi | Arrêter S07 après témoin, santé 0029, reprise et bilan après scheduler, ou consigner l’échec au seuil applicable. | ___ |

Le délai de 120 s est simulé dans la chronologie de F. En cas d’échec réel dans le scénario nominal, appliquer l’arrêt et le nettoyage du dossier. Le journal historique donne un précédent de retour planifié à **07:04:17 UTC**, ligne 3305, après l’envoi Telegram, puis le marqueur de restauration de 8 s ligne 3430. [Compte rendu VM](../phase13-qualification/RESULTAT.md#qualification-vm-hors-ligne-depuis-da01212)

## Accords S01 à S09

Tous les seuils de ce tableau sont **à approuver**. Les valeurs historiques servent de repères. La colonne d’accord permet de référencer une décision signée ou un amendement daté à la proposition.

| ID | Proposition soumise à accord | Repère | Nom | Date UTC | Référence |
| --- | --- | --- | --- | --- | --- |
| S01 | Migration **≤ 120 s par révision et ≤ 300 s au total** jusqu’à lecture de 0032. Arrêt si révision inattendue, témoin divergent ou contrat SQL en échec. | Affichage VM **1 / 0 / 0 s** à la seconde entière. Budgets du support **120 / 300 s**. | ___ | ___ | ___ |
| S02 | Les cinq demandes inscrites, chacun des cinq 202 en **≤ 5 s** de l’envoi à la réponse complète. Accepter chaque mesure et consigner le maximum. | **116 ms** et borne VM **5 s**. | ___ | ___ | ___ |
| S03 | Approuver les effectifs exacts, plafonds, échéances, calculs d’âge et fenêtres chiffrés ci-dessus, y compris le cycle scheduler et les deux bilans sans actif dû. | Jobs terminaux et effet Telegram unique après scheduler. Les maxima et fenêtres du manifeste sont proposés. | ___ | ___ | ___ |
| S04 | Reprise **strictement < 120 s** entre le repère précédant les workers et les résultats métier terminaux avec rapprochement. Calendrier `last_status=success`. Observer l’unicité ensuite selon S03. | **5 et 6 s** sur la VM, avec contrôle historique après scheduler. | ___ | ___ | ___ |
| S05 | **0 erreur inattendue** du premier contrôle au nettoyage. Arrêt immédiat sur échec de contrôle, perte de quiescence ou violation d’un invariant. Consigner comme attendus les refus TLS sans certificat ou avec un certificat non approuvé, HTTP 503 sans clé, ticket hors navigateur/rejeu 404, origine/CSRF 403 et refus SQL explicitement catalogués. Vérifier codes, effets nuls et états par référence au dossier. | Refus prévus vérifiés et échecs historiques distincts. | ___ | ___ | ___ |
| S06 | Dump scellé depuis **≤ 300 s** au départ de chaque migration, avec quiescence continue et zéro écriture de l’état sauvegardé. | Environ **0,32 s** entre trace de l’empreinte et premier marqueur d’upgrade. Le plafond est proposé. | ___ | ___ | ___ |
| S07 | Retour global **≤ 300 s**, de D au dernier contrôle, dont la reprise et le bilan scheduler. Mesurer aussi le temps de restauration du dump seul. | **9 et 8 s** et borne VM **300 s**, selon le protocole historique. | ___ | ___ | ___ |
| S08 | **0 perte sauvegardée, métier ou d’effet dû**, rapprochement de toutes les écritures et effets, **2 exceptions techniques au maximum**, uniquement celles du registre. | Témoin, note rejouée, rapprochement **1 puis 0**, deux exceptions historiques. | ___ | ___ | ___ |
| S09 | Simuler une reprise encore incomplète à **120 s** dans F et approuver les repères, l’ordre des actions et le responsable habilité. | Retour planifié historique à **07:04:17 UTC**. Le seuil simulé reste à approuver. | ___ | ___ | ___ |

## Statut des contrôles

| Contrôle | Statut |
| --- | --- |
| C01 | NON EXÉCUTÉ |
| C02 | NON EXÉCUTÉ |
| C03 | NON EXÉCUTÉ |
| C04 | NON EXÉCUTÉ |
| C05 | NON EXÉCUTÉ |
| C06 | NON EXÉCUTÉ |
| C07 | NON EXÉCUTÉ |
| C08 | NON EXÉCUTÉ |
| C09 | NON EXÉCUTÉ |
| C10 | NON EXÉCUTÉ |
| C11 | NON EXÉCUTÉ |
| C12 | NON EXÉCUTÉ |
