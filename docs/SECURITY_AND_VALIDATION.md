# Règles de conformité, audit de sécurité et preuves

## 1. Sources de données

NCA-R utilise deux sources produites par le Backup Manager :

- **Configuration IOS :** Ansible collecte le running-config via SSH.
- **Preuve SNMPv3 :** Ansible exécute show snmp user séparément.

Python vérifie les fichiers produits, calcule les empreintes, les range dans un dépôt Git local privé et transmet les fichiers de l’exécution courante au Security Audit.

Un snapshot sauvegardé est une observation au moment de la collecte. Il ne prouve pas l’état instantané de l’équipement après cette collecte.

## 2. Network Compliance

Le moteur validation/engine/validator.py utilise le Network Intent comme référence et récupère les snapshots avec validation/sources/local_git.py.

| Règle | Contrôle |
|---|---|
| NET-004 | Mode Trunk attendu |
| NET-005 | Liste des VLAN autorisés |
| NET-006 | Native VLAN attendu |

Le rapport conserve la révision Git source, l’identifiant de blob, le dernier changement, les interfaces examinées et les statuts.

## 3. Security Audit

Le moteur audit/security_audit.py analyse des fichiers de configuration Cisco IOS. Le Backup Manager l’appelle sur le dossier de staging de l’exécution courante et fournit la sortie show snmp user.

Les contrôles incluent SSH, VTY transport/authentification/timeouts, AAA, comptes locaux, enable secret, VLAN de gestion, trunks, SNMP, HTTP, logging et ACL.

Le contrôle SNMPv3 n’infère pas les utilisateurs depuis running-config. Il utilise la sortie distincte show snmp user. Si la sortie n’existe pas ou ne peut pas être interprétée, le résultat est MANUAL_REVIEW.

## 4. Politique YAML

Les paramètres modifiables sont centralisés dans config/policy.yml :
- backup.stale_after_minutes ;
- timeouts, retries et intervalle de collecte ;
- VLAN de gestion ;
- liste des VLAN autorisés sur les trunks ;
- seuil de timeout VTY ;
- types de secret locaux acceptés ;
- préfixes SHA/AES SNMPv3.

Une seule politique VLAN doit être utilisée par les contrôles concernés. Les valeurs doivent être adaptées au laboratoire puis revues avant toute utilisation opérationnelle.

## 5. Interprétation des statuts

| Statut | Signification |
|---|---|
| PASS | Les éléments observés satisfont la règle ciblée |
| FAIL | Une non-conformité a été détectée |
| MANUAL_REVIEW | Une vérification humaine est nécessaire |
| NOT_APPLICABLE | Le contrôle ne s’applique pas |
| UNKNOWN | Données absentes ou insuffisantes |
| UNSUPPORTED | Syntaxe ou cas non pris en charge |

Un PASS ne garantit pas la sécurité complète de l’équipement. Les contrôles sont ciblés.

## 6. Santé des sauvegardes

Le Backup Manager enregistre dans data/backup-state.json :
- last_attempt_at ;
- last_success_at ;
- last_change_at ;
- config_sha256 ;
- status ;
- snmp_evidence.

Le dernier backup réussi et le dernier changement de configuration sont distincts. Une sauvegarde identique actualise last_success_at mais ne crée pas de commit de configuration.

Statuts de collecte :
- SUCCESS ;
- FAILED_LAST_ATTEMPT ;
- MISSING ;
- HISTORY_ERROR.

La fraîcheur est une propriété séparée : un backup SUCCESS peut être STALE si son dernier succès dépasse le seuil de config/policy.yml.

Un échec de collecte d’un appareil ne doit pas supprimer les sauvegardes réussies des autres.

## 7. Tests automatisés

Les tests CI sont séparés en deux catégories :

1. audit/tests/ : fixtures positives et négatives pour SNMPv3, comptes locaux et AAA ;
2. tests/ : tests du Backup Manager avec Ansible mocké et dépôt Git temporaire pour vérifier la sauvegarde initiale, la sauvegarde inchangée, les échecs partiels et les hôtes invalides.

Les tests avec mocks ne prouvent pas que les images IOS du laboratoire acceptent toutes les commandes. Le test réel commence par un seul routeur.

Commandes :

~~~bash
python -m unittest discover -s audit/tests -v
python -m unittest discover -s tests -v
python -m compileall -q audit nca_platform recovery scripts validation
~~~

Le job CI ansible-syntax vérifie aussi l’inventaire exemple et la syntaxe du playbook. Il ne se connecte à aucun équipement.

## 8. Limites et preuves

- Ansible effectue la collecte ; la compatibilité des équipements réels doit être vérifiée individuellement.
- L’audit ne se connecte pas directement aux équipements.
- La sortie show snmp user peut varier selon la version IOS ; une sortie inconnue doit rester MANUAL_REVIEW.
- La présence d’une ACL ne prouve pas que ses règles sont correctes.
- Le masquage du diff couvre des motifs connus, pas toutes les syntaxes.
- Recovery Assistant prépare un plan ; il ne déploie pas de configuration.
- GNS3 décrit le laboratoire, pas nécessairement l’état opérationnel de l’infrastructure.
- Aucun timer systemd n’est activé dans cette version.

## 9. Principes de sécurité

1. Utiliser Ansible Vault pour les identifiants.
2. Garder la vérification des clés SSH activée.
3. Ne pas activer la journalisation des échanges CLI contenant les configurations.
4. Garder data/, le Vault et l’inventaire réel hors de GitHub.
5. Restreindre les permissions des fichiers privés (0600) et des dossiers de données (0700).
6. Tester d’abord sur un seul équipement de laboratoire.
7. Garder toute récupération manuelle, revue et approuvée.
