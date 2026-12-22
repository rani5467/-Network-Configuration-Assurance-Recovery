# Règles de validation, audit de sécurité et preuves

## 1. Network Compliance

Le moteur Network Compliance est déclaré dans `validation/engine/validator.py`. Il utilise le Network Intent comme référence et récupère le snapshot des configurations depuis Oxidized/Git.

### NET-004 — Trunk Mode

Vérifie que l'interface incluse dans le périmètre est configurée dans le mode Trunk attendu. Une interface absente ou dont la configuration ne peut pas être interprétée ne doit pas être présentée comme conforme.

### NET-005 — Trunk Allowed VLANs

Compare la liste effective des VLAN autorisés sur l'interface avec la liste définie dans le Network Intent. Les formats simples de listes et de plages VLAN sont traités par les fonctions du parseur IOS.

### NET-006 — Native VLAN

Vérifie que le Native VLAN configuré correspond à la valeur attendue dans l'Intent.

Le moteur applique les trois règles à chaque interface sélectionnée dans `intent/network_intent.json`. Le rapport est généré à partir d'une révision Git unique et horodatée.

## 2. Security Audit

Le moteur `audit/security_audit.py` analyse des configurations Cisco IOS sauvegardées. Les contrôles actuellement présents couvrent :

| Contrôle | Ce qui est examiné |
|---|---|
| SSH_VERSION | Présence explicite de SSH version 2 ou détection de SSH version 1 |
| VTY_TRANSPORT | Transport autorisé sur les lignes VTY ; Telnet ou transport non restreint |
| VTY_AUTHENTICATION | Méthode d'authentification des lignes VTY |
| VTY_TIMEOUT | Délai d'inactivité EXEC, avec un seuil de 10 minutes |
| CON_AUTHENTICATION | Authentification déclarée sur la ligne console |
| AUX_AUTHENTICATION | Authentification déclarée sur la ligne AUX |
| LOCAL_USER_SECRET | Utilisation de `secret` plutôt que d'un champ `password` et détection du type 5 |
| ENABLE_SECRET | Présence d'un `enable secret` |
| MANAGEMENT_VLAN | Présence de l'interface SVI de gestion et vérification partielle du VLAN |
| TRUNK_VLAN_RESTRICTION | Présence et interprétation d'une liste explicite de VLAN autorisés |
| SNMP_SECURITY | Détection des communautés SNMP et vérification de certains paramètres SNMPv3 |
| HTTP_MANAGEMENT | Détection du serveur HTTP non chiffré |
| LOGGING | Détection d'un serveur Syslog distant ou d'une journalisation locale |
| ACL_POLICY | Présence d'ACL et détection d'au moins un point d'application |

Ces contrôles sont des vérifications ciblées de configuration. Ils ne constituent pas un audit exhaustif de sécurité Cisco.

## 3. Interprétation des statuts

| Statut | Signification |
|---|---|
| `PASS` | Les éléments examinés satisfont le contrôle précis. |
| `FAIL` | Une condition non conforme a été détectée. |
| `MANUAL_REVIEW` | Les données ou la logique ne permettent pas une conclusion automatique fiable ; une personne doit vérifier. |
| `NOT_APPLICABLE` | Le contrôle ne s'applique pas à l'élément examiné. |
| `UNKNOWN` | Les données nécessaires ne sont pas disponibles ou sont insuffisantes. |
| `UNSUPPORTED` | Le format ou le cas rencontré n'est pas pris en charge. |

Un résultat `PASS` signifie uniquement que la règle correspondante a été satisfaite par les données analysées. Il ne prouve pas que l'équipement est entièrement sécurisé ni que son état opérationnel est correct.

## 4. Sources de preuve

- **Network Compliance** : révision Git, Blob ID, dernier changement enregistré et configuration chargée depuis Oxidized.
- **Security Audit** : fichier de configuration local et, pour certains contrôles, preuve de vérification manuelle facultative.
- **GNS3 Discovery** : métadonnées du projet GNS3, nœuds, ports et liens découverts à la date de la requête.
- **Recovery Assistant** : chemins des deux fichiers comparés et empreintes SHA-256.

Ne confondez pas une configuration sauvegardée avec une lecture en direct du périphérique.

## 5. Incohérences et limites à traiter

### 5.1 Liste de VLAN des trunks

L'exemple de Network Intent définit, pour les trunks du périmètre, les VLAN autorisés `[10, 20, 99, 999]`. En revanche, le moteur Security Audit contient actuellement une constante `EXPECTED_TRUNK_VLANS = {10, 20, 99}`.

Ces deux politiques ne sont pas identiques. Selon la configuration du laboratoire, l'audit de sécurité peut donc signaler une différence alors que la règle de conformité s'appuie sur l'Intent. Il faudra choisir une politique unique et faire lire cette valeur par les deux moteurs depuis le même fichier Network Intent.

### 5.2 Audit hors ligne

Le moteur Security Audit lit les fichiers `.cfg` fournis dans `audit/input/`. Il n'interroge pas directement les équipements et n'utilise pas automatiquement le snapshot Oxidized dans la version publiée.

### 5.3 Contrôles partiels

Certains contrôles ne peuvent confirmer que la présence d'une commande dans la configuration sauvegardée. Par exemple, la présence d'une ACL ne démontre pas que ses règles sont correctes ; la présence d'un secret ne mesure pas sa robustesse ; la configuration HTTPS ne valide pas à elle seule les paramètres TLS.

### 5.4 Tests automatisés

Le dépôt contient le package `validation/tests/`, mais pas encore de fichiers de tests unitaires réels. Avant d'utiliser ces résultats comme preuve de conformité, ajouter des cas de test positifs, négatifs, incomplets et non pris en charge pour chaque règle.

## 6. Principes de sécurité opérationnelle

1. Tester d'abord sur GNS3 ou sur des configurations synthétiques.
2. Ne jamais committer de configurations réelles ou de secrets.
3. Conserver les permissions restrictives des rapports et paramètres locaux.
4. Examiner les résultats `MANUAL_REVIEW` au lieu de les convertir automatiquement en succès ou en échec.
5. Ne jamais appliquer une restauration sans revue et approbation explicites.
6. Après toute modification autorisée, effectuer une nouvelle sauvegarde et une vérification opérationnelle.

