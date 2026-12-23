# Guide des fichiers du projet NCA-R

Ce document décrit l’organisation de la branche Ansible/Python. Le projet vise un petit laboratoire Cisco. L’interface Web reste secondaire ; le cœur est la collecte, l’historique, les contrôles et l’assistance à la récupération.

## 1. Fichiers racine

| Fichier | Rôle |
|---|---|
| README.md | Sujet académique, objectifs, architecture et périmètre |
| requirements.txt | Dépendances Python de l’application et PyYAML |
| .gitignore | Exclut les secrets, l’inventaire local et /data/ |
| config/policy.yml | Seuils de fraîcheur, timeouts, VLAN et paramètres d’audit |
| intent/network_intent.example.json | Exemple public de l’état réseau attendu |
| intent/network_intent.json | Intent de laboratoire local, ignoré par Git |

## 2. Ansible

| Fichier | Rôle |
|---|---|
| ansible/ansible.cfg | Configuration du contrôleur Ansible, host-key checking et timeouts |
| ansible/requirements.yml | Versions des collections cisco.ios et ansible.netcommon |
| ansible/requirements-control.txt | Dépendances du contrôleur Python 3.13+ |
| ansible/inventory/lab.example.yml | Inventaire de démonstration avec adresses RFC5737 |
| ansible/inventory/lab.yml | Inventaire réel local, ignoré par Git |
| ansible/inventory/group_vars/cisco_ios.yml | Paramètres communs SSH/network_cli et élévation enable |
| ansible/inventory/group_vars/vault.yml | Variables Vault chiffrées, locales et ignorées |
| ansible/examples/vault.example.yml | Modèle de variables, non chargé automatiquement |
| ansible/playbooks/backup.yml | Sauvegarde running-config et collecte show snmp user, sans commande de configuration |

## 3. Python — Backup Manager et source Git

| Fichier | Rôle |
|---|---|
| scripts/backup.py | Lance Ansible, traite les résultats par appareil, calcule SHA-256, met à jour l’état, Git local et lance l’audit |
| network/ios_parser.py | Parser IOS partagé par Security Audit et Configuration Assurance ; parse les sections et les listes VLAN |
| validation/sources/local_git.py | Interface Git locale commune : snapshots, versions, commits et derniers changements |
| validation/engine/validator.py | Contrôle Network Intent par rapport aux snapshots Git locaux |
| validation/parsers/ios.py | Extrait les sections d'interfaces et les paramètres trunk utiles aux règles NET |
| validation/rules/net_004_trunk_mode.py | Contrôle NET-004 |
| validation/rules/net_005_trunk_allowed_vlans.py | Contrôle NET-005 |
| validation/rules/net_006_native_vlan.py | Contrôle NET-006 |

Le répertoire data/ est généré localement et ignoré par GitHub. Il contient les snapshots, le dépôt Git privé, le staging, les preuves et l’état. Il ne doit jamais être forcé dans un commit.

## 4. Python — Audit et preuves

| Fichier / répertoire | Rôle |
|---|---|
| audit/security_audit.py | Point d’entrée CLI et orchestration de l’audit ; conserve les imports historiques utilisés par la plateforme et les tests |
| audit/common.py | Constantes, chemins et format commun des résultats |
| audit/rules/access.py | Contrôles SSH, VTY, Console, AUX et AAA |
| audit/rules/identity.py | Contrôles des comptes locaux et Enable Secret |
| audit/rules/network.py | Contrôles Management VLAN, Management SVI et Trunks |
| audit/rules/services.py | Contrôles SNMP, HTTP Management, Logging et ACL |
| audit/tests/test_security_audit.py | Tests SNMPv3, comptes locaux, AAA, Management VLAN et statuts globaux |
| audit/tests/fixtures/ | Configurations IOS et sorties CLI synthétiques |
| audit/input/ | Entrées locales manuelles facultatives |
| audit/evidence/ | Preuves locales facultatives, non publiées |
| audit/reports/ | Rapports JSON et Markdown privés |

Le contrôleur Ansible collecte show snmp user et le Backup Manager dépose la preuve dans data/evidence/. En cas de sortie absente ou non reconnue, le contrôle SNMP reste en MANUAL_REVIEW.

## 5. Historique, diff et récupération

| Fichier | Rôle |
|---|---|
| nca_platform/services/configuration.py | Résout l’hôte Ansible, lit les versions et le statut backup depuis Git local et backup-state.json |
| nca_platform/services/configuration_diff.py | Compare deux commits, masque les secrets reconnus et retourne un diff limité |
| recovery/recovery_assistant.py | Génère un diff inversé, les empreintes SHA-256 et un plan de récupération soumis à validation humaine |

## 6. Inventaire, interface et API

| Fichier | Rôle |
|---|---|
| nca_platform/services/inventory.py | Combine Intent, résultats d’audit, topologie facultative et état des backups |
| nca_platform/services/dashboard.py | Prépare les indicateurs et derniers rapports de conformité |
| nca_platform/main.py | Crée l’application FastAPI, monte les ressources statiques et assemble les routeurs |
| nca_platform/api/dependencies.py | Partage les templates, chemins de la plateforme et contrôle same-origin des opérations locales |
| nca_platform/api/routers/system.py | Health, Dashboard et découverte GNS3 |
| nca_platform/api/routers/topology.py | API de topologie et page Topology |
| nca_platform/api/routers/devices.py | Inventaire et détails des appareils |
| nca_platform/api/routers/configuration.py | API d’historique et de comparaison des configurations |
| nca_platform/api/routers/backups.py | Démarrage et suivi des opérations Backup, et page Backups |
| nca_platform/api/routers/security_audit.py | API et page Security Audit |
| nca_platform/api/routers/assurance.py | API et page Configuration Assurance |
| tests/test_api_routes.py | Vérifie que les routes HTTP publiques restent présentes dans OpenAPI |
| nca_platform/templates/backups.html | Page d’historique local et de comparaison |
| nca_platform/static/js/backups.js | Charge l’état, la fraîcheur et l’historique des sauvegardes |
| nca_platform/templates/ | Pages de consultation |
| nca_platform/static/ | CSS et JavaScript de l’interface |

## 7. Données locales à ne jamais publier

- ansible/inventory/lab.yml ;
- ansible/inventory/group_vars/vault.yml ;
- mot de passe Vault ;
- data/ dans son intégralité ;
- configurations IOS réelles ;
- preuves show snmp user ;
- rapports contenant des données internes ;
- configuration GNS3 et mapping local.

Avant chaque commit, vérifier git status --short et git diff --cached --stat.
