# #1035 : identité Git avant revue indépendante

Lecture du 7 décembre 2026 à 10 h 20 (Paris). Rien n'a été fusionné ni relancé.

- [Merge de test](https://github.com/alimtalbi-ata/aiops/commit/bd9c4bd59e762a65184ebc07844cdc13efe40d1f) : parents ordonnés CENTRAL `ef8dc21b052416f2e1fdc9e5dba449b464505fe4`, head `4a2386612e308a734980e552fe27de1b11e00afd`.
- Même arbre Git pour le head et le merge de test : `820685ae99b245796c523f434a6ac5a8fa652a61`. SHA recalculé localement à partir des 17 entrées racines GitHub, avec `git hash-object -t tree --stdin`.
- Les comparaisons CENTRAL→head et CENTRAL→merge ont la même base de divergence et les mêmes 33 chemins, blobs et statuts. Voir [le relevé](pr1035-git-identity-20261207.json).
- [Les deux jobs OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/47154712981) portent sur le **head**, pas sur l'objet merge. L'API du merge ne retourne aucun check-run direct. L'identité de l'arbre ne remplace ni la provenance d'exécution ni la validation de la configuration événementielle.
- [Archive de conservation](https://github.com/alimtalbi-ata/aiops/actions/runs/47159310904/artifacts/15753051653) : métadonnées visibles, octets non relus lors de ce contrôle. D doit encore rendre son verdict indépendant sur les originaux et qualifications applicables. HOLD inchangé.
