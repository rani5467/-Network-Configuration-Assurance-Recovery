# Plan de migration — remplacement d’Oxidized par Ansible et Python

**Statut :** proposition d’architecture et de migration, pas encore une implémentation.
**Base analysée :** branche main, commit a9d2ef95d2e226af9108979d99ea35671810460f.
**Périmètre cible :** deux ou trois équipements Cisco IOS/IOSv dans un laboratoire BTS ASRI.

---

## 1. Décision recommandée

Remplacer Oxidized par une chaîne courte dans laquelle chaque outil a une responsabilité précise :

- **Ansible** se connecte aux équipements Cisco par SSH, sauvegarde le running-config et collecte les sorties CLI nécessaires à l’audit.
- **Python** lance le playbook, vérifie quels équipements ont réellement été sauvegardés, calcule les empreintes, met à jour l’état des sauvegardes et déclenche les audits.
- **Git local** conserve les versions des configurations et permet de retrouver l’historique et les différences.
- **NCA-R** garde ses fonctions métier : audit, conformité, comparaison avec masquage des secrets, rapports et récupération assistée.

Il ne faut pas réécrire le moteur de comparaison, les règles NET ou le Recovery Assistant. Il faut surtout remplacer leur source de configurations.

**Promesse fonctionnelle visée :** sauvegarder les configurations Cisco, montrer les changements et auditer les configurations.

### Pourquoi ce choix ?

La collection Cisco IOS fournit déjà les modules nécessaires :
- cisco.ios.ios_config avec l’option backup pour enregistrer une copie du running-config sur le contrôleur Ansible ;
- cisco.ios.ios_command pour lancer des commandes de consultation comme show snmp user ;
- ansible.netcommon.network_cli pour les connexions CLI aux équipements réseau.

Ansible remplace donc la fonction de collecte d’Oxidized sans demander de développer un client SSH en Python. Python reste responsable de l’intégration avec le projet NCA-R.

---

## 2. État actuel du dépôt : ce qui doit être conservé et ce qui doit changer

L’analyse du code de main révèle que la dépendance à Oxidized est concentrée dans quelques endroits.

| Fichier actuel | Dépendance constatée | Traitement recommandé |
|---|---|---|
| validation/sources/oxidized_git.py | Lit directement le dépôt Git bare d’Oxidized | Remplacer par un lecteur du dépôt Git local NCA-R |
| validation/engine/validator.py | Instancie directement OxidizedGitSource | Utiliser la nouvelle source locale, sans modifier les règles NET |
| nca_platform/services/configuration.py | Chemin fixe /var/lib/oxidized/repo.git et mapping oxidized_node_name | Lire le dépôt local et résoudre le device par son inventory_hostname |
| nca_platform/services/configuration_diff.py | Réutilise les fonctions Git de configuration.py | Garder le diff et le masquage, changer seulement la source Git |
| nca_platform/services/inventory.py | Lit le dépôt Oxidized pour obtenir les sauvegardes et derniers changements | Lire les métadonnées générées par Python et la nouvelle source Git |
| nca_platform/static/js/backups.js | Affiche « Oxidized node » et décrit Oxidized comme source | Afficher le nom Ansible, le dernier backup réussi, le dernier changement et l’état de fraîcheur |
| nca_platform/main.py | Expose déjà inventaire, historique, comparaison et assurance | Conserver les routes/API autant que possible |
| audit/security_audit.py | Accepte déjà un dossier d’entrée et un dossier de preuves SNMP | Alimenter ces chemins automatiquement après la collecte Ansible |
| recovery/recovery_assistant.py | Compare deux fichiers et prépare un plan manuel | Garder le fonctionnement, mettre à jour les références documentaires à Oxidized |

### Fonctions à préserver

1. Les règles de conformité NET-004, NET-005 et NET-006.
2. Le parser Cisco IOS existant.
3. Le masquage des secrets dans les comparaisons.
4. L’historique des versions par équipement.
5. Les rapports d’audit JSON/Markdown.
6. Le Recovery Assistant sans déploiement automatique.
7. Les endpoints API déjà présents pour l’inventaire, l’historique, le diff et l’assurance.

Le PR #3 contenant les améliorations SNMPv3, comptes locaux et AAA est déjà fusionné dans main au moment de cette analyse. Il faut partir de cette version, et non d’une ancienne copie locale.

---

## 3. Architecture minimale cible

Flux de traitement :

    Cisco R1 / SW1 / SW2
              |
              | SSH / network_cli
              v
        Ansible playbook
          |           |
          |           +---- show snmp user
          |
          +---------------- running-config
              |
              v
       Dossier temporaire unique
              |
              v
       Python Backup Manager
          |           |
          |           +---- état JSON des sauvegardes
          |
          +---------------- dépôt Git local
              |
         +----+------------------+
         |                       |
         v                       v
    Historique / Diff      Audit Security + NET
         |                       |
         +-----------+-----------+
                     |
                Rapports NCA-R

Aucune base de données n’est nécessaire. Le dépôt Git de sauvegarde est local au serveur et ne doit pas être poussé vers GitHub.

### Responsabilité des composants

| Composant | Responsabilité | Ne doit pas faire |
|---|---|---|
| Ansible | Connexion SSH, collecte du running-config, commandes de preuve | Gérer les pages Web, les rapports métier ou l’historique applicatif |
| Python Backup Manager | Lancer Ansible, contrôler les résultats, calculer SHA-256, mettre à jour l’état et Git | Réimplémenter SSH ou écrire un framework de tâches |
| Git local | Historiser les configurations lorsqu’elles changent | Servir de dépôt public |
| Security Audit | Vérifier les fichiers et preuves reçus | Se connecter directement aux équipements |
| Network Compliance | Appliquer les règles NET au snapshot courant | Connaître Ansible ou les identifiants SSH |
| FastAPI | Exposer les résultats et, dans une phase ultérieure, déclencher un backup | Être le planificateur principal |

---

## 4. Organisation des fichiers proposée

    ansible/
      ansible.cfg
      inventory/
        lab.yml
        group_vars/
          cisco_ios.yml
          all/
            vault.yml
      playbooks/
        backup.yml
      requirements.yml

    config/
      policy.yml

    scripts/
      backup.py

    validation/
      sources/
        local_git.py

    data/                         # données privées, ignorées par GitHub
      staging/
      config-history/              # dépôt Git local indépendant
        .git/
        devices/
          R1.cfg
          SW1.cfg
          SW2.cfg
      evidence/
        R1.show-snmp-user.txt
        SW1.show-snmp-user.txt
        SW2.show-snmp-user.txt
      backup-state.json

La structure peut être créée progressivement. Il ne faut pas créer de rôles Ansible complexes pour trois équipements. Un inventaire, un playbook et un script Python suffisent.

Ajouter explicitement `/data/` au `.gitignore` de la racine du dépôt de code. Le sous-dépôt `data/config-history/.git` reste utilisable localement par Git, mais aucun fichier de sauvegarde ni état d’exploitation ne doit apparaître dans les commits du projet NCA-R. Ne jamais utiliser `git add -f` pour ces données.

### Identité des équipements

Utiliser le même identifiant dans trois endroits :
- Network Intent : R1 ;
- Ansible inventory_hostname : R1 ;
- Git : devices/R1.cfg.

Faire la même chose pour SW1 et SW2. Cette convention permet de supprimer la dépendance au champ oxidized_node_name et d’éviter un mapping compliqué. L’adresse IP reste définie dans l’inventaire Ansible.

---

## 5. Inventaire Ansible et paramètres réseau

Exemple de ansible/inventory/lab.yml :

    all:
      children:
        cisco_ios:
          hosts:
            R1:
              ansible_host: 192.0.2.1
            SW1:
              ansible_host: 192.0.2.11
            SW2:
              ansible_host: 192.0.2.12

Les adresses ci-dessus sont des valeurs de documentation réservées et doivent être remplacées par les adresses du laboratoire.

Exemple de ansible/inventory/group_vars/cisco_ios.yml :

    ansible_connection: ansible.netcommon.network_cli
    ansible_network_os: cisco.ios.ios
    ansible_port: 22
    ansible_become: true
    ansible_become_method: enable
    ansible_command_timeout: 45
    ansible_connect_timeout: 30
    ansible_network_cli_retries: 2

Les paramètres communs sont centralisés ici. Les adresses et noms d’hôtes restent dans lab.yml.

### Identifiants

Ne pas mettre les mots de passe dans lab.yml, dans le playbook ou dans le dépôt en clair.

Utiliser Ansible Vault pour protéger les variables de connexion :
- ansible_user ;
- ansible_password ;
- ansible_become_password si le mode enable est utilisé.

Le fichier vault.yml peut être versionné uniquement sous forme chiffrée. Le mot de passe Vault lui-même doit rester hors du dépôt, avec des permissions Linux restrictives. Pour un lancement manuel, --ask-vault-pass est possible. Pour un lancement automatique par systemd, un fichier de mot de passe placé hors du dépôt et lisible seulement par le compte de service est plus pratique.

Activer no_log sur les tâches qui manipulent des configurations ou des sorties CLI. Laisser host_key_checking activé. Avant la première connexion, vérifier l’empreinte SSH de chaque équipement et préparer known_hosts. Le plugin network_cli peut ajouter automatiquement une nouvelle clé selon sa configuration ; pour une politique stricte, désactiver l’ajout automatique et n’autoriser que les clés préalablement vérifiées.

Les snapshots contiennent des secrets de configuration : utiliser un umask restrictif et appliquer les permissions 0600 aux fichiers générés, ainsi que 0700 aux dossiers de données.

---

## 6. Playbook de sauvegarde : un seul fichier

Le playbook doit avoir deux objectifs uniquement :
1. récupérer le running-config ;
2. récupérer la sortie de show snmp user.

Exemple de structure pour ansible/playbooks/backup.yml :

    - name: Sauvegarder les équipements Cisco du laboratoire
      hosts: cisco_ios
      gather_facts: false
      serial: 1

      tasks:
        - name: Sauvegarder le running-config
          cisco.ios.ios_config:
            backup: true
            backup_options:
              dir_path: "{{ backup_staging_dir }}"
              filename: "{{ inventory_hostname }}.cfg"
          register: config_backup
          no_log: true

        - name: Collecter les utilisateurs SNMPv3
          cisco.ios.ios_command:
            commands:
              - show snmp user
          register: snmp_users
          changed_when: false
          failed_when: false
          no_log: true

        - name: Enregistrer la preuve SNMP sur le contrôleur
          ansible.builtin.copy:
            content: "{{ snmp_users.stdout[0] | default('') }}"
            dest: "{{ backup_staging_dir }}/{{ inventory_hostname }}.show-snmp-user.txt"
            mode: "0600"
          delegate_to: localhost
          become: false
          when:
            - snmp_users.stdout is defined
            - snmp_users.stdout | length > 0

Le script Python crée le dossier temporaire avant d’appeler le playbook et lui transmet son chemin avec une variable supplémentaire.

**Sécurité importante :** ce playbook est un playbook de lecture. Le module récupère le running-config lorsque backup est activé. Comme l’exemple n’ajoute aucun paramètre lines, parents, src ou content, aucune commande de configuration n’est proposée au routeur. Ne pas ajouter ces paramètres dans ce playbook. Cette séparation est visible dans l’implémentation du module : la récupération du backup est effectuée indépendamment du bloc qui applique des changements de configuration. Valider le comportement sur un équipement de test avant toute utilisation réelle.

La collecte SNMP est séparée de la sauvegarde de configuration. Si show snmp user échoue ou n’est pas disponible sur une image IOS, le backup du running-config peut rester réussi, mais le contrôle SNMP doit conserver MANUAL_REVIEW.

---

## 7. Le rôle limité du script Python

Créer un seul point d’entrée : scripts/backup.py.

Le script n’a pas besoin d’un framework. Il doit utiliser :
- pathlib pour les chemins ;
- subprocess.run pour lancer ansible-inventory et ansible-playbook ;
- json pour l’état des sauvegardes ;
- hashlib.sha256 pour comparer les configurations ;
- shutil ou pathlib pour déplacer les fichiers temporaires ;
- datetime pour les dates UTC ;
- le module logging de Python pour un journal simple.

### Algorithme attendu

1. Vérifier que ansible-playbook et ansible-inventory sont disponibles.
2. Vérifier que l’inventaire Ansible est valide.
3. Lire la liste des hôtes du groupe cisco_ios.
4. Créer un dossier de staging neuf, identifié par un horodatage UTC.
5. Lancer le playbook pour le groupe cisco_ios.
6. Examiner séparément le résultat de chaque équipement : un fichier CFG non vide dans le dossier de cette exécution confirme que la sauvegarde de ce device a produit un fichier.
7. Pour chaque sauvegarde réussie, calculer SHA-256 et comparer avec la version actuelle.
8. Copier la nouvelle configuration vers data/config-history/devices/<device>.cfg.
9. Copier la sortie show snmp user vers data/evidence/, si elle existe.
10. Mettre à jour data/backup-state.json.
11. Créer un commit Git local uniquement si une configuration a changé.
12. Lancer Security Audit sur le dossier des snapshots actuels et le dossier de preuves.
13. Conserver les informations de réussite et d’échec par équipement.

Le code doit utiliser une liste d’arguments pour subprocess.run, sans shell=True. Il doit appliquer un délai maximum à l’exécution et ne jamais inclure un mot de passe dans les logs.

### Pourquoi un dossier temporaire différent à chaque exécution ?

Si le script réutilise directement les anciens fichiers, un ancien backup pourrait être interprété par erreur comme une sauvegarde réussie pendant la nouvelle exécution. Un dossier staging neuf permet de vérifier la présence d’un fichier généré pendant le run courant.

Un équipement inaccessible ne doit pas empêcher d’enregistrer les sauvegardes réussies des autres équipements. Le statut global de la commande Ansible ne suffit donc pas : Python doit examiner le résultat de chaque hôte.

---

## 8. Git local : conserver l’historique sans serveur supplémentaire

Initialiser un dépôt Git indépendant dans data/config-history/.

Il contient uniquement les snapshots de configurations :
- devices/R1.cfg ;
- devices/SW1.cfg ;
- devices/SW2.cfg.

Le dossier data/config-history/ est un dépôt local sans remote. Ne jamais exécuter git push pour ce dépôt. Les configurations IOS peuvent contenir des informations sensibles.

### Politique de commit

- Si le hash d’une configuration change, remplacer le fichier et créer un commit Git.
- Si le hash ne change pas, ne pas créer un nouveau commit de configuration.
- L’heure du dernier backup réussi est enregistrée séparément dans backup-state.json.
- L’heure du dernier changement est mise à jour seulement lorsque le hash de configuration change.

Cela évite une erreur fréquente : confondre « dernière sauvegarde réussie » et « dernier changement de configuration ».

### Exemple d’état JSON

    {
      "devices": {
        "R1": {
          "status": "SUCCESS",
          "last_attempt_at": "2026-12-22T10:00:00Z",
          "last_success_at": "2026-12-22T10:00:00Z",
          "last_change_at": "2026-12-21T15:30:00Z",
          "config_sha256": "HASH_EXEMPLE",
          "snmp_evidence": "AVAILABLE"
        }
      }
    }

Les valeurs sont illustratives. Le fichier d’état reste local et n’est pas versionné dans le dépôt public du code.

### Fraîcheur d’une sauvegarde

Un seuil unique est défini dans config/policy.yml, par exemple 90 minutes pour un intervalle de collecte de 60 minutes. Ce délai absorbe un peu de retard ou une tentative manquée.

États conseillés :
- SUCCESS : dernière collecte réussie et encore fraîche ;
- STALE : dernière collecte réussie trop ancienne ;
- FAILED_LAST_ATTEMPT : la dernière tentative a échoué ; la dernière bonne copie peut encore exister ;
- MISSING : aucune sauvegarde n’a encore été créée ;
- HISTORY_ERROR : le fichier a été collecté, mais l’enregistrement Git a échoué.

Ne pas afficher SUCCESS simplement parce qu’un fichier CFG existe. Vérifier la date du dernier succès.

---

## 9. Une seule politique YAML pour les paramètres modifiables

Créer config/policy.yml et y déplacer les valeurs qui ne devraient pas être codées en dur dans Python.

Exemple :

    backup:
      interval_minutes: 60
      stale_after_minutes: 90
      connect_timeout_seconds: 30
      command_timeout_seconds: 45
      retries: 2
      serial: 1

    audit:
      vty_max_idle_seconds: 600
      management_vlan: 99
      trunk_allowed_vlans:
        - 10
        - 20
        - 99
        - 999
      local_user_secret_types:
        - 8
        - 9
      legacy_secret_type_5: MANUAL_REVIEW
      snmpv3:
        require_authentication: true
        require_privacy: true
        authentication_prefix: SHA
        privacy_prefix: AES

La configuration réelle devra être adaptée à la politique du laboratoire. Une seule valeur de VLAN autorisés doit être utilisée par les contrôles concernés : ne pas conserver une liste différente dans Security Audit et dans le Network Intent.

Le fichier YAML doit être chargé et validé au démarrage. Si une clé obligatoire manque ou si un type est incorrect, le programme doit afficher une erreur claire plutôt que de poursuivre avec des valeurs silencieuses.

---

## 10. Adapter NCA-R sans refaire l’application

### 10.1 Source de configurations

Remplacer validation/sources/oxidized_git.py par validation/sources/local_git.py.

Conserver une interface Python très simple, similaire à la classe actuelle :
- head() ;
- list_devices() ;
- read_config(device, revision) ;
- latest_change(device) ;
- load_snapshot(devices).

La nouvelle classe utilise git -C data/config-history et les chemins devices/<device>.cfg. Elle ne connaît ni Ansible ni SSH.

### 10.2 Network Compliance

Dans validation/engine/validator.py, remplacer l’import et l’instanciation de OxidizedGitSource. Ne modifier ni les fonctions validate_net_004/005/006, ni le format des règles tant que les tests ne le nécessitent pas.

Le rapport doit indiquer une source générique, par exemple LOCAL_GIT, plutôt que OXIDIZED_GIT.

### 10.3 Historique et différences

Dans nca_platform/services/configuration.py :
- remplacer le chemin fixe /var/lib/oxidized/repo.git ;
- utiliser le dépôt data/config-history ;
- résoudre le device par l’identifiant Ansible ;
- exposer last_success_at, last_change_at et freshness_status.

Dans nca_platform/services/configuration_diff.py, conserver difflib et les filtres de masquage. Modifier uniquement la fonction d’accès Git et le chemin de fichier.

### 10.4 Security Audit automatique

Le script actuel accepte déjà :
- --input-dir ;
- --snmp-user-output-dir.

Après une sauvegarde réussie, appeler ces paramètres sur :
- data/config-history/devices ;
- data/evidence.

Il n’est donc pas nécessaire de recopier manuellement les fichiers dans audit/input/. Les rapports existants restent dans audit/reports/.

### 10.5 Interface

Conserver les routes API et la page de comparaison existantes autant que possible.

Remplacer les termes Oxidized par :
- Ansible inventory host ;
- Local configuration history ;
- Last successful backup ;
- Last configuration change ;
- Backup freshness.

La page Backups doit montrer le dernier backup réussi, le dernier changement, le nombre de versions et un avertissement STALE ou FAILED_LAST_ATTEMPT.

Ne pas refaire toute l’interface pendant la migration du moteur de collecte. La simplification en trois pages (Devices & Backups, Differences, Audit) vient après la validation du moteur.

---

## 11. Installation et démarrage

Créer un environnement Python virtuel comme celui déjà utilisé par NCA-R. Ajouter ansible-core dans cet environnement d’automatisation, sans transformer requirements.txt en une longue liste de bibliothèques réseau.

Commandes de départ :

    source .venv/bin/activate
    python -m pip install ansible-core
    ansible-galaxy collection install -r ansible/requirements.yml
    export ANSIBLE_CONFIG=ansible/ansible.cfg

Le fichier ansible/requirements.yml doit déclarer les collections cisco.ios et ansible.netcommon, avec des versions compatibles et enregistrées après le premier test réussi. Le plugin network_cli et les modules IOS ne sont pas inclus dans ansible-core seul : ils proviennent des collections correspondantes.

Vérifications :

    ansible --version
    ansible-galaxy collection list
    ansible-inventory -i ansible/inventory/lab.yml --graph
    ansible-playbook --syntax-check -i ansible/inventory/lab.yml ansible/playbooks/backup.yml

Tester ensuite un seul équipement :

    ansible-playbook -i ansible/inventory/lab.yml ansible/playbooks/backup.yml --limit R1 -e backup_staging_dir=/CHEMIN/ABSOLU/STAGING

Quand le test manuel est stable :

    python scripts/backup.py

Pour une exécution périodique, utiliser un service et un timer systemd qui lancent scripts/backup.py avec le bon utilisateur et le bon environnement. Un intervalle de 60 minutes est une première valeur raisonnable pour le laboratoire. Il n’est pas nécessaire d’ajouter Celery, Redis ou un ordonnanceur Python.

---

## 12. Tests indispensables avant la démonstration

Les tests unitaires Python ne doivent pas se connecter aux équipements. Ils utilisent unittest, des fichiers synthétiques et des mocks de subprocess.

| Test | Résultat attendu |
|---|---|
| Inventaire YAML valide | Les 2 ou 3 hôtes apparaissent dans cisco_ios |
| Inventaire invalide | Erreur claire, aucun lancement de collecte |
| Backup réussi R1 | Fichier CFG non vide, hash créé, statut SUCCESS |
| Un switch inaccessible | Son statut échoue ; les autres sauvegardes valides sont conservées |
| Configuration inchangée | Last success évolue, last change reste identique, pas de commit de config |
| Configuration modifiée | Nouveau commit Git et last change actualisé |
| Backup devenu trop ancien | Statut STALE |
| Aucun backup existant | Statut MISSING |
| show snmp user absent | SNMP_SECURITY reste MANUAL_REVIEW |
| SNMPv3 SHA/AES dans la preuve | Le contrôle peut passer |
| SNMP communautaire ou protocole faible | FAIL |
| Audit après collecte | Le rapport utilise les snapshots générés automatiquement |
| Diff de versions | Les secrets reconnus restent masqués |
| Recovery Assistant | Plan généré, aucune connexion ni modification du device |

La validation sur le réseau réel doit être progressive :
1. R1 seul ;
2. R1 et un switch ;
3. les trois équipements ;
4. un équipement volontairement inaccessible ;
5. une modification contrôlée et une nouvelle sauvegarde.

---

## 13. Scénario de démonstration conseillé

1. Montrer l’inventaire Ansible avec R1, SW1 et SW2.
2. Lancer une sauvegarde et montrer les trois fichiers CFG ainsi que les trois statuts.
3. Montrer un commit Git local.
4. Activer volontairement Telnet sur l’équipement de test.
5. Relancer Python : Ansible collecte une nouvelle configuration.
6. Montrer le diff et le résultat FAIL de VTY_TRANSPORT.
7. Corriger manuellement le paramètre sur l’équipement.
8. Relancer la sauvegarde et l’audit : le résultat doit repasser à PASS.
9. Afficher le dernier backup réussi et le dernier changement.

Le scénario est concret, répétable et reste dans le périmètre de trois appareils.

---

## 14. Ordre de réalisation recommandé

### Phase 1 — Base Ansible et preuve de sauvegarde
Créer l’inventaire, le fichier de variables, le Vault, le playbook backup.yml et vérifier la sauvegarde d’un seul Cisco. Pas de changement d’interface.

**Critère de sortie :** un fichier running-config exact et non vide est créé sur le serveur sans modification du routeur.

### Phase 2 — Python et historique Git local
Créer scripts/backup.py, le staging unique, la vérification par équipement, les hashes et les commits locaux.

**Critère de sortie :** l’historique différencie bien une sauvegarde réussie d’une modification réelle.

### Phase 3 — Remplacer les accès Oxidized
Créer LocalGitSource, adapter Validator, configuration.py, configuration_diff.py et inventory.py.

**Critère de sortie :** Network Compliance et l’historique de versions fonctionnent sans dépôt Oxidized.

### Phase 4 — Audit automatique et santé des backups
Transmettre les snapshots et les preuves SNMP aux moteurs existants ; ajouter les statuts de fraîcheur et le rapport par appareil.

**Critère de sortie :** une seule commande réalise collecte, historique et audit, avec un résultat distinct par équipement.

### Phase 5 — Interface et planification
Adapter la page Backups, conserver le diff et l’audit, puis ajouter un timer systemd. Retirer les références Oxidized de la documentation et reporter les vues GNS3.

**Critère de sortie :** un administrateur peut voir l’état des backups et expliquer un changement sans exécuter manuellement plusieurs scripts.

---

## 15. Ce qu’il ne faut pas construire

Pour ce projet, ces éléments augmenteraient le travail sans améliorer la démonstration principale :

- microservices ou architecture distribuée ;
- PostgreSQL, Redis ou Kafka ;
- Ansible Automation Platform / AWX ;
- Ansible Runner ou plugins callback personnalisés ;
- Netmiko ou Scrapli en parallèle de network_cli ;
- déploiement automatique de configurations ;
- restauration automatique ;
- support multi-vendeur ;
- moteur de découverte GNS3 obligatoire ;
- IA ou recommandations générées ;
- système de rôles et permissions avancé avant d’avoir un vrai besoin.

Un utilisateur administrateur local et une protection de l’interface peuvent être traités séparément après stabilisation de la collecte.

---

## 16. Risques et précautions

1. **Compatibilité IOS :** vérifier les commandes et la sortie show snmp user sur les images IOS exactes du laboratoire. Une sortie différente doit donner MANUAL_REVIEW, pas PASS.
2. **Privilèges :** le compte SSH doit avoir accès à show running-config et aux commandes de vérification. Vérifier le besoin du mode enable.
3. **Secrets :** un fichier running-config contient souvent des secrets. Permissions 0600 sur les fichiers, dossier privé, Vault pour les identifiants et aucun push des snapshots vers GitHub.
4. **Clés SSH :** conserver la vérification des clés et enregistrer les clés des équipements après vérification.
5. **Échecs partiels :** présenter l’état de chaque appareil. Ne pas transformer un échec sur un switch en échec silencieux de toute la collecte.
6. **Horodatage :** last_success_at et last_change_at sont deux données différentes.
7. **Restauration :** le Recovery Assistant reste assisté. Aucune commande de déploiement ne doit être ajoutée à ce projet de migration.

---

## 17. Critères d’acceptation finaux

La migration est considérée comme réussie lorsque :

- aucune fonction de collecte ne dépend encore d’Oxidized ;
- R1, SW1 et SW2 sont sauvegardés par Ansible ;
- une sauvegarde et une modification de configuration sont distinguées ;
- chaque équipement dispose d’un dernier backup réussi, d’un dernier changement et d’un statut de fraîcheur ;
- l’audit Security utilise automatiquement les configurations collectées ;
- le contrôle SNMPv3 s’appuie sur show snmp user ;
- le diff de deux versions fonctionne et masque les secrets reconnus ;
- Network Compliance continue à exécuter NET-004/005/006 ;
- un équipement hors ligne ne fait pas perdre les sauvegardes des autres ;
- les tests unitaires couvrent les succès, les erreurs et les cas incomplets ;
- le Recovery Assistant reste manuel ;
- les configurations et preuves privées ne sont jamais publiées sur GitHub.

---

## 18. Documentation officielle utilisée

- Cisco IOS configuration backup : https://docs.ansible.com/projects/ansible/latest/collections/cisco/ios/ios_config_module.html
- Cisco IOS commands : https://docs.ansible.com/projects/ansible/latest/collections/cisco/ios/ios_command_module.html
- Ansible network_cli : https://docs.ansible.com/projects/ansible/latest/collections/ansible/netcommon/network_cli_connection.html
- Ansible inventory : https://docs.ansible.com/projects/ansible/latest/inventory_guide/intro_inventory.html
- Installation des collections : https://docs.ansible.com/projects/ansible/latest/collections_guide/collections_installing.html
- Ansible Vault : https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html

**Conclusion :** la meilleure migration n’est pas de remplacer Oxidized par un autre gros système. C’est de faire d’Ansible le collecteur, de Python le coordinateur et de Git le journal des configurations. Cette architecture réutilise le travail déjà réalisé et reste réalisable, testable et défendable dans un laboratoire de deux ou trois appareils Cisco.
