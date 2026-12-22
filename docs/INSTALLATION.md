# Installation et exécution de NCA-R

## 1. Comprendre les composants avant l’installation

La solution comporte un outil externe de sauvegarde et une application développée :

- **Oxidized** collecte périodiquement les configurations des équipements compatibles via SSH et les historise dans Git.
- **NCA-R / Python** lit les snapshots, applique les règles de conformité, effectue l’audit ciblé de fichiers IOS, compare les versions et prépare une récupération assistée.
- **GNS3** peut fournir des informations de topologie du laboratoire.
- **FastAPI et l’interface Web** servent à exposer et visualiser certaines fonctions ; ils ne constituent pas le moteur de sauvegarde ou d’audit.

Ces composants sont indépendants. Démarrer Oxidized ne démarre pas NCA-R, et inversement.

## 2. Prérequis

Environnement de référence observé :
- Debian 12 ;
- Python 3.11 ;
- Git ;
- environnement virtuel Python ;
- accès en lecture au dépôt Git Oxidized pour les modules qui consultent les snapshots ;
- accès au contrôleur GNS3 uniquement si la découverte de topologie est utilisée.

Dépendances Python déclarées dans requirements.txt :
- fastapi==0.168.3
- uvicorn==0.58.0
- Jinja2==3.1.6

Oxidized, Ruby, le service Git et GNS3 sont des composants séparés. Le fichier requirements.txt ne les installe pas.

## 3. Cloner le projet et préparer Python

~~~bash
git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
cd nca-r

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python --version
python -m pip show fastapi uvicorn jinja2
~~~

Sur le serveur inventorié, Python 3.11.2 était disponible dans l’environnement virtuel.

## 4. Préparer les fichiers locaux

Créer le Network Intent actif à partir de l’exemple :

~~~bash
cp intent/network_intent.example.json intent/network_intent.json
~~~

Adapter ce fichier aux équipements, interfaces, VLAN et contrôles du laboratoire.

Le mapping nca_platform/config/device_mapping.local.json doit être préparé localement pour relier les identifiants logiques aux noms de nœuds GNS3 et Oxidized. Le format doit être cohérent avec les services inventory et configuration.

Le fichier actif Network Intent et le mapping local sont ignorés par Git car ils peuvent révéler des détails d’infrastructure.

## 5. Préparer Oxidized séparément

Oxidized doit être installé et configuré indépendamment. Les paramètres constatés dans le laboratoire du 22 décembre 2026 :

| Élément | Valeur observée |
|---|---|
| Oxidized | 0.38.1 |
| oxidized-web | 0.19.0 |
| Service | oxidized.service |
| Configuration | /var/lib/oxidized/config |
| Inventaire CSV | /var/lib/oxidized/router.db |
| Dépôt Git | /var/lib/oxidized/repo.git |
| Input / Source / Output | SSH / CSV / Git |
| Intervalle | 3600 secondes |
| Timeout / retries / threads | 20 / 1 / 1 |

Ces paramètres décrivent le laboratoire et ne constituent pas un modèle universel. Les identifiants, les adresses et les fichiers de configuration ne doivent pas être copiés dans le dépôt du projet.

Vérifier le service :

~~~bash
sudo systemctl status oxidized
~~~

Vérifier que le dépôt Git est accessible par le compte qui exécute NCA-R. Utiliser un accès en lecture limité plutôt que des permissions globales trop larges.

La page Oxidized locale observée était sur 127.0.0.1:8888. Elle appartient à l’outil Oxidized, pas à NCA-R.

## 6. Configurer GNS3 (facultatif)

Le client NCA-R lit le fichier local :

~~~text
~/.config/nca-r/gns3.json
~~~

Créer et protéger son répertoire :

~~~bash
mkdir -p ~/.config/nca-r
chmod 700 ~/.config/nca-r
~~~

Exemple de structure sans identifiants réels :

~~~json
{
  "base_url": "http://127.0.0.1:3080",
  "username": "VOTRE_UTILISATEUR",
  "password": "VOTRE_MOT_DE_PASSE"
}
~~~

Renseigner les valeurs locales, puis protéger le fichier :

~~~bash
chmod 600 ~/.config/nca-r/gns3.json
~~~

Ne jamais publier ce fichier.

## 7. Exécuter le moteur Network Compliance

Activer l’environnement virtuel, vérifier les prérequis, puis exécuter :

~~~bash
source .venv/bin/activate
python -m validation.engine.validator
~~~

Préconditions :
1. intent/network_intent.json existe et décrit les équipements et interfaces à contrôler ;
2. le mapping local est correctement configuré ;
3. le dépôt Git Oxidized est accessible en lecture ;
4. les snapshots des équipements ciblés sont disponibles ;
5. le format IOS est compris par le parser.

Les rapports sont écrits dans validation/reports/. Ils incluent la révision Git et les détails des contrôles. Ce traitement est déclenché sur demande ; un planificateur NCA-R global n’est pas recensé.

## 8. Exécuter le moteur Security Audit

Le moteur Security Audit lit les fichiers de configuration IOS placés dans audit/input/. Il ne se connecte pas directement aux équipements et n’importe pas encore automatiquement les snapshots Oxidized. Le contrôle SNMPv3 utilise toutefois une preuve opérationnelle séparée : la sortie de `show snmp user` capturée sur chaque équipement.

~~~bash
mkdir -p audit/input audit/evidence
# Placer les configurations IOS de test/expurgées dans audit/input/<device>.cfg
# Sur chaque équipement Cisco, lancer en mode EXEC :
show snmp user
# Enregistrer la sortie sous audit/evidence/<device>.show-snmp-user.txt
# Le nom <device> doit correspondre au nom du fichier .cfg
python audit/security_audit.py
~~~

Sans fichier `show snmp user`, le contrôle SNMP renvoie `MANUAL_REVIEW` au lieu de prétendre que les utilisateurs SNMPv3 sont absents ou présents. Les protocoles SHA et AES sont exigés par la politique actuelle du prototype. Les dossiers audit/input/, audit/evidence/ et audit/reports/ sont exclus de Git.

Exécuter les tests ciblés des contrôles SNMPv3, comptes locaux et AAA :

~~~bash
python3 -m unittest discover -s audit/tests -v
~~~

Les rapports sont générés localement dans audit/reports/. Les fichiers d’entrée, preuves et rapports peuvent contenir des informations sensibles et ne doivent pas être publiés sans expurgation.

## 9. Comparer deux versions d’une configuration

Le service Python nca_platform/services/configuration.py récupère les versions depuis Git Oxidized en utilisant le mapping local. Le service nca_platform/services/configuration_diff.py compare deux commits d’un même équipement.

La comparaison applique des filtres de masquage à plusieurs motifs de secrets avant de renvoyer le diff. Le masquage ne garantit pas la prise en charge de toutes les syntaxes ou tous les types de secrets ; tester les configurations concernées avant toute utilisation opérationnelle.

## 10. Préparer une récupération assistée

Consulter l’aide :

~~~bash
python recovery/recovery_assistant.py --help
~~~

Le script attend :
- un identifiant d’équipement ;
- un fichier baseline de référence ;
- un fichier current représentant la configuration actuelle.

Les deux chemins doivent être situés à l’intérieur du répertoire du projet. Le script calcule SHA-256, produit un diff inversé et génère des rapports Markdown/JSON. Il ne se connecte pas aux équipements et n’applique aucune configuration.

Toute récupération réelle requiert validation de l’équipement, revue du diff, approbation, procédure de changement et vérification après intervention.

## 11. Découverte de topologie et inventaire

Lorsque le contrôleur GNS3 est accessible et configuré, les services GNS3 peuvent lire les projets, nœuds, ports et liens. Les services de topologie et de réconciliation rapprochent ces informations du Network Intent.

La représentation GNS3 est celle du laboratoire. Elle ne remplace pas les tests de connectivité ou la vérification de l’état opérationnel des équipements.

## 12. Démarrer l’API et l’interface facultative

~~~bash
source .venv/bin/activate
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
~~~

L’API et l’interface sont une couche de consultation. Les moteurs CLI de validation, audit et récupération ne doivent pas être confondus avec l’état de démarrage du serveur Web.

## 13. Vérifications avant une démonstration

~~~bash
python -m compileall -q nca_platform validation recovery audit
~~~

Si Node.js est disponible, vérifier les scripts d’interface :

~~~bash
node --check nca_platform/static/js/assurance.js
node --check nca_platform/static/js/backups.js
node --check nca_platform/static/js/devices.js
node --check nca_platform/static/js/topology.js
~~~

Réaliser ensuite des scénarios positifs et négatifs pour chaque règle de conformité, plusieurs cas d’audit, le masquage, les cas de snapshot manquant et l’assistance à la récupération. La compilation ne remplace pas les tests fonctionnels.

## 14. Données à ne jamais publier

- intent/network_intent.json ;
- nca_platform/config/device_mapping.local.json ;
- ~/.config/nca-r/gns3.json ;
- /var/lib/oxidized/config ;
- /var/lib/oxidized/router.db ;
- /var/lib/oxidized/repo.git ;
- configurations IOS réelles ;
- mots de passe, secrets, clés privées, jetons ;
- audit/evidence/ et rapports contenant des données internes ;
- sauvegardes temporaires, fichiers *.backup, *.before-* et journaux sensibles.

Avant chaque commit, examiner le statut Git, les fichiers indexés et leur contenu.
