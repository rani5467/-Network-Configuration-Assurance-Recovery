# Guide des fichiers du projet NCA-R

## 1. Objet du guide

Ce document décrit les fichiers actuellement présents dans la branche de synchronisation NCA-R. Il précise le rôle des composants Python, des moteurs métier, des fichiers de règles et des éléments d’interface.

Le projet doit être compris comme une solution technique d’automatisation de la sauvegarde (par intégration d’Oxidized), du contrôle de conformité, de l’audit ciblé, de l’historisation et de l’assistance à la restauration. L’interface Web est secondaire.

## 2. Fichiers racine

| Fichier | Rôle |
|---|---|
| README.md | Sujet académique proposé, problématique, objectifs, fonctionnement, automatisations et description des fichiers |
| requirements.txt | Dépendances Python : FastAPI 0.168.3, Uvicorn 0.58.0, Jinja2 3.1.6 |
| .gitignore | Exclut environnements virtuels, secrets, configurations réelles, fichiers locaux, preuves, rapports et fichiers temporaires |

## 3. Network Intent

| Fichier | Rôle |
|---|---|
| intent/network_intent.example.json | Exemple public de la structure décrivant l’état réseau attendu |
| intent/network_intent.json | Fichier actif créé localement à partir de l’exemple ; ne doit pas être publié |

L’Intent fournit la référence déclarative utilisée par les contrôles de conformité et certaines opérations d’inventaire et de rapprochement. Le fichier d’exemple ne contient pas la configuration réelle du laboratoire.

## 4. Python — moteur d’audit de sécurité

| Fichier | Rôle |
|---|---|
| audit/security_audit.py | Parse les configurations Cisco IOS et contrôle SSH, VTY, authentification AAA/local, comptes locaux, timeout, enable secret, VLAN, trunks, SNMP, HTTP, logging et ACL ; lit une preuve `show snmp user` pour vérifier SNMPv3 |
| audit/input/ | Entrées locales du moteur d’audit ; configurations de test expurgées |
| audit/reports/ | Rapports locaux JSON/Markdown créés par le moteur |
| audit/evidence/ | Preuves locales facultatives non publiées, notamment `<device>.show-snmp-user.txt` capturé sur le Cisco cible |
| audit/tests/test_security_audit.py | Tests unitaires ciblés des contrôles SNMPv3, comptes locaux et AAA |
| audit/tests/fixtures/ | Configurations IOS et sorties CLI synthétiques positives/négatives utilisées par les tests |

Le moteur lit les fichiers d’entrée locaux et les preuves SNMPv3 capturées séparément. Il n’effectue pas de connexion SSH et ne consomme pas automatiquement le dépôt Oxidized dans la version actuelle. Les tests audit ciblent actuellement SNMPv3, les comptes locaux et AAA.

## 5. Python — Network Compliance

| Fichier | Rôle |
|---|---|
| validation/engine/validator.py | Charge l’Intent et le snapshot Git, exécute les règles et produit un rapport JSON horodaté |
| validation/parsers/ios.py | Extrait les sections d’interfaces et paramètres Trunk Cisco IOS |
| validation/rules/net_004_trunk_mode.py | NET-004 : contrôle du mode Trunk |
| validation/rules/net_005_trunk_allowed_vlans.py | NET-005 : contrôle de la liste des VLAN autorisés |
| validation/rules/net_006_native_vlan.py | NET-006 : contrôle du Native VLAN |
| validation/sources/oxidized_git.py | Lit la révision Git, les nœuds, les snapshots et les derniers changements du dépôt Oxidized |
| validation/tests/__init__.py | Initialisation du package de tests ; les tests des règles NET-004/005/006 restent à ajouter |

Le rapport de validation inclut la révision source afin de rattacher les résultats à un snapshot identifiable.

## 6. Python — Recovery Assistant

| Fichier | Rôle |
|---|---|
| recovery/recovery_assistant.py | Compare baseline et current, calcule SHA-256, crée un diff inversé, un plan Markdown et des métadonnées JSON |
| recovery/ | Dossier local de sortie possible pour les diffs ; sorties générées non versionnées |

Le script est limité à la préparation d’une récupération. Il n’envoie aucune commande à l’équipement et n’applique aucune configuration.

## 7. Python — plateforme NCA-R

### 7.1 Application et routes

| Fichier | Rôle |
|---|---|
| nca_platform/main.py | Instancie FastAPI, relie les services et expose les routes API et pages |
| nca_platform/__init__.py | Marqueur du package Python |
| nca_platform/routes/__init__.py | Marqueur du package routes ; les routes recensées sont actuellement déclarées dans main.py |
| nca_platform/services/__init__.py | Marqueur du package services |

### 7.2 Services métier

| Fichier | Rôle détaillé |
|---|---|
| nca_platform/services/assurance.py | Lance le moteur de validation, lit les rapports et leur historique |
| nca_platform/services/configuration.py | Lit le mapping local, résout les nœuds Oxidized et accède aux versions Git des équipements |
| nca_platform/services/configuration_diff.py | Compare deux révisions valides, masque des valeurs sensibles reconnues et limite la taille du diff |
| nca_platform/services/inventory.py | Prépare les données d’inventaire en associant Intent, mapping, topologie et résultats disponibles |
| nca_platform/services/dashboard.py | Prépare les indicateurs de synthèse à partir de l’Intent et des rapports |
| nca_platform/services/gns3_discovery.py | Fournit le client de communication avec l’API GNS3 |
| nca_platform/services/gns3_service.py | Charge les paramètres GNS3 locaux et récupère projets et topologies |
| nca_platform/services/topology.py | Charge et structure les informations de topologie |
| nca_platform/services/topology_reconciliation.py | Compare les liens attendus dans l’Intent et ceux découverts par GNS3 |
| nca_platform/services/topology_view.py | Prépare les nœuds, ports et liens pour les consommateurs de la plateforme |

### 7.3 Fichiers de configuration locaux non publiés

| Fichier | Rôle et protection |
|---|---|
| nca_platform/config/device_mapping.local.json | Association locale entre identifiants de l’Intent et noms des nœuds ; ignorée par Git |
| ~/.config/nca-r/gns3.json | Paramètres d’accès au contrôleur GNS3 ; hors du dépôt |

## 8. Interface Web — couche secondaire

Ces fichiers ne contiennent pas les moteurs de sauvegarde, de conformité ou d’audit. Ils servent à consulter et déclencher certaines fonctions exposées par l’API.

### 8.1 Templates

| Fichier | Rôle |
|---|---|
| nca_platform/templates/dashboard.html | Tableau de bord |
| nca_platform/templates/_sidebar.html | Navigation commune |
| nca_platform/templates/devices.html | Présentation de l’inventaire |
| nca_platform/templates/backups.html | Présentation de l’historique des configurations |
| nca_platform/templates/assurance.html | Présentation des rapports de validation |
| nca_platform/templates/topology.html | Présentation de la topologie |

### 8.2 CSS

| Fichier | Rôle |
|---|---|
| nca_platform/static/css/dashboard.css | Styles du Dashboard |
| nca_platform/static/css/shell.css | Structure et navigation |
| nca_platform/static/css/devices.css | Styles Devices |
| nca_platform/static/css/backups.css | Styles Backups |
| nca_platform/static/css/assurance.css | Styles Assurance |
| nca_platform/static/css/topology.css | Styles Topology |

### 8.3 JavaScript

| Fichier | Rôle |
|---|---|
| nca_platform/static/js/devices.js | Interactions et chargement de l’inventaire |
| nca_platform/static/js/backups.js | Interactions et chargement de l’historique |
| nca_platform/static/js/assurance.js | Interactions et chargement des rapports |
| nca_platform/static/js/topology.js | Interactions et chargement de la topologie |

## 9. Automatisations et outils externes

| Outil / mécanisme | Rôle | Déclenchement |
|---|---|---|
| Oxidized | Collecte SSH et sauvegarde externe | Planification du service Oxidized |
| Git | Historique des configurations collectées | Commit généré par Oxidized lors d’un changement |
| Python Validator | Contrôles NET-004/005/006 | CLI ou appel API |
| Python Security Audit | Audit IOS ciblé ; SNMPv3 exige une preuve CLI complémentaire | Commande CLI sur audit/input/ et `audit/evidence/<device>.show-snmp-user.txt` |
| Python Configuration Diff | Comparaison et masquage | Appel avec deux commits |
| GNS3 API | Découverte de topologie | Requête API |
| Python Recovery Assistant | Génération d’un plan de retour | Commande CLI avec deux fichiers |

La planification Oxidized n’est pas un ordonnanceur NCA-R. Aucun playbook Ansible ni déploiement automatique de configurations n’est recensé dans la version actuelle. La migration proposée et ses étapes sont documentées dans docs/ANSIBLE_BACKUP_MIGRATION.md ; ce document est une proposition et ne décrit pas une fonction déjà disponible.

## 10. Documentation

| Fichier | Contenu |
|---|---|
| docs/METHODOLOGIE_MEMOIRE.md | Démarche de projet pratique et plan de mémoire proposé |
| docs/ARCHITECTURE.md | Architecture fonctionnelle et séparation entre outils externes et modules développés |
| docs/FILE_GUIDE.md | Guide présent |
| docs/INSTALLATION.md | Installation et exécution |
| docs/SECURITY_AND_VALIDATION.md | Règles, statuts, preuves et limites |
| docs/PROJECT_STATUS.md | État de synchronisation, tests et points restant à vérifier |
| docs/ANSIBLE_BACKUP_MIGRATION.md | Proposition de migration légère vers Ansible, Python et Git local ; architecture cible non encore implémentée |

## 11. Éléments à protéger et à exclure de Git

Ne pas publier :
- fichiers Network Intent actifs ;
- mapping local des équipements ;
- configuration GNS3 avec identifiants ;
- configuration, inventaire et dépôt de données Oxidized ;
- configurations IOS réelles ;
- rapports d’audit ou de validation contenant des données internes ;
- preuves d’équipements ;
- sauvegardes de travail et fichiers temporaires.

Avant chaque commit, examiner git status et git diff --cached --stat, puis vérifier le contenu de chaque fichier ajouté.
