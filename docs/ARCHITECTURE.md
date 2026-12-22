# Architecture technique de la solution NCA-R

## 1. Positionnement technique et académique

L’intitulé académique proposé est :

**Conception et mise en œuvre d’une solution intégrée d’automatisation de la sauvegarde, du contrôle de conformité et de l’audit de sécurité des configurations réseau, avec assistance à la restauration.**

NCA-R est le nom technique du prototype. Le cœur du projet est constitué des traitements réseau et des modules Python : lecture de snapshots, validation, audit, comparaison, inventaire, rapprochement et récupération assistée.

L’API FastAPI et l’interface Web sont une couche secondaire. Elles présentent certains résultats et facilitent l’interaction avec les fonctions du projet, mais la finalité du travail ne se réduit pas à la réalisation d’un site.

### Responsabilités séparées

- **Équipements réseau :** source des configurations.
- **Oxidized :** outil indépendant qui effectue la collecte périodique et enregistre les configurations.
- **Git :** historisation des snapshots produits par Oxidized.
- **Network Intent :** description locale et déclarative de l’état attendu.
- **NCA-R / Python :** moteur d’analyse, conformité, audit ciblé, comparaison et récupération assistée.
- **GNS3 :** source externe des métadonnées de topologie du laboratoire.
- **API / Web :** accès et présentation facultatifs des traitements NCA-R.

## 2. Architecture fonctionnelle

~~~mermaid
flowchart TB
  subgraph NET["Équipements du laboratoire"]
    R["Routeurs Cisco"]
    S["Commutateurs Cisco"]
  end

  subgraph EXT["Outils externes"]
    OX["Oxidized<br/>collecte périodique SSH"]
    GIT[("Dépôt Git des snapshots")]
    GNS["GNS3 Controller API"]
  end

  subgraph CORE["NCA-R — cœur applicatif développé"]
    subgraph PY["Traitements Python"]
      CM["Configuration / History"]
      DIFF["Configuration Diff<br/>secret redaction"]
      INT["Network Intent"]
      VAL["Parser IOS + Validator<br/>NET-004 / 005 / 006"]
      AUD["Security Audit<br/>analyse IOS ciblée"]
      REC["Recovery Assistant<br/>SHA-256 + reverse diff + plan"]
      INV["Inventory / Topology Reconciliation"]
      REP[("Rapports et métadonnées")]
    end
    API["FastAPI — couche d'accès secondaire"]
    UI["Jinja2 / HTML / CSS / JavaScript<br/>interface facultative"]
  end

  R --> OX
  S --> OX
  OX --> GIT
  GIT --> CM
  GIT --> VAL
  INT --> VAL
  GIT --> DIFF
  CM --> REC
  GIT --> REC
  INT --> INV
  GNS --> INV
  GIT --> INV
  VAL --> REP
  AUD --> REP
  REC --> REP
  CM --> API
  VAL --> API
  INV --> API
  REP --> API
  API --> UI
~~~

Le schéma décrit des flux logiques. Il ne signifie pas que tous les moteurs sont exécutés par un même ordonnanceur. Les déclencheurs et les limites propres à chaque fonction sont décrits ci-dessous.

## 3. Chaîne de sauvegarde externe

### 3.1 Oxidized

Oxidized est installé et exploité séparément de NCA-R. Dans l’environnement Debian inspecté le 22 décembre 2026, les paramètres suivants ont été relevés :

| Paramètre | Valeur observée |
|---|---|
| Oxidized | 0.38.1 |
| oxidized-web | 0.19.0 |
| Service | oxidized.service |
| Compte système | oxidized |
| Configuration | /var/lib/oxidized/config |
| Inventaire | /var/lib/oxidized/router.db |
| Dépôt Git | /var/lib/oxidized/repo.git |
| Intervalle | 3600 secondes |
| Input | SSH |
| Source | CSV |
| Output | Git |
| Timeout / retries / threads | 20 s / 1 / 1 |
| Web local | 127.0.0.1:8888 |

Ces informations décrivent un environnement de laboratoire, pas des paramètres obligatoires pour toute installation. L’inventaire réel, les mots de passe et la configuration complète restent locaux.

La présence d’un nœud dans l’inventaire Oxidized ne prouve pas qu’une connexion SSH ou qu’une sauvegarde a réussi. Les connexions doivent être contrôlées séparément.

### 3.2 Git des configurations

Oxidized enregistre les configurations dans un dépôt Git. Celui-ci permet de retrouver les révisions et l’historique de chaque équipement. Le connecteur validation/sources/oxidized_git.py utilise ce dépôt en lecture.

Un snapshot Git représente une configuration sauvegardée à un moment donné. Il ne prouve pas que l’équipement possède encore cette configuration en direct.

## 4. Cœur Python NCA-R

### 4.1 Lecture des configurations et historique

Le service nca_platform/services/configuration.py charge un mapping local pour associer un identifiant NCA-R à un nom de nœud Oxidized. Il appelle Git pour lire le HEAD, les fichiers des équipements, les versions et les derniers changements.

### 4.2 Comparaison et masquage

Le service nca_platform/services/configuration_diff.py :
- vérifie que les deux révisions sélectionnées appartiennent à l’historique de l’équipement ;
- récupère les deux configurations ;
- limite la taille des configurations traitées ;
- masque les valeurs reconnues par ses motifs de secrets ;
- construit un diff unifié ;
- limite la longueur du diff renvoyé ;
- expose un résumé des lignes ajoutées/supprimées et des valeurs masquées.

Le masquage ne garantit pas l’identification de toutes les syntaxes de secrets existantes.

### 4.3 Network Intent et moteur de conformité

Le fichier intent/network_intent.example.json est un modèle public. Le fichier actif est local et ignoré par Git.

Le moteur validation/engine/validator.py :
1. charge le Network Intent ;
2. lit un snapshot d’une révision Git ;
3. analyse la configuration Cisco IOS ;
4. sélectionne les interfaces du périmètre ;
5. exécute les validateurs enregistrés ;
6. calcule les résultats et statuts ;
7. génère un rapport JSON avec l’horodatage et la révision source.

Règles présentes :
- NET-004 : mode Trunk ;
- NET-005 : liste des VLAN autorisés ;
- NET-006 : Native VLAN.

### 4.4 Security Audit

audit/security_audit.py est un moteur distinct du Validator. Il analyse les fichiers placés dans audit/input/ et produit des rapports JSON et Markdown.

Contrôles ciblés présents : SSH, VTY, authentification console/AUX, timeout, comptes locaux, enable secret, VLAN de gestion, restriction des trunks, SNMP, HTTP, logging et ACL.

Dans la version actuelle :
- l’audit ne se connecte pas directement aux équipements ;
- il ne récupère pas automatiquement les snapshots depuis Oxidized ;
- les résultats sont des contrôles partiels, pas une certification de sécurité globale.

### 4.5 Récupération assistée

recovery/recovery_assistant.py :
- restreint les chemins d’entrée au dossier du projet ;
- lit une configuration de référence et une configuration courante ;
- calcule leur empreinte SHA-256 ;
- calcule le diff inversé vers la référence ;
- produit un rapport Markdown et des métadonnées JSON ;
- marque l’approbation comme non obtenue et l’exécution comme non effectuée.

Aucune connexion aux équipements ni application automatique n’est réalisée par ce script.

### 4.6 Inventaire et topologie

Les services GNS3 interrogent l’API locale et préparent les données des projets, nœuds, ports et liens.

- inventory.py associe les identités du Network Intent, le mapping local, les éléments topologiques et certaines informations des snapshots et résultats.
- topology.py charge les données de topologie.
- topology_reconciliation.py rapproche les liens décrits par l’Intent et les liens découverts via GNS3.
- topology_view.py prépare les données des nœuds, ports et liens pour les consommateurs de la plateforme.

GNS3 décrit le laboratoire simulé ; les données de topologie ne constituent pas une validation opérationnelle de chaque lien réseau.

### 4.7 Assurance et rapports

services/assurance.py exécute le moteur de validation et lit les rapports JSON d’assurance et leur historique. Cette fonction ne fusionne pas automatiquement les résultats du Security Audit dans la même campagne.

Les résultats de l’audit, de la validation et de la récupération doivent garder leur source, leur date et leur périmètre.

## 5. Automatisations et déclencheurs

| Fonction | Automatisation | Déclencheur |
|---|---|---|
| Collecte SSH et sauvegarde | Oxidized, externe | Planification de son service |
| Versionnement Git | Git via Oxidized | Commit lorsqu’une configuration change |
| Validation de conformité | Python | CLI ou appel API Assurance |
| Audit de sécurité | Python | CLI sur fichiers locaux d’entrée |
| Diff et masquage | Python | Appel de comparaison de deux commits |
| Découverte GNS3 | API externe + Python | Requête du service |
| Rapprochement de topologie | Python | Appel du service de réconciliation |
| Récupération assistée | Python | Commande CLI avec deux fichiers |
| Présentation | FastAPI / Web | Requête utilisateur |

Il n’existe pas, dans les composants recensés, d’ordonnanceur NCA-R global exécutant automatiquement toutes les analyses. Ansible, ses playbooks et le déploiement automatique de configurations ne sont pas confirmés dans l’environnement actuel.

## 6. Couche API et interface secondaire

nca_platform/main.py assemble FastAPI et expose des routes de santé, inventaire, topologie, configuration, historique, comparaison et assurance. Les pages Jinja2 et les ressources CSS/JavaScript offrent une couche de consultation.

L’application Web ne doit pas être décrite comme le mécanisme qui sauvegarde ou audite directement les équipements. Ces responsabilités appartiennent aux outils et moteurs précédemment décrits.

## 7. Données locales et sécurité

Données locales à protéger :
- intent/network_intent.json ;
- nca_platform/config/device_mapping.local.json ;
- ~/.config/nca-r/gns3.json ;
- /var/lib/oxidized/config ;
- /var/lib/oxidized/router.db ;
- /var/lib/oxidized/repo.git ;
- configurations réelles, preuves et rapports d’audit.

Les exemples synthétiques peuvent être publiés après examen. Les données réelles ne doivent pas être ajoutées à Git.

## 8. Niveau de vérification et limites

Au cours de la synchronisation de la branche, la compilation Python a réussi avec Python 3.11.2. La vérification syntaxique JavaScript n’a pas été effectuée car Node.js n’était pas installé. La présence des modules et des routes ne démontre pas à elle seule que tous les scénarios ont été testés.

La documentation de sécurité précise les contrôles actuels et les écarts connus, notamment la différence entre la liste de VLAN de l’exemple Intent et la constante définie dans le moteur Security Audit.
