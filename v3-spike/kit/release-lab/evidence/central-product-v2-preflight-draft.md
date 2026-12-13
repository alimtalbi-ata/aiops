# Proposition de préflight produit V2 pour CENTRAL

Le contrat v1 CENTRAL est inchangé : 7 services, HITL séparé, Core seul propriétaire de migration. La preuve V2 LAB retient 9 services, HITL dans GAMMA, initialisation PostgreSQL applicative, état Temporal séparé, 2 images QA non exécutées dans le socle. Le projet de contrôle ne change ni le workflow CENTRAL, ni les compose en service, ni la provenance retenue.

## Entrée et sortie

- Fichiers à fournir par D après fixation du SHA : BOM produit V2, manifeste de provenance produit et Compose canonique matérialisé. Utiliser le SHA source et le SHA-256 du Compose depuis une référence revue séparément ; les valeurs déclarées dans les fichiers ne suffisent pas.
- Le BOM sépare les 9 rôles d'exécution des deux rôles de qualification. Manifeste et configuration OCI sont épinglés pour chaque rôle ; le manifeste de provenance lie les octets du BOM et du Compose ainsi que les références de licence, source, reçu registre et SPDX.
- Le validateur Compose V2 existant vérifie la séparation des réseaux, les ports, les volumes et le profil de schéma. Les données d'origine et le périmètre de la migration restent à approuver.
- `STATIC_PASS_ONLY` ne vérifie ni reçu de registre, ni signature, ni image, ni installation ; `product_bom=NOT_QUALIFIED` et production refusée. L'inventaire signé LAB a été explicitement refusé comme BOM produit en CLI.

## Conditions d'intégration

CENTRAL et D choisissent le contrat puis figent un SHA. D fournit et vérifie indépendamment les pièces et la provenance, C valide installation à froid et reprise du même candidat. Ne passer du job v1 à V2 qu'après accord explicite sur ce périmètre et uniquement avec ces intrants. Ne pas ajouter de faux `product-bom.json` aux branches de livraison.

Vérifications locales : 6 tests V2 ciblés en Python `-O`, 18 tests v1 inchangés, rejet en CLI de l'inventaire signé LAB. Les objets des tests unitaires ne sont pas un BOM.

## Séparer le registre produit du registre jetable

Passer `--registry-namespace HOTE/ESPACE` depuis la même référence revue que le SHA et le hash du Compose, jamais depuis le BOM. Les neuf images d'exécution et les deux images de recette doivent toutes relever de cet espace. Le contrôle refuse les références implicites, le registre LAB `127.0.0.1:15080/aiops-v3`, un autre hôte, ou un espace voisin même si BOM et provenance concordent.

Le [producteur LAB](https://github.com/alimtalbi-ata/aiops/blob/d482ff8405a3acca208f6e854a6483528a4c061a/v3-spike/kit/release-lab/console-release-ci.sh) détruit effectivement son registre après production. [L'export OCI LAB](https://github.com/alimtalbi-ata/aiops/blob/d482ff8405a3acca208f6e854a6483528a4c061a/v3-spike/kit/release-lab/oci_transport.py) vérifie les octets et digests servis par cette instance : ces preuves guident l'adaptation, mais ne sont pas un reçu d'un registre de livraison. Ne jamais substituer le nom d'hôte dans le BOM et conserver les anciens reçus.

Une fois le candidat et l'espace retenus, D relit depuis un récepteur indépendant les 11 manifestes par digest, vérifie la plate-forme et la configuration réellement servies, et compare les 11 SPDX et leurs reçus aux empreintes attendues. C contrôle ensuite le démarrage et la reprise avec le même Compose et les mêmes digests. Le préflight ne résout pas le DNS, ne contacte aucun registre et n'atteste aucune de ces étapes.

Vérification de ce delta : 8/8 tests ciblés en Python `-O`, dont mutations d'origine pour GAMMA et l'image QA E17. Aucun build, déploiement, changement CENTRAL ou verdict D.

## Raccord préparé : pièces de provenance par image

`product_v2_evidence_bytes.py` réutilise le préflight V2 et contrôle les octets du ZIP de preuves fourni par D : 11 reçus `registry/<rôle>.json` et 11 documents `spdx/<rôle>.spdx.json`, comparés aux empreintes du manifeste de provenance. Le contrôle ne sort aucun fichier du ZIP, refuse tout membre manquant, supplémentaire, dupliqué, altéré ou non régulier, et conserve `product_bom=NOT_QUALIFIED`. Il ne signe pas le manifeste et ne consulte pas le registre. Il attend toujours le candidat commun, un espace de livraison confirmé par CENTRAL/D et les preuves réelles produites à cet endroit. Aucun fichier LAB n'est promu en preuve produit.
