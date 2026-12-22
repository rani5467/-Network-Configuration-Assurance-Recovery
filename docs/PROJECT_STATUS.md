# État du projet et feuille de route

**Référence : branche `main` vérifiée le 22 décembre 2026.**

Ce document distingue les fonctionnalités effectivement présentes sur GitHub des développements mentionnés dans l'environnement Debian local. Cette distinction évite de présenter une fonction locale comme déjà livrée dans le dépôt public.

## 1. État vérifié sur GitHub

| Domaine | État de la version publiée | Commentaire |
|---|---|---|
| Python / FastAPI | Présent | Application version 0.1.0, routes API initiales et Dashboard |
| Network Intent | Présent sous forme d'exemple | Fichier actif local ignoré par Git |
| GNS3 Discovery | Présent | Client API, lecture des projets, nœuds, ports et liens |
| Oxidized / Git | Connecteur de lecture présent | Le service Oxidized doit être installé et exploité séparément |
| Network Compliance | Présent en CLI | NET-004, NET-005, NET-006 |
| Security Audit | Présent en CLI | Analyse hors ligne de fichiers Cisco IOS ; sortie JSON/Markdown |
| Recovery Assistant | Présent en CLI | Diff inversé et plan de restauration ; aucune exécution sur l'équipement |
| Dashboard | Présent, initial | Affiche les équipements déclarés, les derniers résultats et les informations du rapport |
| Interface Backups complète | Absente de la branche `main` vérifiée | Les liens correspondants du Dashboard restent marqués « Later » |
| Interface Assurance complète | Absente de la branche `main` vérifiée | Le moteur de validation CLI existe, mais la page Web et ses routes récentes ne sont pas synchronisées |
| Rapport HTML consolidé | Absent | Le moteur d'audit produit actuellement du Markdown et du JSON |
| Ansible | Absent | Aucun playbook ou inventaire Ansible n'est versionné |
| CRUD d'inventaire | Absent | Les équipements sont décrits dans le Network Intent |
| Tests unitaires | À construire | Aucun test unitaire concret n'est actuellement suivi par Git |

## 2. Développements locaux mentionnés dans l'historique de travail

Les éléments ci-dessous apparaissent dans le journal de développement fourni, mais ne figurent pas dans l'arbre de fichiers de `main` consulté pour cette mise à jour. Il faut récupérer leurs fichiers depuis le serveur Debian avant de les publier :

| Élément local | Fichiers ou changements mentionnés | Fonction |
|---|---|---|
| Configuration Diff / Backups | `nca_platform/services/configuration_diff.py`, `nca_platform/static/js/backups.js`, modifications de l'interface Backups | Comparaison de versions de configuration Oxidized/Git et affichage des différences |
| Protection des secrets VTP | Correctif dans `configuration_diff.py` | Masquage de la ligne VTP MD5 et de ses lignes de continuation hexadécimales dans le diff |
| Assurance Web | `nca_platform/services/assurance.py`, modifications de `nca_platform/main.py`, `nca_platform/templates/assurance.html`, `nca_platform/templates/_sidebar.html`, `nca_platform/static/js/assurance.js`, `nca_platform/static/css/assurance.css` | Exécution du moteur de validation depuis la plateforme, historique des rapports et affichage des résultats |

L'historique transmis mentionne des tests synthétiques réussis pour le masquage VTP et un test local Assurance de 9 contrôles réussis sur 3 interfaces. Ces résultats ne sont pas reproductibles depuis un clone GitHub propre tant que les sources locales, les données de laboratoire et les rapports correspondants ne sont pas publiés ou fournis. Ils ne sont donc pas présentés ici comme des tests de la version GitHub.

## 3. Éléments qui doivent être synchronisés depuis Debian

Avant de publier les développements locaux :

1. créer une archive du projet actuel depuis `~/network-project` ;
2. vérifier le contenu de l'archive et exclure `.venv`, identifiants, configurations réelles, dépôts Oxidized et rapports contenant des secrets ;
3. comparer les versions locales de `main.py`, des services, des templates et des fichiers statiques avec celles de GitHub ;
4. transférer les fichiers source manquants, sans écraser les versions publiées avant comparaison ;
5. exécuter les tests de compilation, les tests de fonctions et les tests API ;
6. vérifier que le correctif VTP masque les valeurs dans les diff réellement produits ;
7. mettre à jour ce document une fois les nouveaux fichiers vérifiés et versionnés.

Ne pas recréer manuellement les fichiers de l'application à partir de seuls extraits de conversation : il faut récupérer la version complète réellement exécutée sur Debian.

## 4. Priorités recommandées

### Priorité 1 — Synchronisation et fiabilité

- récupérer et versionner les changements locaux Backups et Assurance ;
- ajouter des tests unitaires réels pour NET-004/005/006 ;
- tester les cas PASS, FAIL, MANUAL_REVIEW, UNKNOWN et UNSUPPORTED ;
- unifier les valeurs attendues entre Network Intent et Security Audit, notamment la liste des VLAN trunk.

### Priorité 2 — Rapports

- concevoir un générateur HTML autonome à partir des résultats JSON/Markdown ;
- inclure la date, le périmètre, la révision Git, les résultats, les preuves, les recommandations et les limites ;
- conserver les rapports générés hors du dépôt lorsqu'ils contiennent des informations sensibles.

### Priorité 3 — Exploitation réseau

- décider si Oxidized seul suffit pour la collecte ou si Ansible doit orchestrer certains contrôles et opérations ;
- formaliser l'inventaire des équipements et le cycle d'approbation des nouveaux équipements ;
- documenter les procédures de remplacement d'un commutateur et de restauration assistée ;
- conserver une vérification après changement et une nouvelle sauvegarde.

### Priorité 4 — Extension maîtrisée

- ajouter d'autres règles uniquement avec des tests et des critères précis ;
- évaluer le besoin réel d'une interface Web complète par rapport à un outil CLI accompagné de rapports HTML ;
- ne pas annoncer le support multi-vendeur avant d'ajouter et de tester les parseurs et règles des autres constructeurs.

## 5. Périmètre de démonstration conseillé

Pour une démonstration BTS ASRI reproductible :

1. démarrer le laboratoire GNS3 ;
2. effectuer une collecte des configurations par Oxidized ;
3. lancer Network Compliance sur le snapshot Git ;
4. lancer Security Audit sur des configurations de test ;
5. examiner les différences et les résultats ;
6. générer ou préparer les preuves ;
7. produire un plan de restauration sans l'appliquer automatiquement ;
8. expliquer les limites entre état sauvegardé, état découvert et état opérationnel.

