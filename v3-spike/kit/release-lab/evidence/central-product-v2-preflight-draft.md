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
