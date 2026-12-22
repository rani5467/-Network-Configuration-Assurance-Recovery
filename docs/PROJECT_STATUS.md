# État du projet NCA-R — migration Ansible/Python

**Branche :** feature/ansible-python-backup  
**Base :** main au commit a9d2ef95d2e226af9108979d99ea35671810460f  
**Statut :** intégration logicielle en cours ; non fusionnée.

## 1. Objectif fonctionnel

Promesse produit : **sauvegarder les configurations Cisco, montrer les changements et auditer les configurations.**

Le périmètre cible est un laboratoire de deux ou trois appareils Cisco. Ansible collecte, Python contrôle et traite, Git local conserve l’historique. La récupération reste assistée et manuelle.

## 2. Changements réalisés dans la branche

### Ansible
- Inventaire exemple R1/SW1/SW2 et paramètres group_vars.
- Playbook en lecture seule avec cisco.ios.ios_config backup: true.
- Collecte séparée de show snmp user.
- Collections Cisco IOS et netcommon déclarées.
- Modèle Vault hors de group_vars ; secrets réels exclus de Git.

### Python / Git
- Nouveau scripts/backup.py pour lancer Ansible.
- Résultat contrôlé par appareil et staging unique par exécution.
- Snapshots conservés dans data/config-history/ (dépôt Git privé local).
- SHA-256 et état dans data/backup-state.json.
- last_success_at et last_change_at séparés.
- Échec partiel d’un appareil sans suppression des sauvegardes réussies des autres.
- Options Vault transmises à ansible-inventory et ansible-playbook.

### Intégration NCA-R
- Nouveau validation/sources/local_git.py.
- Validator, inventaire, historique et diff adaptés à la source locale.
- Security Audit reçoit la politique YAML et les fichiers de l’exécution courante.
- Page Backups renommée pour afficher l’hôte Ansible et la fraîcheur.
- L’ancien connecteur de dépôt de configurations a été remplacé par validation/sources/local_git.py.

## 3. Fichiers clés

- ansible/playbooks/backup.yml
- ansible/inventory/lab.example.yml
- ansible/inventory/group_vars/cisco_ios.yml
- ansible/requirements.yml
- ansible/requirements-control.txt
- scripts/backup.py
- config/policy.yml
- validation/sources/local_git.py
- tests/test_backup_manager.py
- .github/workflows/ci.yml

Les données d’exploitation restent dans data/ et sont ignorées par Git.

## 4. Compatibilité Python / Ansible

Le serveur Debian 12 précédemment inventorié utilisait Python 3.11. Ansible Core 2.22.1 nécessite Python 3.13 ou plus récent sur le contrôleur. La stratégie proposée garde l’application NCA-R dans son environnement Python 3.11 et installe Ansible dans un environnement de contrôle Python 3.13 distinct. Les binaires Ansible doivent être dans le PATH lorsque scripts/backup.py est exécuté.

## 5. Tests CI observés

Le workflow .github/workflows/ci.yml contient :
- compilation Python sous Python 3.11 ;
- tests d’audit ;
- tests unitaires Backup Manager avec mocks ;
- validation de l’inventaire exemple et syntax-check du playbook sous Python 3.13.

Dernier état CI inspecté avant les derniers correctifs :
- compilation Python : PASS ;
- 8 tests d’audit : PASS ;
- syntax-check Ansible : PASS ;
- tests Backup Manager : 3 PASS, 1 FAIL à cause d’une différence de fin de ligne : le lecteur Git supprimait le dernier caractère newline.

Le lecteur LocalGitSource a été corrigé pour préserver les fins de ligne dans le contenu de configuration. Un nouveau run CI doit confirmer le correctif. Ne pas déclarer les tests verts avant cette confirmation.

Les tests CI avec mocks ne remplacent pas les essais SSH sur les équipements réels.

## 6. Ce qui reste à valider

1. Nouveau résultat CI après le correctif LocalGitSource.
2. Installation de l’environnement Ansible Python 3.13 sur le serveur Debian.
3. Création de l’inventaire réel et du fichier Vault chiffré.
4. Première sauvegarde de R1 uniquement.
5. Sauvegarde inchangée, puis changement contrôlé et nouvelle version Git.
6. Test d’un équipement inaccessible et conservation des backups des autres.
7. Security Audit et Network Compliance sur les snapshots locaux.
8. Démarrage de l’interface et vérification de la page Backups.
9. Timer systemd et authentification Web : phases ultérieures.

Aucune commande de collecte n’a encore été exécutée contre les équipements réels dans le cadre de cette branche. Ne pas déclarer le laboratoire validé avant les essais ci-dessus.

## 7. Sécurité

- Ne pas committer l’inventaire réel ou le fichier Vault.
- Ne pas pousser le dépôt data/config-history vers GitHub.
- Conserver les clés SSH vérifiées.
- Le playbook ne doit contenir aucune commande qui applique une configuration.
- Le Recovery Assistant reste manuel.
- Ne pas supprimer le service ou les données historiques de l’ancien collecteur sur Debian avant validation des nouvelles sauvegardes et conservation d’une copie de sécurité.

## 8. État Git

La branche feature/ansible-python-backup est isolée de main. La migration ne doit être fusionnée qu’après :
- CI verte ;
- revue du diff ;
- premier backup réel de R1 ;
- sauvegarde réelle des trois appareils ;
- vérification de l’historique et des différences ;
- confirmation que les données privées restent hors de GitHub.
