# Phase 1.3 — Dossier de recette isolée

**NO-GO. Préparation documentaire depuis `ac6d294e63a2ecc48a43c3f35a4bcb9591cf1a46`. Recette non exécutée, seuils non approuvés.** Aucun accès à la production ni déploiement. Le périmètre de ce dossier est un essai local sur données synthétiques. [Fiche de collecte](phase-1.3-collecte-preuves-cible.md) · [Matrice des écarts](phase-1.3-ecarts-cible.md) · [Décision de mise en service](phase-1.3-mise-en-service.md)

## Préparation et conditions d’entrée

1. Ouvrir une fiche d’essai avec identifiant, date UTC, périmètre, autorisation et référence de ce dossier. Renseigner les noms de l’opérateur et des responsables de validation, de surveillance, du retour arrière et de la mise en service. Faire dater l’approbation des seuils ci-dessous avant lancement.
2. Préparer une VM jetable avec systemd en PID 1, sans interface vers un réseau externe, un frontal de test et des doublures PASS, HUB, CAS, calendrier et Telegram sur la boucle locale. Prévoir deux clusters PostgreSQL isolés avec répertoires et sockets distincts. Consigner l’identité de la VM, les versions, les unités effectives et les écarts vis-à-vis du profil cible documenté. Vérifier l’absence de sorties externes et les destinations effectives avant de démarrer les services. Une identité ou une destination indéterminée arrête l’essai.
3. Utiliser le runtime historique `39b9e2e710c3e89f565c98ef60581f2b521bce44` au schéma 0029 et le candidat `0b48fe671913110a8701d79705599e320d3afc8e` au schéma 0032 comme références locales. Identifier les artefacts exacts, recalculer leurs SHA-256 et consigner les dépendances, l’image, la configuration rendue expurgée et le jeu de données. Vérifier la provenance, les empreintes et les droits dans l’image finale. Les preuves de l’essai VM historique servent de référence. [Support de qualification](../phase13-qualification/README.md) · [Compte rendu VM](../phase13-qualification/RESULTAT.md)
4. Préparer uniquement des comptes, résultats, clés et certificats synthétiques. Créer les profils et résultats hérités en 0029, les jobs `sync` et `calendar` et l’outbox Telegram, avec des entrées dues, futures et terminées selon les états permis. Fixer par identifiant les états, échéances, tentatives et effets attendus. Prévoir des écritures post-dump à rejouer ou à traiter selon la règle approuvée, dont une écriture métier et une entrée spécifique à 0032. Vérifier que le cas calendrier satisfait le validateur 0029 et mesurer le statut métier indépendamment du succès du job.

## Seuils et conditions à approuver avant essai

Les limites et mesures historiques VM sont indicatives pour les valeurs encore à approuver. La borne de reprise `< 120 s` reste impérative. Zéro perte de l’état sauvegardé, zéro effet dupliqué, zéro sortie externe et zéro fichier de capture sont des critères d’arrêt fixes.

| ID | Décision attendue | Mesure et déclenchement de l’arrêt | Repère VM | Approbation |
| --- | --- | --- | --- | --- |
| S01 | Durée maximale de migration par révision et pour la séquence complète (C07, C12). | Temps écoulé entre le début de chaque étape et la lecture de la révision attendue, plus le total du début de 0030 à la confirmation de 0032. Arrêt au seuil convenu ou à une révision inattendue. | Plafond à fixer. | À APPROUVER |
| S02 | Latence HTTP 202 maximale et règle d’échantillonnage (C11, C12). | Durée de l’envoi de la requête côté client à la réponse 202 sur le chemin mTLS. Documenter le nombre de mesures et la règle d’acceptation. | 116 ms observées, limite VM `≤ 5 s`. | À APPROUVER |
| S03 | Âge maximal des entrées dues et profondeur maximale par file (C08, C12). | Âge depuis l’échéance de la plus ancienne entrée due, comptages des états par file, relevés avant migration, à la reprise et après scheduler. Valider aussi la cadence et la fenêtre d’observation. | Limites à fixer. | À APPROUVER |
| S04 | Borne opérationnelle de reprise si plus stricte et repères de mesure (C08, C12). | Du repère juste avant le démarrage des workers jusqu’aux états métier terminaux et au rapprochement des effets dus. Vérifier ensuite leur unicité après scheduler. Arrêt à `120 s` ou plus tôt selon la limite approuvée. | 6 s observées, borne stricte `< 120 s`. | À APPROUVER |
| S05 | Budget d’erreurs, échecs critiques et fenêtre d’observation (C12). | Compter par étape les erreurs inattendues de service, HTTP, SQL et jobs. Énumérer les erreurs qui imposent un arrêt immédiat. Identifier les refus attendus de la recette séparément. | Limites à fixer. | À APPROUVER |
| S06 | Fraîcheur maximale du dump pré-migration (C09). | Âge depuis la fin du dump scellé jusqu’au début de la migration et absence de changement de l’état sauvegardé pendant la quiescence. | Limite à fixer. | À APPROUVER |
| S07 | Durée maximale de restauration globale (C09, C10, C12). | Du déclenchement du retour au dernier contrôle réussi, avec restauration, témoin, santé du runtime 0029, rapprochement et reprise. Relever aussi la durée de restauration du dump seul. | 8 s observées, limite VM `≤ 300 s`. | À APPROUVER |
| S08 | Perte admissible et traitement des écritures post-dump (C10). | Fixer les catégories d’écritures à préserver, la fenêtre et le volume de perte admissibles. Comparer le registre au résultat restauré et vérifier le rejeu sans doublon. Zéro perte de l’état sauvegardé. | Hors état sauvegardé, limites à fixer. | À APPROUVER |
| S09 | Déclencheurs du retour arrière et personne habilitée (C10, C12). | Nommer le responsable habilité et définir l’événement à simuler. À l’horodatage du déclenchement, fermer l’admission et arrêter scheduler et consommateurs. | À décider avant essai. | À APPROUVER |

Pour chaque ligne, conserver ID, valeur et unité ou condition, comparateur, fenêtre et population mesurées, responsable, date UTC et référence de l’accord. Une approbation absente ou ambiguë suspend le lancement.

## Séquence de recette

| Étape | Contrôles | Exécution future dans la VM isolée et preuve à produire |
| --- | --- | --- |
| A. Identifier le départ et les artefacts | C01, C02, C12 | Vérifier le SHA 0029 exécuté, la révision lue sur le cluster de test et les manifestes de départ et du candidat. Préparer le registre horodaté et enregistrer les approbations. |
| B. Sceller l’état de départ | C07, C09 | Fermer l’admission et son socket d’activation, arrêter les planifications, terminer ou rendre récupérables les travaux en cours, puis arrêter les services d’écriture. Vérifier l’absence de transactions d’écriture. Sceller le témoin par comptages et empreintes logiques. Prendre puis vérifier le dump pré-migration et l’associer au SHA de départ, à PostgreSQL, au schéma et au cluster. |
| C. Migrer et contrôler l’intégrité | C07 | Sur le cluster de départ identifié, relever durée, code de sortie et révision aux étapes 0030, 0031 et 0032. Sous quiescence, comparer l’état hérité au témoin. Vérifier les contrats SQL 0032 pour TAF, historique et provenance des imports, scores, jobs et outbox. Conserver les résultats et les SQLSTATE des refus attendus. |
| D. Vérifier le runtime candidat | C03, C04, C05, C06, C11 | Démarrer le web avec admission réservée à la recette. Vérifier ses montages natifs et ses droits, le filtrage IPv4/IPv6, le socket Unix et son alias, puis l’écoute héritée et les trois cas mTLS. Couper la source de clé publique synthétique et vérifier le 503, ses effets nuls, la session existante et la déconnexion avec CSRF, puis rétablir le 202. Pour le parcours nominal, laisser le worker sync arrêté jusqu’à la preuve du 202, du chiffrement du job et de l’absence de session et d’appel portail. Après démarrage du worker, vérifier ses droits sur les clés, les échanges avec les doublures, l’import PASS HTML4.0 et la reprise HUB/CAS. Vérifier le refus du ticket depuis un autre navigateur, son premier usage réussi dans le navigateur lié et le refus du rejeu, ainsi que les refus CSRF attendus. Conserver le statut de chaque cas et l’ordre des essais sous identifiants synthétiques, sans valeur de ticket ni jeton. Comparer les réglages et les fichiers de capture avant et après le parcours. |
| E. Reprendre les files et observer le scheduler | C08, C12 | Chronométrer la reprise à partir du repère précédant le démarrage des workers. Relever âge, profondeur, tentatives, délais et statuts métier, dont `last_status=success`. Rapprocher l’outbox des effets dans la doublure Telegram, puis démarrer le scheduler après les vérifications de santé et des effets. Relever les compteurs avant et après scheduler et vérifier un seul effet Telegram ainsi que le rapprochement en 1 puis 0 mise à jour pour le cas prévu. |
| F. Simuler le retour arrière | C09, C10 | Enregistrer les écritures synthétiques post-dump et simuler le déclencheur approuvé. Garder l’admission fermée et les consommateurs arrêtés. Vérifier le dump et restaurer dans le second cluster vide, contrôler la révision 0029 puis comparer au témoin. Rapprocher les écritures et effets, traiter les entrées restaurées correspondant à des effets déjà produits, puis redémarrer le runtime 0029 compatible sur ce seul cluster. Vérifier santé, parcours de recette et reprise sans doublon. Arrêter le chronomètre au dernier contrôle réussi. |
| G. Clore l’essai | C12 | En cas de réussite ou d’arrêt, consigner le résultat et le dernier contrôle atteint. Arrêter les services et la VM de recette et vérifier le retrait des ressources temporaires, dont les overlays. Conserver la preuve de nettoyage. |

Les étapes D et E partagent le même démarrage des workers. Noter le repère de reprise avant le premier démarrage concerné et relever les états de file dès ce repère. Un essai qui échoue à un critère de la fiche ou à un seuil approuvé s’arrête au contrôle concerné, garde l’admission fermée et passe au nettoyage. La simulation de retour arrière de l’étape F part d’un scénario préparé et d’un dump vérifié.

## Registre initial

Reporter les observations de recette et leurs preuves expurgées dans le modèle de la fiche de collecte. Chaque preuve porte l’ID du contrôle et de l’essai, l’heure UTC et une référence avec SHA-256. Conserver le manifeste, les seuils approuvés, les comptages, les résultats et la chronologie des arrêts. Garder les dumps synthétiques et les clés à part des preuves, dans l’espace temporaire de recette.

| ID | Étape | Portée de l’observation | Statut recette |
| --- | --- | --- | --- |
| C01 | A | Départ 0029 de la VM. Le SHA et le schéma effectifs de la cible restent à confirmer. | NON EXÉCUTÉ |
| C02 | A | Provenance des artefacts exacts utilisés en recette. | NON EXÉCUTÉ |
| C03 | D | Profil de la VM et droits sur les clés synthétiques. | NON EXÉCUTÉ |
| C04 | D | Cloisonnement, socket Unix et flux locaux. | NON EXÉCUTÉ |
| C05 | D | Chaîne mTLS et trois résultats côté frontal de test. | NON EXÉCUTÉ |
| C06 | D | Admission dégradée et capture dans la VM. | NON EXÉCUTÉ |
| C07 | B, C | Témoin et contrats SQL sur données synthétiques héritées. | NON EXÉCUTÉ |
| C08 | E | États métier et effets rapprochés dans les doublures. | NON EXÉCUTÉ |
| C09 | B, F | Applicabilité et restauration du dump synthétique sur le second cluster. | NON EXÉCUTÉ |
| C10 | F | Retour simulé et traitement des écritures et effets synthétiques post-dump. | NON EXÉCUTÉ |
| C11 | D | Parcours sur doublures et navigateur. Compatibilité réelle des portails à établir et flux PASS structuré toujours indéterminé. | NON EXÉCUTÉ |
| C12 | A, E, G | Approbations, mesures, nettoyage et bilan de recette. Décision de mise en service distincte. | NON EXÉCUTÉ |

Le bilan de recette portera sur l’artefact, le profil et les données de l’essai. La clôture des écarts cible reste soumise à des preuves datées dans un cadre autorisé et à une décision explicite du responsable de mise en service. **NO-GO maintenu.**
