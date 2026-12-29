# Conception et mise en œuvre d’une solution intégrée de gestion et d’assurance des configurations des équipements réseau Cisco

**Sous-titre : Sauvegarde automatisée, contrôle de conformité, audit de sécurité et assistance à la restauration**  
**Mémoire de fin de formation pour l’obtention du diplôme de Technicien Supérieur — spécialité BTS ASRI**  
**Nom technique du prototype : NCA-R — Network Configuration Assurance & Recovery**  
**Intitulé proposé à faire valider par l’encadreur et l’établissement.**

---

## 1. Présentation et positionnement du sujet

Ce projet porte sur la conception et la mise en œuvre d’une solution intégrée permettant d’améliorer la gestion des configurations des équipements réseau : conservation de versions, contrôle automatique de paramètres attendus, audit de sécurité ciblé, détection des différences et préparation d’une restauration contrôlée.

Le projet ne se limite pas à la création d’un site Web. **Le cœur du travail est constitué des mécanismes réseau, des traitements Python, des règles de contrôle, de l’analyse des configurations et des procédures de récupération.** L’API et l’interface Web sont des moyens secondaires pour appeler les traitements et présenter leurs résultats.

La solution assemble deux catégories de composants :

- **Ansible** se connecte aux équipements Cisco par SSH, sauvegarde le `running-config` et collecte `show snmp user`.
- **Python / NCA-R** orchestre les sauvegardes, vérifie les résultats par équipement, calcule SHA-256, alimente l’audit et exécute les règles de conformité et de comparaison.
- **Git local privé** conserve les versions de configuration lorsqu’elles changent. Le dépôt se trouve dans `data/` sur le serveur et n’est jamais envoyé vers GitHub.

Ansible est le collecteur, Python est le moteur de traitement et Git conserve l’historique.

## 2. Problématique

Dans une infrastructure informatique, les configurations des routeurs et commutateurs évoluent à la suite des opérations d’administration, des changements de topologie et des interventions de maintenance. Lorsque ces configurations ne sont pas sauvegardées et contrôlées de manière structurée, l’administrateur peut rencontrer plusieurs difficultés : absence d’une version de référence, difficulté à identifier un changement, non-détection d’un paramètre non conforme, présence de paramètres de sécurité faibles et risque d’erreur lors d’une restauration.

**Problématique proposée :**

> Comment concevoir et mettre en œuvre une solution intégrée permettant d’automatiser la sauvegarde et l’historisation des configurations réseau, de contrôler leur conformité et certains paramètres de sécurité, puis de préparer une restauration maîtrisée en cas d’incident ou de remplacement d’un équipement ?

La solution s’appuie sur des configurations sauvegardées et sur des sources de données identifiées. Elle ne prétend pas remplacer la supervision réseau, un audit de sécurité exhaustif ou les procédures de changement d’une entreprise.

## 3. Objectifs du projet

### 3.1 Objectif général

Mettre en place une chaîne technique cohérente qui facilite la sauvegarde, le suivi des versions, le contrôle de conformité, l’audit ciblé et la préparation d’une récupération des configurations des équipements réseau.

### 3.2 Objectifs spécifiques

1. **Centraliser les sauvegardes et l’historique.** Utiliser Ansible pour collecter les configurations via SSH, puis Python et Git local pour conserver les versions antérieures.
2. **Définir l’état réseau attendu.** Décrire les équipements, les interfaces et certains paramètres attendus dans un fichier Network Intent au format JSON.
3. **Automatiser les contrôles de conformité.** Lire un snapshot sauvegardé, analyser la configuration Cisco IOS et vérifier les règles NET-004, NET-005 et NET-006.
4. **Réaliser un audit de sécurité ciblé.** Analyser des configurations IOS fournies au moteur Python et signaler certains paramètres à risque ou nécessitant une vérification manuelle.
5. **Comparer les versions.** Produire un diff entre deux versions d’un équipement, compter les lignes ajoutées/supprimées et masquer les valeurs sensibles reconnues par les filtres.
6. **Préparer la récupération.** Comparer une configuration courante à une référence historique, calculer les empreintes SHA-256 et générer un rapport de récupération soumis à une validation humaine.
7. **Rapprocher les sources réseau.** Mettre en relation l’Intent, le mapping local des équipements et les informations de topologie issues de GNS3.
8. **Produire des éléments de traçabilité.** Conserver les rapports, les horodatages, les révisions Git et les statuts des contrôles.
9. **Faciliter l’exploitation.** Fournir une API et une interface de consultation facultatives pour visualiser l’inventaire, les sauvegardes, les différences, la topologie et les résultats.

## 4. Ce qui est développé et ce qui est intégré

| Élément | Nature | Responsabilité |
|---|---|---|
| NCA-R | Développement du projet | Analyse, conformité, audit, comparaison, inventaire, rapprochement et assistance à la récupération |
| Ansible | Collecteur piloté par NCA-R | Connexion SSH, backup du running-config et collecte de preuves CLI |
| Python / NCA-R | Développement du projet | Orchestration, vérification par hôte, SHA-256, audit et rapports |
| Git local privé | Historique géré par Python | Versions et derniers changements des configurations |
| GNS3 | Outil externe de laboratoire | Fourniture des informations de projets, nœuds, ports et liens |
| Python | Langage principal du développement | Moteurs, règles, parsers, rapports, intégrations et logique métier |
| FastAPI / Uvicorn | Couche applicative secondaire | Exposition de certaines fonctions NCA-R par API |
| HTML / CSS / JavaScript / Jinja2 | Interface secondaire | Affichage et interaction avec les fonctions exposées |

**Ansible effectue la collecte SSH.** Python vérifie les fichiers générés pour chaque équipement. Une sauvegarde réussie sur R1 est conservée même si SW1 est inaccessible ; l’état de chaque appareil est suivi séparément.

## 5. Fonctionnement général de la solution

~~~mermaid
flowchart TD
    DEV["Routeurs et commutateurs Cisco du laboratoire"]
    ANS["Ansible — collecte Cisco IOS<br/>SSH / running-config / show snmp user"]
    STAGE[("Staging temporaire privé")]
    PY["Python Backup Manager<br/>contrôle / SHA-256 / état"]
    GIT[("Git local privé des configurations")]
    INTENT["Network Intent JSON<br/>état attendu"]
    GNS["GNS3 API<br/>topologie du laboratoire"]

    CFG["Python — lecture des configurations<br/>historique et versions"]
    VAL["Python — Network Compliance<br/>NET-004 / NET-005 / NET-006"]
    AUD["Python — Security Audit<br/>contrôles IOS ciblés"]
    DIFF["Python — comparaison<br/>masquage de secrets"]
    REC["Python — Recovery Assistant<br/>diff inversé et plan de revue"]
    INV["Python — inventaire et rapprochement<br/>Intent / mapping / GNS3 / Ansible"]
    REPORTS[("Rapports JSON / Markdown<br/>et métadonnées de traçabilité")]

    API["API FastAPI — accès secondaire"]
    UI["Interface Web — visualisation secondaire"]

    DEV --> ANS --> STAGE --> PY --> GIT
    GIT --> CFG
    GIT --> VAL
    STAGE --> AUD
    INTENT --> VAL
    GIT --> DIFF
    CFG --> REC
    GIT --> REC
    INTENT --> INV
    GNS --> INV
    GIT --> INV
    VAL --> REPORTS
    AUD --> REPORTS
    REC --> REPORTS
    CFG --> API
    VAL --> API
    INV --> API
    REPORTS --> API
    API --> UI
~~~

Le schéma représente les responsabilités logiques. Le Backup Manager transmet à Security Audit les configurations et les sorties `show snmp user` obtenues pendant la dernière collecte. Les échecs d’un équipement ne sont pas remplacés par une ancienne configuration.

### 5.1 Collecte et historisation des configurations

Le playbook `ansible/playbooks/backup.yml` utilise `cisco.ios.ios_config` avec `backup: true` pour sauvegarder le `running-config` et `cisco.ios.ios_command` pour collecter `show snmp user`. Le script `scripts/backup.py` crée un dossier de staging neuf à chaque exécution, vérifie chaque fichier, calcule SHA-256 et copie les sauvegardes réussies vers le dépôt Git local privé.

Git crée un commit uniquement lorsqu’une configuration change. `last_success_at` suit la dernière sauvegarde réussie, tandis que `last_change_at` suit le dernier changement réel. La planification périodique n’est pas encore activée : le Backup Manager se lance manuellement.

### 5.2 Network Intent et contrôle de conformité

Le fichier public intent/network_intent.example.json donne un modèle de description de l’état attendu. Pour le laboratoire réel, une copie locale intent/network_intent.json est adaptée aux équipements et interfaces étudiés. Ce fichier actif n’est pas publié.

Le moteur validation/engine/validator.py lit l’Intent, récupère un snapshot via `validation/sources/local_git.py`, analyse les sections Cisco IOS et exécute les règles disponibles :

| Règle | Contrôle |
|---|---|
| NET-004 | Vérification du mode Trunk attendu |
| NET-005 | Comparaison de la liste des VLAN autorisés sur le trunk |
| NET-006 | Vérification du Native VLAN attendu |

Le moteur produit un rapport JSON avec la révision Git, les équipements/interfaces contrôlés, les statuts et les détails. Les statuts ne doivent pas être réduits à un simple « sécurisé / non sécurisé » : un résultat inconnu ou nécessitant une revue manuelle doit rester visible.

### 5.3 Audit de sécurité des configurations

Le fichier audit/security_audit.py contient un moteur Python qui lit les fichiers de configuration IOS placés dans audit/input/. Il examine notamment :

- version SSH ;
- transport et authentification des lignes VTY ;
- délai d’inactivité des sessions ;
- authentification console et AUX ;
- vérification de chaque compte local : secret Type 8/9 accepté par la politique du prototype, Type 5 en revue manuelle et password/Type 0 en échec ;
- validation de `aaa new-model`, des listes `aaa authentication login` et du lien depuis les lignes VTY ;
- enable secret ;
- VLAN et interface de gestion ;
- restriction des VLAN sur les trunks ;
- communautés SNMP v1/v2c et validation de SNMPv3 à partir de la sortie opérationnelle `show snmp user` ;
- gestion HTTP non chiffrée ;
- journalisation ;
- présence et application de listes de contrôle d’accès (ACL).

L’audit est ciblé et limité aux éléments analysés. Il ne prouve pas la sécurité complète d’un équipement. Le Backup Manager fournit automatiquement les configurations et les sorties `show snmp user` à Security Audit après une collecte Ansible réussie. Le moteur d’audit reste hors ligne et ne se connecte pas directement aux équipements. Huit tests unitaires ciblés couvrent SNMPv3, les comptes locaux et AAA (`python3 -m unittest discover -s audit/tests -v`).

### 5.4 Historique et comparaison des configurations

Le service nca_platform/services/configuration.py associe l’identifiant logique à l’hôte Ansible (par défaut le même identifiant) et consulte le dépôt Git local privé pour afficher les versions et les métadonnées de changement.

Le service nca_platform/services/configuration_diff.py compare deux révisions d’un même équipement. Avant de produire le diff, il applique des motifs de masquage à certaines valeurs sensibles reconnues : communautés SNMP, mots de passe, secrets, clés pré-partagées et blocs de clés privées, entre autres. Le diff est limité en taille et en nombre de lignes.

Le masquage réduit le risque d’exposition dans l’interface ; il ne doit pas être considéré comme une garantie absolue pour tous les formats de configuration possibles.

### 5.5 Assistance à la récupération

Le script recovery/recovery_assistant.py compare un fichier de référence (baseline) et un fichier courant, calcule leurs empreintes SHA-256, construit un diff inversé et génère un plan de récupération au format Markdown et JSON.

Ce mécanisme permet à l’administrateur d’étudier un scénario de retour à une version de référence. **Le script ne se connecte pas aux équipements et n’applique aucune configuration automatiquement.** La vérification du bon équipement, la revue du diff et l’approbation restent obligatoires.

### 5.6 Inventaire et topologie du laboratoire

Les services GNS3 interrogent l’API du contrôleur configuré localement. Les modules de topologie préparent les informations sur les nœuds, ports et liens. Le rapprochement compare les liens attendus dans l’Intent avec les liens découverts dans le laboratoire.

L’inventaire croise les identités d’équipement, le mapping local, certaines informations de configuration et les informations de topologie. Les données GNS3 décrivent le laboratoire simulé ; elles ne constituent pas, à elles seules, une preuve que les interfaces réseau fonctionnent réellement.

### 5.7 Rapports et interface

Les rapports JSON, Markdown et les informations de révision permettent de conserver une trace des analyses. Le module Assurance présent dans cette version exécute le moteur de validation et lit son historique de rapports. Le moteur Security Audit reste un traitement séparé.

FastAPI expose certaines opérations. Les pages Jinja2, CSS et JavaScript sont des vues de consultation et d’interaction. Elles facilitent la démonstration mais ne constituent pas le cœur scientifique et technique du mémoire.


### 5.8 Gestion multi-projet

NCA-R permet de gérer plusieurs laboratoires Cisco IOS indépendants.
Chaque projet possède son propre Intent, mapping, inventaire, politique,
historique Git, état de sauvegarde, preuves et rapports.

Commandes : `nca project list`, `nca project current`,
`nca project create "Second Cisco Lab"` et
`nca project use second-cisco-lab`.

La création génère un modèle Cisco IOS vide, sans copier les équipements,
adresses IP ou identifiants du projet existant. Le chemin par défaut est
`~/nca-projects/<project-id>` ; `--path` permet de le personnaliser.

La création ne sélectionne pas automatiquement le nouveau projet.
Le projet historique `project-01` conserve son organisation et ses données.
Le registre local se trouve par défaut dans `~/.config/nca-r/projects.json`.

La variable `NCA_R_PROJECTS_FILE` permet de personnaliser le registre.
`NCA_R_PROJECT_CONFIG_DIR`, si définie, reste prioritaire.

Le modèle doit être configuré avant toute sauvegarde réelle. Le support
multi-projet actuel cible Cisco IOS ; les autres constructeurs nécessitent
des adaptateurs spécifiques.

## 6. Automatisations réellement présentes

Le terme « automatisé » doit être associé à un mécanisme précis et à son déclencheur.

| Opération | Mécanisme | Déclenchement et limite |
|---|---|---|
| Collecte des configurations | Ansible, piloté par `scripts/backup.py` | Lancement manuel du playbook ; résultat suivi par appareil |
| Historisation | Git local privé | Nouveau commit uniquement si le contenu change |
| Santé des sauvegardes | Python Backup Manager | `last_success_at` comparé au seuil YAML `stale_after_minutes` |
| Contrôle NET-004/005/006 | Python, Validator + parser IOS | Sur demande CLI ou via l’endpoint d’exécution Assurance |
| Audit de sécurité IOS | Python, Security Audit | Lancement CLI sur des fichiers déposés dans audit/input/ |
| Comparaison des versions | Python, Configuration Diff | Sur demande pour deux révisions disponibles |
| Masquage de valeurs sensibles dans les diffs | Python, filtres regex | Appliqué automatiquement pendant la comparaison |
| Découverte de topologie | Client GNS3 | Requête API lorsque le service est appelé |
| Rapprochement de liens | Python, Topology Reconciliation | Comparaison des liens attendus et découverts lors de l’appel |
| Plan de récupération | Python, Recovery Assistant | Généré à la demande à partir de deux fichiers |
| Affichage | API / interface Web | Consultation par l’utilisateur ; couche non indispensable aux moteurs CLI |

Il n’y a pas encore de timer systemd actif. La collecte se lance manuellement avec `python scripts/backup.py`. Un timer systemd pourra être ajouté après validation du scénario manuel. Le playbook reste en lecture seule et le Recovery Assistant ne déploie rien.

## 7. Organisation du code et rôle des fichiers

### 7.1 Fichiers racine et configuration

| Fichier | Rôle |
|---|---|
| README.md | Présente le sujet académique, les objectifs, la méthode, l’architecture et le fonctionnement |
| requirements.txt | Dépendances Python de l’application : FastAPI, Uvicorn et Jinja2 |
| .gitignore | Exclut l’environnement virtuel, les secrets, configurations locales, preuves, rapports et fichiers temporaires |
| intent/network_intent.example.json | Exemple public de l’état réseau attendu ; à copier puis adapter localement |
| intent/network_intent.json | Fichier actif local, ignoré par Git et non fourni dans le dépôt |

### 7.2 Moteur d’audit Python

| Fichier | Fonction |
|---|---|
| audit/security_audit.py | Analyse les fichiers IOS, applique les contrôles de sécurité ciblés et produit des rapports JSON et Markdown |
| audit/input/ | Répertoire local destiné aux configurations d’entrée expurgées ; les fichiers réels ne sont pas publiés |
| audit/reports/ | Répertoire local des résultats générés ; rapports non versionnés par défaut |
| audit/evidence/ | Répertoire local de preuves facultatives ; non publié |

### 7.3 Moteur de conformité Python

| Fichier | Fonction |
|---|---|
| validation/engine/validator.py | Charge l’Intent et les snapshots, exécute les règles et produit un rapport traçable |
| validation/parsers/ios.py | Extrait les sections d’interface et paramètres Trunk depuis une configuration IOS |
| validation/rules/net_004_trunk_mode.py | Contrôle NET-004 : mode Trunk |
| validation/rules/net_005_trunk_allowed_vlans.py | Contrôle NET-005 : VLAN autorisés |
| validation/rules/net_006_native_vlan.py | Contrôle NET-006 : Native VLAN |
| validation/sources/local_git.py | Connecteur en lecture du dépôt Git local privé : révision, liste des appareils, snapshots et dernier changement |
| scripts/backup.py | Lance Ansible, vérifie les backups par appareil, calcule les empreintes et met à jour l’historique Git privé |
| ansible/playbooks/backup.yml | Sauvegarde le running-config et collecte la sortie show snmp user en lecture seule |
| config/policy.yml | Seuils de fraîcheur, timeouts, VLAN attendus et politique de sécurité |
| validation/tests/ | Package réservé aux tests ; aucun fichier de test unitaire réel n’a été recensé dans la branche actuelle |

### 7.4 Assistance à la récupération Python

| Fichier | Fonction |
|---|---|
| recovery/recovery_assistant.py | Valide les chemins d’entrée, calcule SHA-256, produit un diff inversé, un plan Markdown et des métadonnées JSON ; n’applique rien sur l’équipement |
| recovery/ | Répertoire de sortie local des diffs ; les résultats générés ne sont pas publiés |

### 7.5 Application Python et services métier NCA-R

| Fichier | Fonction métier |
|---|---|
| nca_platform/main.py | Assemble l’application FastAPI, les routes API et les pages de consultation |
| nca_platform/services/assurance.py | Exécute la validation et lit/résume les rapports de conformité |
| nca_platform/services/configuration.py | Résout l’équipement via le mapping local, consulte les snapshots Git et construit l’historique |
| nca_platform/services/configuration_diff.py | Compare deux versions et applique les filtres de masquage avant de renvoyer le diff |
| nca_platform/services/inventory.py | Prépare les données d’inventaire à partir de l’Intent, du mapping, de GNS3 et des résultats disponibles |
| nca_platform/services/dashboard.py | Prépare les indicateurs de synthèse à partir des données et rapports disponibles |
| nca_platform/services/gns3_discovery.py | Client de communication avec l’API GNS3 |
| nca_platform/services/gns3_service.py | Charge la configuration GNS3 locale et récupère les projets/topologies |
| nca_platform/services/topology.py | Charge et structure les informations de topologie |
| nca_platform/services/topology_reconciliation.py | Compare les liens attendus et les liens découverts |
| nca_platform/services/topology_view.py | Prépare les nœuds, ports, liens et informations pour la vue topologique |
| nca_platform/config/device_mapping.local.json | Mapping local entre identifiants logiques et noms des nœuds ; ignoré par Git et à créer dans le laboratoire |

### 7.6 Interface secondaire : templates, CSS et JavaScript

L’interface est une couche de présentation. Elle ne remplace ni Ansible ni les moteurs Python.

**Templates HTML / Jinja2**

| Fichier | Rôle |
|---|---|
| nca_platform/templates/dashboard.html | Vue synthétique principale |
| nca_platform/templates/_sidebar.html | Navigation partagée |
| nca_platform/templates/devices.html | Consultation de l’inventaire |
| nca_platform/templates/backups.html | Consultation de l’historique et des sauvegardes |
| nca_platform/templates/assurance.html | Présentation des rapports de validation |
| nca_platform/templates/topology.html | Visualisation de la topologie du laboratoire |

**Feuilles CSS**

| Fichier | Rôle |
|---|---|
| nca_platform/static/css/dashboard.css | Styles du Dashboard |
| nca_platform/static/css/shell.css | Structure et navigation communes |
| nca_platform/static/css/devices.css | Styles de l’inventaire |
| nca_platform/static/css/backups.css | Styles de la page des versions |
| nca_platform/static/css/assurance.css | Styles des résultats de validation |
| nca_platform/static/css/topology.css | Styles de la topologie |

**JavaScript**

| Fichier | Rôle |
|---|---|
| nca_platform/static/js/devices.js | Chargement et interactions de la page Devices |
| nca_platform/static/js/backups.js | Chargement et interactions de la page Backups |
| nca_platform/static/js/assurance.js | Chargement et interactions de la page Assurance |
| nca_platform/static/js/topology.js | Chargement et interactions de la vue Topology |

### 7.7 Documentation

| Fichier | Contenu |
|---|---|
| docs/METHODOLOGIE_MEMOIRE.md | Démarche de travail et proposition de plan du mémoire BTS ASRI |
| docs/ARCHITECTURE.md | Architecture fonctionnelle et flux techniques |
| docs/FILE_GUIDE.md | Inventaire détaillé des fichiers et de leurs responsabilités |
| docs/INSTALLATION.md | Installation, préparation des sources et exécution des traitements |
| docs/SECURITY_AND_VALIDATION.md | Règles, interprétation des statuts, preuves et limites |
| docs/PROJECT_STATUS.md | État de synchronisation et niveau de vérification des composants |

## 8. Technologies et prérequis

| Technologie / outil | Utilisation |
|---|---|
| Debian 12 | Serveur de laboratoire observé |
| Python 3.11 | Moteurs d’analyse, contrôle, comparaison et récupération |
| FastAPI / Uvicorn | API et exécution de l’application de consultation |
| Jinja2 / HTML / CSS / JavaScript | Interface secondaire |
| Ansible Core 2.22.1 | Exécution du playbook sur le contrôleur |
| cisco.ios 12.0.0 / ansible.netcommon 8.8.1 | Modules Cisco IOS et connexion network_cli |
| Git | Historique local privé des configurations |
| GNS3 API | Informations de topologie du laboratoire |
| JSON | Network Intent, mapping et rapports structurés |

Le fichier `requirements.txt` contient FastAPI, Uvicorn, Jinja2 et PyYAML. Ansible est installé séparément dans un environnement de contrôle Python 3.13 ; les collections sont définies dans `ansible/requirements.yml`. Git et GNS3 sont des outils externes.

## 9. Démarrage et exécution des fonctions principales

### 9.1 Installer NCA-R

Cloner le dépôt :

    git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
    cd nca-r

Installer l'environnement Python de l'application (Python 3.11) :

    python3.11 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt

Installer l'environnement Ansible de contrôle (Python 3.13) :

    python3.13 -m venv ~/.venvs/nca-r-ansible
    ~/.venvs/nca-r-ansible/bin/python -m pip install --upgrade pip
    ~/.venvs/nca-r-ansible/bin/python -m pip install ansible-core==2.22.1
    ~/.venvs/nca-r-ansible/bin/ansible-galaxy collection install -r ansible/requirements.yml

Installer le lanceur CLI :

    chmod +x bin/nca
    mkdir -p ~/.local/bin
    ln -sfn "$PWD/bin/nca" ~/.local/bin/nca

Vérifier :

    nca --version
    nca --help
    nca project --help

Préparer ensuite le Network Intent, le mapping local, l'inventaire
Ansible et les variables Vault du laboratoire. L'inventaire exemple
se trouve dans ansible/inventory/lab.example.yml.

Ne jamais publier les fichiers actifs ou les identifiants réels.

### 9.2 Exécuter la validation de conformité

~~~bash
source .venv/bin/activate
python -m validation.engine.validator
~~~

Préconditions : Network Intent local valide, dépôt Git local du projet initialisé et snapshots des équipements visés disponibles. La validation lit les configurations sauvegardées ; elle ne nécessite pas de connexion SSH en direct ni d'inventaire Ansible au moment de l'exécution.

### 9.3 Exécuter l’audit de sécurité

~~~bash
mkdir -p audit/input
# Placer des fichiers de configuration IOS de test et expurgés dans audit/input/
python audit/security_audit.py
~~~

Les rapports sont enregistrés localement dans audit/reports/. Ne pas utiliser des configurations confidentielles dans une démonstration publique.

### 9.4 Préparer un plan de récupération

~~~bash
python recovery/recovery_assistant.py --help
~~~

L’outil attend un nom d’équipement ainsi que des chemins de fichiers baseline et current situés dans le répertoire du projet. Il génère une proposition, pas une commande de déploiement.

### 9.5 Démarrer l’API et l’interface facultative

~~~bash
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
~~~

L’application Web est indépendante du Backup Manager. La disponibilité d’une page Web n’est pas une preuve que la collecte Ansible, la validation ou la restauration fonctionne.

## 10. Méthodologie adaptée au mémoire pratique BTS ASRI

La démarche proposée est structurée selon les étapes habituelles d’un projet technique : étude de l’existant, analyse des besoins, conception, réalisation, tests, évaluation et documentation. **Elle doit être adaptée et validée par l’encadreur de l’établissement ou de l’entreprise d’accueil ; elle n’est pas présentée comme un modèle réglementaire national imposé.**

Les détails et le plan de rédaction sont dans [docs/METHODOLOGIE_MEMOIRE.md](docs/METHODOLOGIE_MEMOIRE.md).

## 11. Scénario de démonstration recommandé

La démonstration doit utiliser le laboratoire Cisco de test et des données
expurgées. Les accès SSH et le Vault doivent être préparés avant le tournage.

1. Présenter NCA-R :
   `nca --version` et `nca --help`.

2. Présenter les projets :
   `nca project list` et `nca project current`.

3. Montrer une sauvegarde réelle :
   `nca -b`.
   Présenter les statuts par équipement et l'historique Git local.

4. Consulter l'historique :
   `nca -d R1`.
   Expliquer les versions et les dates de sauvegarde.

5. Exécuter les contrôles :
   `nca -s` pour l'audit de sécurité et `nca -c` pour la conformité.
   Expliquer les résultats et les règles NET-004, NET-005 et NET-006.

6. Générer les rapports :
   `nca -R -F`.
   Présenter les sorties JSON, HTML et PDF. Cette commande ne lance pas
   une nouvelle sauvegarde.

7. Montrer la gestion multi-projet :
   `nca project create "Second Cisco Lab"`,
   `nca project list`,
   `nca project use second-cisco-lab`,
   `nca project current`,
   puis `nca project use project-01`.
   Le nouveau modèle doit être configuré avant toute collecte réelle.

8. Conclure sur l'architecture Ansible, Python et Git, l'isolation des
   projets, les limites et les évolutions possibles.

Ne jamais afficher les mots de passe, fichiers Vault, configurations
confidentielles, inventaires réels ou preuves SNMP sensibles.

## 12. Limites techniques et travaux à compléter

Les limites suivantes doivent être prises en compte dans le mémoire et avant une démonstration finale :

- Ansible effectue la collecte ; le Backup Manager Python enregistre les configurations et les preuves dans les répertoires locaux privés.
- La planification périodique systemd et les tests sur les trois équipements réels restent à réaliser.
- La politique VLAN de l’audit utilise actuellement une constante qui diffère de la liste de l’exemple Network Intent ; cette divergence doit être harmonisée avant de comparer les deux résultats comme une politique unique.
- Les règles NET-004/005/006 ne couvrent qu’un sous-ensemble des paramètres réseau.
- La gestion multi-projet actuelle cible Cisco IOS. Le support d'autres constructeurs nécessite des parseurs, règles et adaptateurs dédiés.
- L’audit de sécurité est ciblé et ne remplace pas un audit exhaustif.
- Le diff masque plusieurs motifs connus mais doit être testé sur davantage de syntaxes de configuration.
- Le Recovery Assistant prépare un plan ; il ne restaure pas automatiquement l’équipement.
- La topologie GNS3 représente le laboratoire et non nécessairement un état opérationnel réel.
- Les tests automatisés sont répartis entre tests/ et audit/tests/. Les suites vérifiées pour cette version comprennent 44 tests principaux et 8 tests d'audit de sécurité, tous réussis.
- Node.js n’était pas installé lors de la synchronisation du serveur ; la vérification syntaxique des scripts JavaScript reste à réaliser.
- La collecte des configurations Cisco IOS est implémentée avec Ansible. Netmiko, Paramiko et NAPALM ne font pas partie du chemin de collecte actuellement documenté.

## 13. Sécurité et périmètre d’utilisation

NCA-R est un prototype académique de laboratoire. Utiliser GNS3 ou des équipements de test et des configurations expurgées. Ne pas publier les mots de passe, clés, inventaires réels, fichiers actifs, captures d’écran sensibles, mapping privé, dépôts de configuration ni rapports confidentiels.

Toute restauration réelle nécessite l’identification de l’équipement, la validation de la version de référence, la revue du diff, une approbation explicite, une procédure de changement et une vérification après intervention.

## 14. État de publication

Cette version candidate intègre :

- La sauvegarde automatisée des configurations Cisco IOS.
- L'historisation Git locale et la comparaison des versions.
- L'audit de sécurité et les contrôles de conformité.
- L'assistance à la récupération.
- Les rapports JSON, HTML et PDF.
- La gestion de plusieurs projets Cisco IOS indépendants.
- L'isolation des historiques, preuves, inventaires et rapports.

### Résultats des tests

- Tests principaux : 44 réussis.
- Tests d'audit de sécurité : 8 réussis.
- Total : 52 tests réussis, sans échec.

La publication de cette révision sur GitHub reste à effectuer après
la revue du code et des fichiers à inclure.

Les dépôts Git locaux de configurations, fichiers Vault, inventaires
actifs, mappings privés, preuves et rapports opérationnels restent
exclus de la publication.

La gestion multi-projet actuelle cible Cisco IOS. Les autres
constructeurs nécessitent des adaptateurs spécifiques.
