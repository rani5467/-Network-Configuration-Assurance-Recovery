# NCA-R — Network Configuration Assurance & Recovery

> Projet académique BTS ASRI — plateforme de laboratoire en cours de développement.

NCA-R est le projet développé dans le cadre de ce travail. Il vise à analyser, vérifier et documenter l'état des configurations réseau, à réaliser des contrôles de conformité et de sécurité, et à préparer une récupération assistée.

## 1. Identité du projet

NCA-R est une plateforme d'assurance des configurations réseau. Ses fonctions sont complémentaires :

- **Configuration Management** : consulter les configurations sauvegardées, leur historique et les différences entre versions.
- **Network Compliance** : comparer des paramètres réseau à un état attendu décrit dans un *Network Intent*.
- **Security Audit** : examiner des configurations Cisco IOS à la recherche de paramètres faibles ou de non-conformités ciblées.
- **Assurance** : lancer et présenter les résultats des contrôles et leur historique.
- **Recovery Assistance** : comparer une configuration actuelle à une référence et préparer un plan de retour contrôlé.
- **Topology** : découvrir et représenter la topologie du laboratoire à partir des informations disponibles via GNS3.

### Oxidized est un outil externe, pas le projet NCA-R

[Oxidized](https://github.com/ytti/oxidized) est un logiciel open source indépendant, spécialisé dans la collecte et la sauvegarde des configurations réseau. NCA-R l'intègre comme source externe de configurations versionnées.

NCA-R ne cherche pas à réimplémenter Oxidized. Dans le laboratoire actuel, Oxidized collecte les configurations, puis les enregistre dans un dépôt Git. Les composants NCA-R lisent ces données afin d'effectuer leurs propres opérations d'analyse, de validation, d'audit et de préparation de récupération. L'interface Web d'Oxidized reste celle de cet outil externe.

## 2. Problématique

Dans un réseau d'entreprise, les configurations des routeurs et commutateurs évoluent au fil des interventions. L'administrateur doit pouvoir retrouver une version antérieure, comprendre les changements, vérifier certains paramètres selon une politique définie et préparer une récupération sans restaurer aveuglément un ancien fichier.

NCA-R étudie comment relier l'historique des configurations à des contrôles de conformité, à un audit de sécurité et à une procédure de récupération supervisée.

## 3. Architecture générale

~~~mermaid
flowchart TB
  subgraph EXT["Outils et sources externes"]
    DEV["Routeurs et commutateurs"]
    OX["Oxidized<br/>outil externe de sauvegarde"]
    GIT[("Dépôt Git Oxidized")]
    GNS3["Contrôleur GNS3 / API"]
    DEV --> OX --> GIT
  end

  subgraph NCA["NCA-R — plateforme développée"]
    INTENT["Network Intent"]
    CFG["Configuration & Diff"]
    VAL["Network Compliance"]
    AUD["Security Audit"]
    ASS["Assurance"]
    REC["Recovery Assistant"]
    TOP["Topology & Reconciliation"]
    WEB["FastAPI / interface Web"]
    GIT --> CFG
    GIT --> VAL
    INTENT --> VAL
    CFG --> WEB
    VAL --> ASS
    AUD --> ASS
    VAL --> WEB
    AUD --> WEB
    REC --> WEB
    GNS3 --> TOP --> WEB
  end
~~~

Cette vue est conceptuelle. La présence d'un fichier ou d'une route ne prouve pas à elle seule qu'un module est démarré ou que toutes ses intégrations fonctionnent. L'état précis de synchronisation entre le serveur Debian et GitHub est documenté dans [PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## 4. Modules NCA-R

| Module | Responsabilité |
|---|---|
| Configuration | Accès aux configurations et à leurs métadonnées |
| Configuration Diff | Comparaison entre versions et présentation des changements |
| Network Intent | Définition déclarative de l'état réseau attendu |
| Validation / Network Compliance | Règles NET-004, NET-005 et NET-006 dans la base publiée |
| Security Audit | Contrôles ciblés de sécurité sur des configurations Cisco IOS |
| Assurance | Orchestration et présentation des validations et de leur historique |
| Recovery Assistant | Diff inversé, empreintes et plan de récupération soumis à revue humaine |
| Inventory | Fonctions de gestion et de présentation de l'inventaire |
| GNS3 Discovery / Topology | Découverte des projets, nœuds, ports et liens, puis représentation et rapprochement de la topologie |
| Dashboard / API | Accès aux fonctions et présentation des informations |

Le [guide des fichiers](docs/FILE_GUIDE.md) distingue les fichiers de la branche publique de ceux recensés dans le répertoire de travail du serveur.

## 5. Technologies

- **Python 3.11** : logique applicative et moteurs d'analyse.
- **FastAPI / Uvicorn** : API et serveur de l'application Web.
- **Jinja2, HTML, CSS et JavaScript** : interface Web.
- **Git** : historique des versions de configuration.
- **Oxidized** : outil tiers de collecte et de sauvegarde, exploité séparément.
- **GNS3 API** : source externe pour la découverte du laboratoire.
- **JSON** : Network Intent, paramètres locaux et rapports.

Les règles et parseurs actuellement recensés ciblent principalement Cisco IOS. La présence d'un champ multi-vendeur dans un exemple d'Intent ne signifie pas qu'une prise en charge multi-vendeur a déjà été testée.

## 6. Démarrage de la version publiée

~~~bash
git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
cd nca-r
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp intent/network_intent.example.json intent/network_intent.json
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
~~~

Les étapes de configuration des outils externes et des données locales sont décrites dans [INSTALLATION.md](docs/INSTALLATION.md). Les fichiers actifs de laboratoire, les identifiants, les sauvegardes réelles et les rapports sensibles ne doivent pas être ajoutés au dépôt.

## 7. Limites importantes

- Oxidized est un composant externe ; il collecte les configurations. NCA-R exploite les données versionnées qu'il rend disponibles.
- Le connecteur Git lit un snapshot historisé ; cela ne constitue pas une interrogation SSH en direct d'un équipement.
- GNS3 fournit une représentation du laboratoire ; elle ne prouve pas à elle seule l'état opérationnel réel des interfaces.
- Le moteur Security Audit effectue des contrôles ciblés et ne garantit pas la sécurité globale d'un équipement.
- Le Recovery Assistant prépare une analyse et un plan. Il n'applique pas automatiquement une configuration sur un routeur ou un commutateur.
- Les fonctions présentes sur le serveur ne sont pas toutes synchronisées dans la branche GitHub. Consulter l'état du projet avant de considérer un clone public comme identique au serveur.
- Ansible n'est pas une dépendance identifiée dans l'environnement inspecté et aucun playbook Ansible n'a été recensé.

## 8. Documentation

- [Architecture technique](docs/ARCHITECTURE.md)
- [Guide des fichiers](docs/FILE_GUIDE.md)
- [Installation et exploitation](docs/INSTALLATION.md)
- [Sécurité, validation et preuves](docs/SECURITY_AND_VALIDATION.md)
- [État du projet et synchronisation](docs/PROJECT_STATUS.md)

## 9. Cadre d'utilisation

NCA-R est un prototype académique de laboratoire, et non une solution certifiée pour un réseau de production. Utiliser des équipements virtuels ou des configurations de test. Protéger les configurations réelles, les identifiants GNS3, les clés et les rapports. Toute restauration doit faire l'objet d'une revue et d'une approbation humaines.
