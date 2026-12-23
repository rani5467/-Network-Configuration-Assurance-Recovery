# État du projet NCA-R

**Branche principale :** `main`  
**Release :** `713bed1e93b401c9fd779e9d3f0806dd59b8c415`  
**Date de publication :** 23 décembre 2026  
**Statut :** version logicielle intégrée et contrôlée par CI ; validation SSH réelle du laboratoire encore requise.

## 1. Périmètre retenu

Promesse du projet : **sauvegarder les configurations Cisco, montrer les changements et auditer les configurations.**

Le projet reste volontairement limité à un petit laboratoire de deux ou trois équipements Cisco.

- **Ansible** collecte le running-config et la sortie `show snmp user` par SSH.
- **Python / NCA-R** orchestre les sauvegardes, vérifie les résultats par appareil, calcule SHA-256 et exécute les contrôles.
- **Git local privé** conserve les versions des configurations ; le dépôt de données reste dans `data/` et n'est pas publié sur GitHub.
- **FastAPI / Jinja2** fournit une interface de consultation et de lancement des opérations.
- **Recovery Assistant** prépare un plan de récupération et un diff ; il n'applique pas de configuration sur les équipements.

Aucune base de données, Redis, microservices ou automatisation de restauration n'est nécessaire pour ce périmètre.

## 2. Fonctions présentes dans main

### Sauvegarde et historique
- Playbook Ansible en lecture seule pour le running-config et `show snmp user`.
- Script `scripts/backup.py` pour lancer la collecte et traiter chaque appareil séparément.
- Vérification des fichiers collectés, SHA-256 et état des sauvegardes.
- Commit Git uniquement lorsque le contenu d'une configuration change.
- Les échecs partiels ne suppriment pas les sauvegardes réussies des autres appareils.
- Les opérations Web conservent un historique de runs et utilisent un fichier Vault temporaire protégé.

### Audit et conformité
- Security Audit organisé en règles d'accès, d'identité, de réseau et de services.
- Network Compliance avec les règles NET-004, NET-005 et NET-006.
- Parser IOS partagé entre les modules d'analyse.
- Résultats PASS, FAIL, NOT_APPLICABLE et MANUAL_REVIEW selon les preuves disponibles.

### Historique, diff et récupération
- Source Git locale pour lire les snapshots, versions et derniers changements.
- Comparaison de deux versions avec masquage de valeurs sensibles reconnues.
- Recovery Assistant : comparaison, SHA-256 et plan soumis à validation humaine.

### Interface
- Routes FastAPI réparties par domaine : système, topologie, appareils, configuration, backups, audit et assurance.
- Pages de consultation conservées dans l'interface NCA-R.

## 3. Nettoyage de l'ancien mécanisme

- Le connecteur obsolète `validation/sources/oxidized_git.py` a été supprimé de `main`.
- Le code principal utilise désormais `validation/sources/local_git.py`.
- La recherche du code courant n'a trouvé aucune référence à `Oxidized`, `oxidized_git` ou `router.db`.
- Les anciens commits et branches Git sont conservés comme historique ; ils ne font pas partie du code courant de `main`.
- La mise à jour du dépôt GitHub ne désinstalle pas le service Oxidized éventuellement présent sur le serveur Debian et ne supprime pas ses données historiques locales.

## 4. Vérification logicielle

Le workflow GitHub Actions a réussi sur le commit de branche qui a été publié dans main :

- Compilation des modules Python.
- Smoke test du CLI Security Audit.
- Tests de régression Security Audit.
- Tests Local Git.
- Tests Backup Manager et Backup Jobs.
- Installation des collections Cisco IOS.
- Validation de l'inventaire exemple.
- Syntax-check du playbook Ansible en lecture seule.

Run de référence : [GitHub Actions #113](https://github.com/rani5467/-Network-Configuration-Assurance-Recovery/actions/runs/51375448938).

Les tests Backup utilisent un runner simulé. Un résultat CI vert ne prouve pas encore la connectivité SSH aux équipements réels.

## 5. Validation restante dans le laboratoire

1. Préparer l'inventaire privé et Ansible Vault sur Debian.
2. Vérifier la clé SSH et commencer par une sauvegarde R1.
3. Vérifier le fichier, la preuve SNMP et le commit Git local.
4. Répéter sans changement et confirmer qu'aucun commit de configuration supplémentaire n'est créé.
5. Effectuer un changement contrôlé et confirmer l'apparition d'une nouvelle version et d'un diff.
6. Tester un appareil inaccessible et vérifier que les sauvegardes réussies des autres appareils sont conservées.
7. Répéter sur SW1 et SW2, puis vérifier Audit, Compliance et l'interface.

La planification systemd et l'authentification Web ne sont pas activées dans cette release. Elles ne sont pas nécessaires pour présenter le flux manuel du projet.

## 6. Protection des données

Ne jamais publier :
- `ansible/inventory/lab.yml` ;
- `ansible/inventory/group_vars/vault.yml` ;
- le mot de passe Vault ;
- `data/` et le dépôt `data/config-history/` ;
- les configurations IOS réelles, preuves et rapports confidentiels ;
- `intent/network_intent.json` et le mapping local GNS3.

Conserver les anciennes données de configuration jusqu'à ce que la nouvelle collecte ait été testée et qu'une copie de sécurité vérifiée de l'historique soit disponible.

## 7. État des Pull Requests

- [PR #6 — release NCA-R](https://github.com/rani5467/-Network-Configuration-Assurance-Recovery/pull/6) : fusionnée dans `main`.
- PR #5 : fermée, remplacée par la release consolidée.
- PR #4 : fermée, son plan de migration a été remplacé par l'implémentation publiée.
