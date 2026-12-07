# E32 : relire le reçu action et Verify après arrêt du propriétaire

Après la jointure action+Temporal+Verify, la recette retire le conteneur de la cible synthétique et garde le volume nommé. Un processus dans la même appliance ouvre les deux enregistrements SQLite du Run en `mode=ro`, sans réseau, sans jeton et sans montage des sources. Il compare Run/incident/plan/cible, empreintes de l'action et du Verify, verdict et compteurs. La recette garde le reçu joint même si cette relecture échoue et n'émet un reçu durable séparé qu'au succès. Elle ne relance ni sonde, modèle ni action.

Qualification locale : 14 tests normaux et optimisés (4 nouveaux). Les reçus proviennent d'un proxy TCP et d'une base SQLite réels ; les services Core/Policy et l'historique Temporal sont simulés. Les deux ouvertures SQLite sont constatées `mode=ro`, mêmes octets avant/après, conservation de RECOVERED et NOT_RECOVERED, refus d'un autre Run, des reçus altérés et du journal manquant. Bash et enchaînement statique contrôlés. Aucun Docker, processus Temporal ni paquet signé exécuté.

Limites : le composant démontre la lecture de l'état propriétaire, pas un redémarrage de la stack ni la réouverture du magasin Policy/Temporal. Le premier producteur déjà préparé e30330a7 n'est pas modifié ; cette relecture est complémentaire.
