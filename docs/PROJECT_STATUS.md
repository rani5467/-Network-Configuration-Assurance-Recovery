# État du projet et synchronisation GitHub / Debian

**Date de référence : 22 décembre 2026.**

Ce document sépare trois niveaux de preuve :

1. **Publié sur GitHub** : fichiers présents dans la branche publique main.
2. **Présent sur le serveur Debian** : fichiers recensés dans /home/toufik/network-project, mais pas nécessairement publiés.
3. **Vérifié en exécution** : services ou fonctions pour lesquels un contrôle réel a été effectué.

Cette distinction est essentielle : NCA-R est le projet développé ; Oxidized est un outil externe intégré.

## 1. État de GitHub

Le dépôt public est :

https://github.com/rani5467/-Network-Configuration-Assurance-Recovery

La branche main examinée pointe vers le commit :

a0cf7bb20af3625f323a06467e237eeb6f91bff9

Ce commit a ajouté la première documentation française à la base initiale. La branche contient la base initiale de NCA-R : moteur d'audit, plateforme FastAPI de départ, découverte GNS3, Recovery Assistant, moteur de validation et règles NET-004/005/006.

**La branche publique ne contient pas encore tous les modules recensés dans le répertoire serveur.** La documentation ne doit donc pas laisser croire qu'un clone de main est identique au projet présent sur Debian.

## 2. État du répertoire serveur

L'inventaire du 22 décembre 2026 a recensé sur Debian :

- audit/security_audit.py ;
- les moteurs et règles de validation/ ;
- recovery/recovery_assistant.py ;
- une plateforme nca_platform/ plus étendue que la version publiée ;
- les services Assurance, Configuration, Configuration Diff, Inventory, Dashboard, GNS3, Topology, Topology Reconciliation et Topology View ;
- des interfaces CSS et JavaScript pour Assurance, Backups, Devices, Dashboard et Topology ;
- les templates HTML correspondants et un fragment de navigation partagé.

Les fichiers supplémentaires recensés côté serveur sont détaillés dans [FILE_GUIDE.md](FILE_GUIDE.md). La présence sur disque confirme qu'ils existent ; une revue du contenu source et des tests est nécessaire pour confirmer exactement leur comportement.

### 2.1 Routes repérées statiquement

L'analyse AST de nca_platform/main.py a relevé 21 déclarations de routes :

| Fonction | Routes recensées |
|---|---|
| Santé / Dashboard | GET /api/health, GET /api/dashboard, GET / |
| GNS3 / Topology | GET /api/gns3/projects, GET /api/topology, GET /api/topology/reconciliation, GET /api/topology/view, GET /topology |
| Devices | GET /api/devices, GET /api/devices/{device_id}, GET /devices |
| Configuration / Backups | GET /api/configuration, GET /api/devices/{device_id}/configuration/history, GET /api/devices/{device_id}/configuration/diff, GET /backups |
| Assurance | GET /api/assurance, GET /api/assurance/history, GET /api/assurance/reports/{report_id}, POST /api/assurance/run, GET /assurance |

Il s'agit d'une extraction statique des déclarations. Ce relevé n'est pas un test d'intégration de chacune des routes.

### 2.2 Dépendances présentes

L'environnement virtuel du projet contient Python 3.11.2, FastAPI 0.168.3, Uvicorn 0.58.0 et Jinja2 3.1.6.

Ansible, ansible-playbook, Netmiko, Paramiko, NAPALM, pytest et plusieurs autres bibliothèques de test/réseau n'ont pas été relevés comme installés dans cet environnement lors de l'inventaire. Aucun playbook Ansible ni inventaire Ansible n'a été recensé. **Ansible ne fait donc pas partie des composants confirmés de l'installation actuelle.**

### 2.3 Rapports présents sur le serveur

Au moment de l'inventaire :

- validation/reports/ : 5 fichiers ;
- audit/reports/ : 35 fichiers ;
- reports/ : 2 fichiers.

Il s'agit de fichiers locaux générés. Leur nombre n'est pas une mesure de réussite et ils ne doivent pas être publiés sans examen et expurgation.

## 3. Oxidized : outil externe intégré à NCA-R

Oxidized n'est pas NCA-R et n'est pas développé dans ce projet. C'est un outil open source autonome que NCA-R exploite comme source de configurations versionnées.

État observé sur le serveur :

| Élément | Constat |
|---|---|
| Service systemd | oxidized.service, actif lors du contrôle |
| Version | Oxidized 0.38.1 |
| Interface Web | oxidized-web 0.19.0 |
| Configuration | /var/lib/oxidized/config |
| Inventaire | 3 nœuds chargés depuis la source CSV |
| Source | CSV |
| Input | SSH |
| Output | Git |
| Dépôt | /var/lib/oxidized/repo.git |
| Intervalle configuré | 3600 secondes |
| Timeout / retries / threads | 20 secondes / 1 / 1 |
| Web local | HTTP 200 après redirection vers /nodes sur 127.0.0.1:8888 |

L'historique Git local examiné contenait 7 commits de mise à jour pour trois nœuds. Cela prouve qu'il existe un historique local, mais pas que chaque collecte planifiée a réussi.

Lors des tests réseau ponctuels du 22 décembre, deux nœuds répondaient au ping et acceptaient TCP/22 ; le troisième ne répondait pas et n'avait pas de résolution ARP complète. Les journaux précédents avaient aussi enregistré des erreurs de connectivité. L'état de collecte dépend donc de la disponibilité du laboratoire et doit être contrôlé avant une démonstration.

Les secrets, adresses réelles, inventaires détaillés et fichiers de configuration Oxidized restent locaux.

## 4. État d'exécution de NCA-R

Au moment de l'inventaire serveur :

- le code NCA-R et son environnement virtuel étaient présents sur disque ;
- les dépendances FastAPI, Uvicorn et Jinja2 étaient installées dans l'environnement virtuel ;
- aucun processus Uvicorn ou nca_platform n'a été relevé ;
- aucune unité systemd NCA-R/Uvicorn/FastAPI n'a été repérée ;
- aucun service n'écoutait sur le port applicatif 8000 ;
- le port 8888 était utilisé par Oxidized.

Conclusion : **Oxidized était démarré ; l'application Web NCA-R n'était pas démarrée pendant ce contrôle.** Cela ne signifie pas que le code NCA-R est absent.

## 5. État fonctionnel à ne pas confondre

| Domaine | Ce qui est confirmé | Ce qui reste à vérifier |
|---|---|---|
| Oxidized | Service actif, trois nœuds chargés, UI locale répondant HTTP 200, historique Git existant | Succès de collecte régulier pour chaque équipement |
| Git connector | Fichier connecteur présent dans la base publiée | Lecture depuis le processus NCA-R dans l'environnement final |
| Validation | Moteur et trois règles présents | Rejouer les tests depuis un clone propre et confirmer les résultats actuels |
| Security Audit | Moteur présent, rapports locaux existants | Rejouer les contrôles avec des configurations synthétiques et vérifier chaque règle |
| Assurance | Fichiers et routes recensés sur le serveur | Démarrer l'application et tester les routes ainsi que la génération des rapports |
| Configuration / Backups | Services, assets et templates recensés sur le serveur | Revue des sources, tests des diffs et contrôle des redactions |
| Recovery | CLI présent dans la base publiée | Rejouer les scénarios baseline/current et confirmer les garde-fous |
| Topology / GNS3 | Services et routes recensés ; fichier de configuration local présent | Vérifier l'accès au contrôleur et comparer les données découvertes |
| Ansible | Non installé / aucun playbook recensé | Ne l'ajouter que si un besoin technique distinct est établi |

## 6. Synchronisation nécessaire avant de publier le code supplémentaire

Le répertoire local Git du serveur était sur le commit initial bc2cb4f, alors que GitHub main avait avancé au commit documentaire a0cf7bb. Le répertoire local comportait aussi des modifications suivies et plusieurs fichiers non suivis.

**Ne pas exécuter git pull, git reset, git clean ou un push global sans sauvegarde et comparaison.** Ces commandes pourraient écraser ou supprimer des développements locaux.

Procédure recommandée :

1. sauvegarder le répertoire de travail complet ;
2. créer une archive des sources de ~/network-project sans .venv, secrets, configurations réelles, dépôts Git Oxidized, rapports sensibles et fichiers temporaires ;
3. comparer les fichiers à la branche distante main ;
4. réconcilier les changements de main.py, services, templates, CSS et JavaScript sans écrasement aveugle ;
5. ajouter les tests et vérifier la compilation ;
6. publier les modules supplémentaires et actualiser ce document à partir des résultats de tests.

La documentation seule a été actualisée à partir de l'inventaire. Les sources supplémentaires du serveur n'ont pas été reconstruites ni publiées à partir de simples noms de fichiers.

## 7. Prochaines étapes techniques

1. Restaurer la disponibilité du laboratoire et vérifier la collecte Oxidized pour chaque équipement.
2. Démarrer NCA-R manuellement dans son environnement virtuel et tester les routes API.
3. Relire les sources Assurance, Configuration Diff, Inventory et Topology avant de déclarer leurs fonctions achevées.
4. Ajouter des tests reproductibles aux règles NET-004, NET-005 et NET-006.
5. Vérifier la cohérence entre le Network Intent et les constantes utilisées par l'audit.
6. Tester le masquage des secrets dans les différences de configuration.
7. Exécuter les scénarios de récupération sur des fichiers synthétiques, sans application automatique sur les équipements.
8. Synchroniser les sources vérifiées vers GitHub.

## 8. Périmètre de démonstration BTS ASRI

Une démonstration reproductible peut suivre ce scénario :

1. démarrer le laboratoire GNS3 ;
2. vérifier la connectivité des équipements ;
3. laisser Oxidized collecter les configurations et confirmer les commits Git ;
4. exécuter Network Compliance sur le snapshot sauvegardé ;
5. exécuter Security Audit sur les fichiers de test ;
6. examiner un diff et la provenance des deux versions ;
7. présenter les résultats et les limites de l'Assurance ;
8. générer un plan de récupération, le faire examiner, et expliquer pourquoi l'application reste une action contrôlée.

NCA-R apporte la couche d'analyse et d'assurance au-dessus des outils externes et des données du laboratoire. Oxidized fournit la collecte et l'historique ; il ne remplace pas les fonctions propres à NCA-R.
