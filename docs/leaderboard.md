# Leaderboard facultatif

## Règles de calcul

Le leaderboard contient deux classements distincts dans la même section :

- GPA sur 4, pondéré par les crédits ECTS de chaque UE ;
- moyenne générale sur 20, pondérée par les mêmes crédits ECTS.

Le calcul repart des notes brutes synchronisées depuis PASS. Les intitulés, semestres, grades et ECTS sont importés depuis le tableau étudiant COMPETENCES avec la même session CAS ; la colonne des crédits tentés/alloués est utilisée afin qu'une UE non validée conserve son vrai coefficient. Le grade COMPETENCES est prioritaire pour le GPA. Lorsqu'il est absent, le grade est calculé depuis la moyenne PASS ; une UE validée après rattrapage reçoit `E`, soit `2,5` points GPA, et reste bien comptée comme validée. Les grades `FX` et `F` signalent au contraire un rattrapage requis, avec `0` ECTS validé. Les notes manuelles et leurs éventuelles modifications ne sont jamais utilisées. Toutes les UE PASS doivent disposer d'un nombre d'ECTS officiel strictement positif avant l'inscription.

À l'activation, seule la dernière génération complète d'ECTS officiels COMPETENCES devient la base des deux scores publics. Les anciennes valeurs manuelles sont ignorées par l'interface et les calculs. Aucune validation manuelle n'est nécessaire et la publication commence immédiatement. Une nouvelle génération COMPETENCES complète renouvelle automatiquement la base ; si elle devient incomplète pour les UE PASS, le profil est retiré sans cooldown et devra consentir de nouveau après une synchronisation valide. L'administrateur peut aussi relancer explicitement cette copie avec un motif. La migration retire tous les anciens profils actifs et révoque leur ancien consentement, tout en conservant le cooldown des utilisateurs qui s'étaient déjà retirés.

Les égalités utilisent un rang dense : deux scores identiques ont le même rang et le rang suivant est incrémenté de un. Aucun nombre minimal de participants n'est requis.

## Classification

Le prénom, le nom, le campus courant, le cursus de primo-inscription et la date prévisionnelle de sortie sont extraits individuellement de `Ma fiche` dans PASS à l'inscription, lorsqu'une valeur manque, sur demande administrateur ou après 30 jours. Rennes, Brest et Nantes sont reconnus explicitement ; un libellé de campus différent reste classé dans `autre`. Le cursus reconnaît notamment `FIP`, `FIT`, `FIL` et `FISE`, avec un libellé générique contrôlé en repli. L'année de la date de sortie devient l'année de promotion.

Ces valeurs officielles ne sont pas modifiables par l'étudiant. Une icône d'information l'oriente vers l'administrateur en cas d'erreur ; seul ce dernier peut corriger la classification académique de manière motivée et auditée. L'identité nominative est rafraîchie depuis PASS et n'est jamais remplacée par un pseudonyme.

Le classement est strictement séparé par couple `cursus + promotion`. Le campus est uniquement un filtre à l'intérieur de ce segment. Ces attributs ne figurent pas dans les lignes publiques et ne sont pas renvoyés comme champs d'un autre participant.

## Vœux TAF déclaratifs

Chaque participant dispose d'une page **Mes vœux de TAF**. La liste est facultative : zéro vœu est un état valide, et les dix options canoniques sont toujours présentées, séparées en **Cœur de métier** et **Complémentaires**, avec le campus Rennes ou Brest comme métadonnée informative. Le campus étudiant et le lieu de l'entreprise ne limitent jamais la sélection et aucun TAF n'est automatiquement favorisé.

Les codes persistés sont `NetCloud`, `ILSD`, `OPE`, `STAR`, `Cyber`, `COUAD`, `SEH`, `Dasci`, `HEALTH` et `TERO`. Chaque code ne peut apparaître qu'une fois par participant ; `V1`, `V2`, `V3` et les positions suivantes sont l'ordre volontaire enregistré. Le serveur valide la liste entière et la remplace en une seule transaction, puis renvoie l'ordre canonique.

Le classement conserve son calcul et sa présentation existants. Une ligne avec déclaration affiche un aperçu `V1 · CODE` et un volet accessible permet de lire la liste complète ; une ligne sans déclaration affiche `Aucun vœu renseigné`. Les filtres TAF s'ajoutent aux filtres existants avec les portées **V1 seulement**, **Top 3** et **Tout vœu**. Le panneau **Tendances TAF** affiche, pour chaque option, le campus, le nom complet et les trois compteurs de déclarations. Une carte ouvre le même classement filtré : les participants sont ordonnés par leur rang actuel et la position de leur vœu est indiquée.

> Déclarations indicatives des participants au classement. Elles ne constituent pas les vœux officiels ni une affectation IMT Atlantique.

La table `taf_preferences` est additive et appartient au compte participant. Elle utilise le code canonique, le rang, les dates de création/mise à jour, une clé d'appartenance au compte et une contrainte d'unicité par compte et rang. La migration `0030` n'altère aucune colonne ni donnée du classement existant ; les anciennes versions de l'application ignorent cette table et restent compatibles avec le schéma ajouté.

## Confidentialité

La section est visible par défaut, mais aucun classement, rang ou compteur n'est accessible sans participation volontaire.

À l'activation :

1. son prénom, son nom, son campus, son cursus et sa promotion officiels PASS doivent être disponibles ;
2. elle accepte explicitement la publication immédiate de son identité nominative, de ses deux scores, de sa date de dernière synchronisation réussie et de son état de fraîcheur auprès des participants déjà actifs ;
3. elle ne reçoit elle-même aucune donnée du classement pendant 48 heures ;
4. après 48 heures, elle accède aux deux classements et à leurs filtres ;
5. le retrait et l'effacement restent disponibles immédiatement, y compris pendant le délai initial.

Le retrait masque immédiatement le profil à tous. Une réactivation est possible sans délai, mais elle publie de nouveau le profil et redémarre intégralement les 48 heures pendant lesquelles l'étudiant ne voit aucun classement, rang ni nombre de participants. L'effacement distinct est lui aussi immédiat : il supprime le consentement et les données propres au leaderboard sans supprimer le compte, l'identité officielle ni les notes. Une suppression complète du compte est également disponible auprès de l'administrateur. Les sauvegardes chiffrées suivent leur cycle normal de rétention ; les données effacées ne réapparaissent pas dans la base active.

La réponse publique d'une ligne est limitée à :

```json
{
  "rank": 1,
  "official_name": "Camille Dupont",
  "score": 3.8,
  "verified_at": "2026-07-18T17:30:00Z",
  "freshness": "current",
  "is_self": false,
  "taf_wishes": []
}
```

La fraîcheur vaut `current` après une synchronisation réussie. Lorsqu'une nouvelle note est détectée pour un autre participant du même cursus et de la même promotion, les profils concernés passent en `recommended` pendant une grâce de 72 heures, puis en `stale` s'ils ne se sont pas actualisés. Une vérification vieille de 30 jours devient également `stale`. Le profil reste alors visible pour respecter le consentement de publication, mais son rang devient `null` et il est placé après les profils classés. Le nombre d'UE et les ECTS ne sont jamais publiés dans une ligne.

## Administration

Le portail `/admin` n'est référencé dans aucune navigation étudiante. Son API exige simultanément :

- une identité `X-BotNote-Client-Identity` appartenant à `BOTNOTE_ADMIN_ALLOWED_IDENTITIES` ;
- une connexion provenant du proxy mTLS de confiance ;
- des identifiants administrateur distincts ;
- une session et un jeton CSRF dédiés, liés à l'identité réseau exacte ;
- le remplacement obligatoire du mot de passe initial.

Une requête depuis le LAN ou une autre identité reçoit `404`, y compris pour l'état de session. Les actions sensibles exigent un motif lorsque nécessaire et sont enregistrées dans `admin_audit_logs`, limité aux 10 000 entrées les plus récentes.

Le portail permet de désactiver/réactiver un compte, révoquer sessions web, session PASS/HUB, tokens et passkeys, supprimer un token ciblé, déclencher une synchronisation PASS motivée, relire la fiche PASS, lever un cooldown d'authentification, corriger explicitement campus/cursus/promotion, actualiser avec motif les ECTS utilisés par le classement, suspendre/restaurer/retirer une publication, lever le délai de consultation initial, effacer les données leaderboard et supprimer définitivement un compte. Les suppressions irréversibles exigent un motif et la confirmation littérale `SUPPRIMER`.

La section PASS de l'administration expose des agrégats sur 24 heures, 7 jours ou 30 jours : volumes, requêtes réelles, latences, réutilisation SSO, lectures de profil, refus et classes d'erreur. Un observatoire privé liste aussi, pour le support, l'état de session de chaque compte, son échéance, sa dernière utilisation et la santé PASS/HUB, sans mot de passe ni valeur de cookie. Les références HMAC ne sont jamais renvoyées. Une sonde contrôlée exige un compte et un motif audité.

## Exploitation

Avant toute migration de production, créer et vérifier un dump PostgreSQL ainsi qu'un `vzdump` du LXC. Après migration :

1. amorcer l'administrateur avec `botnote admin-bootstrap` ;
2. lire le fichier initial uniquement via une session SSH privilégiée ;
3. se connecter par Tailscale et changer immédiatement le mot de passe ;
4. supprimer le fichier initial ;
5. vérifier le `404` admin depuis le LAN et l'accès depuis l'identité autorisée ;
6. exécuter les scénarios d'attente, retrait, réactivation et égalité dense.

Le downgrade `0003 -> 0002` détruit les tables de classement et d'administration. La révision `0004` ajoute le consentement d'actualisation automatique ; la révision `0006` ajoute les promotions officielles, passkeys et protections PASS ; la révision `0007` ajoute l'identité officielle et révoque les anciens consentements pseudonymes avant toute publication nominative ; la révision `0009` remplace la validation ECTS manuelle, révoque les consentements antérieurs au nouveau modèle de publication et retire les anciens profils actifs ; la révision `0010` ajoute la provenance et la fraîcheur des métadonnées UE officielles ; la révision `0011` ajoute le code officiel, le semestre, le grade et les crédits obtenus COMPETENCES, puis restaure les valeurs PASS brutes comme seules valeurs officielles affichées ; la révision `0012` efface les anciens délais de réinscription devenus obsolètes. En production, préférer un rollback applicatif avec la base laissée à sa révision courante, ou restaurer intégralement le dump pré-release.
