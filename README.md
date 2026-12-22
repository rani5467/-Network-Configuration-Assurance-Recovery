# NCA-R — Network Configuration Assurance & Recovery

> **Projet académique BTS ASRI — prototype de laboratoire.**  
> NCA-R vise à améliorer la traçabilité des configurations réseau, à vérifier certains paramètres techniques et de sécurité, et à préparer une restauration assistée. Le dépôt décrit l'état réellement versionné sur la branche `main` ; les fonctions locales non encore publiées sont signalées séparément dans [l'état du projet](docs/PROJECT_STATUS.md).

## 1. Problématique

Dans un réseau d'entreprise, les configurations des routeurs et commutateurs évoluent au fil des changements. Sans méthode centralisée, l'administrateur peut rencontrer plusieurs difficultés :

- retrouver rapidement une configuration antérieure après une modification ;
- identifier précisément les lignes ajoutées ou supprimées entre deux versions ;
- vérifier que les VLAN, les trunks et les paramètres de sécurité respectent une politique définie ;
- conserver des preuves datées et liées à la version de configuration contrôlée ;
- préparer une restauration sans appliquer aveuglément une ancienne configuration.

NCA-R propose une chaîne d'outils qui relie les sauvegardes versionnées, le contrôle de conformité, l'audit de sécurité et la préparation d'une restauration supervisée.

## 2. Objectif général

Concevoir et expérimenter un système de **Network Configuration Assurance & Recovery** pour un laboratoire réseau, principalement fondé sur Cisco IOS, Oxidized, Git, Python et GNS3.

Le système doit permettre de :

1. centraliser l'historique des configurations à l'aide d'Oxidized et de Git ;
2. définir l'état attendu du réseau dans un fichier *Network Intent* ;
3. comparer les configurations sauvegardées aux règles définies ;
4. analyser certains paramètres de sécurité Cisco IOS ;
5. découvrir la topologie du laboratoire à travers l'API GNS3 ;
6. générer des éléments de preuve et préparer un plan de restauration contrôlé.

## 3. Architecture générale

Le schéma ci-dessous représente les composants présents dans le dépôt. Il distingue les sources de données : GNS3 fournit la topologie du laboratoire, tandis qu'Oxidized/Git fournit les configurations sauvegardées.

```mermaid
flowchart LR
    GNS3["GNS3 Controller API<br/>Nœuds, ports et liens"]
    OX["Oxidized"]
    GIT[("Dépôt Git Oxidized<br/>Versions des configurations")]
    INTENT["Network Intent<br/>network_intent.json"]
    IOS["Fichiers Cisco IOS<br/>audit/input/*.cfg"]
    DISC["GNS3 Discovery"]
    VAL["Network Compliance<br/>NET-004 / NET-005 / NET-006"]
    AUD["Security Audit"]
    REC["Recovery Assistant"]
    API["FastAPI<br/>API et Dashboard"]
    OUT["Preuves JSON / Markdown<br/>Diff et plan de restauration"]

    GNS3 --> DISC --> API
    OX --> GIT
    GIT --> VAL
    INTENT --> VAL
    IOS --> AUD
    GIT --> REC
    IOS --> REC
    VAL --> OUT
    AUD --> OUT
    REC --> OUT
    OUT --> API
```

## 4. Fonctionnalités dans la version publiée

| Composant | Fonction | État dans le dépôt `main` |
|---|---|---|
| Oxidized / Git | Lire l'historique versionné des configurations | Connecteur de lecture utilisé par le moteur de validation ; Oxidized reste un service externe |
| Network Intent | Décrire les équipements, interfaces, VLAN, liens et le périmètre de validation | Exemple JSON versionné ; le fichier actif est local |
| Network Compliance | Vérifier le mode trunk, les VLAN autorisés et le Native VLAN | Moteur Python CLI avec NET-004, NET-005 et NET-006 |
| Security Audit | Examiner des fichiers Cisco IOS sauvegardés | Moteur Python CLI ; rapports JSON et Markdown |
| GNS3 Discovery | Découvrir projets, nœuds, ports et liens via l'API GNS3 | Client et endpoints FastAPI présents |
| Dashboard | Présenter l'inventaire déclaré et le dernier rapport de validation | Première interface FastAPI/Jinja2 |
| Recovery Assistant | Comparer une configuration actuelle à une référence et préparer un plan | Outil CLI ; aucune connexion ni application de configuration |
| Rapport HTML consolidé | Produire un rapport HTML réunissant les audits | **Non présent dans la version publiée** |

Le détail du périmètre et des éléments locaux non encore synchronisés est indiqué dans [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## 5. Technologies

- **Python 3.11** : moteur de validation, audit et préparation de restauration.
- **FastAPI** et **Uvicorn** : API et application web initiale.
- **Jinja2, HTML et CSS** : rendu du Dashboard.
- **Oxidized** : collecte et sauvegarde périodique des configurations (service externe).
- **Git** : historique, commits et versions de configuration.
- **GNS3 API** : découverte de la topologie du laboratoire.
- **JSON** : Network Intent, paramètres et rapports.

Le code d'analyse et les règles actuellement présentes ciblent principalement les configurations **Cisco IOS**. La propriété `MULTI_VENDOR` de l'exemple d'Intent ne signifie pas que des parseurs multi-constructeurs sont déjà disponibles.

## 6. Démarrage rapide

Les instructions détaillées, y compris la configuration locale d'Oxidized et de GNS3, se trouvent dans [docs/INSTALLATION.md](docs/INSTALLATION.md).

```bash
git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
cd nca-r

python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp intent/network_intent.example.json intent/network_intent.json

uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
```

Ouvrir ensuite [http://127.0.0.1:8000](http://127.0.0.1:8000). La documentation interactive de l'API est disponible sur [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs).

> Le fichier `intent/network_intent.json`, les configurations réelles, les identifiants et les rapports générés ne doivent pas être publiés. L'exemple fourni utilise des plages d'adresses réservées à la documentation : adaptez-le à votre laboratoire avant toute exécution.

## 7. Limites importantes

- Le moteur de validation lit le dernier snapshot du dépôt Git Oxidized ; il ne réalise pas une interrogation SSH en direct du commutateur.
- La découverte GNS3 décrit les nœuds et les liens du projet GNS3. Elle ne prouve pas, à elle seule, l'état opérationnel réel d'une interface Cisco.
- Le moteur Security Audit analyse des fichiers de configuration sauvegardés et des éléments de preuve manuels facultatifs. Il ne garantit pas la sécurité globale d'un équipement.
- Le Recovery Assistant produit un diff inversé et un plan de revue. Il ne se connecte pas aux équipements et n'applique aucune commande.
- Le dépôt ne contient pas encore de playbooks Ansible, de CRUD complet d'inventaire, de tests automatisés détaillés ni de générateur de rapport HTML consolidé.

## 8. Documentation

- [Architecture et flux de données](docs/ARCHITECTURE.md)
- [Guide de tous les fichiers versionnés](docs/FILE_GUIDE.md)
- [Installation et exploitation](docs/INSTALLATION.md)
- [Règles d'audit, preuves et limites](docs/SECURITY_AND_VALIDATION.md)
- [État du projet et feuille de route](docs/PROJECT_STATUS.md)

## 9. Sécurité et utilisation académique

NCA-R est un prototype de laboratoire, pas une solution certifiée pour un réseau de production. Utilisez des équipements virtuels ou des configurations de test. Protégez les fichiers de configuration, les identifiants GNS3 et les rapports d'audit. Toute restauration doit être relue et approuvée par un administrateur avant une éventuelle application manuelle.

