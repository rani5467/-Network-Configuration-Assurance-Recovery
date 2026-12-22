# Règles de conformité, audit de sécurité et preuves

## 1. Rôle des deux moteurs

Le projet possède deux traitements Python différents qui ne doivent pas être présentés comme un moteur unique :

- **Network Compliance** : compare les paramètres ciblés d’un snapshot Oxidized/Git avec l’état attendu décrit par le Network Intent.
- **Security Audit** : analyse des fichiers de configuration Cisco IOS déposés localement dans audit/input/.

Dans la version actuelle, Security Audit ne lit pas automatiquement le dépôt Oxidized et ne se connecte pas directement aux équipements. Ces deux moteurs produisent des résultats de périmètre différent.

## 2. Network Compliance

Le moteur est défini dans validation/engine/validator.py. Il utilise le Network Intent comme référence et récupère un snapshot de configuration via validation/sources/oxidized_git.py.

### NET-004 — Trunk Mode

Vérifie que l’interface comprise dans le périmètre est configurée dans le mode Trunk attendu. Une interface absente ou une configuration impossible à interpréter ne doit pas être présentée comme conforme.

### NET-005 — Trunk Allowed VLANs

Compare la liste effective des VLAN autorisés sur l’interface avec la liste définie dans le Network Intent. Le parser IOS traite les formats simples de listes et de plages.

### NET-006 — Native VLAN

Vérifie que le Native VLAN configuré correspond à la valeur attendue dans l’Intent.

Le rapport est généré à partir d’une révision Git unique et horodatée. Il contient des métadonnées de provenance, les équipements/interfaces examinés, les statuts et les détails.

## 3. Security Audit

Le moteur audit/security_audit.py lit les fichiers de configuration IOS locaux fournis dans audit/input/. Les contrôles actuellement présents comprennent :

| Contrôle | Paramètres examinés |
|---|---|
| SSH_VERSION | Présence explicite de SSH version 2 ou détection de SSH version 1 |
| VTY_TRANSPORT | Transport autorisé sur les lignes VTY ; Telnet ou transport non restreint |
| VTY_AUTHENTICATION | Méthode `login local` ou validation du `login authentication <list>` référencé sur les lignes VTY |
| AAA_CONFIGURATION | Présence de `aaa new-model`, définition des listes AAA login et rejet d’une méthode `none` |
| VTY_TIMEOUT | Délai d’inactivité EXEC, seuil défini dans le code à 10 minutes |
| CON_AUTHENTICATION | Authentification déclarée sur la ligne console |
| AUX_AUTHENTICATION | Authentification déclarée sur la ligne AUX |
| LOCAL_USER_SECRET | Vérification de chaque compte local : Type 8/9 accepté par la politique du prototype, Type 5 en revue manuelle, champ `password` ou Type 0 en échec |
| ENABLE_SECRET | Présence d’un enable secret |
| MANAGEMENT_VLAN | Présence de l’interface SVI de gestion et vérification partielle du VLAN |
| TRUNK_VLAN_RESTRICTION | Présence et interprétation d’une liste explicite de VLAN autorisés |
| SNMP_SECURITY | Détection des communautés v1/v2c dans la configuration et vérification des protocoles de chaque utilisateur via la sortie opérationnelle `show snmp user` (SHA + AES exigés par la politique du prototype) |
| HTTP_MANAGEMENT | Détection du serveur HTTP non chiffré |
| LOGGING | Détection d’un serveur Syslog distant ou d’une journalisation locale |
| ACL_POLICY | Présence d’ACL et détection d’au moins un point d’application |

Le contrôle AAA vérifie que la liste référencée existe, que `aaa new-model` est actif et que la liste ne contient pas `none`. Il ne vérifie pas la disponibilité d’un serveur TACACS+/RADIUS. Le contrôle SNMPv3 ne déduit pas la présence des utilisateurs depuis `running-config` : IOS peut ne pas afficher complètement ces informations. Pour chaque équipement, capturer `show snmp user` et enregistrer sa sortie dans `audit/evidence/<device>.show-snmp-user.txt`. Sans cette preuve, le résultat reste `MANUAL_REVIEW`. Les types 8 et 9 sont acceptés comme politique du prototype ; vérifier leur prise en charge sur l’image IOS cible avant déploiement.

Ces contrôles sont ciblés. Ils ne remplacent pas un audit exhaustif, un contrôle dynamique de l’équipement ou une vérification de la robustesse réelle de chaque secret.

## 4. Interprétation des statuts

| Statut | Signification |
|---|---|
| PASS | Les éléments examinés satisfont le contrôle précis |
| FAIL | Une condition non conforme a été détectée |
| MANUAL_REVIEW | Une vérification humaine est nécessaire |
| NOT_APPLICABLE | Le contrôle ne s’applique pas à l’élément examiné |
| UNKNOWN | Les données sont absentes ou insuffisantes |
| UNSUPPORTED | Le format ou le cas n’est pas pris en charge |

Un statut PASS concerne uniquement la règle évaluée. Il ne signifie pas que l’équipement est entièrement sécurisé ou que son fonctionnement opérationnel a été prouvé.

## 5. Sources de preuve

- **Network Compliance :** révision Git, identifiant de blob, dernier changement et snapshot chargé depuis Oxidized.
- **Security Audit :** fichier IOS local et, pour SNMPv3, sortie distincte de la commande live `show snmp user` ; la sortie est conservée localement dans `audit/evidence/` et n’est pas publiée.
- **GNS3 Discovery :** métadonnées du projet, nœuds, ports et liens à la date de la requête.
- **Configuration Diff :** deux révisions Git et nombre de valeurs reconnues puis masquées.
- **Recovery Assistant :** chemins des fichiers comparés et empreintes SHA-256.

Un snapshot sauvegardé n’est pas une lecture en direct de l’équipement. Des métadonnées GNS3 ne prouvent pas la disponibilité réelle d’un lien.

## 6. Écart de politique VLAN à résoudre

L’exemple de Network Intent définit, pour les trunks du périmètre, les VLAN autorisés [10, 20, 99, 999]. Le moteur Security Audit contient actuellement la constante EXPECTED_TRUNK_VLANS = {10, 20, 99}.

Ces politiques ne sont pas identiques. L’écart doit être résolu avant de présenter les deux résultats comme une vérification d’une politique unique. Une amélioration consiste à lire une politique VLAN commune depuis un fichier de référence contrôlé.

## 7. Limites du moteur d’audit

- l’audit de configuration lit audit/input/ ; il ne se connecte pas directement aux équipements ;
- la vérification SNMPv3 utilise une sortie `show snmp user` capturée manuellement et n’est pas encore collectée automatiquement ;
- il n’est pas alimenté automatiquement par Oxidized ;
- une commande présente dans un fichier ne prouve pas toujours que le paramètre est opérationnel ;
- la présence d’une ACL ne prouve pas que les règles sont correctes ;
- la présence d’un secret ne mesure pas sa robustesse ;
- les paramètres HTTPS ne valident pas à eux seuls tous les paramètres TLS.

## 8. Configuration Diff et masquage des secrets

Le service nca_platform/services/configuration_diff.py applique des motifs de masquage à plusieurs catégories de valeurs sensibles avant de construire le diff. Il limite également la taille des configurations et la longueur du résultat.

Les limites :
- les expressions régulières ne couvrent pas nécessairement toutes les syntaxes propriétaires ;
- le masquage doit être testé avec des exemples synthétiques représentatifs ;
- les configurations originales et les rapports restent sensibles même si une partie du diff est masquée.

Ne pas considérer le masquage comme une autorisation de publier des configurations réelles.

## 9. Tests à réaliser et preuves à conserver

Le dossier audit/tests/ contient une suite ciblée de 8 tests avec des fixtures positives et négatives pour SNMPv3, les comptes locaux et AAA. Lancer : `python3 -m unittest discover -s audit/tests -v`. Le package validation/tests/ ne contient toujours pas de tests unitaires réels. Les scénarios complémentaires suivants restent à ajouter et à consigner :

1. pour chaque règle NET, un cas conforme, un cas non conforme et un cas incomplet ;
2. étendre les tests Security Audit aux autres catégories de contrôle, au-delà de SNMPv3, des comptes locaux et d’AAA ;
3. cas avec syntaxes IOS non prises en charge afin de vérifier le statut de revue ;
4. tests de diff avec secrets synthétiques et vérification du masquage ;
5. test d’absence de snapshot et de mapping incorrect ;
6. test Recovery Assistant avec baseline/current, contrôle des SHA-256 et absence de déploiement ;
7. tests de rapprochement entre liens attendus et liens GNS3 découverts.

Conserver pour chaque test : identifiant, préconditions, entrée expurgée, résultat attendu, résultat observé, statut, date et référence de la preuve.

## 10. Principes de sécurité opérationnelle

1. Tester d’abord sur GNS3 ou sur des configurations synthétiques.
2. Ne jamais committer de configurations réelles ou de secrets.
3. Protéger les paramètres GNS3 et les mappings locaux.
4. Conserver des permissions restrictives sur les rapports.
5. Examiner MANUAL_REVIEW, UNKNOWN et UNSUPPORTED ; ne pas les convertir en succès.
6. Ne jamais appliquer une restauration sans revue et approbation explicites.
7. Après une modification autorisée, effectuer une nouvelle sauvegarde Oxidized et une vérification opérationnelle.
