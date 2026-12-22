# Architecture technique de NCA-R

## 1. Positionnement

NCA-R est la plateforme développée dans ce projet. Elle ne doit pas être confondue avec Oxidized.

**Oxidized est un logiciel tiers autonome** dont la responsabilité est la collecte et la sauvegarde périodique des configurations des équipements réseau. NCA-R exploite les configurations historisées dans le dépôt Git associé pour réaliser des traitements supplémentaires : consultation, comparaison, validation, audit et préparation d'une récupération.

Les responsabilités sont distinctes :

- équipements réseau : source des configurations ;
- Oxidized : collecte et sauvegarde ;
- Git : conservation des versions et de leur provenance ;
- NCA-R : analyse, assurance, audit, comparaison, visualisation et assistance à la récupération ;
- GNS3 : source externe d'informations sur la topologie du laboratoire.

## 2. Vue en couches

~~~mermaid
flowchart TB
  subgraph NETWORK["Couche réseau de laboratoire"]
    R["Routeurs"]
    S["Commutateurs"]
  end
  subgraph BACKUP["Outil tiers de sauvegarde"]
    OX["Oxidized<br/>SSH / collecte planifiée"]
    REPO[("Git repository<br/>snapshots et historique")]
    R --> OX
    S --> OX
    OX --> REPO
  end
  subgraph SOURCES["Autres sources"]
    NI["Network Intent JSON"]
    GNS["GNS3 Controller API"]
    CFG["Fichiers IOS de test"]
  end
  subgraph PLATFORM["NCA-R — application développée"]
    API["FastAPI / Web UI"]
    CM["Configuration & Diff"]
    V["Validation Engine"]
    A["Security Audit"]
    AS["Assurance"]
    T["Topology / Discovery / Reconciliation"]
    REC["Recovery Assistant"]
    REPO --> CM
    REPO --> V
    NI --> V
    CFG --> A
    REPO --> REC
    CFG --> REC
    GNS --> T
    CM --> API
    V --> AS
    A --> AS
    AS --> API
    T --> API
    REC --> API
  end
~~~

Le diagramme exprime les flux logiques recensés dans le projet. Les liaisons doivent être confirmées par des tests d'intégration avant d'être considérées comme opérationnelles dans tous les cas.

## 3. Couche externe : Oxidized et Git

### 3.1 Rôle d'Oxidized

Oxidized est installé et exploité comme service indépendant sur le serveur Debian inspecté. Les informations constatées lors de l'inventaire du 22 décembre 2026 sont :

| Paramètre | Valeur observée |
|---|---|
| Version Oxidized | 0.38.1 |
| Version oxidized-web | 0.19.0 |
| Service systemd | oxidized.service |
| Compte système | oxidized |
| Fichier de configuration | /var/lib/oxidized/config |
| Répertoire de travail | /var/lib/oxidized |
| Interface Web locale | 127.0.0.1:8888 |
| Intervalle de collecte configuré | 3600 secondes |
| Timeout | 20 secondes |
| Retries | 1 |
| Threads | 1 |
| Input | SSH |
| Source | CSV |
| Output | Git |

La page Web a répondu HTTP 200 après redirection vers /nodes pendant le contrôle. Trois nœuds étaient chargés dans l'inventaire Oxidized. Le chargement d'un nœud ne signifie cependant pas que sa collecte a réussi.

Les paramètres, mots de passe, adresses réelles et contenu de router.db sont locaux et ne sont pas reproduits dans ce dépôt.

### 3.2 Dépôt Git Oxidized

Le dépôt local observé est /var/lib/oxidized/repo.git. Il contient un historique de configurations par équipement.

Le connecteur **validation/sources/oxidized_git.py** présent dans la base publiée permet de lire une révision Git et les snapshots des équipements. Le chemin doit être accessible en lecture par le processus qui exécute NCA-R.

Git est ici une source de données versionnées. Il ne garantit pas que la configuration sauvegardée correspond toujours à l'état courant du périphérique.

## 4. Couche NCA-R : modules applicatifs

Le répertoire de travail Debian recensé contient les modules suivants. Cette liste est un inventaire de fichiers ; elle ne remplace pas une revue ligne par ligne du code ni les tests fonctionnels.

| Module / fichiers | Responsabilité représentée |
|---|---|
| nca_platform/main.py | Application FastAPI et déclaration des routes |
| services/configuration.py | Accès et présentation des configurations |
| services/configuration_diff.py | Comparaison et filtrage des différences |
| services/inventory.py | Fonctions liées à l'inventaire |
| services/dashboard.py | Données de synthèse du Dashboard |
| services/assurance.py | Services utilisés par la partie Assurance |
| services/gns3_discovery.py | Interrogation et normalisation des données GNS3 |
| services/gns3_service.py | Accès aux paramètres et services GNS3 |
| services/topology.py | Construction de la topologie |
| services/topology_reconciliation.py | Rapprochement de topologies |
| services/topology_view.py | Préparation des données destinées à la vue Topology |
| validation/engine/validator.py | Orchestration de Network Compliance |
| validation/rules/ | Règles NET-004, NET-005 et NET-006 |
| validation/sources/oxidized_git.py | Lecture des configurations depuis Git/Oxidized |
| audit/security_audit.py | Moteur d'audit des configurations Cisco IOS |
| recovery/recovery_assistant.py | Diff inversé et plan de récupération assistée |

### 4.1 Network Intent et Validation

Le Network Intent décrit l'état attendu : équipements, interfaces, VLAN, paramètres et périmètre des contrôles. Le moteur de validation utilise ce référentiel et un snapshot de configuration versionné pour évaluer les règles disponibles.

Règles présentes dans la base publiée :

- **NET-004** : mode trunk attendu ;
- **NET-005** : VLAN autorisés sur le trunk ;
- **NET-006** : Native VLAN attendu.

Les résultats et leurs métadonnées de provenance sont écrits dans des rapports locaux. Une lecture de snapshot ne doit pas être présentée comme une interrogation en temps réel.

### 4.2 Security Audit

Le moteur **audit/security_audit.py** analyse des configurations IOS fournies localement. Les entrées d'audit sont distinctes du flux de validation Network Intent. Dans la version publiée, l'audit n'interroge pas directement les équipements et ne consomme pas automatiquement le snapshot Oxidized.

### 4.3 Assurance

Les fichiers **services/assurance.py**, **templates/assurance.html**, **static/js/assurance.js** et **static/css/assurance.css** sont recensés dans le répertoire serveur. Les routes associées permettent, d'après l'analyse statique de main.py, de lancer des validations et de consulter les rapports et l'historique.

L'analyse statique des routes n'établit pas que l'application Web était démarrée ni que toutes ces routes ont été testées par HTTP au moment de l'inventaire.

### 4.4 Recovery Assistant

Le Recovery Assistant compare un état courant à une configuration de référence, calcule des empreintes, construit un diff inversé et génère un plan de revue. Il s'agit d'une **assistance à la récupération**, et non d'un moteur qui se connecte aux périphériques et déploie automatiquement les commandes.

### 4.5 Topology et GNS3

Les composants GNS3 récupèrent des informations sur les projets, nœuds, ports et liens via l'API du contrôleur. Les modules de réconciliation et de visualisation préparent ces informations pour l'interface NCA-R.

La topologie GNS3 décrit le laboratoire simulé. Elle ne prouve pas à elle seule qu'un lien est opérationnel au niveau réseau ou IOS.

## 5. API identifiée dans le code serveur

L'analyse statique de nca_platform/main.py a relevé les routes suivantes dans la version présente sur le serveur :

| Domaine | Routes recensées |
|---|---|
| Santé et Dashboard | GET /api/health, GET /api/dashboard, GET / |
| GNS3 et Topology | GET /api/gns3/projects, GET /api/topology, GET /api/topology/reconciliation, GET /api/topology/view, GET /topology |
| Devices / Inventory | GET /api/devices, GET /api/devices/{device_id}, GET /devices |
| Configuration | GET /api/configuration, GET /api/devices/{device_id}/configuration/history, GET /api/devices/{device_id}/configuration/diff, GET /backups |
| Assurance | GET /api/assurance, GET /api/assurance/history, GET /api/assurance/reports/{report_id}, POST /api/assurance/run, GET /assurance |

Il s'agit d'une liste extraite du code, pas d'un résultat de test HTTP pour chacune des routes.

## 6. Données et artefacts

Les données suivantes sont produites ou utilisées localement :

- Network Intent actif ;
- inventaire CSV d'Oxidized ;
- dépôt Git des configurations ;
- paramètres locaux GNS3 ;
- rapports de validation et d'audit ;
- rapports et artefacts de récupération.

Les fichiers actifs, les configurations réelles et les rapports contenant des informations sensibles doivent rester hors de Git. Seuls des exemples synthétiques et des documents expurgés peuvent être publiés.

## 7. Déploiement et état d'exécution observé

Au moment de l'inventaire, le service Oxidized était actif et son interface répondait. En revanche, aucun processus Uvicorn/NCA-R ni service systemd NCA-R n'a été relevé, et aucun processus n'écoutait sur le port applicatif 8000. L'application doit donc être considérée comme présente dans le répertoire de travail, mais non démarrée lors de cette vérification.

Consulter [PROJECT_STATUS.md](PROJECT_STATUS.md) pour les détails et la distinction entre code serveur, code publié et tests réellement effectués.

## 8. Frontières de confiance

- un snapshot Git est une preuve de ce qui a été sauvegardé, pas de l'état courant ;
- GNS3 fournit des métadonnées de laboratoire, pas une preuve complète de fonctionnement ;
- un résultat PASS est limité à la règle évaluée ;
- les rapports doivent conserver leurs métadonnées de provenance ;
- une restauration doit être revue, approuvée et appliquée par une procédure contrôlée ;
- les services externes et NCA-R doivent être surveillés séparément.
