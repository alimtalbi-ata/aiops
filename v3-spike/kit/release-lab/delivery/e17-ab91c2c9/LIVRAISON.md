# AIOps V3 · Remise développeur et kit OCI E17

**LAB isolé uniquement. Ce dossier n’autorise ni production ni déploiement.**

## État de livraison au 10 décembre 2026

Le kit original signé est conservé sans reconstruction ni réduction de taille. Les preuves exactes sont distinctes du code récepteur en évolution :

- [Socle persistant](RECETTE-SOCLE-PERSISTANT.md) : 9 services, run 48548824527.
- [Observabilité](RECETTE-OBSERVABILITE.md) : 13 services, run 48553349909.
- [Activation métier](RECETTE-METIER-ACTIVATION.md) : 17 services, run 48555592607.
- Installateur unique et statut Enterprise : [recette 48558871646](https://github.com/alimtalbi-ata/aiops/actions/runs/48558871646) réussie sur `ff30a45b` (Core, observabilité, n8n et GLPI ; 17 conteneurs).
- Création et relecture d’un ticket GLPI via n8n sur le même kit signé : [recette 48580117690](https://github.com/alimtalbi-ata/aiops/actions/runs/48580117690) réussie sur `afaadfaf`, `RUN-5F047D01265A4697` ; aucun Worker, ni diagnostic ou remédiation qualifiés par cette recette.

Les preuves attestent le candidat exact indiqué dans chaque document. Elles ne constituent ni une qualification de la remédiation, ni une qualification Mattermost, ni un GO L4.

## Installation centralisée — parcours LAB vérifié sur le candidat de recette

Sur un hôte LAB isolé conforme aux prérequis ci-dessous, conserver les deux archives originales et préprovisionner uniquement l'image registry exacte du manifeste signé. Réserver les ports loopback 15080, 18080 et le port choisi pour GLPI. Depuis la racine du dépôt, créer un fichier enterprise.json contenant :

```json
{
  "environment": "lab",
  "project": "v3-lab-enterprise",
  "modules": {
    "core": true,
    "observability": true,
    "n8n": true,
    "glpi": true,
    "mattermost": false
  },
  "ports": {"glpi": 18081, "mattermost": 18082},
  "mattermost_binding_dir": null
}
```

```bash
kit=v3-spike/kit/release-lab
bash "$kit/aiops" preflight
bash "$kit/aiops" config-plan enterprise.json
bash "$kit/aiops" deploy enterprise.json ./archives ./receiver --authorized-lab
bash "$kit/aiops" enterprise-status ./receiver v3-lab-enterprise
bash "$kit/aiops" status-html ./receiver v3-lab-enterprise ./enterprise-status.html
```

Le récepteur et le fichier HTML doivent être absents avant création. La page est une photographie locale, pas une intégration native GAMMA. Le projet GLPI a son propre cycle de vie : `aiops glpi {start|stop|status} RECEIVER PROJECT --authorized-lab`. Les commandes générales start/stop ne pilotent que le projet principal. Ne pas activer Mattermost sans relais privé réel qualifié. En cas d'échec, conserver l'état pour diagnostic; ne pas relancer l'installation sur un récepteur partiel.

### Vérifier les liens de console

`aiops enterprise-status` compare l’adresse de GLPI et Mattermost au port local réellement publié par le conteneur inspecté. Pour GAMMA et l’observabilité, le lien est masqué si le conteneur trouvé par Docker n’est plus exactement celui dont l’image a été vérifiée. Si le lien est absent ou le module `UNVERIFIED`, contrôler l’état du module et son port local avant d’ouvrir la console ; les autres liens vérifiés restent affichés. Un port valide ne prouve ni disponibilité HTTP ni fonctionnement métier. Si le moteur Docker change pendant la collecte, la photographie est refusée.

En cas d’échec d’une étape de `aiops deploy`, le reçu `V3_ENTERPRISE_LAB_DEPLOY_STOPPED` (stderr) indique le module en échec, les commandes déjà terminées et les modules non tentés. « Commande terminée » ne veut pas dire « service sain » : inspecter `aiops enterprise-status` si le récepteur existe. Rien n’est relancé automatiquement ; ne pas relancer `deploy` sur un récepteur partiel.

## Choisir la bonne version

| Vous voulez… | Référence exacte | Niveau de preuve |
|---|---|---|
| Restaurer les images du kit LAB validé | Producteur signé `ab91c2c9`, [recette à froid](https://github.com/alimtalbi-ata/aiops/actions/runs/48482842181/artifacts/16372130500) | 24/24 images restaurées sur un second démon rootless ; aucun service applicatif lancé durant cette recette |
| Vérifier le dossier privé E17 installé | [Récepteur Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/48499492036/artifacts/16380688168), même producteur | Lecture et révocation ; connexion de test automatisée, aucune décision ni exécution |
| Reprendre le développement GAMMA | [Source `4d08d13a`](https://github.com/alimtalbi-ata/aiops/commit/4d08d13a5dc56db98b2dd6bc1b414e3995a94517) | Panneau câblé aux routes existantes ; trois tests Python et deux tests Node locaux, pas de qualification sur OCI |
| Fusionner les trains existants | [#1038](https://github.com/alimtalbi-ata/aiops/pull/1038), [#1039](https://github.com/alimtalbi-ata/aiops/pull/1039) | Brouillons séparés : ne pas leur transférer les preuves E17 ni présumer du verdict de D |

L’accueil, la lecture et la décision restent séparés. Le code le plus récent du panneau **n’est pas dans l’image du kit signé**. Pour le livrer, former un candidat exact avec le profil opérateur LAB proposé par C, faire vérifier d’abord le rendu et les refus sur ce candidat, puis conditionner une seule fois après stabilisation. La qualification humaine restera une recette distincte : même Run et incident, décision nominative, soumission séparée, une seule activité et Verify physique indépendant. C intègre ; D statue sur le SHA exact. Aucun GO transféré.

## Conserver les deux originaux avant expiration

| Archive, nom local attendu | Octets | SHA-256 |
|---|---:|---|
| [Métadonnées, signatures et SBOM](https://github.com/alimtalbi-ata/aiops/actions/runs/48478999083/artifacts/16370271704) : `v3-full-enterprise-release-signed-producer.zip` | 8 889 837 | `fefdb050d54e63852c346a6808ea4fb0595ba7a4912120e2942652fbb7f62a17` |
| [Images OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/48478999083/artifacts/16370596241) : `v3-full-enterprise-release-oci-content.zip` | 3 523 788 936 | `2f80b01fddc7a0ce4de8644a3195e616316aa69222c3b96defdb6d84626d0255` |

Expiration GitHub : **24 décembre 2026 à 06 h 35, heure de Paris**. Copier les deux originaux dans un stockage privé approuvé ; ne pas les réemballer. Garder ces fichiers d’origine même après vérification. Le dossier de remise n'inclut ni les ZIP GitHub ni les images ; le snapshot d’acquisition ne remplace jamais leurs octets.

## Vérifier l’hôte et le registre avant de récupérer la charge OCI

Sur un **moteur Docker rootless dédié et vide**, il suffit d’abord de placer le ZIP de support original dans `archives/` (nom exact dans le tableau) et de préprovisionner l’image de registre au digest du manifeste signé. La charge OCI de 3,52 Go n’est pas nécessaire à ce stade.

```bash
kit=v3-spike/kit/release-lab
bash "$kit/aiops" preflight --retained ./archives --authorized-lab
```

La commande vérifie l’hôte et le support signé (signature, BOM, SBOM), puis contrôle l’image du registre et l’état du démon par des lectures locales. Elle ne télécharge rien, ne prépare aucun récepteur et ne démarre aucun service. En cas de succès, la sortie standard contient uniquement le reçu JSON `SIGNED_REGISTRY_LOCAL_READY`. Les diagnostics sont sur stderr. Un échec `phase=signed-support` demande de vérifier le ZIP de support ; `phase=local-registry` demande de contrôler le démon dédié, son inventaire et l’image exacte. Ne pas nettoyer un démon partagé pour le faire correspondre. Après ce contrôle, récupérer la charge OCI et reprendre l’installation centralisée. Ce reçu ne valide ni la charge OCI, ni l’installation, ni la production.

La [recette Docker rootless du prévol](https://github.com/alimtalbi-ata/aiops/actions/runs/48601624589/artifacts/16432156231) a validé sur `d48c7932` le refus sans registre ou sans accord LAB, puis le succès avec l’image exacte. Le ZIP OCI était absent ; aucun récepteur n’a été créé.

## Préparation en une commande

Depuis la racine du dépôt, sur Linux avec un compte LAB non root, Python 3 et OpenSSL :

```bash
bash v3-spike/kit/release-lab/prepare_retained_e17.sh archives ./recepteur-e17
```

Le dossier parent doit exister et le dossier récepteur doit être absent. Le script contrôle d’abord le support signé, puis vérifie et extrait les deux originaux via le récepteur existant. Si un ZIP est absent, altéré ou si l’extraction échoue, le chemin du récepteur n’est pas créé ; corriger le problème puis réutiliser ce chemin. Si un dossier est déjà présent, rien n’est écrasé. Cette commande prépare les fichiers uniquement : elle n’installe pas les images et n’autorise aucun démarrage. Préparation exécutée avec succès dans les recettes exactes référencées ci-dessus.

La [recette de préparation 48615239013](https://github.com/alimtalbi-ata/aiops/actions/runs/48615239013/job/149398161421) a utilisé le support signé original. La commande a refusé un ZIP OCI absent puis tronqué au même chemin, sans créer de récepteur. Ce résultat ne qualifie pas une nouvelle restauration des 24 images.

## Vérifier et préparer les fichiers, sans démarrer Docker

Exécuter sur un poste Linux LAB non root muni de Python 3, avec les ZIP dans `archives/`. S’assurer d’avoir de la place pour les originaux et leurs extraits (au moins deux copies de la charge OCI avant même de compter le stockage Docker). Les scripts ne téléchargent rien.

Depuis la racine du dépôt, sur cette branche de livraison, avec les deux ZIP originaux dans `archives/` à la racine :

```bash
kit=v3-spike/kit/release-lab
delivery="$kit/delivery/e17-ab91c2c9"
pins=.github/lab-pins/e17-named-ab91c2c9.json
python3 "$kit/full_enterprise_producer_pins.py" "$pins" \
  "$delivery/run.json" "$delivery/artifacts.json" archives --named-e17 --retained

# Facultatif : préparer les fichiers du récepteur ; choisir un dossier neuf.
umask 077
stage="$PWD/recepteur-e17"
mkdir -m 700 -- "$stage" && \
python3 "$kit/full_enterprise_receiver_stage.py" "$pins" \
  "$delivery/run.json" "$delivery/artifacts.json" archives "$stage" --named-e17 --retained
```

Le mode normal conserve le contrôle d’expiration en ligne. `--retained` exige les deux ZIP, le snapshot d’acquisition et l’épinglage exact ancré dans le code. Il ne valide ni une autre recette ni un téléchargement expiré. Un hash ou une taille divergente arrête le traitement avant extraction. Le récepteur n’écrase jamais un dossier déjà préparé.

**Ce que le résultat signifie :** `ZIP_BYTES_VERIFIED` atteste les octets transportés, pas la signature interne ni une installation. Réutiliser ensuite le récepteur signé existant, [verrouillé au bac à sable CI](https://github.com/alimtalbi-ata/aiops/blob/27d0275b6077a8bceaf3b3f438b229458ca0538b/v3-spike/kit/release-lab/full-enterprise-cold-oci.py#L69-L83), qui contrôle Ed25519, le BOM, le SBOM, l’archive interne et l’identité des images restaurées. Ne pas assouplir ce verrou pour l’exécuter sur un autre hôte. Le nouveau profil d’installation opérateur hors CI, le BOM produit et la qualification L4 ne sont pas livrés par ce dossier.

## Contrôler la signature avant de transférer les images

Le vérificateur de cette branche réutilise le contrôle d’admission du récepteur, sans Docker ni téléchargement. Depuis la racine du dépôt, avec Python 3 et OpenSSL sur Linux :

```bash
python3 v3-spike/kit/release-lab/check_named_e17_signed_support.py \
  .github/lab-pins/e17-named-ab91c2c9.json \
  archives/v3-full-enterprise-release-signed-producer.zip
```

`SIGNED_SUPPORT_VERIFIED_ONLY` confirme la signature Ed25519, le support, le BOM et les rapports SBOM des 24 images. Le [reçu sur l’original](support-verifie.json) ne confirme ni la charge OCI ni une nouvelle restauration. Une archive dont un octet a été modifié, un fichier d’épinglage altéré ou un lien symbolique sont rejetés.

## Procédure détaillée du socle persistant

Utiliser exclusivement un hôte LAB isolé autorisé, Linux amd64, un compte non root, Python 3.11+ avec PyYAML, OpenSSL, Docker rootless et Compose v2. Le démon doit être dédié, sans conteneur ni volume et avec uniquement l'image registry exacte préprovisionnée (référence dans la déclaration signée). Les ports loopback 15080 et 18080 doivent être libres. Prévoir le stockage des ZIP, du TAR, des blobs extraits et des images importées. Ne pas utiliser un démon partagé ou de production.

Depuis la racine du dépôt, après préparation réussie des archives dans un dossier neuf :

```bash
set -e
kit=v3-spike/kit/release-lab
receiver="$PWD/recepteur-e17"
project=v3-lab-demo
python3 "$kit/verify_prepared_e17.py" "$receiver"
python3 "$kit/import_prepared_e17.py" "$receiver" --authorized-lab
python3 "$kit/e17_base_lifecycle.py" install "$receiver" "$project" --authorized-lab
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
python3 "$kit/e17_lab_status.py" "$receiver" "$project"
# Vérifier GAMMA sur http://127.0.0.1:18080 depuis le poste LAB.
python3 "$kit/e17_base_lifecycle.py" stop "$receiver" "$project" --authorized-lab
python3 "$kit/e17_base_lifecycle.py" start "$receiver" "$project" --authorized-lab
python3 "$kit/e17_lab_status.py" "$receiver" "$project"
```

Critères de recette : 24 images importées avec identité signée, neuf services sains, trois volumes conservés, accès GAMMA local, conservation d'un enregistrement synthétique identifié avant/après arrêt et redémarrage. Le contrôle de santé seul ne prouve pas la persistance : comparer cet enregistrement dans le même projet et conserver les résultats sans secrets. En cas d'échec, arrêter la recette, inspecter l'état privé et ne pas supprimer automatiquement les volumes. Ne pas relancer l'import sur un moteur partiellement alimenté.

Cette procédure ne démarre pas le propriétaire E17 nominatif ni les consoles complémentaires. Aucun PASS de la recette CI historique n'est transféré au nouveau cycle de vie. Les preuves du socle persistant sont disponibles dans RECETTE-SOCLE-PERSISTANT.md ; les modifications ultérieures nécessitent une qualification ciblée.
