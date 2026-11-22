# Phase 1.3 — Dossier de recette isolée

La recette s’exécute sur une VM locale et des données synthétiques. Les seuils et le jeu de données figurent dans le [manifeste S01 à S09](phase-1.3-fiche-approbation-recette-isolee.md).

## Préparation et conditions d’entrée

1. Journaliser automatiquement l’identifiant de l’essai, son horodatage et les versions des artefacts.
2. Préparer une VM jetable avec systemd en PID 1, sans interface vers un réseau externe, un frontal de test et des doublures PASS, HUB, CAS, calendrier et Telegram sur la boucle locale. Prévoir deux clusters PostgreSQL isolés avec répertoires et sockets distincts. Consigner l’identité de la VM, les versions, les unités effectives et les écarts vis-à-vis du profil cible documenté. Vérifier l’absence de sorties externes et les destinations effectives avant de démarrer les services. Une identité ou une destination indéterminée arrête l’essai.
3. Utiliser le runtime historique `39b9e2e710c3e89f565c98ef60581f2b521bce44` au schéma 0029 et le candidat `0b48fe671913110a8701d79705599e320d3afc8e` au schéma 0032 comme références locales. Identifier les artefacts exacts, recalculer leurs SHA-256 et consigner les dépendances, l’image, la configuration rendue expurgée et le jeu de données. Vérifier la provenance, les empreintes et les droits dans l’image finale. Les preuves de l’essai VM historique servent de référence. [Support de qualification](../phase13-qualification/README.md) · [Compte rendu VM](../phase13-qualification/RESULTAT.md)
4. Préparer uniquement des comptes, résultats, clés et certificats synthétiques. Créer les profils et résultats hérités en 0029, les jobs `sync` et `calendar` et l’outbox Telegram, avec des entrées dues, futures et terminées selon les états permis. Fixer par identifiant les états, échéances, tentatives et effets attendus. Prévoir des écritures post-dump à rejouer ou à traiter selon S08, dont une écriture métier et une entrée spécifique à 0032. Vérifier que le cas calendrier satisfait le validateur 0029 et mesurer le statut métier indépendamment du succès du job.

## Conditions techniques

Appliquer les seuils du manifeste. Mesurer les durées au chronomètre monotone et horodater les preuves automatiquement. Arrêter l’essai sur perte de l’état sauvegardé, effet dupliqué, sortie externe ou fichier de capture.

## Séquence de recette

| Étape | Contrôles | Exécution dans la VM isolée et preuve à produire |
| --- | --- | --- |
| A. Identifier le départ et les artefacts | C01, C02, C12 | Vérifier le SHA 0029 exécuté, la révision lue sur le cluster de test et les manifestes de départ et du candidat. Journaliser les empreintes des artefacts. |
| B. Sceller l’état de départ | C07, C09 | Fermer l’admission et son socket d’activation, arrêter les planifications, terminer ou rendre récupérables les travaux en cours, puis arrêter les services d’écriture. Vérifier l’absence de transactions d’écriture. Sceller le témoin par comptages et empreintes logiques. Prendre puis vérifier le dump pré-migration et l’associer au SHA de départ, à PostgreSQL, au schéma et au cluster. |
| C. Migrer et contrôler l’intégrité | C07 | Sur le cluster de départ identifié, relever durée, code de sortie et révision aux étapes 0030, 0031 et 0032. Sous quiescence, comparer l’état hérité au témoin. Vérifier les contrats SQL 0032 pour TAF, historique et provenance des imports, scores, jobs et outbox. Conserver les résultats et les SQLSTATE des refus attendus. |
| D. Vérifier le runtime candidat | C03, C04, C05, C06, C11 | Démarrer le web avec admission réservée à la recette. Vérifier ses montages natifs et ses droits, le filtrage IPv4/IPv6, le socket Unix et son alias, puis l’écoute héritée et les trois cas mTLS. Couper la source de clé publique synthétique et vérifier le 503, ses effets nuls, la session existante et la déconnexion avec CSRF, puis rétablir le 202. Pour le parcours nominal, laisser le worker sync arrêté jusqu’à la preuve du 202, du chiffrement du job et de l’absence de session et d’appel portail. Après démarrage du worker, vérifier ses droits sur les clés, les échanges avec les doublures, l’import PASS HTML4.0 et la reprise HUB/CAS. Vérifier le refus du ticket depuis un autre navigateur, son premier usage réussi dans le navigateur lié et le refus du rejeu, ainsi que les refus CSRF attendus. Conserver le statut de chaque cas et l’ordre des essais sous identifiants synthétiques, sans valeur de ticket ni jeton. Comparer les réglages et les fichiers de capture avant et après le parcours. |
| E. Reprendre les files et observer le scheduler | C08, C12 | Chronométrer la reprise à partir du repère précédant le démarrage des workers. Relever âge, profondeur, tentatives, délais et statuts métier, dont `last_status=success`. Rapprocher l’outbox des effets dans la doublure Telegram, puis démarrer le scheduler après les vérifications de santé et des effets. Relever les compteurs avant et après scheduler et vérifier un seul effet Telegram ainsi que le rapprochement en 1 puis 0 mise à jour pour le cas prévu. |
| F. Simuler le retour arrière | C09, C10 | Enregistrer les écritures synthétiques post-dump et simuler le déclencheur S09. Garder l’admission fermée et les consommateurs arrêtés. Vérifier le dump et restaurer dans le second cluster vide, contrôler la révision 0029 puis comparer au témoin. Rapprocher les écritures et effets, traiter les entrées restaurées correspondant à des effets déjà produits, puis redémarrer le runtime 0029 compatible sur ce seul cluster. Vérifier santé, parcours de recette et reprise sans doublon. Arrêter le chronomètre au dernier contrôle réussi. |
| G. Clore l’essai | C12 | En cas de réussite ou d’arrêt, consigner le résultat et le dernier contrôle atteint. Arrêter les services et la VM de recette et vérifier le retrait des ressources temporaires, dont les overlays. Conserver la preuve de nettoyage. |

Les étapes D et E partagent le même démarrage des workers. Noter le repère de reprise avant le premier démarrage concerné et relever les états de file dès ce repère. Un essai qui échoue à un critère technique ou à un seuil s’arrête au contrôle concerné, garde l’admission fermée et passe au nettoyage. La simulation de retour arrière de l’étape F part d’un scénario préparé et d’un dump vérifié.

## Contrôles à relever

Reporter les observations de recette et leurs preuves expurgées dans le journal de recette. Chaque preuve porte l’ID du contrôle et de l’essai, l’heure UTC et une référence avec SHA-256. Conserver le manifeste, les seuils, les comptages, les résultats et la chronologie des arrêts. Garder les dumps synthétiques et les clés à part des preuves, dans l’espace temporaire de recette.

| ID | Étape | Portée de l’observation |
| --- | --- | --- |
| C01 | A | Départ 0029 de la VM. Le SHA et le schéma effectifs de la cible restent à confirmer. |
| C02 | A | Provenance des artefacts exacts utilisés en recette. |
| C03 | D | Profil de la VM et droits sur les clés synthétiques. |
| C04 | D | Cloisonnement, socket Unix et flux locaux. |
| C05 | D | Chaîne mTLS et trois résultats côté frontal de test. |
| C06 | D | Admission dégradée et capture dans la VM. |
| C07 | B, C | Témoin et contrats SQL sur données synthétiques héritées. |
| C08 | E | États métier et effets rapprochés dans les doublures. |
| C09 | B, F | Applicabilité et restauration du dump synthétique sur le second cluster. |
| C10 | F | Retour simulé et traitement des écritures et effets synthétiques post-dump. |
| C11 | D | Parcours sur doublures et navigateur. Compatibilité réelle des portails à établir et flux PASS structuré toujours indéterminé. |
| C12 | A, E, G | Mesures, nettoyage et bilan de recette. |

Le bilan porte sur les artefacts, le profil et les données de l’essai. Voir le [compte rendu](../phase13-qualification/RESULTAT.md#essai-isolé-depuis-e5c6347).

Une mise en service sur CT105 requiert une demande explicite du propriétaire et des preuves techniques propres à la cible, dont la vérification du point de départ réel et la restauration de sa sauvegarde. [Critères de mise en service](phase-1.3-mise-en-service.md)
