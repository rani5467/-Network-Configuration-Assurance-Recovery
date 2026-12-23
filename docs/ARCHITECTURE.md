# Architecture technique de NCA-R — Ansible, Python et Git local

**Périmètre :** laboratoire de deux ou trois équipements Cisco IOS/IOSv.
**Statut :** version publiée dans `main` ; validation SSH réelle du laboratoire encore requise.

## 1. Objectif

NCA-R doit permettre de sauvegarder les configurations Cisco, montrer les changements et auditer les configurations. Le périmètre initial est volontairement limité à deux ou trois appareils Cisco.

- Ansible collecte les configurations via SSH.
- Python vérifie les résultats, suit la santé des sauvegardes et lance les audits.
- Git local privé conserve l’historique des fichiers.
- L’interface Web affiche les résultats, mais n’est pas le moteur de collecte.

## 2. Composants retenus

| Composant | Responsabilité |
|---|---|
| Ansible Core | Exécution des playbooks et connexions réseau |
| Collection cisco.ios | Modules ios_config et ios_command |
| Collection ansible.netcommon | Plugin network_cli sur SSH |
| Python / NCA-R | Orchestration, intégrité SHA-256, état des backups, audit et rapports |
| Git local privé | Historique des configurations |
| FastAPI / Jinja2 | API et interface de consultation ; main.py assemble des routeurs séparés par domaine dans nca_platform/api/routers/ |
| GNS3 | Laboratoire et topologie facultatifs |

Aucune base de données, Redis, microservice, Ansible Automation Platform, framework SSH Python ou prise en charge multi-vendeur n’est nécessaire.

FastAPI est organisé par domaines : System/Dashboard, Topology, Devices, Configuration, Backups, Security Audit et Assurance. Les chemins HTTP existants sont conservés ; les routeurs partagent les templates et le contrôle same-origin via nca_platform/api/dependencies.py.

## 3. Flux fonctionnel

~~~mermaid
flowchart TD
    DEV["R1 / SW1 / SW2"]
    ANS["Ansible network_cli / SSH"]
    CFG["ios_config backup:true"]
    SNMP["ios_command: show snmp user"]
    STAGE[("Staging privé par exécution")]
    PY["Python Backup Manager"]
    GIT[("Git local privé")]
    STATE[("backup-state.json")]
    AUD["Security Audit"]
    VAL["Network Compliance"]
    DIFF["Configuration Diff"]
    UI["API / page Backups"]

    DEV --> ANS
    ANS --> CFG
    ANS --> SNMP
    CFG --> STAGE
    SNMP --> STAGE
    STAGE --> PY
    PY --> GIT
    PY --> STATE
    STAGE --> AUD
    GIT --> VAL
    GIT --> DIFF
    GIT --> UI
    STATE --> UI
    AUD --> UI
    VAL --> UI
~~~

1. Python valide l’inventaire Ansible et crée un staging neuf.
2. Ansible collecte le running-config et la sortie show snmp user.
3. Python contrôle le résultat séparément pour chaque appareil.
4. Les fichiers non vides sont hachés et copiés dans les dossiers privés.
5. Git crée un commit uniquement si le contenu de la configuration change.
6. Security Audit traite les snapshots et preuves de l’exécution courante.
7. Network Compliance et Configuration Diff lisent l’historique Git privé.

## 4. Collecte Ansible

Le playbook ansible/playbooks/backup.yml utilise :
- cisco.ios.ios_config avec backup: true pour sauvegarder le running-config sur le contrôleur ;
- cisco.ios.ios_command pour exécuter show snmp user ;
- des tâches locales pour enregistrer la preuve et protéger les permissions.

Le playbook ne contient aucune commande de configuration (lines, parents, src ou content) et ne pousse aucune configuration vers les routeurs. Les tâches traitant des contenus sensibles utilisent no_log.

Le groupe cisco_ios utilise network_cli, cisco.ios.ios, SSH port 22, les timeouts de connexion/commande et l’élévation enable si nécessaire.

## 5. Inventaire et identifiants

Le modèle public est ansible/inventory/lab.example.yml. L’inventaire réel ansible/inventory/lab.yml est privé et ignoré par Git.

Les identifiants logiques R1, SW1 et SW2 sont utilisés comme inventory_hostname. Cette convention simplifie la correspondance avec le Network Intent et les fichiers devices/R1.cfg, devices/SW1.cfg et devices/SW2.cfg.

Les identifiants sont placés dans ansible/inventory/group_vars/vault.yml et chiffrés avec Ansible Vault. Le modèle non chiffré est conservé sous ansible/examples/ et ne doit pas contenir de secrets réels.

## 6. Python Backup Manager

Le point d’entrée est scripts/backup.py. Il :
- vérifie la présence d’ansible-inventory et ansible-playbook ;
- valide le groupe cisco_ios ;
- accepte --limit pour tester un seul appareil ;
- crée un dossier de staging neuf pour chaque exécution ;
- lance le playbook ;
- vérifie chaque appareil indépendamment ;
- calcule SHA-256 ;
- met à jour backup-state.json ;
- sauvegarde les preuves SNMP ;
- alimente Security Audit avec les fichiers du run courant.

Un équipement inaccessible ne doit pas effacer les sauvegardes réussies des autres. Une ancienne configuration ne doit jamais être présentée comme résultat de la tentative courante.

## 7. Git local privé

Le dépôt local est data/config-history/. Il contient :
- .git/ ;
- devices/R1.cfg ;
- devices/SW1.cfg ;
- devices/SW2.cfg.

Le dépôt est local, sans remote GitHub. Le dossier data/ complet est ignoré par le dépôt public du projet. Les snapshots Cisco peuvent contenir des mots de passe, clés, adresses et autres informations sensibles.

Une nouvelle sauvegarde identique met à jour last_success_at sans créer de nouveau commit. Un changement de contenu crée un nouveau commit et met à jour last_change_at.

## 8. État et fraîcheur

Le fichier data/backup-state.json enregistre par équipement :
- last_attempt_at ;
- last_success_at ;
- last_change_at ;
- config_sha256 ;
- status ;
- snmp_evidence.

Le seuil de fraîcheur provient de config/policy.yml, clé backup.stale_after_minutes.

Statuts de collecte :
- SUCCESS : sauvegarde de l’exécution courante et enregistrement Git réussis ;
- FAILED_LAST_ATTEMPT : dernière tentative en échec, mais une ancienne sauvegarde réussie existe ;
- MISSING : aucune sauvegarde valide ;
- HISTORY_ERROR : fichier collecté mais impossible à enregistrer dans Git.

La fraîcheur est une propriété séparée : un backup SUCCESS peut être STALE si son dernier succès dépasse le seuil.

## 9. Audit et conformité

Security Audit reçoit automatiquement les configurations et les sorties show snmp user de l’exécution Ansible courante. Le point d’entrée audit/security_audit.py orchestre le contrôle et génère les rapports ; les règles sont séparées dans audit/rules/access.py, identity.py, network.py et services.py. Chaque appareil partage un contexte AAA pré-calculé entre les règles d’accès, et le batch charge les rôles depuis Network Intent une seule fois. Le moteur d’audit reste hors ligne et ne se connecte pas directement aux appareils.

SNMPv3 s’appuie sur la sortie séparée show snmp user. Sans preuve présente ou interprétable, le contrôle retourne MANUAL_REVIEW. Si la sortie confirme que l’agent SNMP est désactivé, la politique décide entre NOT_APPLICABLE et FAIL.

Network Compliance utilise validation/sources/local_git.py et conserve les règles NET-004, NET-005 et NET-006. Le parser IOS partagé est situé dans network/ios_parser.py et est utilisé indépendamment par Security Audit et Configuration Assurance. Les fonctions des règles ne doivent pas dépendre d’Ansible.

Les paramètres changeants sont centralisés dans config/policy.yml : VLAN attendus, timeout VTY, types de secret acceptés, préfixes SHA/AES, timeouts et fraîcheur.

## 10. Diff et récupération

Configuration Diff compare deux commits du dépôt Git local et masque les secrets reconnus avant de retourner le résultat à l’interface.

Recovery Assistant reste assisté : il génère le diff inversé, les empreintes SHA-256 et un plan de revue. Il ne se connecte pas aux équipements et ne déploie aucune configuration.

## 11. Sécurité et limites

- Ansible Vault protège les identifiants au repos.
- Les clés SSH doivent être vérifiées ; host_key_checking reste activé.
- Les fichiers de configuration et de preuve sont privés.
- Le dépôt data/config-history ne doit pas être poussé sur GitHub.
- Aucune sauvegarde ne doit être publiée.
- Aucun timer systemd n’est activé dans cette version.
- Les tests CI utilisent des mocks et ne prouvent pas la compatibilité de chaque image IOS.
- L’authentification Web demeure un travail séparé avant toute exposition réseau.

## 12. Critères de validation du laboratoire

1. R1 produit un fichier de configuration non vide.
2. Une seconde sauvegarde identique actualise last_success_at sans nouveau commit de configuration.
3. Un changement contrôlé crée un nouveau commit et modifie last_change_at.
4. La sortie show snmp user est conservée séparément.
5. Un échec sur SW1 ne supprime pas la sauvegarde réussie de R1.
6. Network Compliance et Diff lisent l’historique local.
7. Le playbook n’applique aucune configuration.

## 13. Références officielles

- Cisco IOS config backup: https://docs.ansible.com/projects/ansible/latest/collections/cisco/ios/ios_config_module.html
- Cisco IOS commands: https://docs.ansible.com/projects/ansible/latest/collections/cisco/ios/ios_command_module.html
- Ansible network_cli: https://docs.ansible.com/projects/ansible/latest/collections/ansible/netcommon/network_cli_connection.html
- Ansible Vault: https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html
