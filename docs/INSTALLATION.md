# Installation et exploitation de NCA-R

## 1. Prérequis

Environnement de référence documenté par le dépôt :

- Debian ou Linux compatible ;
- Python 3.11 ;
- Git ;
- accès réseau au contrôleur GNS3 si la découverte est utilisée ;
- Oxidized déjà installé et configuré si le moteur Network Compliance doit lire des configurations sauvegardées.

Oxidized et GNS3 ne sont pas installés par `requirements.txt`.

## 2. Cloner le projet et installer Python

```bash
git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
cd nca-r

python3.11 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

Le fichier `requirements.txt` contient les dépendances Python directes de l'application. Vérifiez l'installation :

```bash
python --version
python -m pip show fastapi uvicorn jinja2
```

## 3. Préparer le Network Intent

```bash
cp intent/network_intent.example.json intent/network_intent.json
```

Modifiez ensuite `intent/network_intent.json` pour décrire votre propre laboratoire : noms des équipements, interfaces, VLAN, liens et périmètre de validation.

Le fichier actif est ignoré par Git. Ne forcez pas son ajout au dépôt. L'exemple contient des plages d'adresses réservées à la documentation et doit être adapté avant toute utilisation réelle.

## 4. Configurer l'accès à GNS3

Le service cherche les paramètres dans :

```text
~/.config/nca-r/gns3.json
```

Créer le répertoire et protéger ses permissions :

```bash
mkdir -p ~/.config/nca-r
chmod 700 ~/.config/nca-r
```

Créer le fichier avec les valeurs de votre contrôleur :

```json
{
  "base_url": "http://127.0.0.1:3080",
  "username": "VOTRE_UTILISATEUR",
  "password": "VOTRE_MOT_DE_PASSE"
}
```

Enregistrer ce contenu dans `~/.config/nca-r/gns3.json`, puis :

```bash
chmod 600 ~/.config/nca-r/gns3.json
```

Le programme vérifie que le fichier n'est pas un lien symbolique, qu'il appartient à l'utilisateur courant et que ses permissions ne sont pas ouvertes aux autres utilisateurs. N'enregistrez jamais ce fichier dans Git.

## 5. Préparer Oxidized/Git

Le connecteur Network Compliance utilise par défaut :

```text
/var/lib/oxidized/repo.git
```

Vérifiez que le dépôt existe et que le compte qui exécute NCA-R peut le lire :

```bash
sudo -u oxidized git --git-dir=/var/lib/oxidized/repo.git rev-parse HEAD
```

Adaptez l'utilisateur de cette commande selon votre installation. L'application NCA-R ne remplace pas le service Oxidized : ce dernier doit déjà collecter les configurations et les enregistrer dans Git.

## 6. Démarrer le Dashboard

Depuis la racine du dépôt, avec l'environnement virtuel actif :

```bash
uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000
```

Ouvrir :

- Dashboard : http://127.0.0.1:8000/
- Santé de l'API : http://127.0.0.1:8000/api/health
- Documentation API : http://127.0.0.1:8000/api/docs

Pour un accès depuis une autre machine du laboratoire, utilisez une adresse d'écoute adaptée et appliquez des règles de pare-feu restrictives. Ne publiez pas directement l'API sur Internet.

## 7. Exécuter Network Compliance

Le moteur peut être lancé en ligne de commande :

```bash
python -m validation.engine.validator
```

Conditions nécessaires :

1. le fichier actif `intent/network_intent.json` existe et contient le périmètre de validation ;
2. les interfaces du périmètre sont décrites dans l'Intent ;
3. les équipements ciblés existent dans le dépôt Git Oxidized ;
4. le dépôt Oxidized est accessible en lecture.

Le moteur écrit un rapport JSON horodaté sous `validation/reports/`. Le rapport conserve la révision Git utilisée et les identifiants de configuration nécessaires à la traçabilité.

## 8. Exécuter Security Audit

Placer les fichiers de configuration de test dans `audit/input/` avec l'extension `.cfg`. Ce dossier est ignoré par Git.

```bash
mkdir -p audit/input
python audit/security_audit.py
```

Pour utiliser un autre répertoire :

```bash
python audit/security_audit.py --input-dir /chemin/vers/configurations
```

Le moteur génère des fichiers JSON et Markdown dans `audit/reports/`, ainsi qu'un résumé JSON. Aucun équipement n'est contacté et aucune configuration n'est modifiée.

## 9. Générer un plan de restauration assistée

Préparer deux fichiers de configuration locaux, par exemple dans le répertoire ignoré `audit/input/` :

- une configuration de référence ;
- une configuration actuelle.

Puis exécuter :

```bash
python recovery/recovery_assistant.py \
  --device SW1 \
  --baseline audit/input/SW1-baseline.cfg \
  --current audit/input/SW1-current.cfg
```

Les chemins doivent rester à l'intérieur du répertoire du projet. Le programme crée un diff inversé dans `recovery/`, ainsi qu'un plan Markdown et des métadonnées JSON dans `reports/`. Les fichiers générés sont protégés par des permissions restrictives et ignorés par Git.

**La restauration n'est pas exécutée.** L'administrateur doit examiner le diff, approuver la procédure et appliquer les changements par un mécanisme autorisé, puis vérifier le réseau.

## 10. Données à ne pas publier

Ne versionnez jamais :

- les configurations réelles des routeurs et commutateurs ;
- les mots de passe, clés privées ou jetons ;
- `~/.config/nca-r/gns3.json` ;
- les rapports contenant des données sensibles ;
- la base d'équipements Oxidized ou les captures de trafic.

Le fichier `.gitignore` contient les exclusions prévues, mais vérifiez toujours `git status` avant un commit.

