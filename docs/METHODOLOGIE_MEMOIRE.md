# Méthodologie du mémoire de fin de formation — BTS ASRI

## Intitulé académique proposé

**Conception et mise en œuvre d’une solution intégrée de gestion et d’assurance des configurations des équipements réseau Cisco**  
*Sous-titre : Sauvegarde automatisée, contrôle de conformité, audit de sécurité et assistance à la restauration.*

Nom technique du prototype : **NCA-R — Network Configuration Assurance & Recovery**.

Cet intitulé met l’accent sur les problèmes d’administration réseau traités. Il ne présente pas le projet comme un simple site Web. La collecte des configurations est exécutée par Ansible, tandis que Python/NCA-R coordonne les sauvegardes, l’historique Git local, les contrôles de conformité, l’audit, la comparaison et la récupération assistée.

**À faire valider par l’encadreur :** l’intitulé final, le périmètre exact des équipements, le contexte de l’entreprise ou du laboratoire et le plan imposé par l’établissement. Ce document propose une démarche adaptée à un mémoire pratique BTS ASRI ; il ne prétend pas reproduire un formulaire réglementaire national unique.

## Repères de méthodologie en contexte algérien

Il n’existe pas, dans les sources publiques consultées pour ce dépôt, de titre unique qui serait obligatoire pour tous les mémoires de fin de formation BTS ASRI. Les canevas peuvent dépendre de l’INSFP, de la spécialité, de l’encadreur et de l’établissement d’accueil. Le modèle de page de garde doit donc être demandé à l’institut.

Les repères méthodologiques retenus ici reprennent une démarche de mémoire professionnel décrite dans un support attribué à l’INPFP : observation du terrain, question de départ, exploration documentaire et entretiens, formulation de la problématique, hypothèses, observation/collecte d’informations, analyse, pistes d’action et conclusion. Un cours universitaire algérien sur le rapport et le mémoire rappelle également que le document doit exposer un véritable sujet, ses analyses et ses conclusions, et non porter seulement le titre générique « rapport de stage ».

**Références pédagogiques consultées :**
- [Le mémoire professionnel — support attribué à l’INPFP (2010)](https://amar-constantine.e-monsite.com/pages/programme-1ere-annee/methodologie-du-memoire-professionnel/le-memoire-professionnel-i-n-p-f-p-2010.html)
- [Université des Sciences et de la Technologie d’Oran — Chapitre VII : Rédiger un rapport](https://www.univ-usto.dz/images/coursenligne/TEC_HB.pdf)

Ces références servent de repères pédagogiques, et non de texte réglementaire spécifique au BTS ASRI. La validation finale revient à l’encadreur et à l’établissement.

## 1. Contexte et justification

Les routeurs et commutateurs utilisent des configurations qui définissent les VLAN, trunks, protocoles, accès d’administration, services réseau et mécanismes de sécurité. Ces paramètres évoluent pendant l’exploitation du réseau. Une erreur ou une modification non suivie peut provoquer une interruption, une perte d’accès ou une faiblesse de sécurité.

Le projet vise à organiser le cycle de vie des configurations à partir de cinq besoins :
- disposer d’une copie historique des configurations ;
- retrouver les versions et les changements ;
- comparer la configuration à un état réseau attendu ;
- détecter des paramètres de sécurité à examiner ;
- préparer une récupération sans modifier automatiquement les équipements.

## 2. Problématique

Comment concevoir et mettre en œuvre une solution intégrée permettant d’automatiser la sauvegarde et l’historisation des configurations réseau, de contrôler leur conformité et certains paramètres de sécurité, puis de préparer une restauration maîtrisée en cas d’incident ou de remplacement d’un équipement ?

## 3. Hypothèses de travail

1. L’existence de snapshots versionnés permet de retrouver une configuration antérieure et de retracer les changements enregistrés.
2. La description d’un état attendu dans un Network Intent facilite la vérification répétable de paramètres de configuration.
3. Des règles Python ciblées peuvent identifier certains écarts de configuration et produire un rapport exploitable par un administrateur.
4. Un diff expurgé et un plan de récupération soumis à approbation réduisent le risque d’une restauration aveugle.

Ces hypothèses doivent être évaluées par des scénarios de test. Elles ne constituent pas des résultats acquis avant les essais.

## 4. Objectifs

### Objectif général

Réaliser une solution intégrée de gestion de versions, de contrôle de conformité, d’audit ciblé et d’assistance à la restauration des configurations d’équipements réseau.

### Objectifs spécifiques

- intégrer une collecte SSH des configurations Cisco avec Ansible ;
- utiliser Python pour vérifier les sauvegardes par équipement et les enregistrer dans un dépôt Git local privé ;
- définir les paramètres attendus dans un Network Intent ;
- réaliser les contrôles NET-004, NET-005 et NET-006 ;
- développer un moteur Python d’audit de sécurité ciblé sur Cisco IOS ;
- comparer deux versions et masquer plusieurs catégories de valeurs sensibles ;
- produire des rapports exploitables ;
- préparer un plan de récupération avec empreintes SHA-256 et validation humaine ;
- exploiter GNS3 pour représenter et rapprocher la topologie de laboratoire ;
- documenter les limites et les conditions d’exploitation.

## 5. Démarche méthodologique

### Phase 1 — Étude de l’existant

Décrire le contexte du réseau ou du laboratoire étudié, les équipements concernés, les méthodes actuelles de sauvegarde, les pratiques de modification et les difficultés rencontrées.

Travaux à réaliser :
- identifier les équipements et leurs rôles ;
- relever les méthodes de sauvegarde et les lieux de conservation ;
- décrire les difficultés d’identification d’une ancienne version ;
- étudier les risques associés aux changements non contrôlés ;
- identifier les limites de l’audit manuel et de la restauration.

Livrable : description de l’existant, schéma réseau initial et tableau des problèmes constatés.

### Phase 2 — Analyse des besoins et cahier des charges

Définir le périmètre et les exigences à partir des problèmes observés.

**Besoins fonctionnels :**
- sauvegarder et historiser les configurations ;
- retrouver les versions d’un équipement ;
- décrire les paramètres attendus ;
- contrôler les règles de conformité ;
- analyser certains paramètres de sécurité ;
- comparer deux versions ;
- préparer une récupération assistée ;
- consulter les rapports et les informations d’inventaire.

**Besoins non fonctionnels :**
- protéger les identifiants et configurations ;
- garder une trace des versions et des rapports ;
- traiter les erreurs et les données manquantes ;
- limiter les actions présentant un risque ;
- séparer les outils externes du code développé ;
- assurer la reproductibilité des scénarios de test.

Livrable : cahier des charges fonctionnel et technique, périmètre, contraintes et critères d’acceptation.

### Phase 3 — Conception de la solution

Concevoir la chaîne technique avant l’implémentation.

Travaux à réaliser :
- dessiner l’architecture physique/logique du laboratoire ;
- distinguer les équipements, l’inventaire Ansible, le Backup Manager Python, Git local, GNS3 facultatif et les moteurs NCA-R ;
- définir le format du Network Intent ;
- définir la correspondance entre identifiants du Network Intent, inventory_hostname Ansible et nœuds GNS3 si cette vue est utilisée ;
- définir les règles de conformité et les statuts de résultat ;
- définir les contrôles de sécurité et leurs limites ;
- définir le format des rapports et leurs métadonnées ;
- définir les étapes de récupération et les validations humaines.

Livrables : diagramme d’architecture, schéma des flux, exemple d’Intent, tableau des règles et procédure de récupération.

### Phase 4 — Réalisation et intégration

Réaliser les modules avec Python et configurer les outils externes nécessaires.

Ordre recommandé :
1. préparer Debian, Python, Git et les environnements virtuels séparés de l’application et du contrôleur Ansible ;
2. installer ansible-core et les collections Cisco IOS / netcommon ;
3. préparer l’inventaire Ansible, le fichier Vault chiffré et le Network Intent ;
4. tester une collecte R1 puis SW1 et SW2 ;
5. vérifier les snapshots, les hashes et l’historique Git local ;
6. définir le Network Intent de test ;
7. implémenter le parsing IOS et les règles de conformité ;
8. développer les contrôles Security Audit ;
9. réaliser la comparaison de versions et le masquage des données sensibles ;
10. générer les plans de récupération ;
11. intégrer les informations GNS3 et le rapprochement de topologie ;
12. ajouter l’API et l’interface Web comme couche secondaire de consultation.

Livrable : code Python, configuration de laboratoire expurgée, rapports d’essai et documentation d’installation.

### Phase 5 — Tests et validation

Utiliser des configurations synthétiques ou des équipements virtuels. Pour chaque essai, noter les préconditions, les entrées, le résultat attendu, le résultat observé, la preuve et la conclusion.

| Essai | Préparation | Résultat attendu |
|---|---|---|
| Sauvegarde | Équipement de laboratoire joignable en SSH | Nouvelle version ou confirmation d’absence de changement dans l’historique Git |
| Collecte impossible | Équipement arrêté ou inaccessible | Échec clairement identifié ; ne pas considérer le nœud chargé comme sauvegardé |
| NET-004 | Trunk conforme puis mode incorrect | PASS puis FAIL/état de revue selon les données |
| NET-005 | Liste de VLAN conforme puis modifiée | Détection de la différence avec l’Intent |
| NET-006 | Native VLAN attendu puis valeur différente | Détection de l’écart |
| Security Audit | Configurations IOS avec paramètres sûrs et faibles | Statuts ciblés, avec MANUAL_REVIEW lorsque la preuve est insuffisante |
| Diff | Deux versions contenant des changements | Lignes ajoutées/supprimées identifiées |
| Masquage | Diff contenant des secrets de test | Valeurs reconnues masquées avant présentation |
| Récupération | Baseline et current différents | Diff inversé, empreintes et plan non approuvé |
| Topologie | Liens GNS3 identiques puis différents de l’Intent | Liens rapprochés, manquants ou découverts uniquement |
| Données absentes | Mapping, Intent ou snapshot manquant | Erreur ou statut explicite, sans faux résultat PASS |

Les tests doivent être réalisés et consignés avant de présenter leurs résultats dans le mémoire. La compilation Python seule ne constitue pas une validation fonctionnelle. De même, l’absence d’erreur dans l’interface ne prouve pas la réussite de la collecte réseau.

### Phase 6 — Évaluation, sécurité et documentation

Évaluer les résultats selon les critères définis : présence d’un historique, cohérence des versions, exactitude des règles, qualité des rapports, efficacité du masquage et respect des garde-fous de récupération.

Documenter :
- les fonctions qui sont automatisées ;
- les opérations encore manuelles ;
- les résultats non concluants ;
- les limites liées à l’accès réseau et à GNS3 ;
- les risques de publication des configurations ;
- les améliorations à réaliser.

Livrable : bilan des tests, limites, recommandations et dossier de démonstration.

## 6. Plan proposé pour la rédaction du mémoire

Le plan suivant est une proposition de rédaction. Il doit être adapté aux consignes de l’encadreur et aux informations réelles de l’organisme d’accueil.

### Introduction générale
Contexte, intérêt du sujet, problématique, objectifs, périmètre et démarche adoptée.

### Chapitre 1 — Présentation du cadre de stage et de l’environnement réseau
Présentation de l’organisme d’accueil (à compléter avec des informations vérifiées), service informatique, rôle du réseau, équipements étudiés et organisation du laboratoire.

### Chapitre 2 — Étude technique et analyse de l’existant
Configurations réseau, sauvegarde, historisation, Git, audit de sécurité, conformité, incidents possibles et limites de la méthode existante.

### Chapitre 3 — Analyse des besoins et conception
Cahier des charges, architecture générale, flux de données, Network Intent, règles de contrôle, sources externes et sécurité de la solution.

### Chapitre 4 — Réalisation et intégration
Inventaire et playbook Ansible, collecte SSH, Backup Manager Python, dépôt Git local, parser Cisco IOS, Validator, Security Audit, comparaison, Recovery Assistant et interface secondaire.

### Chapitre 5 — Tests, résultats et discussion
Scénarios, résultats attendus/observés, captures expurgées, analyse des écarts, limites et mesures correctives.

### Conclusion générale et perspectives
Bilan par rapport aux objectifs, difficultés, limites, améliorations et perspectives.

## 7. Critères de réussite à démontrer

- une configuration sauvegardée est reliée à une révision identifiable ;
- les contrôles de conformité produisent des résultats explicables et traçables ;
- l’audit identifie des paramètres précis sans prétendre certifier l’équipement ;
- le diff permet de comprendre les changements sans exposer les secrets reconnus ;
- le plan de récupération identifie ses sources et ses empreintes ;
- aucune restauration n’est lancée sans revue ni approbation ;
- les limites de la collecte Ansible, des sorties IOS, de Git local et les opérations manuelles sont clairement expliquées.

## 8. Précautions de périmètre

- Ansible est l’outil de collecte piloté par le Backup Manager Python.
- Dans la version actuelle, la collecte est lancée à la demande ; un timer systemd sera ajouté après validation des scénarios manuels.
- Python transmet à Security Audit les snapshots et preuves collectés pendant l’exécution courante.
- Git local conserve les versions et n’est pas un dépôt distant public.
- La topologie GNS3 est secondaire et peut être retirée du périmètre final si elle n’apporte pas de valeur à la démonstration.
- Le Recovery Assistant ne déploie pas de commandes sur les équipements.
- Les fonctionnalités d’interface ne sont pas le résultat principal du mémoire.
- L’intitulé et le plan doivent être validés par l’encadreur et ajustés au contexte réel du stage.
