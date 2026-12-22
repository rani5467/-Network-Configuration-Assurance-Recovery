# Installation et exécution de NCA-R avec Ansible

## 1. Architecture d’exécution

- **Ansible** se connecte aux équipements Cisco par SSH, sauvegarde le running-config et collecte show snmp user.
- **Python / NCA-R** lance le playbook, vérifie les fichiers par appareil, calcule SHA-256, met à jour les statuts et lance l’audit.
- **Git local privé** conserve l’historique des configurations.
- **FastAPI** affiche les données et l’historique ; il n’est pas nécessaire pour lancer le Backup Manager.

Le playbook ne pousse aucune configuration. Le Recovery Assistant reste manuel.

## 2. Prérequis

- Debian 12 ou système Linux de contrôle.
- Python 3.11 pour l’application NCA-R.
- Python 3.13+ pour l’environnement Ansible de cette version.
- Git.
- Accès SSH depuis le serveur vers les équipements.
- Compte IOS disposant des privilèges nécessaires à show running-config et show snmp user.

**Compatibilité :** Ansible Core 2.22.1 nécessite Python 3.13 ou plus récent sur le contrôleur. Le serveur Debian précédemment inventorié utilise Python 3.11. Il faut donc installer un Python 3.13 dédié pour Ansible, sans remplacer le Python système Debian ni l’environnement Python 3.11 de l’application.

## 3. Installer les dépendances de NCA-R

Depuis la racine du projet :

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
~~~

Cette commande installe FastAPI, Uvicorn, Jinja2 et PyYAML.

## 4. Installer Ansible dans un environnement séparé

Le serveur Debian 12 précédemment inventorié utilise Python 3.11. Pour ne pas modifier le Python système, la méthode simple recommandée est d’utiliser uv pour installer un Python 3.13 privé dans le compte utilisateur. La documentation officielle uv décrit cette installation gérée : https://docs.astral.sh/uv/guides/install-python/.

Installer uv si nécessaire :

~~~bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
~~~

Créer l’environnement Ansible :

~~~bash
uv python install 3.13
uv venv --python 3.13 ~/.venvs/nca-r-ansible
source ~/.venvs/nca-r-ansible/bin/activate
uv pip install -r ansible/requirements-control.txt
ansible-galaxy collection install -r ansible/requirements.yml
~~~

Cette méthode ne remplace pas Python 3.11 du système ni l’environnement NCA-R. Les versions des collections sont définies dans ansible/requirements.yml. Le plugin network_cli et les modules IOS viennent de ces collections, pas d’ansible-core seul.

Quand tu exécutes le Backup Manager Python, rends les binaires Ansible disponibles :

~~~bash
export PATH="$HOME/.venvs/nca-r-ansible/bin:$PATH"
ansible --version
ansible-galaxy collection list
~~~

## 5. Préparer l’inventaire du laboratoire

Créer l’inventaire privé à partir du modèle :

~~~bash
cp ansible/inventory/lab.example.yml ansible/inventory/lab.yml
nano ansible/inventory/lab.yml
~~~

Remplacer les adresses d’exemple par les adresses réelles de R1, SW1 et SW2. Garder les noms d’hôtes Ansible identiques aux IDs de l’Intent (R1, SW1, SW2), ou renseigner ansible_inventory_hostname dans le mapping local.

L’inventaire lab.yml est ignoré par Git.

Vérifier sa syntaxe et l’arbre :

~~~bash
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-inventory -i ansible/inventory/lab.yml --graph
~~~

## 6. Préparer Ansible Vault

Copier le modèle en dehors du dossier d’exemples :

~~~bash
cp ansible/examples/vault.example.yml ansible/inventory/group_vars/vault.yml
nano ansible/inventory/group_vars/vault.yml
~~~

Remplacer CHANGE_ME par le compte SSH, son mot de passe et le secret enable. Puis chiffrer le fichier :

~~~bash
ansible-vault encrypt ansible/inventory/group_vars/vault.yml
~~~

Créer le fichier du mot de passe Vault en dehors du dépôt :

~~~bash
mkdir -p ~/.config/nca-r
chmod 700 ~/.config/nca-r
nano ~/.config/nca-r/vault-password.txt
chmod 600 ~/.config/nca-r/vault-password.txt
~~~

Ne jamais placer le mot de passe Vault dans le dépôt ou dans l’inventaire. Le Vault réel et le mot de passe Vault sont ignorés par Git.

## 7. Vérifier la connexion avant la première sauvegarde

Avant la première connexion, vérifier l’empreinte SSH de chaque appareil et enregistrer la clé après contrôle dans known_hosts du compte qui exécutera Ansible. La vérification des clés SSH reste activée.

Vérifier la syntaxe du playbook sans contacter les appareils :

~~~bash
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-playbook -i ansible/inventory/lab.yml ansible/playbooks/backup.yml --syntax-check
~~~

Démarrer par un seul appareil et vérifier qu’une commande read-only fonctionne :

~~~bash
ANSIBLE_CONFIG=ansible/ansible.cfg ansible -i ansible/inventory/lab.yml R1 -m cisco.ios.ios_command -a 'commands="show version"'
~~~

Si le compte et l’accès enable sont valides, continuer avec la sauvegarde.

## 8. Lancer une sauvegarde avec Python

Activer l’environnement Python de l’application et mettre Ansible dans le PATH :

~~~bash
source .venv/bin/activate
export PATH="$HOME/.venvs/nca-r-ansible/bin:$PATH"
python scripts/backup.py --inventory ansible/inventory/lab.yml --limit R1 --vault-password-file ~/.config/nca-r/vault-password.txt
~~~

Quand R1 fonctionne, lancer les trois appareils :

~~~bash
python scripts/backup.py --inventory ansible/inventory/lab.yml --vault-password-file ~/.config/nca-r/vault-password.txt
~~~

Le script crée un staging neuf pour chaque exécution. Il conserve les backups réussis même si un autre appareil échoue. Les données privées sont stockées sous data/ :
- data/config-history/ : dépôt Git local privé ;
- data/config-history/devices/ : fichiers de configuration actuels ;
- data/evidence/ : sorties show snmp user ;
- data/backup-state.json : statuts, SHA-256 et horodatages ;
- data/staging/ : fichiers temporaires par exécution.

Ne jamais ajouter ces fichiers au dépôt public.

## 9. Lancer audits et validations

Le Backup Manager lance automatiquement Security Audit sur les snapshots qui viennent d’être collectés pendant la même exécution.

Tests unitaires :

~~~bash
python -m unittest discover -s audit/tests -v
python -m unittest discover -s tests -v
python -m compileall -q audit nca_platform recovery scripts validation
~~~

Network Compliance :

~~~bash
python -m validation.engine.validator
~~~

Préconditions : intent/network_intent.json présent, mapping local aligné sur les identifiants de l’Intent et dépôt data/config-history/ contenant des snapshots.

## 10. Historique et comparaison

Le service nca_platform/services/configuration.py lit l’historique dans le dépôt Git local. La page Backups affiche l’hôte Ansible, la dernière sauvegarde réussie, le dernier changement, le nombre de versions et la fraîcheur.

Le service nca_platform/services/configuration_diff.py compare deux versions et applique des filtres de masquage avant de retourner le diff. Les configurations brutes ne sont pas affichées par la page.

## 11. Recovery Assistant

~~~bash
python recovery/recovery_assistant.py --help
~~~

Le script compare un fichier baseline et un fichier current, calcule SHA-256 et génère un plan. Il ne se connecte pas aux équipements et n’applique aucune configuration.

## 12. Démarrer l’interface Web

~~~bash
source .venv/bin/activate
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
~~~

La page Backups lit l’état de data/ et le dépôt Git local. Le démarrage de l’API ne déclenche pas automatiquement une collecte.

## 13. Planification périodique

Aucun timer systemd n’est activé par défaut dans cette branche. Il sera ajouté après validation de la collecte manuelle sur tous les équipements. Pour l’instant, exécuter python scripts/backup.py à la demande.

## 14. Données à ne jamais publier

- ansible/inventory/lab.yml ;
- ansible/inventory/group_vars/vault.yml ;
- ~/.config/nca-r/vault-password.txt ;
- data/ dans son intégralité ;
- configurations IOS réelles et preuves show snmp user ;
- intent/network_intent.json ;
- mapping GNS3 local ;
- rapports contenant des informations internes.

Avant chaque commit, examiner git status --short et git diff --cached --stat.
