# Guide des fichiers et de leur synchronisation

## 1. Comment lire ce guide

Deux arbres de fichiers ont été comparés le 22 décembre 2026 :

1. la branche publique main de GitHub, qui contient la version initiale publiée et la documentation ;
2. le répertoire /home/toufik/network-project sur le serveur Debian, qui contient davantage de modules et de fichiers d'interface.

**Un fichier recensé sur le serveur n'est pas nécessairement déjà présent dans GitHub.** Les sections ci-dessous distinguent les sources publiées de celles qui restent à synchroniser. Les descriptions des fichiers supplémentaires côté serveur sont établies à partir de leur chemin, nom et taille relevés dans l'inventaire ; leur revue fonctionnelle détaillée reste à faire.

## 2. Fichiers présents dans la version publique de base

| Fichier ou dossier | Rôle |
|---|---|
| .gitignore | Exclusions Git pour environnements, secrets, configurations locales, rapports et fichiers temporaires. |
| README.md | Présentation du projet et points d'entrée de la documentation. |
| requirements.txt | Dépendances Python déclarées par la version publiée. |
| audit/security_audit.py | Moteur d'audit des configurations Cisco IOS. |
| intent/network_intent.example.json | Modèle public de Network Intent. |
| nca_platform/main.py | Application FastAPI de base et routes initiales. |
| nca_platform/services/dashboard.py | Préparation des données du Dashboard. |
| nca_platform/services/gns3_discovery.py | Découverte via l'API GNS3. |
| nca_platform/services/gns3_service.py | Service d'accès aux paramètres et données GNS3. |
| nca_platform/services/topology.py | Représentation de la topologie. |
| nca_platform/static/css/dashboard.css | Styles du Dashboard initial. |
| nca_platform/templates/dashboard.html | Template Jinja2 du Dashboard initial. |
| recovery/recovery_assistant.py | Outil CLI de préparation d'une récupération. |
| validation/engine/validator.py | Moteur de validation des configurations. |
| validation/parsers/ios.py | Fonctions de parsing Cisco IOS. |
| validation/rules/net_004_trunk_mode.py | Contrôle NET-004. |
| validation/rules/net_005_trunk_allowed_vlans.py | Contrôle NET-005. |
| validation/rules/net_006_native_vlan.py | Contrôle NET-006. |
| validation/sources/oxidized_git.py | Connecteur en lecture du dépôt Git Oxidized. |
| validation/**/__init__.py | Marqueurs de packages Python et du répertoire de tests. |

La branche publique comprend également les fichiers de documentation listés à la fin de ce document.

## 3. Modules présents dans le répertoire serveur mais absents de la version publique de base

### 3.1 Services backend supplémentaires

| Fichier recensé sur Debian | Fonction représentée par son nom et son emplacement |
|---|---|
| nca_platform/services/assurance.py | Service de la fonctionnalité Assurance. |
| nca_platform/services/configuration.py | Opérations de consultation de configuration. |
| nca_platform/services/configuration_diff.py | Calcul et traitement des différences de configuration. |
| nca_platform/services/inventory.py | Fonctions d'inventaire des équipements. |
| nca_platform/services/topology_reconciliation.py | Rapprochement de topologies. |
| nca_platform/services/topology_view.py | Préparation des données d'affichage de la topologie. |

### 3.2 Fichiers CSS

| Fichier | Interface concernée |
|---|---|
| nca_platform/static/css/assurance.css | Assurance |
| nca_platform/static/css/backups.css | Backups |
| nca_platform/static/css/devices.css | Devices |
| nca_platform/static/css/shell.css | Structure et navigation partagées |
| nca_platform/static/css/topology.css | Topology |

Le fichier dashboard.css est également présent sur le serveur.

### 3.3 Fichiers JavaScript

| Fichier | Interface concernée |
|---|---|
| nca_platform/static/js/assurance.js | Actions et affichage Assurance |
| nca_platform/static/js/backups.js | Actions et affichage Backups |
| nca_platform/static/js/devices.js | Actions et affichage Devices |
| nca_platform/static/js/topology.js | Actions et affichage Topology |

### 3.4 Templates HTML

| Fichier | Page ou fragment |
|---|---|
| nca_platform/templates/assurance.html | Page Assurance |
| nca_platform/templates/backups.html | Page Backups |
| nca_platform/templates/devices.html | Page Devices |
| nca_platform/templates/topology.html | Page Topology |
| nca_platform/templates/_sidebar.html | Fragment de navigation partagé |
| nca_platform/templates/dashboard.html | Dashboard, version présente sur le serveur |

Ces fichiers ont été recensés dans l'arbre local. Ils doivent être récupérés et examinés avant leur ajout à GitHub ; ce guide ne remplace pas la revue du code source.

## 4. Fichiers de configuration et données locales à ne pas publier

| Élément local | Raison de l'exclusion |
|---|---|
| intent/network_intent.json | Intent actif adapté au laboratoire ; peut contenir des adresses et informations internes. |
| nca_platform/config/device_mapping.local.json | Mapping local des équipements ; peut révéler des détails d'infrastructure. |
| ~/.config/nca-r/gns3.json | Paramètres locaux du contrôleur GNS3 ; peut contenir des identifiants. |
| /var/lib/oxidized/config | Configuration du service externe ; potentiellement sensible. |
| /var/lib/oxidized/router.db | Inventaire des nœuds et paramètres de connexion. |
| /var/lib/oxidized/repo.git | Historique des configurations réelles des équipements. |
| audit/reports/, validation/reports/, reports/ | Rapports générés pouvant contenir des informations du laboratoire. |
| *.cfg réels | Configurations réseau confidentielles. |
| *.before-*, copies et sauvegardes temporaires | Fichiers de travail qui ne doivent pas être publiés comme source officielle. |

Ne jamais utiliser git add -f pour contourner ces protections sans avoir examiné le contenu et confirmé qu'il est expurgé.

## 5. Routes API recensées dans le code du serveur

L'analyse statique de nca_platform/main.py a identifié les routes suivantes :

| Domaine | Routes |
|---|---|
| Santé / Dashboard | /api/health, /api/dashboard, / |
| GNS3 / Topology | /api/gns3/projects, /api/topology, /api/topology/reconciliation, /api/topology/view, /topology |
| Devices | /api/devices, /api/devices/{device_id}, /devices |
| Configuration / Backups | /api/configuration, /api/devices/{device_id}/configuration/history, /api/devices/{device_id}/configuration/diff, /backups |
| Assurance | /api/assurance, /api/assurance/history, /api/assurance/reports/{report_id}, /api/assurance/run, /assurance |

Cette liste décrit des déclarations relevées dans le code. Elle ne signifie pas que chaque endpoint a été validé par un test HTTP.

## 6. Rapports et état des données générées

Lors de l'inventaire serveur, les répertoires contenaient :

- validation/reports/ : 5 fichiers ;
- audit/reports/ : 35 fichiers ;
- reports/ : 2 fichiers.

Ces nombres décrivent l'état du disque à la date du relevé. Ils ne doivent pas être interprétés comme un nombre de tests réussis, ni comme une obligation de publier ces rapports.

## 7. Documentation

| Fichier | Contenu |
|---|---|
| docs/ARCHITECTURE.md | Architecture, couches, flux et frontières entre NCA-R et les outils externes. |
| docs/FILE_GUIDE.md | Présent guide de fichiers et de synchronisation. |
| docs/INSTALLATION.md | Installation, configuration locale et exécution. |
| docs/SECURITY_AND_VALIDATION.md | Règles de validation, audit, preuves et limites. |
| docs/PROJECT_STATUS.md | État GitHub, état serveur et travaux de synchronisation. |

## 8. Synchronisation du code serveur

Avant de publier les fichiers supplémentaires :

1. créer une archive des sources de ~/network-project depuis le serveur ;
2. exclure .venv, configurations locales, secrets, fichiers de sauvegarde et rapports sensibles ;
3. comparer chaque fichier de l'archive à celui de la branche main ;
4. examiner les différences avant tout remplacement ;
5. exécuter les contrôles de syntaxe et les tests ;
6. publier les sources et cette documentation dans un commit cohérent.

Ne pas reconstruire manuellement les fichiers manquants à partir de ce guide ou d'extraits de conversation.
