# Installation et exploitation de NCA-R

## 1. Architecture de déploiement

NCA-R et Oxidized sont deux composants indépendants :

- **NCA-R** : application Python/FastAPI et moteurs d'analyse ;
- **Oxidized** : outil externe chargé de collecter les configurations ;
- **Git** : dépôt utilisé par Oxidized pour versionner les configurations ;
- **GNS3** : contrôleur externe facultatif utilisé pour la découverte de topologie.

Installer ou démarrer Oxidized ne démarre pas automatiquement NCA-R, et inversement. Chaque service doit être configuré et surveillé séparément.

## 2. Prérequis NCA-R

Environnement de référence :

- Debian 12 ou distribution Linux compatible ;
- Python 3.11 ;
- Git ;
- accès au dépôt Git Oxidized si les fonctions qui consomment des snapshots sont utilisées ;
- accès à l'API du contrôleur GNS3 si la découverte de topologie est utilisée.

Le fichier requirements.txt décrit les dépendances Python de la branche publique. Oxidized, Ruby, GNS3 et Git sont des composants système ou externes, et ne sont pas installés par ce fichier.

## 3. Cloner et préparer l'environnement Python

~~~bash
git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
cd nca-r
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python --version
python -m pip show fastapi uvicorn jinja2
~~~

L'inventaire du serveur du projet a relevé Python 3.11.2 et, dans l'environnement virtuel existant, FastAPI 0.168.3, Uvicorn 0.58.0 et Jinja2 3.1.6. Ces versions sont un constat du serveur, pas une contrainte imposée à toutes les installations.

## 4. Préparer le Network Intent

~~~bash
cp intent/network_intent.example.json intent/network_intent.json
~~~

Adapter le fichier actif au laboratoire : équipements, rôles, interfaces, VLAN, liens et périmètre des contrôles.

Le fichier actif intent/network_intent.json est local et ne doit pas être publié. Utiliser uniquement l'exemple synthétique dans Git.

## 5. Préparer GNS3

Le service NCA-R utilise un fichier de configuration local à l'utilisateur :

~~~text
~/.config/nca-r/gns3.json
~~~

Créer le dossier et protéger ses permissions :

~~~bash
mkdir -p ~/.config/nca-r
chmod 700 ~/.config/nca-r
~~~

Exemple de structure à adapter localement :

~~~json
{
  "base_url": "http://127.0.0.1:3080",
  "username": "VOTRE_UTILISATEUR",
  "password": "VOTRE_MOT_DE_PASSE"
}
~~~

Enregistrer les valeurs propres à votre contrôleur, puis appliquer :

~~~bash
chmod 600 ~/.config/nca-r/gns3.json
~~~

Ne jamais committer ce fichier. Il peut contenir un mot de passe ou révéler l'organisation du laboratoire. Le serveur inventorié contenait ce fichier avec les permissions 600 ; cela confirme sa présence, pas que le contrôleur GNS3 était hébergé sur ce même serveur.

## 6. Préparer Oxidized séparément

Oxidized doit être installé et opérationnel avant que NCA-R puisse lire ses snapshots.

Dans le laboratoire observé le 22 décembre 2026 :

| Élément | Valeur constatée |
|---|---|
| Version | Oxidized 0.38.1 |
| Interface Web | oxidized-web 0.19.0 |
| Service | oxidized.service |
| Configuration | /var/lib/oxidized/config |
| Inventaire CSV | /var/lib/oxidized/router.db |
| Dépôt Git | /var/lib/oxidized/repo.git |
| Intervalle | 3600 secondes |
| Timeout | 20 secondes |
| Retries | 1 |
| Threads | 1 |
| Input | SSH |
| Source | CSV |
| Output | Git |

Ces valeurs décrivent un environnement déjà configuré. Elles ne constituent pas un fichier de configuration universel. Ne copiez pas les fichiers de production ou les identifiants dans le dépôt Git.

Vérifier le service et l'accès au dépôt avec les commandes adaptées à votre installation :

~~~bash
sudo systemctl status oxidized
sudo -u oxidized git --git-dir=/var/lib/oxidized/repo.git rev-parse HEAD
~~~

La page Oxidized observée était disponible localement sur 127.0.0.1:8888. Elle appartient à Oxidized, et non à l'interface NCA-R.

## 7. Démarrer NCA-R

Depuis la racine du projet et avec l'environnement virtuel activé :

~~~bash
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
~~~

Consulter ensuite l'adresse locale du Dashboard et les routes réellement déclarées par la version du code utilisée.

Au moment de l'inventaire du serveur, aucun processus Uvicorn/NCA-R ni écoute sur le port 8000 n'avait été relevé. Le projet était présent sur disque mais l'application n'était pas démarrée pendant ce contrôle. Cette commande décrit le démarrage manuel ; elle ne prouve pas qu'un service systemd ou un démarrage automatique est déjà configuré.

## 8. Exécuter Network Compliance

Dans la version publiée, le point d'entrée CLI est :

~~~bash
python -m validation.engine.validator
~~~

Préconditions :

1. le fichier local intent/network_intent.json existe ;
2. les interfaces ciblées sont décrites dans l'Intent ;
3. les équipements visés sont présents dans le dépôt Git Oxidized ;
4. le processus NCA-R peut lire le dépôt ;
5. les snapshots nécessaires sont disponibles.

Le moteur produit des rapports locaux dans validation/reports/. Vérifier le contenu et la provenance du rapport avant de présenter un résultat comme preuve.

## 9. Exécuter Security Audit

Le moteur CLI publié analyse des fichiers de configuration Cisco IOS fournis localement. Il ne se connecte pas directement aux routeurs et commutateurs.

Placer des fichiers de test expurgés dans audit/input/, puis lancer :

~~~bash
mkdir -p audit/input
python audit/security_audit.py
~~~

Les rapports sont générés dans audit/reports/. Ne pas committer les fichiers de configuration réels ni des rapports contenant des informations sensibles.

## 10. Préparer une récupération assistée

Le point d'entrée publié est recovery/recovery_assistant.py. Préparer une configuration de référence et une configuration courante expurgées, puis lancer l'outil selon son aide :

~~~bash
python recovery/recovery_assistant.py --help
~~~

Le résultat est un diff et un plan à examiner. L'outil ne se connecte pas aux équipements et n'applique pas automatiquement les commandes. Toute intervention réelle doit être approuvée, appliquée selon une procédure maîtrisée, puis vérifiée.

## 11. Vérifications réseau et disponibilité

Le chargement d'un équipement dans l'inventaire Oxidized ne prouve pas sa joignabilité. Vérifier séparément le routage, la résolution ARP, la connectivité IP et SSH.

Lors du contrôle du laboratoire du 22 décembre 2026, deux des trois équipements testés répondaient au ping et acceptaient une connexion TCP sur le port 22 ; le troisième n'était pas joignable. Cet état est ponctuel et doit être revérifié avant une démonstration.

## 12. Données à ne pas publier

Ne jamais ajouter au dépôt :

- configurations réelles des routeurs et commutateurs ;
- mots de passe, secrets, clés privées et jetons ;
- intent/network_intent.json ;
- device_mapping.local.json ;
- ~/.config/nca-r/gns3.json ;
- /var/lib/oxidized/config et /var/lib/oxidized/router.db ;
- /var/lib/oxidized/repo.git ;
- rapports locaux contenant des adresses, noms, preuves ou détails d'infrastructure ;
- fichiers de sauvegarde temporaires ou copies *.before-*.

Avant chaque commit, vérifier git status, les fichiers ajoutés et leur contenu.
