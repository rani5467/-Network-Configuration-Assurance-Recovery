# Architecture technique de NCA-R

## 1. Vue d'ensemble

NCA-R est organisé autour de plusieurs composants Python indépendants. La plateforme FastAPI sert de point de consultation initial ; les moteurs de validation, d'audit et de restauration peuvent aussi être exécutés en ligne de commande.

```mermaid
flowchart TB
    subgraph SOURCES["Sources"]
      NI["intent/network_intent.json"]
      OG[("Oxidized Git Repository")]
      CFG["Fichiers Cisco IOS<br/>audit/input/*.cfg"]
      G3["GNS3 Controller API"]
    end

    subgraph ENGINES["Moteurs"]
      V["validation.engine.validator"]
      S["audit.security_audit"]
      R["recovery.recovery_assistant"]
      D["GNS3Client / Discovery"]
    end

    subgraph OUTPUTS["Résultats"]
      VR["validation/reports/*.json"]
      AR["audit/reports/*.json et *.md"]
      RP["recovery/*.diff<br/>reports/*.json et *.md"]
      TOPO["Topologie découverte"]
    end

    subgraph WEB["Interface"]
      APP["FastAPI — nca_platform/main.py"]
      DASH["Dashboard Jinja2"]
    end

    NI --> V
    OG --> V
    CFG --> S
    CFG --> R
    OG --> R
    G3 --> D --> TOPO --> APP
    V --> VR --> APP
    S --> AR
    R --> RP
    APP --> DASH
```

## 2. Les sources de données

### 2.1 Network Intent

Le fichier actif attendu est `intent/network_intent.json`. Il est volontairement ignoré par Git pour éviter de versionner des paramètres propres à un environnement. Le dépôt fournit `intent/network_intent.example.json` comme modèle.

L'Intent décrit notamment :

- les métadonnées du projet et son environnement ;
- les équipements, leur rôle, leur plateforme et leur adresse de gestion ;
- le serveur de gestion ;
- les VLAN et leurs réseaux ;
- les interfaces, leur mode, leur VLAN natif et les VLAN autorisés ;
- les liens entre les équipements ;
- le périmètre et les états de résultat du moteur de validation.

L'Intent représente une **conception attendue**. Il ne constitue pas une preuve de l'état opérationnel du réseau.

### 2.2 Oxidized et Git

Oxidized est chargé de collecter et de versionner les configurations. Le dépôt NCA-R ne contient pas la configuration complète du service Oxidized ; il lit son dépôt Git local.

Le connecteur `validation/sources/oxidized_git.py` utilise Git en lecture seule pour :

1. identifier le commit HEAD ;
2. lister les équipements présents à cette révision ;
3. récupérer le fichier de configuration d'un équipement ;
4. calculer son identifiant Blob ;
5. retrouver le dernier changement enregistré pour cet équipement.

Le chemin par défaut utilisé par le connecteur est `/var/lib/oxidized/repo.git`. Il doit être accessible en lecture par le compte qui exécute NCA-R.

### 2.3 GNS3

Le client `GNS3Client` interroge l'API du contrôleur GNS3. Il récupère les projets, les nœuds, les ports et les liens. Les liens suspendus sont signalés séparément.

La découverte GNS3 et la validation des configurations sont deux opérations différentes : un lien GNS3 non suspendu n'est pas une preuve que l'interface réseau est opérationnelle au niveau IOS.

## 3. Moteur Network Compliance

Le point d'entrée est `validation/engine/validator.py`.

```mermaid
flowchart TD
    A["Démarrer run_validation()"] --> B["Lire Network Intent"]
    B --> C["Vérifier le périmètre des interfaces"]
    C --> D["Charger un snapshot Oxidized/Git"]
    D --> E["Analyser les configurations IOS"]
    E --> F["Exécuter NET-004"]
    E --> G["Exécuter NET-005"]
    E --> H["Exécuter NET-006"]
    F --> I["Assembler les résultats et les preuves"]
    G --> I
    H --> I
    I --> J["Écrire un rapport JSON horodaté"]
```

Chaque interface incluse dans le périmètre reçoit les trois contrôles :

- **NET-004** : vérification du mode Trunk attendu ;
- **NET-005** : comparaison de la liste des VLAN autorisés avec l'Intent ;
- **NET-006** : vérification du Native VLAN attendu.

Le rapport conserve la révision Git et des informations de provenance par équipement, notamment le Blob ID et le dernier changement. Le rapport est écrit dans `validation/reports/` avec des permissions restrictives.

## 4. Moteur Security Audit

Le point d'entrée est `audit/security_audit.py`. Il lit les fichiers `.cfg` présents dans `audit/input/`, analyse les sections globales, interfaces et lignes VTY, puis exécute des contrôles de sécurité Cisco IOS.

Le moteur produit un rapport JSON et Markdown par équipement ainsi qu'un résumé JSON global. Les rapports sont créés avec des permissions `0600`.

Le moteur est actuellement distinct de Network Compliance : il utilise ses propres entrées `.cfg` et ses paramètres internes. Il ne faut pas supposer qu'il consomme automatiquement le snapshot Oxidized utilisé par le moteur NET.

## 5. Recovery Assistant

Le point d'entrée est `recovery/recovery_assistant.py`.

```mermaid
flowchart TD
    A["Configuration de référence"] --> C["Calcul du SHA-256"]
    B["Configuration actuelle"] --> D["Calcul du SHA-256"]
    C --> E["Diff inversé : actuel vers référence"]
    D --> E
    E --> F["Plan Markdown + métadonnées JSON"]
    E --> G["Fichier .diff"]
    F --> H["Revue et approbation humaine"]
    G --> H
    H --> I["Application manuelle éventuelle<br/>hors du programme"]
```

Le programme vérifie que les fichiers d'entrée se trouvent dans le répertoire du projet, calcule leur SHA-256, génère un diff inversé et prépare un plan. Il n'exécute aucune commande sur un équipement et ne déploie aucune configuration.

## 6. Couche Web

`nca_platform/main.py` expose actuellement les endpoints suivants :

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/` | Dashboard HTML |
| GET | `/api/health` | État de santé de l'application |
| GET | `/api/dashboard` | Données du Dashboard |
| GET | `/api/gns3/projects` | Liste des projets GNS3 |
| GET | `/api/topology?project_id=...` | Topologie découverte d'un projet GNS3 |
| GET | `/api/docs` | Documentation OpenAPI interactive |

Le Dashboard utilise Jinja2 et le fichier CSS `nca_platform/static/css/dashboard.css`. Dans la version publiée, les liens Backups et Recovery affichés dans le menu sont des éléments « Later » : ils ne correspondent pas à des pages Web intégrées.

## 7. Frontières et limites de confiance

- L'Intent décrit l'état attendu ; il ne prouve pas l'état courant.
- Oxidized/Git contient un état sauvegardé à une révision donnée ; ce n'est pas une interrogation temps réel.
- GNS3 décrit le laboratoire simulé ; il ne remplace pas les commandes de vérification opérationnelle IOS.
- Les états `PASS` de l'audit ne garantissent pas la sécurité complète du routeur ou du commutateur.
- Une proposition de restauration doit être examinée, approuvée et exécutée selon une procédure contrôlée.

