# Guide des fichiers du dépôt NCA-R

Ce guide décrit les **28 fichiers suivis par Git dans la version de référence** avant l'ajout de cette documentation, ainsi que les documents créés dans ce commit. Les répertoires de données locales et les fichiers générés ne sont volontairement pas versionnés.

## 1. Fichiers à la racine

| Fichier | Rôle |
|---|---|
| `.gitignore` | Exclut les environnements virtuels, caches Python, secrets, clés, fichiers de configurations réseau, preuves locales, rapports générés, journaux et sauvegardes temporaires. |
| `README.md` | Présentation du projet, de ses objectifs, de son architecture, de son état et des liens vers la documentation. |
| `requirements.txt` | Dépendances Python directes de la plateforme : FastAPI, Uvicorn et Jinja2. Oxidized, Git et GNS3 sont des composants externes ou système. |

## 2. Audit de sécurité

| Fichier | Rôle |
|---|---|
| `audit/security_audit.py` | Parse les configurations Cisco IOS et exécute les contrôles de sécurité. Produit des rapports JSON et Markdown par équipement et un résumé global. |

Le moteur lit par défaut les fichiers `audit/input/*.cfg`. Ce répertoire et les rapports sont ignorés par Git : les configurations réelles ne doivent pas être publiées.

## 3. Network Intent

| Fichier | Rôle |
|---|---|
| `intent/network_intent.example.json` | Exemple de modèle déclaratif : équipements, serveur de gestion, VLAN, interfaces, liens, politiques et périmètre de validation. |

Le fichier actif `intent/network_intent.json` est local et ignoré par Git. Il est créé à partir de l'exemple puis adapté au laboratoire.

## 4. Plateforme Web

| Fichier | Rôle |
|---|---|
| `nca_platform/__init__.py` | Marque le package Python de la plateforme. |
| `nca_platform/main.py` | Initialise FastAPI, monte les fichiers statiques, déclare les routes API et sert le Dashboard. |
| `nca_platform/routes/__init__.py` | Marque le package destiné aux routes. Aucun module de route séparé n'est actuellement présent. |
| `nca_platform/services/__init__.py` | Marque le package des services de la plateforme. |
| `nca_platform/services/dashboard.py` | Lit le Network Intent et le dernier rapport de validation afin de préparer les données affichées dans le Dashboard. |
| `nca_platform/services/gns3_discovery.py` | Implémente le client HTTP GNS3, l'authentification Basic et la normalisation des projets, nœuds, ports et liens. |
| `nca_platform/services/gns3_service.py` | Charge les paramètres GNS3 depuis le fichier local protégé et fournit les fonctions de lecture des projets et de la topologie. |
| `nca_platform/services/topology.py` | Transforme le Network Intent en représentation de topologie de conception : nœuds, interfaces et liens attendus. |
| `nca_platform/static/css/dashboard.css` | Mise en forme CSS du Dashboard. |
| `nca_platform/templates/dashboard.html` | Template Jinja2 du Dashboard : synthèse, inventaire déclaré, derniers résultats et informations du rapport. |

## 5. Recovery Assistant

| Fichier | Rôle |
|---|---|
| `recovery/recovery_assistant.py` | Outil CLI qui compare une configuration actuelle à une référence, calcule les empreintes SHA-256 et génère un diff inversé ainsi qu'un plan de restauration à valider manuellement. |

## 6. Network Compliance

| Fichier | Rôle |
|---|---|
| `validation/__init__.py` | Initialise le package Validation. |
| `validation/engine/__init__.py` | Initialise le package du moteur. |
| `validation/engine/validator.py` | Orchestre la lecture de l'Intent, le chargement du snapshot Oxidized/Git, l'analyse IOS, l'exécution des règles et l'écriture du rapport JSON. |
| `validation/parsers/__init__.py` | Initialise le package des parseurs. |
| `validation/parsers/ios.py` | Fournit des fonctions utilitaires pour retrouver une section d'interface et extraire des paramètres trunk IOS. |
| `validation/rules/__init__.py` | Initialise le package des règles. |
| `validation/rules/net_004_trunk_mode.py` | Règle NET-004 : contrôle du mode Trunk attendu pour une interface. |
| `validation/rules/net_005_trunk_allowed_vlans.py` | Règle NET-005 : contrôle des VLAN autorisés sur une interface par rapport à l'Intent. |
| `validation/rules/net_006_native_vlan.py` | Règle NET-006 : contrôle du Native VLAN attendu. |
| `validation/sources/__init__.py` | Initialise le package des sources de données. |
| `validation/sources/oxidized_git.py` | Lit les configurations et les métadonnées d'historique dans le dépôt Git local d'Oxidized. |
| `validation/tests/__init__.py` | Initialise le package de tests. Aucun fichier de test automatisé concret n'est actuellement versionné dans ce répertoire. |

## 7. Documentation ajoutée

| Fichier | Rôle |
|---|---|
| `docs/ARCHITECTURE.md` | Décrit les composants, les flux de données, les diagrammes et les frontières entre données sauvegardées et données découvertes. |
| `docs/FILE_GUIDE.md` | Référence fichier par fichier du dépôt. |
| `docs/INSTALLATION.md` | Procédure d'installation, configuration des dépendances externes et commandes d'exploitation. |
| `docs/SECURITY_AND_VALIDATION.md` | Détaille les règles, les statuts, les sources de preuve et les limites d'interprétation. |
| `docs/PROJECT_STATUS.md` | Distingue les capacités présentes sur GitHub, les travaux locaux non publiés et les prochaines étapes. |

## 8. Éléments volontairement absents du dépôt

Les répertoires suivants sont ignorés ou ne sont pas encore implémentés dans la version publiée :

- configurations réelles et fichiers `.cfg` ;
- identifiants et paramètres GNS3 locaux ;
- dépôt Git Oxidized et sa base de nœuds ;
- rapports de validation, d'audit et de restauration ;
- playbooks Ansible ;
- module complet de gestion CRUD de l'inventaire ;
- générateur de rapport HTML consolidé.

Cette séparation évite de publier des secrets, des configurations sensibles ou des données générées propres au laboratoire.

