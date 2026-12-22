# État du projet NCA-R — synchronisation, vérifications et limites

**Date de mise à jour : 22 décembre 2026.**

Ce document distingue :
1. les fichiers publiés dans la branche de synchronisation ;
2. la version de la branche principale ;
3. les vérifications réellement exécutées ;
4. les fonctions qui restent à tester.

## 1. Intitulé et objectif du mémoire

Intitulé proposé :

**Conception et mise en œuvre d’une solution intégrée de gestion et d’assurance des configurations des équipements réseau Cisco.**  
Sous-titre : *Sauvegarde automatisée, contrôle de conformité, audit de sécurité et assistance à la restauration.*

Nom technique du prototype : NCA-R (Network Configuration Assurance & Recovery).

Le cœur du projet est le traitement des configurations réseau et les automatisations associées. L’interface Web est un outil secondaire de visualisation et d’accès aux fonctions Python. L’intitulé académique et le plan doivent être validés par l’encadreur de l’établissement ou du stage.

## 2. État GitHub

Dépôt : https://github.com/rani5467/-Network-Configuration-Assurance-Recovery

La branche principale main était au commit 8ed1d12cf7715e10a532f7be4c54840313f5df33 avant la synchronisation des sources du serveur.

La synchronisation des fichiers sources du serveur a été publiée dans :

- Branche : sync/nca-r-server-source-20261222
- Commit initial de synchronisation : 61e9b04dd92d8d8e00e39ae79c1cc751f876a98e
- Pull Request : https://github.com/rani5467/-Network-Configuration-Assurance-Recovery/pull/1
- Base : main
- État de la PR à la dernière vérification : ouverte, non fusionnée, sans conflit signalé.

Le premier commit de synchronisation contient 23 chemins source modifiés ou ajoutés, avec 4 206 insertions et 31 suppressions. La mise à jour de ce document et des autres fichiers de cadrage est destinée à être ajoutée à la même Pull Request.

La branche main ne doit pas être considérée comme mise à jour avant la fusion effective de la PR.

## 3. Ce qui a été synchronisé

### Moteurs Python et services métier
- nca_platform/main.py ;
- services/assurance.py ;
- services/configuration.py ;
- services/configuration_diff.py ;
- services/inventory.py ;
- services/topology_reconciliation.py ;
- services/topology_view.py.

### Interface secondaire
- templates : sidebar, assurance, backups, devices, topology, dashboard ;
- CSS : assurance, backups, devices, shell, topology ;
- JavaScript : assurance, backups, devices, topology.

### Fichiers déjà présents dans la base publiée
- audit/security_audit.py ;
- validation/engine/validator.py ;
- validation/parsers/ios.py ;
- règles NET-004, NET-005 et NET-006 ;
- validation/sources/oxidized_git.py ;
- recovery/recovery_assistant.py ;
- services Dashboard et GNS3 existants ;
- exemple de Network Intent.

## 4. Vérifications réellement réalisées pendant la synchronisation

| Vérification | Résultat | Interprétation |
|---|---|---|
| SHA-256 de l’archive source | Conforme à la valeur communiquée avant transfert | Intégrité de l’archive confirmée |
| Compilation Python avec Python 3.11.2 | PASS | Les modules compilent ; cela ne prouve pas leur fonctionnement complet |
| Vérification syntaxique JavaScript | Non effectuée | Node.js n’était pas installé sur le serveur |
| Tests unitaires ciblés Security Audit | 8 tests PASS | Fixtures positives/négatives pour SNMPv3, comptes locaux et AAA dans audit/tests/ ; les règles NET de validation restent sans tests dédiés |
| git diff --cached --check | À exécuter/consigner avant fusion si pas encore fait | Vérifie certains problèmes de whitespace dans le diff |
| Smoke test HTTP antérieur | Routes principales et ressources statiques ont répondu en environnement local avec un Intent d’exemple | Ce test ne valide pas l’ensemble des scénarios et ne prouve pas que le service NCA-R est démarré en permanence |
| Validation fonctionnelle de tous les équipements | Non complète | La connectivité et les collectes doivent être revérifiées individuellement |

La compilation Python effectuée sur le serveur était :

~~~bash
python3 -m compileall -q nca_platform validation recovery audit
python3 -m unittest discover -s audit/tests -v
~~~

Le contrôle JavaScript reste à réaliser après installation de Node.js ou depuis une machine de développement équipée :

~~~bash
node --check nca_platform/static/js/assurance.js
node --check nca_platform/static/js/backups.js
node --check nca_platform/static/js/devices.js
node --check nca_platform/static/js/topology.js
~~~

## 5. État des composants externes observé sur Debian

### Oxidized

Le relevé du 22 décembre 2026 indiquait :
- Oxidized 0.38.1 ;
- oxidized-web 0.19.0 ;
- service systemd oxidized.service actif pendant l’inventaire ;
- source CSV, entrée SSH, sortie Git ;
- intervalle configuré à 3600 secondes ;
- trois nœuds présents dans l’inventaire ;
- dépôt local /var/lib/oxidized/repo.git ;
- interface Web locale 127.0.0.1:8888 répondant après redirection.

Un historique de commits Git existait pour trois nœuds. Cependant, les tests de connectivité ponctuels réalisés pendant l’inventaire ont montré que deux équipements étaient joignables et qu’un troisième ne répondait pas au test réseau. La présence du nœud dans l’inventaire n’est pas une preuve de collecte réussie. La connectivité doit être vérifiée à nouveau avant chaque démonstration.

### GNS3

Le client utilise les paramètres locaux du compte utilisateur dans ~/.config/nca-r/gns3.json. Ce fichier peut contenir des identifiants et ne doit pas être publié.

### NCA-R

Au moment de l’inventaire initial, aucun processus Uvicorn/NCA-R n’avait été relevé sur le serveur et aucun service n’écoutait sur le port 8000. Les tests locaux réalisés pendant la préparation de la synchronisation ne doivent pas être confondus avec un service permanent démarré au boot.

## 6. Automatisations confirmées et limites

| Fonction | État |
|---|---|
| Collecte périodique | Configurée dans Oxidized, outil externe |
| Historisation Git | Dépôt Git Oxidized présent |
| Validation NET-004/005/006 | Moteur Python disponible ; à retester sur un jeu d’essai reproductible |
| Security Audit | Script Python disponible ; lit audit/input/ et utilise une sortie `show snmp user` séparée pour le contrôle SNMPv3 ; 8 tests ciblés exécutés localement |
| Configuration Diff et redaction | Service Python présent ; cas de tests complémentaires à réaliser |
| Recovery Assistant | CLI génère un plan et un diff ; aucune application automatique |
| GNS3 discovery et topology | Services Python recensés ; API et correspondance à vérifier dans le laboratoire |
| Interface Web | Pages et scripts présents ; couche secondaire |
| Ordonnanceur global NCA-R | Non présent/confirmé |
| Ansible ou playbooks de déploiement | Non recensés dans l’environnement inventorié |

## 7. Écarts et travaux prioritaires

1. Vérifier que la branche de synchronisation et la PR restent cohérentes avec le répertoire de travail local.
2. Exécuter git diff --check et examiner la liste des fichiers avant fusion.
3. Installer Node.js ou utiliser une machine équipée et vérifier les quatre scripts JavaScript.
4. Ajouter des tests unitaires reproductibles pour les règles NET-004/005/006 et étendre les tests Security Audit aux autres familles de contrôles.
5. Harmoniser la politique VLAN : l’exemple de Network Intent utilise la liste [10, 20, 99, 999], alors que Security Audit contient la constante EXPECTED_TRUNK_VLANS = {10, 20, 99}.
6. Vérifier le masquage sur plusieurs formats Cisco IOS synthétiques, notamment les clés, mots de passe et données SNMP.
7. Tester l’assistant de récupération avec un scénario de référence et un scénario modifié, sans pousser de commande sur l’équipement.
8. Vérifier les correspondances entre Intent, mapping local, GNS3 et noms des nœuds Oxidized.
9. Vérifier la réussite effective des collectes Oxidized pour chaque équipement.
10. Mettre à jour le mémoire avec les résultats d’essais réellement observés, sans transformer des fonctions présentes en fonctionnalités validées.

## 8. Démonstration recommandée pour BTS ASRI

1. Présenter l’architecture du laboratoire et les équipements du périmètre.
2. Vérifier l’accès SSH et montrer une sauvegarde réussie par Oxidized.
3. Présenter le commit Git généré et une version antérieure.
4. Définir l’état attendu à l’aide du Network Intent.
5. Lancer le Validator et expliquer les résultats par règle.
6. Lancer Security Audit sur une configuration synthétique et détailler les résultats.
7. Comparer deux versions, contrôler le diff et le masquage.
8. Générer un plan de récupération et expliquer les étapes d’approbation.
9. Montrer le rapprochement de topologie GNS3/Intent.
10. Utiliser l’interface Web comme support de consultation seulement.

## 9. Protection des données

Les configurations réelles, inventaires, identifiants GNS3, clés, rapports contenant des données internes et mapping local restent sur le serveur. Ne pas contourner .gitignore avec git add -f sans revue et expurgation explicites.

Ne pas exécuter git reset --hard, git clean ou git stash pop sans avoir vérifié l’état des changements locaux et leur sauvegarde.
